# Proposal: operation types on the cultural practice hierarchy (CL127, CL291, CL293, CL292)

Status: draft, for discussion. Nothing here is published or used by the converter yet.

## Starting point

On 14 December 2026, WUR (Agrosystems Research) sent a concept update, v2026p01, of three
code lists. It also maps every code of CL127 onto these lists:

| List | Lexicon | Now (repo) | In the concept |
|---|---|---|---|
| CL291 Cultural practice, level 1 (what, roughly) | `culturalPractice` | 15 codes, v2015p01 | 17, including 9999 Unknown |
| CL293 Cultural practice, level 2 (what, exactly) | `culturalPracticeDetail` | 74 codes, v2016p01 | 123: 49 new, 11 renamed |
| CL292 Operation technique (how) | `operationTechnique` | 125 codes, v2020p01 | 226: 101 new, 22 renamed, 3 to be deleted |
| CL127 Operation type, the code farm management systems use | `operationType` | 403 codes, v2026p04 | each code mapped to CL291/CL293/CL292 |

The workbook also has:

- a sheet "Hiërarchie" with the 348 allowed combinations of level 1, level 2 and technique;
- a sheet "CL127 mapping" that gives each CL127 code a level 1, a level 2, a technique, any
  extra operations, and a "kenmerk", a characteristic that is not in a code list.

The mail asks AgroConnect three questions:

1. Can you look at the 28 mappings marked "Te beoordelen" (to be assessed)?
2. Are the new level-2 codes and techniques classified correctly?
3. Are any techniques or practices missing?

Those questions are about content. This proposal is about the format: how the concept fits
our lexicons once it is adopted.

What we have now:

- **No relations at all.** The four lexicons are published, but their records only have a
  `listEntry`. A level-2 practice doesn't say which level 1 it belongs to. CL127 doesn't say
  which practice or technique it is. The CL127 spreadsheet has the mapping as text
  ("Product handling | Transport | Bulk wagon"), which the converter drops.
- **Header rows as records (fixed).** The source sheets have a second header row, which the
  converter used to turn into records (`CulturalPractice`, `Level_1`, `Level_2`,
  `OperationTechnique`). The converter now starts at the first data row (`data_row`), but
  those records may still be in the space.
- **CL290**, the old table of combinations, is marked deprecated and is not converted. The
  hierarchy sheet of the concept replaces it.

## Proposal

The same pattern as the crop type proposal: every record points to its parent with a
`codeType`, and the code list the system uses (CL127, like CL263) carries all the levels.

### Level 2: its level 1

```json
{ "$type": "nl.agroconnect.codelist.culturalPracticeDetail",
  "listEntry": { "entryId": "202", "name": "Primary soil tillage", "modified": "2026-12-14T00:00:00Z", … },
  "culturalPractice": { "listId": "nl.agroconnect.codelist.culturalPractice", "content": "200" } }
```

A level-2 practice has exactly one level 1 (the concept says so). The code usually shows the
parent (202 → 200), but not always: 1006 and 1007 are under 1100, and 1403 to 1405 are under
1500. So the parent is stored in the record, not derived from the code.

### Technique: the level-2 practices it is allowed for

```json
{ "$type": "nl.agroconnect.codelist.operationTechnique",
  "listEntry": { "entryId": "1055", "name": "Mowing", … },
  "culturalPracticeDetails": [
    { "listId": "nl.agroconnect.codelist.culturalPracticeDetail", "content": "401" },
    { "listId": "nl.agroconnect.codelist.culturalPracticeDetail", "content": "506" },
    … ] }
```

A technique can be used for more than one practice: 27 techniques are. The hierarchy sheet
becomes this list, so the allowed combinations are in the records and need no separate
table such as CL290. The link points from the child to the parent, as everywhere else. A new
technique is one new record, and no existing practice record has to change.

### Operation type (CL127): where it sits in the hierarchy

```json
{ "$type": "nl.agroconnect.codelist.operationType",
  "listEntry": { "entryId": "50200", "name": "Ploughing and packing", … },
  "culturalPractice": { "listId": "nl.agroconnect.codelist.culturalPractice", "content": "200" },
  "culturalPracticeDetail": { "listId": "nl.agroconnect.codelist.culturalPracticeDetail", "content": "202" },
  "operationTechnique": { "listId": "nl.agroconnect.codelist.operationTechnique", "content": "1054" },
  "additionalOperations": [
    { "culturalPracticeDetail": { "listId": "nl.agroconnect.codelist.culturalPracticeDetail", "content": "207" },
      "operationTechnique": { "listId": "nl.agroconnect.codelist.operationTechnique", "content": "1035" } } ] }
```

CL127 stays the code that systems exchange. The hierarchy is an addition, not a replacement:

- **All three levels**, as on the crop type: an app can group the 403 codes by level 1
  without loading the level-2 list.
- **`additionalOperations`** holds the extra operations of a code that combines several in
  one pass (35 codes). In the example, ploughing is the main
  operation and the furrow press is an additional one. Each extra operation is a level-2
  practice, with a technique if it is known.
- **The "kenmerk" is not stored.** 112 codes add a characteristic to a combination: drift
  reduction 50 %, frigo or fresh plants, in boxes, and so on. That is why CL127 has 403 codes
  for about 300 combinations. The characteristic is free text in the concept, and it is
  already in the CL127 name. See open question 2.
- **The mapping type is not stored** ("one to one", "collection code", "duplicate", …). It
  describes the quality of the mapping, not the code. The duplicates are listed in
  `check.txt`, for AgroConnect to decide on.

### "Unknown" and "not specified"

As with the fertilizer composition and the crop groups, a missing field means unknown:

- **9999 is left out** in all three lists: L1 "Unknown", L2 "Unknown" and technique
  "not specified". 84 CL127 codes leave the technique open; they get no
  `operationTechnique`. 999999 Unknown gets no hierarchy at all.
- **The xx99 codes of level 2 are kept** ("Crop protection, target not specified", 499;
  one per level 1). Unlike 9999, they say something: the level 1 is known and the technique
  can be (499 + 1156 Shielded spraying). 83 CL127 codes use one. Techniques also use them
  as parents, for combinations whose purpose is open. See open question 1.

### Names, dates and deletions

| Concept status | In the record |
|---|---|
| bestaand (existing) | `added` from the current record |
| gewijzigd (renamed) | new names, `modified` 2026-12-14 |
| nieuw (new) | `added` 2026-12-14, the date of the concept |
| vervalt (voorstel) (to be deleted) | `deleted` 2026-12-14: techniques 1002, 1096 and 1097; no CL127 code refers to them |

The 5 combinations the concept proposes to drop (401/1107, 1402/1002, 809/1096, 809/1097,
910/1088) are left out of the technique's list. Level 1 710 Pollinate is in the source
v2015p01 under code 700, so the converter kept only one of the two. The concept gives it its
own code, and so it is new here.

### Changes to the lexicons

| Lexicon | Change |
|---|---|
| `culturalPractice` | description only |
| `culturalPracticeDetail` | new `culturalPractice` (`codeType`) |
| `operationTechnique` | new `culturalPracticeDetails` (array of `codeType`, at least 1) |
| `operationType` | new `culturalPractice`, `culturalPracticeDetail`, `operationTechnique` (`codeType`) and `additionalOperations` (array of the new `#operation`: a level 2 with an optional technique) |

The four lexicons are published, so the new fields are optional: `goat lex breaking` reports
no breaking change. The generated records always have the parent of a level-2 practice and
at least one practice for each technique. See open question 4.

The drafts are in [`lexicons/`](lexicons/nl/agroconnect/codelist/). The records are generated
by [`convert_cl127.py`](convert_cl127.py) into [`records/`](records/):

```sh
python3 docs/proposals/operationtype-lexicon/convert_cl127.py   # from the repository root
```

The script reads the workbook attached to the mail in `docs/codelists/email cl127/` (not in
git), or a workbook or mail given as its argument. It reads CL127 itself from the AgroConnect
zip (v2026p04).

| Folder | Content |
|---|---|
| `records/culturalPractice/` | 16 level-1 practices |
| `records/culturalPracticeDetail/` | 122 level-2 practices, each with its level 1 |
| `records/operationTechnique/` | 225 techniques (3 deleted), with 280 combinations |
| `records/operationType/` | all 403 CL127 codes: 401 with level 1 and 2, 317 with a technique, 35 with additional operations |

All 766 records validate against the draft lexicons with `goat lex validate`, and every
reference points to a record that exists and is not deleted. The first three folders have a
`.replace` file: the editor's dev-data script replaces those lists, which removes the current
technique 9999. To see them in the editor (data source **Bundled**):

```sh
cd editor && node scripts/dev-data.mjs --proposal ../docs/proposals/operationtype-lexicon
```

## What doesn't fit yet

`convert_cl127.py` writes the rows to check to `check.txt` (46 rows):

- **Version difference.** The concept maps CL127 v2026p03, but the repository has v2026p04:
  - 400620 Crop stage scouting is new in p04 and has no mapping;
  - 82300 is in the mapping but has no name in CL127, and is not converted.
- **27 mappings "Te beoordelen"** (to be assessed; the mail counts 28, including 82300),
  e.g. 80700 Chemische hak, 110900 Bladspreiden, 161200 Dammen. They are included as WUR
  mapped them.
- **16 duplicates**, e.g. 70910 / 70912 (fertigation) and 80080 / 82070 (fogging). They stay
  separate codes. If AgroConnect deletes one, it gets a `deleted` date like any other code.

## Adopting it

Once AgroConnect publishes the new spreadsheets of CL291, CL292 and CL293 and adds the
mapping to CL127, the converter does what this script does now:

- parents and combinations come from the new sheets;
- the CL127 mapping columns are read as codes instead of as text.

The proposal folder is then removed, as with the fertilizer and nutrient proposals.

## Open questions

1. **Keep the xx99 level-2 codes?** The proposal keeps them, because CL127 needs "level 1
   known, purpose open" with a technique. Without them, a CL127 code like 80278 could only
   point to level 1 400 and technique 1156, and the technique would need a level-1 parent
   as well.
2. **Make the "kenmerk" a field?** It could become a `characteristics` list once the values
   are a code list. Some may already be in one: drift reduction perhaps in `nozzle`
   (CL131) or `nozzleType` (CL130), timing in `operationTiming` (CL046). As free text it
   adds nothing that the name doesn't have.
3. **Which way does the technique link point?** The proposal puts the practices on the
   technique (child → parent, like everywhere else). The other way, a list of techniques on
   each practice, is easier for an app that picks the practice first. Either way, the app
   can build the other direction from the records.
4. **Required or optional?** The new fields are optional to stay compatible. Making
   `culturalPracticeDetail.culturalPractice` and `operationTechnique.culturalPracticeDetails`
   required is a breaking change of a published lexicon. That is acceptable only if no one
   else writes records of these types yet.
5. **CL018 Operation main category** (`operationMainCategory`, 14 codes, v2015p01) looks
   like an older version of level 1: Hoofdgrondbewerking, Zaaibedbereiding, … Should it be
   linked to CL291, or deprecated?
