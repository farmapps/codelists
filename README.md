# AgroConnect code lists as atproto records

The [AgroConnect](https://www.agroconnect.nl) code lists (CLnnn), converted from their
Excel sources into [atproto](https://atproto.com) lexicons and records under the NSID
prefix `nl.agroconnect.codelist`.

Each code list is one record lexicon, and each code in that list is one record. The code
is the record key, so a code is addressed by its collection and code, e.g.
`nl.agroconnect.codelist.fertilizer/2501`. The nutrient and unit lists use readable keys
instead of their codes, e.g. `nl.agroconnect.codelist.nutrient/N-total` and
`nl.agroconnect.codelist.unit/kg-per-ha` (see
[Readable keys for nutrients](#readable-keys-for-nutrients-cl363) and
[Readable keys for units](#readable-keys-for-units-cl020)).

The records are published to an atproto space (see [Publishing](#publishing)).

The 29 lists in the first space (`docs/min clset.txt`) are maintained in this repository:
their lexicons and records are the source, not the spreadsheets. Edit their records
directly; the converter skips them (see [Lists maintained in the records](#lists-maintained-in-the-records)).

## Repository layout

| Path | Contents |
|---|---|
| `docs/codelists/Code_lists_AgroConnect_master.zip` | The source spreadsheets (one per code list) and the overview of all lists |
| `lexicons/nl/agroconnect/codelist/` | `defs.json` (shared types), one record lexicon per code list, `space.json` and `authManage.json` |
| `records/<list>/<code>.json` | One record per code, e.g. `records/fertilizer/2501.json`, `records/unit/kg.json` |
| `tools/convert.py` | Converts the spreadsheets to records and lexicons |
| `tools/codelists.json` | Conversion settings for each code list |
| `tools/spacepub/` | Publishes selected code lists to an atproto space (Go) |
| `docs/conversion-report.md` | What was converted per list, what was adjusted, and which lists are not converted |
| `docs/min clset.txt` | The code lists in the first space (one CL number per line) |
| `docs/translation-review/` | Generated English, German and French names and descriptions, for review |

## Record format

Every record has a `listEntry` (`nl.agroconnect.codelist.defs#listEntry`), plus extra fields
for some lists. This is code 1 of the nutrient list (CL363), N-total:

```json
{
  "$type": "nl.agroconnect.codelist.nutrient",
  "listEntry": {
    "entryId": "N-total",
    "name": "N-total",
    "added": "2013-01-08T00:00:00Z",
    "localized": [{ "lang": "nl", "name": "N-totaal" }],
    "thirdPartyIds": [{ "content": "1", "schemeId": "cl363" }]
  },
  "unit": { "listId": "nl.agroconnect.codelist.unit", "content": "percent" },
  "parentChild": "parent"
}
```

- `name` and `description` are English. In the lists maintained in the records, a name
  that is the same in every language (a variety, a product or brand, a taxon code, a
  formula) is kept as it is. In the other lists, `name` holds the Dutch name when the
  source has no English name.
- `localized` holds the Dutch, German and French names and descriptions. Generated ones
  are listed in `docs/translation-review/`.
- `added`, `modified` and `deleted` are the dates from the source. Deleted codes are kept,
  so existing references keep resolving.
- `thirdPartyIds` holds the original AgroConnect code. Its `schemeId` is the list id in
  lowercase (`cl363`). The original code differs from `entryId` when it is not a valid record key:
  `VBBZ%0` becomes `VBBZpct0`, `I&RMLD` becomes `IandRMLD`, and spaces become `_`. In the
  nutrient and unit lists, `entryId` is the readable key and `thirdPartyIds` the CL363 or
  CL020 code. A unit whose code is a UN/ECE Recommendation 20 common code has it a second
  time, with schemeId `unece-rec20`. A crop type (CL263) with an EPPO code has it with
  schemeId `eppo`.
- References to other code lists use `nl.agroconnect.codelist.defs#codeType`
  (`listId` + `content`), e.g. the `unit` field refers to the units list (CL020).

## Fertilizer composition (CL022)

The fertilizer records describe the fertilizer itself, not only its name. This is
Betacal-Carbo (`records/fertilizer/2501.json`), 8.5 kg N, 20.4 kg P2O5 and 0.6 kg K2O per
ton (`listEntry` left out):

```json
"fertilizerType": "inorganic",
"unitOfMeasurement": { "listId": "nl.agroconnect.codelist.unit", "content": "kg-per-t" },
"scaleFactor": -1,
"composition": [
  { "nutrient": { "listId": "nl.agroconnect.codelist.nutrient", "content": "N-total" },    "value": 85 },
  { "nutrient": { "listId": "nl.agroconnect.codelist.nutrient", "content": "P2O5-total" }, "value": 204 },
  { "nutrient": { "listId": "nl.agroconnect.codelist.nutrient", "content": "K2O-total" },  "value": 6 }
]
```

- **Nutrients are codes, not fields.** Each nutrient column of the spreadsheet maps to a
  code in the nutrient list (CL363), set in the `composition` entry of CL022 in
  `tools/codelists.json`. A new element needs a CL363 code and one line there; the lexicon
  doesn't change.
- **Each code states the form the value is expressed in**: Nitraat is `NO3`, not
  `N-NO3` (nitrate nitrogen).
- **Only determined values are listed.** An empty cell is unknown, not zero; an explicit 0
  is listed as 0.
- **One unit per fertilizer.** `unitOfMeasurement` (a CL020 code) applies to all
  composition values.
- **Values are integers with one `scaleFactor` per record**: real value = value ×
  10^scaleFactor, because atproto has no floating point numbers.
- `fertilizerType` is `organic` (MOR), `inorganic` (MAN) or `organoMineral` (MOR/MAN).
  `density` (g/l), `amountUnit` (from the notes: amount in litres or kg) and
  `compositionText` (the Samenstelling column, for display only) are optional.

### Codes not in the AgroConnect spreadsheets

The composition needs codes that CL363 and CL020 don't have. They are added through `add`
and `restore` in `tools/codelists.json`, and still have to be added to the AgroConnect
spreadsheets. The new nutrients have no CL363 number yet, so they have no `cl363` entry in
`thirdPartyIds`; add it (`"code"` in their `add` entry) once AgroConnect assigns one.

| List | Key | Name (en / nl) | For |
|---|---|---|---|
| CL363 nutrient | `NO3` | NO3 / NO3 (nitraat), child | column Nitraat |
| CL363 nutrient | `K2O-total` | K2O-total / K2O-totaal, parent | column K2O (CL363 only has `K2O-ws`) |
| CL363 nutrient | `Mg` | Mg / Mg, parent | column Mg |
| CL363 nutrient | `Si` | Si / Si, parent | column Si (`SiO2` is a different quantity) |
| CL363 nutrient | `S-ws` (22) | S-ws, **restored**: deleted in 2015 but still used | column S-water oplosbaar |
| CL020 unit | `kg-per-100L` (KGM100LTR) | kilogram per 100 litre / kilogram per 100 liter, `kg/100 l` | UoM kg/100L |

### Known gaps in the source

- `Samenstelling` sometimes names more nutrients than the columns hold (29 times in 23
  fertilizers; 7729 says `30 %N, 20% SO3, 7% CaO, 2% MgO`, but only N is filled in). The
  text is kept as `compositionText`, not parsed; the columns should be filled in at the
  source.
- Other information in the notes (source, supplier, N efficiency) stays in the description.
- `Aangepast` is `1` instead of a date for 3385 and 3386.

## Readable keys for nutrients (CL363)

The nutrient records have readable keys instead of their CL363 numbers, so a composition
says `K2O-total` rather than `67`. The keys are set in `keys` of CL363 in
`tools/codelists.json`; the CL363 number stays in `listEntry.thirdPartyIds`
(`{content: "67", schemeId: "cl363"}`), so systems that exchange the numbers can map both ways.

Rules for a key:

1. **The formula of what the value is expressed as**, in chemical notation and case: `N`,
   `P2O5`, `K2O`, `MgO`, `Na2O`, `SO3`, `Fe`, `NO3`.
2. **Then the form or solubility**, after a `-`: `total`, `ws` (water soluble), `chelated`;
   a chelating agent or form in its usual abbreviation (`EDTA`, `DTPA`, `EDDHA`, `NO3`, `NH4`,
   `CDU`, `IBDU`, `UF` for ureaformaldehyde, `MOP`); otherwise short English words
   (`organic`, `urea`, `neutral-citrate`, `formic-acid`).
3. **No form when the source gives none**: `Se`, `Cl`, `Mg`, `Si`, `Na2O`, `SiO2`, `pH`. When
   the Dutch name says *totaal* and the English one doesn't, the key follows the Dutch name
   (`Mn-total`).
4. **A form of an element, expressed as that element, puts the element first**: `N-NO3` is
   nitrate nitrogen, `NO3` is nitrate.
5. **Syntax:** a letter or digit, then letters, digits, `.`, `-` and `_`. Keys don't differ
   only in case and are never all digits, so they can't be mistaken for CL363 numbers.

A new CL363 code without a key stops the conversion, so it gets a readable key before it is
published. Deleted codes have keys too.

Some keys make a question for AgroConnect visible, because the English and Dutch names
differ:

- `Fe-ws` (12) and `Mo-ws` (25): English "Fe" and "Mo", Dutch *water soluble*. The CL022
  columns Fe and Mo map to them, so 17 and 22 fertilizers say their Fe or Mo is water soluble.
  Should the columns be total Fe and Mo, which CL363 doesn't have?
- `Mn-total`, `B-total`, `Zn-total`, `Co-total`: the English names leave out "total".
- `organic-matter` (80): the only key without a formula; its English name in the source is
  Dutch ("Organische stof").

## Readable keys for units (CL020)

The unit records have readable keys instead of their CL020 codes, so a record says
`kg-per-t` rather than `KGMTNE`. The keys are set in `keys` of CL020 in
`tools/codelists.json`. The CL020 code stays in `listEntry.thirdPartyIds` (schemeId
`cl020`), and the 55 UN/ECE Recommendation 20 common codes are there a second time (schemeId
`unece-rec20`), so a system that receives `KGM` in a UN/CEFACT message finds `kg`.

In `tools/codelists.json`, references to units are still written as CL020 codes (`P1`,
`KGMTNE`); the converter writes them as keys.

Rules for a key:

| Rule | Examples |
|---|---|
| SI symbols, with their case | `kg`, `g`, `mg`, `L`, `mL`, `m2`, `m3`, `MJ`, `kWh`, `mbar` |
| micro is `u`, degree is `deg`, powers are digits | `ug`, `umol`, `um`, `degC`, `degF`, `deg`, `cm2` |
| a division is `-per-` | `kg-per-ha`, `mg-per-L`, `g-per-100g`, `MJ-per-kg` |
| a qualifier follows with `-` | `mg-per-kg-fat`, `mEq-per-kg-DM`, `percent-FAME`, `mS-per-cm-25degC` |
| `%`, ‰, ppm are written out | `percent`, `ppth`, `ppm`, `ppb` |
| time units are words | `minute`, `hour`, `day`, `week`, `month`, `year`, `km-per-hour` |
| imperial units and units without a symbol: an English word | `acre`, `pound`, `inch`, `gallon-UK`, `bale`, `pallet`, `piece`, `cask`, `shrink-pack`, `none` |
| Dutch feed units keep their abbreviation | `FE`, `kVEM`, `VEM-per-kg`, `cfu-per-g` (kve) |

Keys don't differ only in case (files on Windows and macOS ignore case), so millijoule is
`millijoule`, next to `MJ`. The converter stops when two keys do. 11 deleted entries
duplicate an active one (GRMLTR, MGMLTR, MINUTE, MINUTEKGM, NBRHAR and six LOR codes). They
keep their code as key, because the readable key belongs to the active entry; MINUTE is
`MINUTE-deleted`, because `minute` is taken.

Questions for AgroConnect:

- KGMLTR is "kilogram per kilogram" in English, but per liter in Dutch and in its symbol: the
  key is `kg-per-L`. GRM16GN has `?` as English name; MTQHUR has a Dutch English name.
- Active entries that look the same: PH `pH` and MINLOG `minus-log-H`; NMRHAR
  `number-per-ha` and STHAR `pieces-per-ha`; NBR `number` and H87 `piece`.

## Converting the code lists

Requires Python 3 (standard library only). Publishing to a space requires Go 1.27 or later.

```sh
python3 tools/convert.py           # all lists, also rewrites docs/conversion-report.md
python3 tools/convert.py CL363     # one or more lists
```

The converter reads the spreadsheets straight from the zip. For each list it replaces
`records/<list>/` and writes the lexicon, except for the lists marked
`"source": "records"`. The lexicons of `nutrient` (CL363), `unit`
(CL020) and `fertilizer` (CL022) are maintained by hand and are not overwritten.

To read the old `.xls` files (CL762, CL767), the converter needs LibreOffice Calc
(`soffice`).

### Lists maintained in the records

The lists in `docs/min clset.txt` are marked `"source": "records"` in
`tools/codelists.json`. The converter does not convert them and does not overwrite their
records or lexicons; the conversion report lists them as maintained in the records. Other
lists still read them: references to units go through the unit records, and the proposal
scripts read `records/cropType` and `records/operationType`. A new version of one of these
spreadsheets is not converted: apply its changes to the records by hand.

The English, German and French names and descriptions of these lists were partly
generated. `docs/translation-review/<list>.tsv` lists every generated value (record key,
field, language, Dutch source, generated text) for AgroConnect to review. Names that are
the same in every language have no German or French entries.

### Updating or adding a list

1. Put the new spreadsheet in `docs/codelists/Code_lists_AgroConnect_master.zip`.
2. Point the list's `file` in `tools/codelists.json` to it, or add an entry for a new list.
   The options are documented at the top of `tools/convert.py`. Columns are referred to by
   their header text, so a new version of a sheet usually only needs the file name changed.
3. Run the converter and check `docs/conversion-report.md`.
4. Validate (see below).

Once a lexicon is published, do not rename it or change a record key. References to
the old names would break.

## Validating

With [goat](https://github.com/bluesky-social/goat):

```sh
goat lex lint lexicons
find records -name '*.json' -print0 \
  | xargs -0 -P 8 -n 1 sh -c 'goat lex validate -c lexicons "$0" >/dev/null || echo "FAIL $0"'
go test ./tools/spacepub
```

The tests run `spacepub` against an in-memory fake PDS, with both publish methods.

## Space and permission set

- `nl.agroconnect.codelist.space` declares a space type for code list records and lists
  the collections a space may hold. The space key (`key: any`) names a code list set.
- `nl.agroconnect.codelist.authManage` is a permission set that an app can request. It
  grants read, create, update and delete on the code list collections in any
  `nl.agroconnect.codelist.space`, and create, update and delete in the user's own
  repository.

For now both are limited to the collections of the code lists in `docs/min clset.txt`.
That list also names mapping tables (CL290, CL296, CL421, CL510, CL889). They are not
converted, so they have no collection. CL264 (crop type × variety) is converted, as
`cropTypeVariety`: one record per pair, with references to both. It is only there to limit
the varieties an app offers for a crop; records refer to the variety itself (`cropVariety`),
never to a pair. So a pair has no code of its own: its record key is an integer made of the
crop type and the variety code (8000028 and 17983 give `800002817983`), which doesn't change
when rows are added, and it has no `thirdPartyIds`, translations or description. When a list is added to the set, add its
collection to both files.

## Publishing

Publish the lexicons first, then the records.

### Lexicons

The lexicons are published as schema records by the account `ecrop.agroconnect.nl`
(`did:plc:nx3sjjz4dgur3lroujerlh3r`). The DNS record `_lexicon.codelist.agroconnect.nl`
already points to it.

```sh
goat lex status lexicons                                  # compare with what is published
goat lex publish --username ecrop.agroconnect.nl lexicons # publish new lexicons
```

`goat lex publish` publishes only new lexicons. To replace a published lexicon, add
`--update`, but check the differences with `goat lex status` first.

Published are `defs`, `space`, `authManage` and the lexicons of the 29 lists in the min
set (`docs/min clset.txt`). They are the same as in this repository. The other code list
lexicons are not published yet.

To publish a subset, such as the lexicons of one space, copy those files into a separate
`lexicons/` directory and publish that. Include `defs.json`.

### Records in a space

`tools/spacepub` (Go) writes selected code lists to a member space with a public read
policy. The space is `at:space/<account DID>/nl.agroconnect.codelist.space/<skey>`, and
the tool creates it when it does not exist. Run it from the repository root:

```sh
export CODELIST_USERNAME=ecrop.agroconnect.nl CODELIST_PASSWORD=<app password>
go run ./tools/spacepub -set "docs/min clset.txt" -dry-run   # show what would change
go run ./tools/spacepub -set "docs/min clset.txt"
go run ./tools/spacepub CL363 CL020 cropType                 # CL numbers or lexicon names
```

- **Two methods.**
  - `-method import` (the default) uploads the account's whole repo in the space as one
    STAR archive with `com.atproto.space.importRepo`. The per-record write limits (5,000
    points per hour, 35,000 per day; a create costs 3) don't apply to it. The min set (29
    lists, about 31,700 records) is one archive.
  - `-method writes` sends only the changes with `com.atproto.space.applyWrites`, 200 per
    call, and is subject to those limits.
- **An import replaces the account's whole repo in the space.** Records of collections that were not selected
  are read from the space and included unchanged. The PDS manages the policy and member
  records itself.
- **Re-running is safe.** If nothing changed, nothing is sent. Records that no longer
  exist locally are reported, and deleted only with `-prune`.
- **Undeclared collections are refused.** A collection that is not declared in
  `space.json` is rejected unless you pass `-allow-undeclared`.
- **An existing space must be public read.** If the space exists with another policy, the
  tool stops. `-update-policy` switches it to public read.
- `-skey` sets the space key (default `min`). `-pds-host` skips resolving the PDS from the
  account. `-star-out <file>` also saves the archive. `-batch` sets the number of writes
  per `applyWrites` call.
- **Other code list families.** `-prefix` publishes code lists in the same structure under
  another NSID prefix, into `<prefix>space` (unless `-space-type` says otherwise), e.g. the
  Farmapps lists:

  ```sh
  go run ./tools/spacepub -prefix org.farmapps.codelists. -skey main \
    -space-lexicon ../farmapps/lexicons/org/farmapps/codelists/space.json \
    -records ../farmapps/data/codelists ctgbProduct
  ```

### Records in the account repo

Records can also be written to the account's public repo with
`com.atproto.repo.putRecord` or `applyWrites`, with the code as record key. The PDS limits
writes to 5,000 points per hour and 35,000 per day, and a create costs 3 points. Writing
all 26,000 records that way takes several days.

## Lists that are not converted

Mapping tables (e.g. CL296, CL421; CL264 is converted), drafts, files that do not contain one code list,
and the `.xls` lists are not converted. See the last section of `docs/conversion-report.md`
for the full list and reasons.
