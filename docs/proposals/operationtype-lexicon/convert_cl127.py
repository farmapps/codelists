"""Converts the WUR concept for CL291/CL293/CL292 (v2026p01) and its CL127 mapping to records.

    python3 docs/proposals/operationtype-lexicon/convert_cl127.py [concept.xlsx | mail.eml]

Run from the repository root. Without an argument it reads the workbook attached to the mail in
docs/codelists/email cl127/. CL127 itself (names, dates) comes from the AgroConnect zip through
tools/convert.py (v2026p04); the concept adds the hierarchy and the mapping. Writes, all under
docs/proposals/operationtype-lexicon/records/:

- culturalPractice/<code>.json        CL291 level 1
- culturalPracticeDetail/<code>.json  CL293 level 2, with its level 1
- operationTechnique/<code>.json      CL292, with the level-2 practices it may be used for
- operationType/<code>.json           CL127, with its level 1, level 2, technique and the
                                      extra operations of a combined code

A `.replace` file in the first three folders tells the editor's dev-data script to drop the
current records of the list first (CL292 9999 is left out).

Prints a summary and writes the rows to look at to check.txt.
"""
import collections
import email
import email.policy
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
import xlsx_reader  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
NSID = 'nl.agroconnect.codelist'
MAIL = os.path.join(ROOT, 'docs/codelists/email cl127/Bewerkingen in codelijsten.eml')
CONCEPT = '2026-12-14T00:00:00Z'  # date of the concept (v2026p01)
UNKNOWN = '9999'                  # "Unknown" / "not specified": left out, a missing field means unknown

LISTS = {  # sheet, lexicon, scheme, column of the parent (None for level 1), status column
    'CL291': ('CL291 Level1', 'culturalPractice', None, 3),
    'CL293': ('CL293 Level2', 'culturalPracticeDetail', 1, 4),
    'CL292': ('CL292 OperationTechnique', 'operationTechnique', None, 3),
}


def code(list_name, content):
    return {'listId': f'{NSID}.{list_name}', 'content': content}


def write(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
        f.write('\n')


def workbook(path, tmp):
    if path.endswith('.eml'):
        msg = email.message_from_bytes(open(path, 'rb').read(), policy=email.policy.default)
        part = next(p for p in msg.walk() if (p.get_filename() or '').endswith('.xlsx'))
        path = os.path.join(tmp, 'concept.xlsx')
        with open(path, 'wb') as f:
            f.write(part.get_payload(decode=True))
    return xlsx_reader.read(path)


def current(lexicon):
    """Records in the repository now, by record key."""
    out = {}
    for p in glob.glob(os.path.join(ROOT, 'records', lexicon, '*.json')):
        out[os.path.basename(p)[:-5]] = json.load(open(p))
    return out


def entry(rkey, en, nl, status, scheme, old):
    """List entry for a code of the concept. Keeps the added date of the current record."""
    e = {'entryId': rkey, 'name': en,
         'added': old['listEntry']['added'] if old else CONCEPT}
    if status == 'gewijzigd' or (old and status == 'bestaand' and old['listEntry']['name'] != en):
        e['modified'] = CONCEPT
    if status.startswith('vervalt'):
        e['deleted'] = CONCEPT
    e['localized'] = [{'lang': 'nl', 'name': nl}]
    e['thirdPartyIds'] = [{'content': rkey, 'schemeId': scheme}]
    return e


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else MAIL
    out = os.path.join(HERE, 'records')
    shutil.rmtree(out, ignore_errors=True)
    stats, check = collections.Counter(), []
    with tempfile.TemporaryDirectory() as tmp:
        wb = workbook(src, tmp)
        config = json.load(open(C.CONFIG))
        units = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(ROOT, 'records/unit/*.json'))}
        with zipfile.ZipFile(C.ZIP) as zf:
            overview = C.read_overview(zf, config['overview'])
            cl127, _ = C.convert('CL127', config['lists']['CL127'], zf, units, overview, tmp)

    # The three lists of the concept.
    recs = {}
    for cl, (sheet, lexicon, parent_col, status_col) in LISTS.items():
        old = current(lexicon)
        recs[cl] = {}
        for r in wb[sheet][1:]:
            rkey, en, nl = r[0], r[status_col - 2], r[status_col - 1]
            if rkey == UNKNOWN:
                stats[f'{cl}: {UNKNOWN} left out'] += 1
                continue
            status = r[status_col]
            rec = {'$type': f'{NSID}.{lexicon}',
                   'listEntry': entry(rkey, en, nl, status, cl.lower(), old.get(rkey))}
            if parent_col is not None:
                rec['culturalPractice'] = code('culturalPractice', r[parent_col])
            recs[cl][rkey] = rec
            stats[f'{cl}: {status.split(" ")[0]}'] += 1
        gone = sorted(k for k in old if k not in recs[cl])
        if gone:
            check.append(f'{cl}: current records not in the concept, removed: {", ".join(gone)}')

    # Hierarchy: the level-2 practices a technique may be used for.
    allowed, dropped = collections.defaultdict(list), collections.defaultdict(list)
    for r in wb['Hiërarchie'][1:]:
        l1, l2, ot, status = r[0], r[3], r[6], r[9]
        if l2 == UNKNOWN:
            continue
        if recs['CL293'].get(l2, {}).get('culturalPractice', {}).get('content') != l1:
            check.append(f'hierarchy {l1}/{l2}/{ot}: {l2} is not in {l1}')
        if status.startswith('vervalt'):
            stats['hierarchy: combinations dropped (proposed by the concept)'] += 1
            dropped[ot].append(l2)
            continue
        if ot == UNKNOWN:
            stats[f'hierarchy: combinations with technique {UNKNOWN} left out'] += 1
            continue
        if l2 not in allowed[ot]:
            allowed[ot].append(l2)
            stats['hierarchy: combinations'] += 1
    for ot, rec in recs['CL292'].items():
        if not allowed.get(ot) and 'deleted' in rec['listEntry']:
            allowed[ot] = dropped[ot]  # a deleted technique keeps the combination it had
        if allowed.get(ot):
            rec['culturalPracticeDetails'] = [code('culturalPracticeDetail', x) for x in allowed[ot]]
            if len(allowed[ot]) > 1:
                stats['CL292: techniques for more than one level 2'] += 1
        else:
            check.append(f'CL292 {ot}: in no combination of the hierarchy')

    # CL127: the mapping.
    mapping = {r[0]: r for r in wb['CL127 mapping'][1:]}
    for rkey, rec in cl127.items():
        r = mapping.get(rkey)
        if r is None:
            check.append(f'CL127 {rkey} "{rec["listEntry"]["name"]}": not in the mapping '
                         f'(added in v2026p04, the concept is based on v2026p03)')
            stats['CL127: without mapping'] += 1
            continue
        l1, l2, ot, extra, kind = r[4], r[6], r[8], r[10], r[12]
        if l1 != UNKNOWN:
            rec['culturalPractice'] = code('culturalPractice', l1)
        if l2 and l2 != UNKNOWN:
            rec['culturalPracticeDetail'] = code('culturalPracticeDetail', l2)
        if ot and ot != UNKNOWN:
            rec['operationTechnique'] = code('operationTechnique', ot)
            if l2 not in allowed.get(ot, []):
                check.append(f'CL127 {rkey}: {l2}/{ot} is not a combination of the hierarchy')
        if extra:
            ops = []
            for x in re.findall(r'(\d+)/(\d+)', extra):
                op = {'culturalPracticeDetail': code('culturalPracticeDetail', x[0])}
                if x[1] != UNKNOWN:
                    op['operationTechnique'] = code('operationTechnique', x[1])
                ops.append(op)
            rec['additionalOperations'] = ops
            stats['CL127: with additional operations'] += 1
        stats[f'CL127 mapping: {kind}'] += 1
        if kind in ('Te beoordelen', 'Dubbel / bijna dubbel'):
            check.append(f'CL127 {rkey} "{r[2]}" ({kind}): {r[13]}')
    for rkey in sorted(set(mapping) - set(cl127)):
        check.append(f'CL127 {rkey}: in the mapping, not in CL127 v2026p04 ({mapping[rkey][13]})')

    # Every reference has to exist and not be deleted.
    lists = {'culturalPractice': recs['CL291'], 'culturalPracticeDetail': recs['CL293'],
             'operationTechnique': recs['CL292']}

    def refs(rec):
        for k, v in rec.items():
            if isinstance(v, dict) and 'listId' in v:
                yield v
            elif isinstance(v, list):
                for x in v:
                    yield from refs(x) if 'listId' not in x else [x]
    for group in (recs['CL293'], recs['CL292'], cl127):
        for rkey, rec in group.items():
            for ref in refs(rec):
                target = lists[ref['listId'].rsplit('.', 1)[1]].get(ref['content'])
                if target is None or 'deleted' in target['listEntry']:
                    check.append(f'{rec["$type"].rsplit(".", 1)[1]} {rkey}: '
                                 f'{ref["listId"]} {ref["content"]} does not exist or is deleted')

    for cl, (_, lexicon, _, _) in LISTS.items():
        for rkey, rec in recs[cl].items():
            write(f'{out}/{lexicon}/{rkey}.json', rec)
        open(f'{out}/{lexicon}/.replace', 'w').close()
    for rkey, rec in cl127.items():
        write(f'{out}/operationType/{rkey}.json', rec)

    for k in sorted(stats):
        print(f'{stats[k]:6d}  {k}')
    with open(os.path.join(HERE, 'check.txt'), 'w') as f:
        f.write('\n'.join(check) + '\n')
    print(f'{len(check):6d}  rows to check, see check.txt')


if __name__ == '__main__':
    main()
