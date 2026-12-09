"""Converts CL022 (fertilizers) to records for the draft fertilizer lexicon of this proposal.

    python3 docs/proposals/fertilizer-lexicon/convert_cl022.py

Run from the repository root. Reads the CL022 spreadsheet from
docs/codelists/Code_lists_AgroConnect_master.zip and the current fertilizer records
(records/fertilizer, for the list entries made by tools/convert.py), and writes:

- records/fertilizer/<code>.json   every fertilizer, with composition, density, amount unit
- records/nutrient/<code>.json     the CL363 codes this proposal adds or restores
- records/unit/<code>.json         the CL020 codes this proposal adds

all under docs/proposals/fertilizer-lexicon/.
"""
import collections
import io
import json
import os
import re
import shutil
import sys
import zipfile
from decimal import Decimal

ROOT = os.getcwd()
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import xlsx_reader  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ZIP = os.path.join(ROOT, 'docs/codelists/Code_lists_AgroConnect_master.zip')
SHEET = 'CL022.Meststoffen.v2026p12.xlsx'
NSID = 'nl.agroconnect.codelist'
ADDED = '2026-12-09T00:00:00Z'

# Codes this proposal adds to CL363. The numbers are the next free ones; AgroConnect
# assigns the final codes.
NEW_NUTRIENTS = {
    '66': ('NO3', 'NO3 (nitraat)', 'child'),
    '67': ('K2O-total', 'K2O-totaal', 'parent'),
    '68': ('Mg', 'Mg', 'parent'),
    '69': ('Si', 'Si', 'parent'),
}
# S-ws (22) was deleted from CL363 in 2015 but CL022 still uses it: restored.
RESTORE_NUTRIENTS = ['22']
# Codes this proposal adds to CL020.
NEW_UNITS = {
    'KGM100LTR': ('kilogram per 100 litre', 'kilogram per 100 liter', 'kg/100 l'),
}

# Column → CL363 code.
NUTRIENTS = {
    'Org. subst.': '80', 'N': '1', 'NH4': '6', 'Nitraat': '66', 'P2O5': '15', 'K2O': '67',
    'SO3': '42', 'S-water oplosbaar': '22', 'Fe': '12', 'NaO': '10', 'CaO': '17', 'Mn': '18',
    'Cu': '11', 'MgO': '9', 'Mg': '68', 'Zn': '24', 'Bo': '23', 'Si': '69', 'Mo': '25',
}
EMPTY_COLUMNS = ['NH3', 'Ca']
# UoM → CL020 code: one unit per fertilizer, for all its composition values.
UNITS = {'%': 'P1', 'kg/ton': 'KGMTNE', 'g/l': 'GL', 'kg/100L': 'KGM100LTR'}
TYPES = {'MAN': 'inorganic', 'MOR': 'organic', 'MOR/MAN': 'organoMineral'}


def code(list_name, content):
    return {'listId': f'{NSID}.{list_name}', 'content': content}


def decimal(s):
    """A cell value as (Decimal, exponent of its last decimal, at most 0)."""
    d = Decimal('%.10g' % float(s)).normalize()
    return d, min(d.as_tuple().exponent, 0)


def write(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
        f.write('\n')


def entry(rkey, name, nl, scheme):
    return {
        'entryId': rkey, 'name': name, 'added': ADDED,
        'localized': [{'lang': 'nl', 'name': nl}],
        'thirdPartyIds': [{'content': rkey, 'schemeId': scheme}],
    }


def code_records(out):
    for rkey, (name, nl, pc) in NEW_NUTRIENTS.items():
        write(f'{out}/nutrient/{rkey}.json', {
            '$type': f'{NSID}.nutrient', 'listEntry': entry(rkey, name, nl, 'cl363'),
            'unit': code('unit', 'P1'), 'parentChild': pc,
        })
    for rkey in RESTORE_NUTRIENTS:
        rec = json.load(open(os.path.join(ROOT, f'records/nutrient/{rkey}.json')))
        rec['listEntry'].pop('deleted', None)
        rec['listEntry']['modified'] = ADDED
        write(f'{out}/nutrient/{rkey}.json', rec)
    for rkey, (name, nl, symbol) in NEW_UNITS.items():
        write(f'{out}/unit/{rkey}.json', {
            '$type': f'{NSID}.unit', 'listEntry': entry(rkey, name, nl, 'cl020'),
            'symbol': symbol, 'unitType': 'composed', 'uneceCommonCode': False,
        })


def main():
    out = os.path.join(HERE, 'records')
    shutil.rmtree(out, ignore_errors=True)
    code_records(out)

    rows = xlsx_reader.read(io.BytesIO(zipfile.ZipFile(ZIP).read(SHEET)))['Sheet1']
    header = rows[5]
    col = {h: i for i, h in enumerate(header) if h}
    missing = [h for h in [*NUTRIENTS, *EMPTY_COLUMNS, 'Type', 'UoM', 'Density g/l', 'Samenstelling', 'Opmerking'] if h not in col]
    if missing:
        sys.exit(f'columns not found: {missing}')
    data = [r + [''] * (len(header) - len(r)) for r in rows[6:] if any(c.strip() for c in r)]

    stats, problems = collections.Counter(), collections.Counter()
    for r in data:
        rkey = r[1]
        src = os.path.join(ROOT, f'records/fertilizer/{rkey}.json')
        if not os.path.exists(src):
            problems[f'{rkey}: no record in records/fertilizer'] += 1
            continue
        rec = json.load(open(src))
        rec['fertilizerType'] = TYPES[r[col['Type']]]
        for h in EMPTY_COLUMNS:
            if r[col[h]].strip():
                problems[f'column {h} has values but no code'] += 1

        values = [(NUTRIENTS[h], r[col[h]]) for h in NUTRIENTS if r[col[h]].strip()]
        uom = r[col['UoM']].strip()
        if values:
            if uom not in UNITS:
                problems[f'composition with unit {uom!r} dropped'] += 1
            else:
                parsed = [(n, *decimal(v)) for n, v in values]
                sf = min(e for _, _, e in parsed)
                rec['unitOfMeasurement'] = code('unit', UNITS[uom])
                if sf:
                    rec['scaleFactor'] = sf
                rec['composition'] = [
                    {'nutrient': code('nutrient', n), 'value': int(d.scaleb(-sf))} for n, d, _ in parsed
                ]
                stats['with composition'] += 1
                stats['composition values'] += len(parsed)
                stats[f'unit {UNITS[uom]}'] += 1

        density = r[col['Density g/l']].strip()
        if density:
            d, e = decimal(density)
            rec['density'] = {'value': int(d.scaleb(-e))} | ({'scaleFactor': e} if e else {})
            stats['with density'] += 1

        note = r[col['Opmerking']].lower()
        if 'uitgedrukt in liter' in note:
            rec['amountUnit'] = code('unit', 'LTR')
            stats['amount unit LTR'] += 1
        elif 'uitgedrukt in kg' in note:
            rec['amountUnit'] = code('unit', 'KGM')
            stats['amount unit KGM'] += 1

        text = r[col['Samenstelling']].strip()
        if text:
            rec['compositionText'] = text
            stats['with compositionText'] += 1

        write(f'{out}/fertilizer/{rkey}.json', rec)
        stats['fertilizers'] += 1

    for k in sorted(stats):
        print(f'{stats[k]:6d}  {k}')
    for k in sorted(problems):
        print(f'{problems[k]:6d}  PROBLEM {k}')


if __name__ == '__main__':
    main()
