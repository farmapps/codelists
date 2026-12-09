# Proposal: fertilizer lexicon with composition (CL022)

Status: draft, for discussion. Nothing here is published or used by the converter yet.

## Starting point

The CL022 spreadsheet (v2026p12, 1,609 fertilizers) has 33 columns. The converter now
only uses the code, the names, the dates and the notes. Everything that describes the
fertilizer itself is dropped:

| Columns | Content | Filled |
|---|---|---|
| Type | MOR (organic), MAN (inorganic), MOR/MAN | 1,609 rows |
| UoM | unit of the contents: `%`, `kg/ton`, `g/l`, `kg/100L`, `-` | 1,072 |
| Org. subst., N, NH3, NH4, Nitraat, P2O5, K2O, SO3, S-water oplosbaar, Fe, NaO, CaO, Ca, Mn, Cu, MgO, Mg, Zn, Bo, Si, Mo | one column per nutrient | 1,051 rows, 3,056 values |
| Density g/l | density | 198 |
| Samenstelling | composition as free text, e.g. `24%N, 10%SO3, 0.3%B` | 170 |
| Opmerking | notes: liquid/solid, source, supplier, N efficiency | 190 |

A `fertilizer` lexicon is already published with a composition design: `fertilizerType`,
`unitOfMeasurement`, `scaleFactor`, and `composition` as a list of
`{nutrient, value}`. This proposal builds on that design, so updating it is compatible.

## Proposal

### Composition: one list, nutrients by code

The 21 nutrient columns become one `composition` list, and each item refers to a code in
the nutrient list (CL363):

```json
"unitOfMeasurement": { "listId": "nl.agroconnect.codelist.unit", "content": "KGMTNE" },
"scaleFactor": -1,
"composition": [
  { "nutrient": { "listId": "nl.agroconnect.codelist.nutrient", "content": "1" },  "value": 85 },
  { "nutrient": { "listId": "nl.agroconnect.codelist.nutrient", "content": "15" }, "value": 204 },
  { "nutrient": { "listId": "nl.agroconnect.codelist.nutrient", "content": "19" }, "value": 6 }
]
```

This is Betacal-Carbo (2501): 8.5 kg N, 20.4 kg P2O5 and 0.6 kg K2O per ton.

**This is what makes it flexible.** The lexicon has no field per nutrient. To register an
element that has no column today, add it to CL363 (or use a code that is already there)
and list it in `composition`. The lexicon doesn't change. For example, CL363 already has
Cl (28), Se (26), Co (27), the chelated forms (Fe-EDDHA, Zn-EDTA, …) and the nitrogen
forms (N-ureum, …). The spreadsheet has no columns for any of them. Calcium chloride 21%
(7605) says `21% Cl; 16.5%CaO` in its text, but only CaO has a column.

Rules:

- **Only determined values are listed.** An empty cell is not zero: a missing nutrient is
  unknown, and an explicit `0` is listed as 0. Some notes say "alleen N is bepaald"
  ("only N was determined"); this rule keeps that distinction.
- **Values are integers with one `scaleFactor` per record**, as in the published design:
  real value = value × 10^scaleFactor. atproto has no floating point numbers.
- **`unitOfMeasurement` is a CL020 code** and applies to all composition values of the
  record.
- `nutrient` is a `codeType`, so it can point to another list, such as the manure
  analysis parameters (CL445), which has K, Mg and Na as elements. Only use that as an
  exception; normally new elements should be added to CL363.

### Other fields

| Field | Source | Type |
|---|---|---|
| `fertilizerType` | Type: MOR → `organic`, MAN → `anorganic`, MOR/MAN → `organoMineral` | string, known values |
| `density` | Density g/l | `{value, scaleFactor}` in g/l |
| `amountUnit` | Notes "hoeveelheid uitgedrukt in liter / kg" (amount expressed in litres / kg) → `LTR` / `KGM` | CL020 code |
| `compositionText` | Samenstelling, as written | string, for display only |

Changes to the published lexicon:

- **`fertilizerType`** is published as a closed `enum` with `organic` and `anorganic`.
  The proposal makes it `knownValues` and adds `organoMineral`, because one fertilizer
  (101, "Mengmest, blend") is MOR/MAN. Records that are valid now stay valid.
- **`density`, `amountUnit` and `compositionText`** are new and optional.

The draft is in [`lexicons/`](lexicons/nl/agroconnect/codelist/fertilizer.json), with five
example records in [`records/`](records/fertilizer/):

| Example | Shows |
|---|---|
| 2501 | kg/ton |
| 3208 | g/l, with an explicit 0 |
| 7605 | liquid, with density, amount in litres, and a text that has more nutrients than the columns |
| 7729 | % |
| 101 | MOR/MAN |

All 1,609 fertilizers were converted with this mapping (in a test, not in the repository)
and validate against the draft:

- 1,048 records get a composition, with 3,043 of the 3,056 values. The other 13 are the
  cases under "What doesn't fit yet";
- 198 get a density, and 127 an amount unit.

## Column mapping

| Column | CL363 code | Remark |
|---|---|---|
| Org. subst. | 80 Organische stof | |
| N | 1 N-total | |
| NH4 | 6 N-ammonium | |
| Nitraat | 5 N-nitrate | assumed to be nitrate-N; to confirm |
| P2O5 | 15 P2O5-total | |
| K2O | 19 K2O-ws | **CL363 has no K2O-total**; to add |
| SO3 | 42 SO3-total | |
| S-water oplosbaar | 22 S-ws | **deleted in CL363 (2015)** but still used (7 values) |
| Fe | 12 Fe | CL363 name: Fe soluble in water |
| NaO | 10 Na2O | header typo |
| CaO | 17 CaO-total | |
| Mn | 18 Mn | |
| Cu | 11 Cu-total | |
| MgO | 9 MgO-total | |
| Zn | 24 Zn | |
| Bo | 23 B | |
| Mo | 25 Mo | CL363 name: Mo soluble in water |
| Mg | — | 1 value; not in CL363 (CL445 has Magnesium, 114) |
| Si | — | 3 values; CL363 only has SiO2 (13), which is a different quantity |
| NH3, Ca | — | empty columns |

The mapping would be part of the CL022 entry in `tools/codelists.json`, so a new column
only needs one line there:

```json
"composition": {
  "unit_col": "UoM",
  "units": { "%": "P1", "kg/ton": "KGMTNE", "g/l": "GL" },
  "nutrients": { "N": "1", "P2O5": "15", "K2O": "19", "...": "..." }
}
```

## What doesn't fit yet

- **`kg/100L` has no CL020 code.** Three fertilizers (7423, 7424, …) use it, so their
  composition is dropped until a code is added (or the values are converted to g/l).
- **Si and Mg** (4 values) have no CL363 code.
- **`Samenstelling` sometimes lists more nutrients than the columns.** This happens 29
  times in 23 fertilizers. For example, 7729 says `30 %N, 20% SO3, 7% CaO, 2% MgO`, but
  only the N column is filled. The proposal doesn't parse the text; it keeps it as
  `compositionText`. The cases should go to AgroConnect, to fill in the columns.
- **Other information in the notes**, such as the source ("Bron: Eurofins Agro"), the
  supplier, and the N efficiency coefficient ("werkingscoefficient N = 50%", 3 times),
  stays in the description. It could become fields later if it is used.
- **`Aangepast` is `1`** for 3385 and 3386 instead of a date.

## Open questions

1. Should the published field names be kept (`unitOfMeasurement`, `scaleFactor`,
   `anorganic`), as proposed, for compatibility? The alternative is clearer names
   (`inorganic`) with a breaking change.
2. Is Nitraat nitrate-N or NO3?
3. Can AgroConnect add K2O-total (and Mg, Si) to CL363, restore S-ws, and add a unit for
   kg/100L to CL020?
4. Is one unit per fertilizer enough, or should each composition item be able to carry
   its own unit?
