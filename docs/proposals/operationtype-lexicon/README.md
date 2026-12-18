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

**The plan for CL127:** it is deprecated. New interfaces exchange the practice and the
technique (CL291, CL293, CL292). CL127 is kept only for backward compatibility with legacy
interfaces, and its records become the translation between the two.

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
`codeType`. The hierarchy (CL291, CL293, CL292) becomes the model that new interfaces use.
CL127 becomes a legacy list, and each of its codes says where it sits in the hierarchy.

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

### Operation type (CL127, legacy): where it sits in the hierarchy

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

The CL127 records are the translation table for legacy interfaces (see
[Legacy use of CL127](#legacy-use-of-cl127)):

- **All three levels**, as on the crop type: an app can group the 403 codes by level 1
  without loading the level-2 list.
- **`additionalOperations`** holds the extra operations of a code that combines several in
  one pass (35 codes). In the example, ploughing is the main
  operation and the furrow press is an additional one. Each extra operation is a level-2
  practice, with a technique if it is known.
- **The "kenmerk" is not stored yet.** 112 codes add a characteristic to a combination:
  drift reduction 50 %, frigo or fresh plants, in boxes, and so on. That is why CL127 has
  403 codes for about 300 combinations. The characteristic is free text in the concept, so
  it can't be a field yet. Now that CL127 is deprecated, it has to get a place in the new
  model; see open question 1.
- **The mapping type is not stored** ("one to one", "collection code", "duplicate", …). It
  describes the quality of the mapping, not the code. The duplicates are listed in
  `check.txt`, for AgroConnect to decide on.

### Legacy use of CL127

A legacy interface sends or expects a CL127 code. Translating between the two:

- **CL127 → hierarchy** works for every mapped code (401 of 403): the record gives the level
  1, level 2, technique and additional operations. But it can lose information. 157 codes
  share their combination with at least one other code, in 55 combinations. For example, 11
  spraying codes all become 499 (crop protection, purpose not specified) with 1034
  (full-field spraying): 80200 Full field spraying, 80271/80272/80273/80282 with 50, 75, 90
  and 95 % drift reduction, 80250 with an off-centre end nozzle, and so on. The difference
  is only in the CL127 name. Drift reduction matters for the rules on spraying, so it must
  not be lost.
- **Hierarchy → CL127** is a lookup in the other direction. For the 244 combinations with
  one code, the code follows. For the other 55, the interface needs the characteristic to
  choose, or a default code per combination. 59 of the 280 allowed combinations have no
  CL127 code at all, so there is nothing to send. A collection code for the same level 2,
  with the technique left open, is one possible fallback.

So deprecating CL127 works once the characteristics that CL127 codes carry can be
expressed in the new model. Until then, a legacy code can be translated into the new model
only by dropping the characteristic.

### "Unknown" and "not specified"

As with the fertilizer composition and the crop groups, a missing field means unknown:

- **9999 is left out** in all three lists: L1 "Unknown", L2 "Unknown" and technique
  "not specified". 84 CL127 codes leave the technique open; they get no
  `operationTechnique`. 999999 Unknown gets no hierarchy at all.
- **The xx99 codes of level 2 are kept** ("Crop protection, target not specified", 499;
  one per level 1). Unlike 9999, they say something: the level 1 is known and the technique
  can be (499 + 1156 Shielded spraying). 83 CL127 codes use one. Techniques also use them
  as parents, for combinations whose purpose is open. See open question 2.

### Names, dates and deletions

| Concept status | In the record |
|---|---|
| bestaand (existing) | `added` from the current record |
| gewijzigd (renamed) | new names, `modified` 2026-12-14 |
| nieuw (new) | `added` 2026-12-14, the date of the concept |
| vervalt (voorstel) (to be deleted) | `deleted` 2026-12-14: techniques 1002, 1096 and 1097; no CL127 code refers to them |

The concept proposes to drop 5 combinations (401/1107, 1402/1002, 809/1096, 809/1097,
910/1088). Two of them belong to techniques that stay, and those are left out of the
technique's list. The other three belong to the deleted techniques, and those keep them: a
technique must have at least one practice. Level 1 710 Pollinate is in the source
v2015p01 under code 700, so the converter kept only one of the two. The concept gives it its
own code, and so it is new here.

### Changes to the lexicons

| Lexicon | Change |
|---|---|
| `culturalPractice` | description only |
| `culturalPracticeDetail` | new **required** `culturalPractice` (`codeType`) |
| `operationTechnique` | new **required** `culturalPracticeDetails` (array of `codeType`, at least 1) |
| `operationType` | marked as legacy in its description; new `culturalPractice`, `culturalPracticeDetail`, `operationTechnique` (`codeType`) and `additionalOperations` (array of the new `#operation`: a level 2 with an optional technique) |

The four lexicons are published, but they are still drafts, so breaking changes are allowed.
`goat lex breaking` reports the two new required fields. The fields of `operationType` are
optional, because a code can leave the practice or technique open (999999 Unknown,
400620 without a mapping, 84 codes without a technique).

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
- the CL127 mapping columns are read as codes instead of as text;
- CL127 gets the title "Operation type (legacy)", as the other legacy lists (CL163
  `legacyCropType`, CL612, CL707). The NSID stays `operationType`.

The proposal folder is then removed, as with the fertilizer and nutrient proposals.

## Open questions

1. **Where do the characteristics go?** CL127 is deprecated, so what only its codes say
   (drift reduction, timing, frigo or fresh plants, in boxes) needs a place in the new model,
   or it is lost when a legacy code is translated. A few may already be in a code list: drift
   reduction perhaps in `nozzle` (CL131) or `nozzleType` (CL130), timing in
   `operationTiming` (CL046). The others need a list first. An interface could then send
   them next to the practice and technique, and the CL127 records could give them for each
   code, which also settles the translation back to CL127. That is a question for
   AgroConnect and WUR, and goes beyond the three lists of the concept.
2. **Keep the xx99 level-2 codes?** The proposal keeps them, because CL127 needs "level 1
   known, purpose open" with a technique. Without them, a CL127 code like 80278 could only
   point to level 1 400 and technique 1156, and the technique would need a level-1 parent
   as well.
3. **Which way does the technique link point?** The proposal puts the practices on the
   technique (child → parent, like everywhere else). The other way, a list of techniques on
   each practice, is easier for an app that picks the practice first. Either way, the app
   can build the other direction from the records.
4. **A default CL127 code per combination?** For the translation back to legacy interfaces,
   the CL127 records could mark one code as the default for its combination. Or each
   interface chooses for itself.
5. **CL018 Operation main category** (`operationMainCategory`, 14 codes, v2015p01) looks
   like an older version of level 1: Hoofdgrondbewerking, Zaaibedbereiding, … Should it be
   linked to CL291, or deprecated?
