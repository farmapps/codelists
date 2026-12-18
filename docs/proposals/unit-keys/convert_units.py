"""Gives the unit records (CL020) readable record keys, as unit-keys.json proposes.

    python3 docs/proposals/unit-keys/convert_units.py

Run from the repository root. Reads the current records in records/ and writes, under
docs/proposals/unit-keys/records/:

- unit/<key>.json      every unit under its readable key; the CL020 code stays in
                       thirdPartyIds (cl020), a UN/ECE Rec 20 common code is added as a
                       second id (unece-rec20) instead of the uneceCommonCode flag
- <list>/<rkey>.json   every record of another list that refers to a unit, with the
                       reference changed to the new key

A `.replace` file in unit/ tells the editor's dev-data script to drop the current unit
records first. Stops when a key is missing, not a valid record key, all digits, the same as
another key apart from case.
"""
import collections
import glob
import json
import os
import re
import shutil
import sys

ROOT = os.getcwd()
HERE = os.path.dirname(os.path.abspath(__file__))
UNIT = 'nl.agroconnect.codelist.unit'
RKEY = re.compile(r'[A-Za-z0-9.\-_:~]{1,512}')


def write(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
        f.write('\n')


def main():
    keys = json.load(open(os.path.join(HERE, 'unit-keys.json')))
    units = {os.path.basename(p)[:-5]: json.load(open(p))
             for p in glob.glob(os.path.join(ROOT, 'records/unit/*.json'))}
    errors = []
    for code in sorted(set(units) - set(keys)):
        errors.append(f'{code}: no key')
    for code in sorted(set(keys) - set(units)):
        errors.append(f'{code}: key for a code that is not in the list')
    seen = {}
    for code, key in keys.items():
        if not RKEY.fullmatch(key) or key in ('.', '..') or key.isdigit():
            errors.append(f'{code}: {key!r} is not a valid readable record key')
        if key.lower() in seen:
            errors.append(f'{code}: {key!r} is the same as {seen[key.lower()]!r} apart from case')
        seen[key.lower()] = key
    if errors:
        sys.exit('\n'.join(errors))

    out = os.path.join(HERE, 'records')
    shutil.rmtree(out, ignore_errors=True)
    stats = collections.Counter()

    for code, rec in units.items():
        e = rec['listEntry']
        e['entryId'] = keys[code]
        if rec.pop('uneceCommonCode', False):
            e['thirdPartyIds'].append({'content': code, 'schemeId': 'unece-rec20'})
            stats['units with a UN/ECE Rec 20 code'] += 1
        # descriptions that name a replacing unit by its code
        for d in [e] + e.get('localized', []):
            if d.get('description'):
                d['description'] = re.sub(r'\b(GL)\b', lambda m: keys[m.group(1)], d['description'])
        write(f'{out}/unit/{keys[code]}.json', rec)
        stats['units'] += 1
        if keys[code] == code:
            stats['units keeping their code' + (' (deleted)' if 'deleted' in e else '')] += 1
    open(f'{out}/unit/.replace', 'w').close()

    def fix(v):
        n = 0
        if isinstance(v, dict):
            if v.get('listId') == UNIT:
                v['content'] = keys[v['content']]
                return 1
            for x in v.values():
                n += fix(x)
        elif isinstance(v, list):
            for x in v:
                n += fix(x)
        return n

    for p in glob.glob(os.path.join(ROOT, 'records/*/*.json')):
        lst = p.split(os.sep)[-2]
        if lst == 'unit':
            continue
        rec = json.load(open(p))
        n = fix(rec)
        if n:
            write(f'{out}/{lst}/{os.path.basename(p)}', rec)
            stats[f'references: {lst}'] += n
            stats['references'] += n
            stats['records with references'] += 1

    for k in sorted(stats):
        print(f'{stats[k]:6d}  {k}')


if __name__ == '__main__':
    main()
