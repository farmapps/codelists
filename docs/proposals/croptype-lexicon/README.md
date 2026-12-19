# Proposal: crop type lexicon with crop groups (CL263)

Status: draft, for discussion. Nothing here is published or used by the converter yet.

## Starting point

The CL263 spreadsheet (v2026p02, 2,660 rows, 2,657 crop types) places every crop in a
three-level hierarchy, and some crops have a GS1 GPC code. The converter keeps the code,
the names, the dates, the botanical name and the EPPO code (in `thirdPartyIds`, scheme
`eppo`). It drops everything else:

| Columns | Content | Filled |
|---|---|---|
| Code / Naam teeltgroep | cultivation group, e.g. 1 Akkerbouwgewassen | 2,653 rows |
| Code / Naam gewasgroep | crop group, e.g. 11 Wortel en knolgewassen | 2,654 |
| Code / Naam sub-gewasgroep | crop subgroup, e.g. 111 Aardappelen | 2,654 |
| Gegeven | Gewassoort (crop type), Voorlopige code (provisional code), Onbeteeld (uncultivated) | 2,660 |
| GPC-Brick-code | GS1 GPC brick code, `x` = none | 586 |

The three levels are code lists of their own: cultivation group (CL259, `cultivationGroup`),
crop group (CL260, `cropGroup`) and crop subgroup (CL261, `cropSubgroup`). They are
converted, but their records only have a list entry: nothing says which group a subgroup
belongs to, and nothing says which group a crop belongs to.

The crop code does not encode the groups. Potato is 1010101 and in subgroup 111, but 2,632 of
the 2,660 crop codes do not start with their subgroup code. So the groups cannot be derived
from the code; they have to be in the record.

## Proposal

### Crop type: references to the three groups

```json
{
  "$type": "nl.agroconnect.codelist.cropType",
  "listEntry": {
    "entryId": "2040401",
    "name": "Kale",
    "thirdPartyIds": [
      { "content": "2040401", "schemeId": "cl263" },
      { "content": "BRSOG", "schemeId": "eppo" },
      { "content": "10006144", "schemeId": "gs1-gpc" },
      { "content": "10006146", "schemeId": "gs1-gpc" }
    ]
  },
  "cultivationGroup": { "listId": "nl.agroconnect.codelist.cultivationGroup", "content": "2" },
  "cropGroup": { "listId": "nl.agroconnect.codelist.cropGroup", "content": "24" },
  "cropSubgroup": { "listId": "nl.agroconnect.codelist.cropSubgroup", "content": "244" },
  "botanicalName": "Brassica oleracea var. gongylodes"
}
```

(The list entry is shortened. The botanical name and EPPO code are as in the source: they
are those of kohlrabi, which is worth reporting to AgroConnect.)

- **All three levels are on the crop type**, as in the spreadsheet. An app can filter the
  2,657 crops by any level without loading and joining the group lists, and a crop whose
  subgroup is not specified still has its crop group.
- **The cultivation group and crop group are required.** Every crop has both. The sheet
  leaves them out for 7 crops:
  - 8888888 Crop mixture has crop group 90, so it gets cultivation group 9 from that group;
  - 0000000 Unknown, 8000026 Sugarcane and the 4 provisional crops get crop group 91
    "niet gespecificeerd", which CL260 already has, in cultivation group 9.

  9 means "Uncultivated", which is wrong for sugarcane and the provisional crops, but it is
  where CL260 puts "not specified". They move when AgroConnect places them.
- **"niet gespecificeerd" (not specified) is left out.** 247 crops have a subgroup named
  "niet gespecificeerd", with a code per group (136, 141, 351, …) that CL261 doesn't have.
  As with the fertilizer composition, a missing value means unknown: these crops get no
  `cropSubgroup`, rather than 16 codes that all mean "unknown".
- **`provisional: true`** for the 4 crops with a provisional code ("Voorlopige code"). They
  are not placed in the groups yet, so they are in 91. "Onbeteeld" (1 crop, temporarily uncultivated land) needs no field:
  it is cultivation group 9.
- **GPC brick codes go in `listEntry.thirdPartyIds`** with schemeId `gs1-gpc`. That is what
  `thirdPartyIds` is for: identifiers in an external scheme. No new field is needed, and a
  crop can have more than one.

### Crop group and crop subgroup: a parent

```json
{ "$type": "nl.agroconnect.codelist.cropSubgroup", "listEntry": { "entryId": "111", "name": "Aardappelen" },
  "cropGroup": { "listId": "nl.agroconnect.codelist.cropGroup", "content": "11" } }
```

- `cropSubgroup.cropGroup` and `cropGroup.cultivationGroup` make the hierarchy a tree that
  an app (or the editor) can show without the crop list.
- The parent follows from the code: subgroup 111 → group 11 → cultivation group 1 (90 and 91
  → 9). The exceptions are the codes this proposal adds, see below.
- The parent is required. The lexicons of CL260 and CL261 are not published yet (they are
  not in `docs/min clset.txt`), so that is not a breaking change.

### Changes to the lexicons

| Lexicon | Change |
|---|---|
| `cropType` | new required `cultivationGroup` and `cropGroup`, new optional `cropSubgroup` (`codeType`) and `provisional` (boolean). This is a breaking change of the published `cropType`, which is allowed because the code list lexicons are still drafts. |
| `cropGroup` | new required `cultivationGroup` |
| `cropSubgroup` | new required `cropGroup` |

The drafts are in [`lexicons/`](lexicons/nl/agroconnect/codelist/). The records are
generated by [`convert_cl263.py`](convert_cl263.py) into [`records/`](records/):

```sh
python3 docs/proposals/croptype-lexicon/convert_cl263.py   # from the repository root
```

| Folder | Content |
|---|---|
| `records/cropType/` | all 2,657 crop types |
| `records/cropGroup/` | all 34 crop groups, with their cultivation group, including 90 (new) |
| `records/cropSubgroup/` | all 61 crop subgroups, with their crop group, including 4 new codes and 341 changed |

All 2,752 records validate against the draft lexicons with `goat lex validate`, and every
group they refer to exists and is not deleted:

- all 2,657 crop types get a cultivation group and a crop group (6 of them 91 "niet
  gespecificeerd"), and 2,402 a subgroup (247 subgroups are "not specified");
- 373 get GPC brick codes (379 codes);
- 4 are provisional.

To see them in the editor (data source **Bundled**):

```sh
cd editor && node scripts/dev-data.mjs --proposal ../docs/proposals/croptype-lexicon
```

Examples:

| Crop type | Shows |
|---|---|
| 1010101 Potato | all three levels |
| 2040401 Kale | two GPC codes |
| 3030101 Field rose | GPC from the sheet's legend (`*` = 10003714) |
| 3010218 Siberian iris | subgroup not specified: only the cultivation and crop group |
| 3010357 Bird's-nest fern | subgroup 335 Kamerplanten (new) |
| 3040147 Flaming Katy | subgroup 342 Vetplanten (new, split from 341) |
| 8888888 Crop mixture | group 90 and subgroup 901 Mengteelt (new); cultivation group 9 from group 90 |
| 9110103 Little Gem | provisional, in crop group 91 "niet gespecificeerd" |

## New and changed codes

CL263 uses group codes that CL260 and CL261 don't have, and uses subgroup 341 for three
different things. The proposal adds the codes as records. AgroConnect assigns the final
codes, and they still have to be added to the AgroConnect spreadsheets.

| List | Code | Name (nl / suggested en) | Parent | Why |
|---|---|---|---|---|
| CL260 crop group | 90 | Mengteelt / Mixed cropping | 9 | used by CL263 (1 crop), missing in CL260 |
| CL261 subgroup | 901 | Mengteelt / Mixed cropping | 90 | used by CL263 (1 crop) |
| CL261 subgroup | 335 | Kamerplanten / House plants | 32 | used by CL263 (2 crops). The code says group 33, the crops are in 32. |
| CL261 subgroup | 341 | **changed** to Kruidachtige gewassen / Herbaceous plants | 34 | CL261 has 341 twice (Vetplanten and 1-2-jarige plant), CL263 uses it for Kruidachtige gewassen (694 crops) |
| CL261 subgroup | 342 | Vetplanten / Succulents | 34 | split from 341 (18 crops); next free code |
| CL261 subgroup | 343 | 1-2-jarige plant / Annual and biennial plants | 34 | split from 341 (1 crop); next free code |

CL260 and CL261 have no English names, so `name` is the Dutch name, as for their other
entries. 341 is the only code that changes meaning. No published record refers to it,
because the subgroup lists are not published yet.

## What doesn't fit yet

`convert_cl263.py` writes the rows to check to `check.txt` (19 rows):

- **Group mismatches.** 3040147 and 3040174 (Vetplanten) are in crop group 32 but subgroup 341,
  which is in group 34. They keep group 32 and get subgroup 342.
- **Subgroups that don't exist.** 3042073 has subgroup 321 named "Bolgewas" (321 is
  Kruidachtige gewassen), 5030113 has 531 named "Kruidachtige gewassen" in group 34. Both
  are left without a subgroup.
- **GPC codes that are not codes.** "welke?" (which?) and codes with a question mark (7
  crops) and `99999999` (Unknown) are left out. Where the cell also has an attribute value
  (`30000557 bij 10006102`, 5 crops) only the brick is kept. Notes like "(snijbloem)" are
  dropped.
- **No groups.** 0000000 Unknown, 8000026 Sugarcane and the 4 provisional crops have no
  groups in the sheet, and 8888888 has no cultivation group. They are filled in as described
  above. 8 (the first digit of sugarcane) is not a cultivation group.
- **Typos in the group names**, e.g. "Akkerbouwgewasssen", "Wortel en knolgewasssen",
  "Vezelgewasssen". They come from the source lists and are not corrected here.

## Not in this proposal

- **Crop type × production purpose (CL296).** This table is in the space set but not
  converted. It would fit on the crop type as a list of `productionPurpose` references, but
  207 of its 634 rows have no production purpose, and about 80 crop codes in it are not in
  CL263. It needs cleaning at the source first.
- **Crop type × variety (CL264).** This belongs on the variety (`cropVariety`), not on the crop type.

## Open questions

1. **All three levels on the crop type, or only the subgroup?** The proposal stores all
   three, for filtering and for crops with an unspecified subgroup. With only the subgroup,
   the records are smaller, but 247 crops lose their group.
2. **Leave out "niet gespecificeerd", or add codes for it?** Adding them would mean 16 codes
   (one per group) that all mean "unknown".
3. **341:** keep the code for Kruidachtige gewassen (most used) and give Vetplanten and
   1-2-jarige plant new codes, as proposed?
4. **Space set:** CL260 and CL261 have to be added to `docs/min clset.txt`, `space.json` and
   `authManage.json`, so the references from the crop types resolve in the space.
