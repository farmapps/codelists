# Proposal: readable record keys for units (CL020)

Status: draft, for discussion. Nothing here is published or used by the converter yet.

## Starting point

The unit records use the CL020 code as record key: `unit/KGM`, `unit/KGMHAR`, `unit/LOR001`.
55 of the 181 codes are UN/ECE Recommendation 20 common codes (KGM, LTR, HAR, P1), and the
others are AgroConnect codes, mostly built from Rec 20 codes (KGMHAR = KGM per HAR). Neither
is readable without the list: `P1` is percent, `JK` is MJ/kg, `M1` is mg/l, and `LOR012` is
"number per 25 gram".

Units are referenced a lot: 3,063 references in 2,952 records of 13 other lists point
to a unit. In a record, `"content": "KGMTNE"` means little to the reader, and
`"content": "kg-per-t"` explains itself.

This proposal does for units what was done for nutrients (CL363): a readable record key, with
the code kept in `thirdPartyIds`.

## Proposal

```json
{
  "$type": "nl.agroconnect.codelist.unit",
  "listEntry": {
    "entryId": "kg-per-ha",
    "name": "kilogram per hectare",
    "localized": [{ "lang": "nl", "name": "kilogram per hectare" }],
    "thirdPartyIds": [{ "content": "KGMHAR", "schemeId": "cl020" }]
  },
  "symbol": "kg/ha",
  "unitType": "composed"
}
```

```json
{
  "$type": "nl.agroconnect.codelist.unit",
  "listEntry": {
    "entryId": "kg",
    "name": "kilogram",
    "thirdPartyIds": [
      { "content": "KGM", "schemeId": "cl020" },
      { "content": "KGM", "schemeId": "unece-rec20" }
    ]
  },
  "symbol": "kg",
  "unitType": "basic"
}
```

(The list entries are shortened.)

### Rules for the key

A record key may only contain `A-Z a-z 0-9 . - _ : ~`. So the key follows the symbol, written
in those characters:

| Rule | Examples |
|---|---|
| SI symbols, with their case | `kg`, `g`, `mg`, `L`, `mL`, `m2`, `m3`, `MJ`, `kWh`, `mbar`, `mS-per-cm` |
| micro is `u`, degree is `deg`, powers are digits | `ug`, `umol`, `um`, `degC`, `degF`, `deg`, `cm2` |
| a division is `-per-` (decided) | `kg-per-ha`, `mg-per-L`, `g-per-100g`, `MJ-per-kg`, `mmol-O2-per-kg-OM-per-h` |
| a qualifier follows with `-` | `mg-per-kg-fat`, `mEq-per-kg-DM`, `percent-FAME`, `mS-per-cm-25degC` |
| `%`, ‰, ppm are written out | `percent`, `ppth`, `ppm`, `ppb` |
| time units are words (decided) | `minute`, `hour`, `day`, `week`, `month`, `year`, `km-per-hour`, `percent-per-hour` |
| imperial units and units without a symbol: an English word | `acre`, `pound`, `inch`, `gallon-UK`, `bale`, `pallet`, `piece`, `number`, `none` |
| Dutch feed units keep their abbreviation | `FE`, `kVEM`, `VEM-per-kg`, `cfu-per-g` (kve) |

Two keys may not differ only in case. A record key is case-sensitive, but files on Windows and
macOS are not, and a reader would mix them up. Only MJ (megajoule, 3B) and mJ (millijoule,
C15) clash, so millijoule is written out: `millijoule`, `millijoule-per-kg`.

The full table is [`unit-keys.json`](unit-keys.json) (CL020 code → key).

### Deleted duplicates keep their code

11 deleted entries are duplicates of an active one:
- GRMLTR is the same as GL `g-per-L`;
- MGMLTR is the same as M1 `mg-per-L`;
- MINUTE and MINUTEKGM are the same as `minute` and `minute-per-kg`;
- NBRHAR is the same as `number-per-ha`;
- LOR006, LOR007, LOR009, LOR010, LOR011 and LOR013 repeat LOR001 to LOR008.

The readable key belongs to the active entry, so the deleted one keeps its code as key. No
record refers to them. MINUTE is the exception: it would differ from `minute` only in case,
so its key is `MINUTE-deleted`.

### The UN/ECE code becomes a second id

The `uneceCommonCode` flag only says that the CL020 code is also a Rec 20 code. Once the code
is no longer the key, that is better said with an identifier: the 55 Rec 20 codes get a second
`thirdPartyIds` entry with schemeId `unece-rec20`, and the flag is removed. A system that
receives `KGM` in a UN/CEFACT message finds the unit by that id. (The code is the same as the
CL020 code: CL020 took it from Rec 20.)

### Changes to the lexicons

| Lexicon | Change |
|---|---|
| `unit` | description explains the keys; `uneceCommonCode` removed (replaced by the `unece-rec20` id) |
| `fertilizer` | descriptions use the keys: `percent`, `kg-per-t`, `g-per-L`, `kg-per-100L`, `L`, `kg` |

The other lexicons only refer to the unit list, not to codes in it. Removing
`uneceCommonCode` is a breaking change, which is allowed because the code list lexicons are
still drafts.

The drafts are in [`lexicons/`](lexicons/nl/agroconnect/codelist/). The records are generated
by [`convert_units.py`](convert_units.py) from the current records into [`records/`](records/):

```sh
python3 docs/proposals/unit-keys/convert_units.py   # from the repository root
```

| Folder | Content |
|---|---|
| `records/unit/` | all 181 units under their new key: 169 readable, FE as is, and the 11 deleted duplicates under their code (MINUTE as `MINUTE-deleted`) |
| `records/<list>/` | the 2,952 records of 13 other lists that refer to a unit, with the new keys |

The script stops when a code has no key, or when a key is not a valid record key, is all
digits or is the same as another apart from case. All 3,133 records validate against the
draft lexicons with `goat lex validate`, and every unit reference points to a unit that exists.
`records/unit/` has a `.replace` file: the editor's dev-data script replaces the list, so the
old keys disappear. To see them in the editor (data source **Bundled**):

```sh
cd editor && node scripts/dev-data.mjs --proposal ../docs/proposals/unit-keys
```

| References | List |
|---|---|
| 1,178 | fertilizer |
| 663 | feedAnalysisParameter |
| 465 | soilBiologicalParameter |
| 237 | soilChemicalParameter |
| 216 | auxiliaryProduct |
| 69 | nutrient |
| 235 | 7 other lists |

The most used units are `percent` (1,157), `number-per-100mL` (268), `L-per-ha` (195),
`g-per-kg` (181) and `number-per-25g` (145).

## What to check

Some keys depend on what a unit means, and the source is not always clear:

- **Dutch packaging and counting units**, translated (confirmed): FU fust `cask`, GR grootverbruik,
  geschenkverpakking `catering-or-gift-pack`, KP krimp `shrink-pack`, RE reep `strip`, VB
  verpakkingsband `strap`, SZ stazak `stand-up-pouch`, LV losverpakt `loose`, RIT `trip`,
  BLNC blanco `blank`. ROE roede is kept as `roede`, because the Dutch rod is not the English
  rod.
- **Errors in the source** that the key does not follow:
  - KGMLTR is "kilogram per kilogram" in English, but per liter in Dutch and in its symbol
    `kg/l`: the key is `kg-per-L`;
  - GRM16GN has `?` as English name;
  - MTQHUR has a Dutch English name.
- **Active entries that look the same:**
  - PH `pH` (acidity) and MINLOG `minus-log-H` (-log(H+));
  - NMRHAR `number-per-ha` and STHAR `pieces-per-ha`;
  - NBR `number` and H87 `piece`.

  They get different keys, as in the source. AgroConnect may want to delete one of each pair.
- **Ambiguous symbols are avoided:**
  - ARE is `are`, not `a`, which in UCUM is the year;
  - NX is `ppth`, not `ppt`, which can also mean parts per trillion;
  - TNEACR "ton per acre" is `ton-per-acre`, because the source doesn't say which ton;
  - LOR005 is `number-per-1000mL`, as in the source, not per litre.

## Adopting it

The converter has the `keys` option already (CL363). For CL020:

- `tools/codelists.json`: CL020 gets `keys` with the table of `unit-keys.json`.
- `tools/convert.py`:
  - references to units (the `extra` columns with `"ref": unit`, and the fertilizer `unit`
    and `amount_unit`) are translated from code to key;
  - `uneceCommonCode` becomes the `unece-rec20` id;
  - the GRMLTR description says "Replaced by g-per-L".
- README: the examples `unit/KGM` and `KGMTNE` change.
- Publishing: the 181 unit records are replaced (old keys deleted), and the records of the 13
  other lists that refer to units are published again.

The proposal folder is then removed, as with the nutrient keys.

## Open questions

1. **Add UCUM codes?** UCUM (`kg/ha`, `mg/L`, `Cel`, `%`) is the standard machine-readable
   notation for units. A `ucum` id in `thirdPartyIds` would let systems convert between
   units. That is not in this proposal: it needs a check of all 181 units.
