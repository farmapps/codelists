"""Converts CL263 (crop types) to records for the draft cropType lexicon of this proposal.

    python3 docs/proposals/croptype-lexicon/convert_cl263.py

Run from the repository root. Takes the crop types from records/cropType (maintained in the
records), converts CL260 and CL261 with tools/convert.py, reads the groups from the CL263 sheet
and adds what this proposal describes. Writes, all under
docs/proposals/croptype-lexicon/records/:

- cropType/<code>.json       every crop type, with its groups, provisional flag and GPC codes
- cropGroup/<code>.json      every crop group, with its cultivation group, plus the added codes
- cropSubgroup/<code>.json   every crop subgroup, with its crop group, plus the added codes

Prints a summary and the rows whose groups need checking at the source.
"""
import collections
import glob
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

ROOT = os.getcwd()
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import convert as C  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
NSID = 'nl.agroconnect.codelist'
ADDED = '2026-12-09T00:00:00Z'
UNSPECIFIED = 'niet gespecificeerd'
UNSPECIFIED_GROUP = ('9', '91')  # cultivation group, crop group for crops without groups

# Codes this proposal adds: (English, Dutch, parent). CL260 and CL261 have no English names,
# so `name` is the Dutch name, as for the other entries; the English name is a suggestion.
# The numbers are taken from the CL263 sheet (90, 901, 335) or are
# the next free ones (342, 343); AgroConnect assigns the final codes.
NEW_GROUPS = {
    '90': ('Mixed cropping', 'Mengteelt', '9'),
}
NEW_SUBGROUPS = {
    '901': ('Mixed cropping', 'Mengteelt', '90'),
    '335': ('House plants', 'Kamerplanten', '32'),
    '342': ('Succulents', 'Vetplanten', '34'),
    '343': ('Annual and biennial plants', '1-2-jarige plant', '34'),
}
# 341 has three meanings in the source. It keeps the meaning CL263 uses for 694 crops; the
# other two get their own code.
SUBGROUP_RENAMED = {'341': ('Herbaceous plants', 'Kruidachtige gewassen')}
SUBGROUP_BY_NAME = {('341', 'Vetplanten'): '342', ('341', '1-2-jarige plant'): '343'}
# GPC legend of the CL263 sheet.
GPC_STARS = {'*': '10003714', '**': '10003290', '***': '10003715'}


def code(list_name, content):
    return {'listId': f'{NSID}.{list_name}', 'content': content}


def write(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
        f.write('\n')


def new_entry(rkey, en, nl, scheme):
    return {
        'entryId': rkey, 'name': en, 'added': ADDED,
        'localized': [{'lang': 'nl', 'name': nl}],
        'thirdPartyIds': [{'content': rkey, 'schemeId': scheme}],
    }


def dutch(entry):
    return next((x['name'] for x in entry.get('localized', []) if x['lang'] == 'nl'), entry['name'])


def gpc_codes(cell):
    """GPC brick codes in a cell, or (None, reason) when the cell is not usable."""
    if not cell or cell == 'x':
        return [], None
    if '?' in cell:
        return None, 'uncertain'
    codes = [GPC_STARS[s] for s in re.findall(r'(?<!\*)\*{1,3}(?!\*)', cell)]
    codes += re.findall(r'\b10\d{6}\b', cell)  # GPC attribute values (30…) are left out
    if not codes:
        return None, 'no brick code'
    return list(dict.fromkeys(codes)), None


def main():
    config = json.load(open(C.CONFIG))
    units = C.load_units()
    out = os.path.join(HERE, 'records')
    shutil.rmtree(out, ignore_errors=True)
    with zipfile.ZipFile(C.ZIP) as zf, tempfile.TemporaryDirectory() as tmp:
        overview = C.read_overview(zf, config['overview'])
        conv = {cl: C.convert(cl, config['lists'][cl], zf, units, overview, tmp)
                for cl in ('CL260', 'CL261', 'CL263')}
    stats, check = collections.Counter(), []

    # Crop groups: parent from the first digit of the code (90 and 91 → 9).
    groups, _ = conv['CL260']
    for rkey, (en, nl, parent) in NEW_GROUPS.items():
        groups[rkey] = {'$type': f'{NSID}.cropGroup', 'listEntry': new_entry(rkey, nl, nl, 'cl260')}
    for rkey, rec in groups.items():
        rec['cultivationGroup'] = code('cultivationGroup', rkey[0])
        write(f'{out}/cropGroup/{rkey}.json', rec)

    # Crop subgroups: parent from the first two digits, except where the sheet says otherwise.
    subgroups, _ = conv['CL261']
    for rkey, (en, nl) in SUBGROUP_RENAMED.items():
        e = subgroups[rkey]['listEntry']
        e['name'], e['localized'], e['modified'] = nl, [{'lang': 'nl', 'name': nl}], ADDED
    for rkey, (en, nl, parent) in NEW_SUBGROUPS.items():
        subgroups[rkey] = {'$type': f'{NSID}.cropSubgroup', 'listEntry': new_entry(rkey, nl, nl, 'cl261')}
    for rkey, rec in subgroups.items():
        parent = NEW_SUBGROUPS.get(rkey, (None, None, rkey[:2]))[2]
        rec['cropGroup'] = code('cropGroup', parent)
        write(f'{out}/cropSubgroup/{rkey}.json', rec)

    # Crop types.
    crops = C.load_records('cropType')  # the records are the source; the sheet only for the groups
    sheet = conv['CL263'][1]['sheet']
    rows = collections.defaultdict(list)
    for r in sheet.rows[sheet.header_row + 1:]:
        c = C.normalise_code(sheet.value(r, 'Code gewassoort (CL263)'))
        if c:
            rows[C.to_rkey(c)].append(r)
    for rkey, rec in crops.items():
        # the row the converter kept: the first one that is not deleted, else the first
        cand = rows[rkey]
        r = next((x for x in cand if not C.excel_date(sheet.value(x, 'Datum afvoer'))), cand[0])
        v = lambda h: sheet.value(r, h)  # noqa: E731
        out_rec = {'$type': rec['$type'], 'listEntry': rec['listEntry']}
        t, g, s, sname = v('Code teeltgroep'), v('Code gewasgroep'), v('Code sub-gewasgroep'), v('Naam sub-gewasgroep')
        if not g:  # no groups in the sheet: crop group 91 "niet gespecificeerd" (in 9)
            t, g = UNSPECIFIED_GROUP
            check.append(f'{rkey}: no groups in the sheet, crop group {g} and cultivation group {t}')
            stats['without groups: 9 / 91'] += 1
        elif not t:  # the cultivation group of the crop group
            t = groups[g]['cultivationGroup']['content']
            check.append(f'{rkey}: no cultivation group in the sheet, {t} from crop group {g}')
        out_rec['cultivationGroup'] = code('cultivationGroup', t)
        out_rec['cropGroup'] = code('cropGroup', g)
        if s and sname.lower() != UNSPECIFIED:
            s = SUBGROUP_BY_NAME.get((s, sname), s)
            target = subgroups.get(s)
            if target is None or dutch(target['listEntry']).lower() != sname.lower():
                check.append(f'{rkey}: subgroup {v("Code sub-gewasgroep")} "{sname}" is not in CL261, left out')
            else:
                out_rec['cropSubgroup'] = code('cropSubgroup', s)
                stats['with crop subgroup'] += 1
                if target['cropGroup']['content'] != g:
                    check.append(f'{rkey}: subgroup {s} belongs to crop group '
                                 f'{target["cropGroup"]["content"]}, the crop to {g}')
        elif s:
            stats['subgroup not specified'] += 1
        if not g.startswith(t):
            check.append(f'{rkey}: crop group {g} is not in cultivation group {t}')
        if 'botanicalName' in rec:
            out_rec['botanicalName'] = rec['botanicalName']
        status = v('Gegeven')
        if status == 'Voorlopige code':
            out_rec['provisional'] = True
            stats['provisional'] += 1
        gpc, why = gpc_codes(v('GPC-Brick-code'))
        if gpc and re.search(r'\b30\d{6}\b', v('GPC-Brick-code')):
            stats['GPC attribute value left out, brick kept'] += 1
        if gpc:
            out_rec['listEntry']['thirdPartyIds'] += [{'content': x, 'schemeId': 'gs1-gpc'} for x in gpc]
            stats['with GPC brick code'] += 1
            stats['GPC brick codes'] += len(gpc)
        elif why:
            stats[f'GPC left out: {why}'] += 1
            check.append(f'{rkey}: GPC "{v("GPC-Brick-code")}" left out ({why})')
        write(f'{out}/cropType/{rkey}.json', out_rec)
        stats['crop types'] += 1

    stats['crop groups'] = len(groups)
    stats['crop subgroups'] = len(subgroups)
    for k in sorted(stats):
        print(f'{stats[k]:6d}  {k}')
    with open(os.path.join(HERE, 'check.txt'), 'w') as f:
        f.write('\n'.join(check) + '\n')
    print(f'{len(check):6d}  rows to check at the source, see check.txt')


if __name__ == '__main__':
    main()
