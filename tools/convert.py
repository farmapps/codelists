#!/usr/bin/env python3
"""Convert AgroConnect code list spreadsheets into nl.agroconnect.codelist.* records.

Usage: python3 tools/convert.py [CLnnn ...]     (default: all configured lists)

Reads the spreadsheets from docs/codelists/Code_lists_AgroConnect_master.zip, driven by
tools/codelists.json, and writes:
  records/<lexicon>/<rkey>.json                      one record per code
  lexicons/nl/agroconnect/codelist/<lexicon>.json    generated record lexicons
  docs/conversion-report.md                          what was converted / skipped

Configuration per list (tools/codelists.json, "lists" -> "CLnnn"):
  lexicon      NSID name of the list (nl.agroconnect.codelist.<lexicon>)
  title        English title, used in the lexicon description
  file         spreadsheet file name inside the zip (.xlsx or .xls)
  sheet        sheet name (default: first sheet in which the code column is found)
  header_row   0-based header row (default: first row containing the code column)
  data_row     0-based first data row (default: the row after header_row), for sheets with
               a second header row below the header
  columns      role -> column spec. Roles: code, en, nl, de, fr, added, modified,
               deleted, notes. A column spec is a header text (matched case- and
               whitespace-insensitive), a 0-based column index, a list of specs
               (first non-empty value wins) or a template "{Header A}: {Header B}".
  source       "records": the list is maintained in records/<lexicon> and is not converted
               (its records and lexicon are not overwritten; the min set lists)
  notes_lang   language of the notes column: "nl" (default) or "en"
  key          template for the record key when the code alone is not unique
  duplicates   "current" (default: identical repeats are merged; on conflict an entry
               that is not deleted wins, else the first; conflicts are reported) or "error"
  key          may reference mapped extra properties as {@property}
  integer_key  [[column spec, digits], ...]: the record key is an integer made of these
               columns, each zero-padded to its number of digits (CL264: crop type 7 and
               variety 5, so 8000028 and 17983 give 800002817983). It doesn't change when
               rows are added or reordered. A value that isn't a number or has more digits
               stops the conversion. Replaces key.
  localized    false: no localized names (the name is the first of en, nl, de, fr)
  third_party_ids  false: no thirdPartyIds, for lists whose entries have no code of their
               own, such as mapping tables (CL264)
  listid       false when the sheet has no list id column (default: rows are only taken
               when their list id matches the list)
  listid_also  extra list ids accepted in the list id column (typos in the source)
  extra        record property -> {"col": spec, "map": {...}, "ref": list nsid,
               "type": "string"|"boolean"|"integer"}; see lexicon generation below. With
               "scheme": the value goes to thirdPartyIds with that schemeId instead of
               setting a property: without "map" the cell value (CL263: eppo), with "map"
               the code when the mapped value is true (CL020: unece-rec20)
  fixup        name of a Python fixup function in FIXUPS
  keys         code -> record key: readable record keys instead of the codes (CL363, CL020).
               Every code needs one, or the conversion stops. The code stays in thirdPartyIds.
               References to units are given as CL020 codes and written as their keys.
  add          code -> {en, nl, added (yyyy-mm-dd), extra: {property: raw cell value}}: codes
               that are not in the spreadsheet (yet), converted like a row. With keys, the
               dict key is the record key, and an optional "code" is the code in the source
               list once it is assigned (thirdPartyIds).
  restore      record key -> date (yyyy-mm-dd): deleted codes that are still used; the deleted
               date is removed and modified set
  composition  CL022: mapping of the fertilizer columns (type, unit, one column per nutrient
               -> CL363 code, density, composition text, amount unit), see add_composition
  manual_lexicon  true when the lexicon file is maintained by hand
"""
import collections
import datetime
import decimal
import glob
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
from xlsx_reader import read  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, 'docs/codelists/Code_lists_AgroConnect_master.zip')
CONFIG = os.path.join(ROOT, 'tools/codelists.json')
LEXDIR = os.path.join(ROOT, 'lexicons/nl/agroconnect/codelist')
REPORT = os.path.join(ROOT, 'docs/conversion-report.md')
NSID_PREFIX = 'nl.agroconnect.codelist'
UNIT = f'{NSID_PREFIX}.unit'
RKEY = re.compile(r'^[A-Za-z0-9.\-_:~]{1,512}$')
EMPTY = {'', '-'}  # cell values meaning "no value"
ROLES = ('code', 'en', 'nl', 'de', 'fr', 'added', 'modified', 'deleted', 'notes')
LISTID_HEADERS = {'codelijst nummer', 'codelijst', 'nr. codelijst', 'id code list', 'code list id',
                  'code coderingslijst', 'code list', 'codelist id', 'identifier code list', 'id codelijst'}
MAX_NAME = 100


# ---------------------------------------------------------------- fixups

def cl020_fixup(f):
    """Known data errors in CL020 v2025p03."""
    if not f['en'] and not f['nl'] and f['extra'].get('symbol'):
        # imperial units: the English name was entered in the symbol column
        f['en'], f['extra']['symbol'] = f['extra']['symbol'], ''
    if f['code'] == 'CO2EQFPCM':
        # English name is 'pieces' (copy error); notes give the meaning
        f['en'] = 'kilogram CO2 equivalent per kilogram fat and protein corrected milk'
    if f['notes'] == f['nl']:
        f['notes'] = ''  # notes only repeat the Dutch name
    if f['code'] == 'GRMLTR':
        f['description'] = 'Replaced by g-per-L'
        f['notes'] = f['notes'].replace('GL', 'g-per-L')
    return f


def cl372_fixup(f):
    """CL372: the code is spread over four 2-digit cells."""
    f['code'] = ''.join(p.zfill(2) for p in f['code'].split('|'))
    return f


FIXUPS = {'cl020': cl020_fixup, 'cl372': cl372_fixup}


# ---------------------------------------------------------------- helpers

def norm(h):
    return re.sub(r'\s+', ' ', str(h)).strip().lower()


def excel_date(value):
    """Excel serial (1900 date system) or d-m-yyyy text -> atproto datetime, or None."""
    if not value:
        return None
    v = value.strip()
    if re.fullmatch(r'\d+(\.\d+)?', v):
        d = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=float(v))
    else:
        m = re.fullmatch(r'(\d{1,2})-(\d{1,2})-(\d{4})', v)
        if not m:
            return None
        d = datetime.datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    if not 1900 < d.year < 2100:
        return None
    return d.strftime('%Y-%m-%dT%H:%M:%SZ')


def normalise_code(code):
    code = re.sub(r'\s+', ' ', code).strip()
    if re.fullmatch(r'\d+\.0', code):
        code = code[:-2]
    return code


def integer_key(cl, sheet, r, parts):
    """The integer record key of row r: the columns of parts, each zero-padded to its digits."""
    key = ''
    for spec, digits in parts:
        v = sheet.value(r, spec)
        if not re.fullmatch(r'\d+', v) or len(v.lstrip('0') or '0') > digits:
            raise ValueError(f'{cl}: {v!r} in {spec!r} is not a number of at most {digits} digits')
        key += v.lstrip('0').rjust(digits, '0')
    return str(int(key))


def to_rkey(code):
    """Map a code to a valid record key; the original code stays in thirdPartyIds."""
    k = code.replace('&lt', 'lt').replace('&gt', 'gt').replace('<', 'lt').replace('>', 'gt')
    k = k.replace('%', 'pct').replace('+', 'plus').replace('&', 'and')
    k = re.sub(r'\s+', '_', k.strip())
    k = re.sub(r'[^A-Za-z0-9.\-_:~]', '-', k)
    k = re.sub(r'([-_])[-_]+', r'\1', k).strip('-_')
    if not k or k in ('.', '..') or not re.search(r'[A-Za-z0-9]', k) or len(k) > 512:
        return None
    return k


def truncate(s, n):
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


def load_workbook(zf, name, tmp):
    data = zf.read(name)
    if name.endswith('.xls'):
        src = os.path.join(tmp, 'in.xls')
        with open(src, 'wb') as fh:
            fh.write(data)
        subprocess.run(['soffice', '--headless', '--convert-to', 'xlsx', '--outdir', tmp, src],
                       check=True, capture_output=True)
        with open(os.path.join(tmp, 'in.xlsx'), 'rb') as fh:
            data = fh.read()
    return read(io.BytesIO(data))


class Sheet:
    """Resolves column specs against the header row of a sheet."""

    def __init__(self, rows, header_row):
        self.rows = rows
        self.header_row = header_row
        self.header = [norm(h) for h in rows[header_row]]

    def index(self, spec):
        if isinstance(spec, int):
            return spec
        n = norm(spec)
        if n in self.header:
            return self.header.index(n)
        raise KeyError(f'column {spec!r} not found in header {self.rows[self.header_row]}')

    def used(self, spec):
        """Column indexes a spec refers to."""
        if spec is None:
            return []
        if isinstance(spec, list):
            return [i for s in spec for i in self.used(s)]
        if isinstance(spec, str) and '{' in spec:
            return [self.index(h) for h in re.findall(r'\{([^}]+)\}', spec)]
        return [self.index(spec)]

    def value(self, row, spec):
        if spec is None:
            return ''
        if isinstance(spec, list):
            for s in spec:
                v = self.value(row, s)
                if v:
                    return v
            return ''
        if isinstance(spec, str) and '{' in spec:
            # template: empty placeholders are left out together with the text before them
            out, sep = '', ''
            for tok in re.split(r'(\{[^}]+\})', spec):
                if tok.startswith('{'):
                    v = self.value(row, tok[1:-1])
                    if v:
                        # separators between values; leading text is kept when it holds letters
                        out += (sep if out or re.search(r'[A-Za-z0-9]', sep) else '') + v
                    sep = ''
                else:
                    sep += tok
            return out
        i = self.index(spec)
        v = row[i].strip() if i < len(row) else ''
        if re.fullmatch(r'-?\d+\.\d{12,}', v):
            v = '%.10g' % float(v)  # binary float noise, e.g. 9.1999999999999993
        return '' if v in EMPTY else re.sub(r'\s+', ' ', v)


def find_header(rows, spec):
    if isinstance(spec, list):
        spec = spec[0]
    if isinstance(spec, str) and '{' in spec:
        spec = re.findall(r'\{([^}]+)\}', spec)[0]
    if isinstance(spec, int):
        raise ValueError('header_row is required when the code column is given by index')
    for i, r in enumerate(rows[:30]):
        if norm(spec) in [norm(h) for h in r]:
            return i
    return None


def iso_date(value):
    """yyyy-mm-dd (used in tools/codelists.json) -> atproto datetime, or None."""
    if value and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return value + 'T00:00:00Z'
    return None


def scaled(value):
    """A cell value as (Decimal, exponent of its last decimal, at most 0)."""
    d = decimal.Decimal('%.10g' % float(value)).normalize()
    return d, min(d.as_tuple().exponent, 0)


def composition_columns(sheet, c):
    cols = [c['type']['col'], c['unit']['col'], *c['nutrients'], *c['empty'], c['density'], c['text'],
            c['amount_unit']['col']]
    return [sheet.index(h) for h in cols]


def check_composition(sheet, c):
    composition_columns(sheet, c)  # raises KeyError when a column is missing
    for h in c['empty']:
        i = sheet.index(h)
        if any(i < len(r) and r[i].strip() not in EMPTY for r in sheet.rows[sheet.header_row + 1:]):
            raise ValueError(f'column {h!r} has values but no nutrient code (composition.empty)')


def add_composition(record, sheet, r, c, units, report):
    """CL022: type, composition, density, amount unit and composition text of a fertilizer."""
    nsid = lambda name, content: {'listId': f'{NSID_PREFIX}.{name}', 'content': content}  # noqa: E731
    stats = report['composition']
    t = sheet.value(r, c['type']['col'])
    if t:
        record['fertilizerType'] = c['type']['map'][t]
        stats[record['fertilizerType']] += 1
    values = [(n, sheet.value(r, h)) for h, n in c['nutrients'].items() if sheet.value(r, h)]
    if values:
        uom = sheet.value(r, c['unit']['col'])
        unit = c['unit']['map'].get(uom)
        if unit is None or unit not in units:
            report['unknown_units'].add(uom)
        else:
            parsed = [(n, *scaled(v)) for n, v in values]
            sf = min(e for _, _, e in parsed)
            record['unitOfMeasurement'] = nsid('unit', units[unit])  # one unit for all values
            if sf:
                record['scaleFactor'] = sf
            record['composition'] = [{'nutrient': nsid('nutrient', n), 'value': int(d.scaleb(-sf))}
                                     for n, d, _ in parsed]
            stats['with composition'] += 1
            stats['composition values'] += len(parsed)
    density = sheet.value(r, c['density'])
    if density:
        d, e = scaled(density)
        record['density'] = {'value': int(d.scaleb(-e))} | ({'scaleFactor': e} if e else {})
        stats['with density'] += 1
    note = sheet.value(r, c['amount_unit']['col']).lower()
    for text, unit in c['amount_unit']['match'].items():
        if text in note:
            record['amountUnit'] = nsid('unit', units[unit])
            stats['with amount unit'] += 1
            break
    text = sheet.value(r, c['text'])
    if text:
        record['compositionText'] = truncate(text, 300)
        stats['with composition text'] += 1


# ---------------------------------------------------------------- conversion

def convert(cl, cfg, zf, units, overview, tmp):
    wb = load_workbook(zf, cfg['file'], tmp)
    cols = cfg['columns']
    code_spec = cols['code']
    if isinstance(code_spec, dict):  # {"join": [...]} -> cells joined with '|'
        code_spec = code_spec['join']
    sheets = [cfg['sheet']] if 'sheet' in cfg else list(wb)
    sheet = None
    for sn in sheets:
        rows = wb[sn]
        hr = cfg.get('header_row')
        if hr is None:
            hr = find_header(rows, code_spec if not isinstance(cols['code'], dict) else cols['code']['join'][0])
        if hr is not None:
            sheet = Sheet(rows, hr)
            break
    if sheet is None:
        raise ValueError(f'{cl}: code column {code_spec!r} not found')

    listid_col = next((i for i, h in enumerate(sheet.header) if h in LISTID_HEADERS), None)
    if cfg.get('listid') is False:
        listid_col = None
    extra = cfg.get('extra', {})
    fixup = FIXUPS.get(cfg.get('fixup'))
    report = {'skipped': [], 'fallback_added': 0, 'truncated': 0, 'unknown_units': set(),
              'rkey_changed': 0, 'duplicates': [], 'composition': collections.Counter(), 'keyed': 0}

    def code_of(r):
        if isinstance(cols['code'], dict):
            return '|'.join(sheet.value(r, s) or '00' for s in code_spec)
        return normalise_code(sheet.value(r, code_spec))

    list_added = excel_date(overview.get(cl, {}).get('added')) or \
        f"{re.search(r'v(\d{4})', cfg['file']).group(1)}-01-01T00:00:00Z"
    accepted_ids = {cl} | set(cfg.get('listid_also', []))
    rows = []
    for r in sheet.rows[cfg.get('data_row', sheet.header_row + 1):]:
        if not any(r):
            continue
        if listid_col is not None:
            lid = r[listid_col].strip() if listid_col < len(r) else ''
            m = re.fullmatch(r'(CL)?\s*0*(\d+)(\.\S*)?', lid, re.I)
            if not m or 'CL%03d' % int(m.group(2)) not in accepted_ids:
                continue  # notes, separators, sub-headers, rows of other lists
        code = code_of(r)
        if not code or (isinstance(cols['code'], dict) and not code.strip('0|')):
            continue
        f = {role: sheet.value(r, cols.get(role)) for role in ROLES if role != 'code'}
        f['code'] = code
        f['extra'] = {p: sheet.value(r, x['col']) for p, x in extra.items()}
        f['description'] = ''
        f['row'] = r
        if fixup:
            f = fixup(f)
        rows.append(f)
    # codes that are not (or no longer) in the spreadsheet; see "add" in the module docstring
    for code, a in cfg.get('add', {}).items():
        f = {role: '' for role in ROLES} | {k: v for k, v in a.items() if k != 'extra'}
        f.update(code=code, description='', row=None, added_entry=True,
                 extra={p: a.get('extra', {}).get(p, '') for p in extra})
        rows.append(f)

    composition = cfg.get('composition')
    if composition:
        check_composition(sheet, composition)
    records, seen = {}, {}
    for f in rows:
        r = f['row']
        code = f['code']
        name = f['en'] or f['nl'] or f['de'] or f['fr']
        if not name:
            report['skipped'].append((code, 'no name'))
            continue
        keys = cfg.get('keys')
        if keys and not f.get('added_entry'):
            if code not in keys:
                raise ValueError(f'{cl}: code {code!r} has no record key in "keys"')
            raw_key = keys[code]
            if to_rkey(raw_key) != raw_key or re.fullmatch(r'\d+', raw_key):
                raise ValueError(f'{cl}: {raw_key!r} (code {code!r}) is not a readable record key')
        elif cfg.get('integer_key'):
            raw_key = integer_key(cl, sheet, r, cfg['integer_key'])
        elif cfg.get('key'):
            key_spec = cfg['key']
            for prop, x in extra.items():  # {@prop}: mapped value of an extra property
                if '{@' + prop + '}' in key_spec:
                    key_spec = key_spec.replace('{@' + prop + '}', str(x['map'].get(f['extra'][prop]) or ''))
            raw_key = sheet.value(r, key_spec) if '{' in key_spec else key_spec
        else:
            raw_key = code
        rkey = to_rkey(raw_key)
        if rkey is None:
            report['skipped'].append((code, 'code cannot be used as record key'))
            continue
        if rkey != raw_key:
            report['rkey_changed'] += 1
        if keys and not f.get('added_entry'):
            report['keyed'] += 1
        if rkey in records:
            if cfg.get('duplicates') == 'error':
                raise ValueError(f'{cl}: duplicate record key {rkey!r} (code {code!r})')
            if seen[rkey] != (name, f['nl']):
                report['duplicates'].append(code)
            # an entry that is still valid wins over a deleted one; otherwise the first stays
            if not ('deleted' in records[rkey]['listEntry'] and not excel_date(f['deleted'])):
                continue
        seen[rkey] = (name, f['nl'])

        entry = {'entryId': rkey, 'name': truncate(name, MAX_NAME)}
        if len(name) > MAX_NAME:
            report['truncated'] += 1
            entry['description'] = truncate(name, 300)
        notes_lang = cfg.get('notes_lang', 'nl')
        if f['description']:
            entry['description'] = f['description']
        elif f['notes'] and notes_lang == 'en':
            entry['description'] = truncate(f['notes'], 300)
        added = excel_date(f['added']) or iso_date(f['added'])
        if not added:
            added = list_added
            report['fallback_added'] += 1
        entry['added'] = added
        for k in ('modified', 'deleted'):
            if excel_date(f[k]):
                entry[k] = excel_date(f[k])
        localized = []
        for lang in ('nl', 'de', 'fr'):
            if f[lang]:
                loc = {'lang': lang, 'name': truncate(f[lang], MAX_NAME)}
                if lang == notes_lang and f['notes']:
                    loc['description'] = truncate(f['notes'], 300)
                localized.append(loc)
        if localized and cfg.get('localized', True):
            entry['localized'] = localized
        source_code = code
        if f.get('added_entry') and keys:
            source_code = cfg['add'][code].get('code')  # None until the code is assigned
        if source_code and cfg.get('third_party_ids', True):
            entry['thirdPartyIds'] = [{'content': source_code.replace('|', ''), 'schemeId': cl.lower()}]
        record = {'$type': f"{NSID_PREFIX}.{cfg['lexicon']}", 'listEntry': entry}

        for prop, x in extra.items():
            raw = f['extra'].get(prop, '')
            if raw in EMPTY:
                continue
            if 'map' in x:
                if raw not in x['map']:
                    raise ValueError(f'{cl}: code {code!r} has unmapped {prop} value {raw!r}')
                value = x['map'][raw]
                if value is None:
                    continue
                if isinstance(value, list):
                    value = {'listId': value[0], 'content': units[value[1]] if value[0] == UNIT else value[1]}
                if x.get('scheme'):  # an identifier in another scheme, not a property
                    if value is True:
                        entry.setdefault('thirdPartyIds', []).append({'content': code, 'schemeId': x['scheme']})
                    continue
            elif x.get('scheme'):  # the cell value is the identifier in that scheme
                entry.setdefault('thirdPartyIds', []).append({'content': raw, 'schemeId': x['scheme']})
                continue
            elif x.get('ref'):
                if x['ref'] == UNIT and raw not in units:
                    report['unknown_units'].add(raw)
                    continue
                value = {'listId': x['ref'], 'content': units[raw] if x['ref'] == UNIT else raw}
            elif x.get('type') == 'boolean':
                value = raw.lower() in ('1', 'ja', 'yes', 'x', 'true', 'wel')
            elif x.get('type') == 'integer':
                if not re.fullmatch(r'-?\d+(\.0+)?', raw):
                    continue  # not a number (e.g. a dash meaning "none")
                value = int(float(raw))
            else:
                value = truncate(raw, 1000)
            record[prop] = value
        if composition and r is not None:
            add_composition(record, sheet, r, composition, units, report)
        if rkey in cfg.get('restore', {}):
            entry.pop('deleted', None)
            entry['modified'] = iso_date(cfg['restore'][rkey])
        records[rkey] = record

    if cfg.get('keys'):  # files on Windows and macOS ignore case
        clash = [k for k, n in collections.Counter(k.lower() for k in records).items() if n > 1]
        if clash:
            raise ValueError(f'{cl}: record keys that differ only in case: {", ".join(clash)}')

    used = set()
    for role in ROLES:
        used.update(sheet.used(cols.get(role)) if role != 'code' else sheet.used(code_spec))
    for x in extra.values():
        used.update(sheet.used(x['col']))
    if listid_col is not None:
        used.add(listid_col)
    if composition:
        used.update(composition_columns(sheet, composition))
    if cfg.get('key'):
        used.update(sheet.used(re.sub(r'\{@[^}]+\}', '', cfg['key'])))
    for spec, _ in cfg.get('integer_key', []):
        used.update(sheet.used(spec))
    unused = [h for i, h in enumerate(sheet.rows[sheet.header_row]) if h.strip() and i not in used]
    report['unused'] = unused
    report['sheet'] = sheet
    return records, report


def unit_keys(records):
    """CL020 code -> record key of the unit records."""
    return {i['content']: rkey for rkey, rec in records.items()
            for i in rec['listEntry'].get('thirdPartyIds', []) if i['schemeId'] == 'cl020'}


def load_records(lexicon):
    """Record key -> record, from records/<lexicon>."""
    records = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'records', lexicon, '*.json'))):
        with open(p, encoding='utf-8') as fh:
            records[os.path.basename(p)[:-5]] = json.load(fh)
    return records


def load_units():
    """CL020 code -> record key, from the unit records in records/unit."""
    return unit_keys(load_records('unit'))


def write_records(lexicon, records):
    out = os.path.join(ROOT, 'records', lexicon)
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, '*.json')):
        os.remove(f)
    for rkey, rec in records.items():
        with open(os.path.join(out, f'{rkey}.json'), 'w', encoding='utf-8') as fh:
            json.dump(rec, fh, ensure_ascii=False, indent=2)
            fh.write('\n')


def write_lexicon(cl, cfg):
    props = {'listEntry': {'type': 'ref', 'ref': f'{NSID_PREFIX}.defs#listEntry'}}
    for prop, x in cfg.get('extra', {}).items():
        if x.get('scheme'):  # goes to thirdPartyIds, not a property
            continue
        if x.get('ref') or (x.get('map') and any(isinstance(v, list) for v in x['map'].values())):
            p = {'type': 'ref', 'ref': f'{NSID_PREFIX}.defs#codeType'}
        elif x.get('type') in ('boolean', 'integer'):
            p = {'type': x['type']}
        else:
            p = {'type': 'string', 'maxLength': 1000}
        if x.get('description'):
            p['description'] = x['description']
        if x.get('map') and all(isinstance(v, str) or v is None for v in x['map'].values()):
            p['knownValues'] = sorted({v for v in x['map'].values() if v})
        props[prop] = p
    lex = {
        'lexicon': 1,
        'id': f"{NSID_PREFIX}.{cfg['lexicon']}",
        'defs': {'main': {
            'type': 'record',
            'description': f"{cfg['title']} (AgroConnect code list {cl})",
            'key': 'any',
            'record': {'type': 'object', 'required': ['listEntry'], 'properties': props},
        }},
    }
    with open(os.path.join(LEXDIR, f"{cfg['lexicon']}.json"), 'w', encoding='utf-8') as fh:
        json.dump(lex, fh, ensure_ascii=False, indent=2)
        fh.write('\n')


def read_overview(zf, name):
    out = {}
    for r in read(io.BytesIO(zf.read(name))).popitem()[1]:
        if r and re.fullmatch(r'CL\d+', r[0].strip()):
            r = r + [''] * 7
            out[r[0].strip()] = {'nl': r[1], 'en': r[2], 'added': r[3], 'deleted': r[5]}
    return out


def write_report(results, skipped_lists, config):
    lines = ['# Code list conversion report', '',
             'Generated by `tools/convert.py` from `docs/codelists/Code_lists_AgroConnect_master.zip`.', '',
             '## Converted lists', '',
             '| List | Lexicon | Source | Records | Deleted | Notes |', '|---|---|---|---|---|---|']
    for cl, (cfg, records, rep) in sorted(results.items()):
        deleted = sum('deleted' in r['listEntry'] for r in records.values())
        if cfg.get('source') == 'records':
            lines.append(f"| {cl} | `{cfg['lexicon']}` | records (was {cfg['file']}) | {len(records)} | "
                         f"{deleted} | maintained in the records, not converted |")
            continue
        notes = []
        if rep['skipped']:
            reasons = {}
            for code, why in rep['skipped']:
                reasons.setdefault(why, []).append(code)
            for why, codes in reasons.items():
                notes.append(f"{len(codes)} rows skipped ({why}: {', '.join(c[:20] for c in codes[:5])}"
                             f"{'…' if len(codes) > 5 else ''})")
        if rep['duplicates']:
            notes.append(f"{len(rep['duplicates'])} codes used for more than one entry, current entry kept "
                         f"({', '.join(rep['duplicates'][:5])})")
        if cfg.get('listid_also'):
            notes.append(f"rows marked with list id {', '.join(cfg['listid_also'])} included (typo in the source)")
        if rep['keyed']:
            notes.append(f"readable record keys (keys), the code is in thirdPartyIds")
        if cfg.get('integer_key'):
            notes.append('integer record keys: ' + ' + '.join(f"{re.sub(r'[,(].*', '', c).strip()} ({n} digits)"
                                                             for c, n in cfg['integer_key']))
        if cfg.get('third_party_ids') is False:
            notes.append('no thirdPartyIds')
        if cfg.get('localized') is False:
            notes.append('no localized names')
        if rep['rkey_changed']:
            notes.append(f"{rep['rkey_changed']} codes changed to fit the record key syntax")
        if rep['fallback_added']:
            notes.append(f"{rep['fallback_added']} without added date (list date used)")
        if rep['truncated']:
            notes.append(f"{rep['truncated']} names truncated to {MAX_NAME} characters")
        if rep['unknown_units']:
            notes.append(f"unit codes not in CL020 dropped: {', '.join(sorted(rep['unknown_units']))}")
        if rep['composition']:
            notes.append('composition: ' + ', '.join(f'{v} {k}' for k, v in sorted(rep['composition'].items())))
        if cfg.get('add'):
            notes.append(f"codes added that are not in the spreadsheet: {', '.join(cfg['add'])}")
        if cfg.get('restore'):
            notes.append(f"deleted codes restored: {', '.join(cfg['restore'])}")
        if rep['unused']:
            notes.append('not converted: ' + ', '.join(re.sub(r'\s+', ' ', h) for h in rep['unused']))
        lines.append(f"| {cl} | `{cfg['lexicon']}` | {cfg['file']} | {len(records)} | {deleted} | "
                     f"{'<br>'.join(notes).replace('|', '/')} |")
    lines += ['', '## Not converted', '', '| List | File | Reason |', '|---|---|---|']
    for cl, (files, reason) in sorted(skipped_lists.items()):
        lines.append(f"| {cl} | {'<br>'.join(files)} | {reason} |")
    with open(REPORT, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def main(argv):
    with open(CONFIG, encoding='utf-8') as fh:
        config = json.load(fh)
    lists = config['lists']
    wanted = [a.upper() for a in argv] or sorted(lists)
    results, failed = {}, {}
    with zipfile.ZipFile(ZIP) as zf, tempfile.TemporaryDirectory() as tmp:
        overview = read_overview(zf, config['overview'])
        # units first: other lists reference CL020 codes
        order = sorted(wanted, key=lambda c: c != 'CL020')
        converted = 'CL020' in order and lists['CL020'].get('source') != 'records'
        units = {} if converted else load_units()
        for cl in order:
            cfg = lists[cl]
            if cfg.get('source') == 'records':  # maintained in the records, not converted
                results[cl] = (cfg, load_records(cfg['lexicon']), None)
                if argv:
                    print(f"{cl}: maintained in records/{cfg['lexicon']}, not converted")
                continue
            try:
                records, rep = convert(cl, cfg, zf, units, overview, tmp)
            except Exception as e:  # report and continue with the other lists
                failed[cl] = str(e)
                print(f'{cl}: FAILED {e}')
                continue
            if cl == 'CL020':
                units = unit_keys(records)
            write_records(cfg['lexicon'], records)
            if not cfg.get('manual_lexicon'):
                write_lexicon(cl, cfg)
            results[cl] = (cfg, records, rep)
            print(f"{cl} -> {cfg['lexicon']}: {len(records)} records"
                  + (f", {len(rep['skipped'])} rows skipped" if rep['skipped'] else ''))
    if not argv:
        skipped = {cl: (v['files'], v['reason']) for cl, v in config['skip'].items()}
        skipped.update({cl: ([lists[cl]['file']], 'conversion failed: ' + e) for cl, e in failed.items()})
        write_report(results, skipped, config)
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main(sys.argv[1:])
