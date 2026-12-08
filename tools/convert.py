#!/usr/bin/env python3
"""Convert AgroConnect code list spreadsheets into nl.agroconnect.codelist.* records.

Usage: python3 tools/convert.py [list ...]     (default: all configured lists)

Reads the spreadsheets directly from docs/codelists/Code_lists_AgroConnect_master.zip
and writes records/<lexicon-name>/<code>.json. Existing records of a converted list
are removed first, so the output always mirrors the source.
"""
import datetime
import io
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
from xlsx_reader import read  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, 'docs/codelists/Code_lists_AgroConnect_master.zip')
NSID_PREFIX = 'nl.agroconnect.codelist'
RKEY = re.compile(r'^[A-Za-z0-9.\-_:~]{1,512}$')

EMPTY = {'', '-'}  # cell values meaning "no value"
UNIT = f'{NSID_PREFIX}.unit'


def cl020_fixup(f):
    """Known data errors in CL020 v2025p03."""
    if not f['en'] and not f['nl'] and f['extra'].get('symbol'):
        # imperial units: the English name was entered in the symbol column
        f['en'], f['extra']['symbol'] = f['extra']['symbol'], ''
    if f['code'] == 'CO2EQFPCM':
        # English name is 'pieces' (copy error); notes give the meaning
        f['en'] = 'kilogram CO2 equivalent per kilogram fat and protein corrected milk'
    if f['notes_nl'] == f['nl']:
        f['notes_nl'] = ''  # notes only repeat the Dutch name
    if f['code'] == 'GRMLTR':
        f['description'] = 'Replaced by GL'
    return f


# Per-list configuration. Column values are 0-based indexes in the data rows.
#   cols:  code, nl, en (required); added, modified, deleted (Excel dates);
#          notes_nl (Dutch description) -- all optional except code/added
#   extra: record property -> (column, mapping); mapping maps the cell value to
#          the output value (a (listId, code) tuple becomes a codeType reference,
#          None maps -> omit property); mapping None passes the cell value as-is
#   fixup: function(fields) -> fields, to repair known data errors
LISTS = {
    'CL020': {
        'file': 'CL020.UnitsOfMeasurement.v2025p03.xlsx',
        'sheet': 'Blad1',
        'header_row': 6,
        'lexicon': 'unit',
        'cols': {'code': 2, 'nl': 4, 'en': 5, 'added': 7, 'modified': 8, 'deleted': 9,
                 'notes_nl': 10},
        'extra': {
            'symbol': (3, None),
            'unitType': (1, {'Unit, basic': 'basic', 'Unit, composed': 'composed',
                             'Unit': None}),
            'uneceCommonCode': (6, {'1': True, '0': False}),
        },
        'fixup': cl020_fixup,
    },
    'CL363': {
        'file': 'CL363.Nutrienten.v2022p01.xlsx',
        'sheet': 'Blad1',
        'header_row': 4,          # 0-based row index of the column header
        'lexicon': 'nutrient',
        'cols': {'code': 2, 'nl': 3, 'en': 5, 'added': 7, 'deleted': 8},
        'extra': {
            'unit': (6, {
                'procent': (UNIT, 'P1'),   # CL020 P1 = percent
                'float': (UNIT, 'PH'),     # only used for pH; CL020 PH = acidity
            }),
            'parentChild': (4, {'P': 'parent', 'C': 'child'}),
        },
    },
}


def excel_date(value):
    """Excel serial (1900 date system) -> atproto datetime string."""
    if not value:
        return None
    days = float(value)
    d = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=days)
    return d.strftime('%Y-%m-%dT%H:%M:%SZ')


def normalise_code(code):
    code = code.strip()
    if re.fullmatch(r'\d+\.0', code):
        code = code[:-2]
    return code


def convert(cl, cfg, zf):
    with zf.open(cfg['file']) as fh:
        wb = read(io.BytesIO(fh.read()))
    rows = wb[cfg['sheet']]
    c = cfg['cols']
    extra = cfg.get('extra', {})

    records = {}
    for r in rows[cfg['header_row'] + 1:]:
        # data rows carry a list id (CLnnn) in column A; notes and separators do not
        if not r or not re.fullmatch(r'CL\d+', r[0].strip().upper()):
            continue
        f = {k: (r[i].strip() if i < len(r) else '') for k, i in c.items()}
        f = {k: ('' if v in EMPTY else v) for k, v in f.items()}
        f.setdefault('notes_nl', '')
        f['code'] = normalise_code(f['code'])
        f['extra'] = {p: (r[i].strip() if i < len(r) else '') for p, (i, _) in extra.items()}
        if r[0].strip().upper() != cl:
            print(f'  warning: {cl} code {f["code"]!r} has list id {r[0]!r} in column A')
        if 'fixup' in cfg:
            f = cfg['fixup'](f)
        code, nl, en = f['code'], f['nl'], f['en']
        if not code:
            raise ValueError(f'{cl}: row without code: {r}')
        if not RKEY.match(code) or code in ('.', '..'):
            raise ValueError(f'{cl}: code {code!r} is not a valid record key')
        if code in records:
            raise ValueError(f'{cl}: duplicate code {code!r}')
        if not (en or nl):
            raise ValueError(f'{cl}: code {code!r} has no name')
        entry = {
            'entryId': code,
            'name': en or nl,          # English is the main language; Dutch as fallback
        }
        if f.get('description'):
            entry['description'] = f['description']
        entry['added'] = excel_date(f.get('added'))
        if not entry['added']:
            raise ValueError(f'{cl}: code {code!r} has no added date')
        for k in ('modified', 'deleted'):
            if excel_date(f.get(k)):
                entry[k] = excel_date(f[k])
        if nl:
            loc = {'lang': 'nl', 'name': nl}
            if f['notes_nl']:
                loc['description'] = f['notes_nl']
            entry['localized'] = [loc]
        entry['thirdPartyIds'] = [{'content': code, 'schemeId': f'{NSID_PREFIX}.{cl.lower()}'}]
        record = {'$type': f"{NSID_PREFIX}.{cfg['lexicon']}", 'listEntry': entry}
        for prop, (_, mapping) in extra.items():
            raw = f['extra'].get(prop, '')
            if raw in EMPTY:
                continue
            if mapping is None:
                record[prop] = raw
                continue
            if raw not in mapping:
                raise ValueError(f'{cl}: code {code!r} has unmapped {prop} value {raw!r}')
            value = mapping[raw]
            if value is None:
                continue
            if isinstance(value, tuple):
                value = {'listId': value[0], 'content': value[1]}
            record[prop] = value
        records[code] = record

    out = os.path.join(ROOT, 'records', cfg['lexicon'])
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith('.json'):
            os.remove(os.path.join(out, f))
    for code, rec in records.items():
        with open(os.path.join(out, f'{code}.json'), 'w', encoding='utf-8') as fh:
            json.dump(rec, fh, ensure_ascii=False, indent=2)
            fh.write('\n')
    print(f'{cl} -> {out}: {len(records)} records')


def main(argv):
    wanted = [a.upper() for a in argv] or list(LISTS)
    with zipfile.ZipFile(ZIP) as zf:
        for cl in wanted:
            convert(cl, LISTS[cl], zf)


if __name__ == '__main__':
    main(sys.argv[1:])
