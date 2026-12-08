# AgroConnect code lists as atproto records

The [AgroConnect](https://www.agroconnect.nl) code lists (CLnnn), converted from their
Excel sources into [atproto](https://atproto.com) lexicons and records under the NSID
prefix `nl.agroconnect.codelist`.

Each code list is one record lexicon, and each code in that list is one record. The code
is the record key, so a code can be referenced as an AT URI:

```
at://codelist.agroconnect.nl/nl.agroconnect.codelist.nutrient/1
```

## Repository layout

| Path | Contents |
|---|---|
| `docs/codelists/Code_lists_AgroConnect_master.zip` | The source spreadsheets (one per code list) and the overview of all lists |
| `lexicons/nl/agroconnect/codelist/` | `defs.json` (shared types) and one record lexicon per code list |
| `records/<list>/<code>.json` | One record per code, e.g. `records/nutrient/1.json` |
| `tools/convert.py` | Converts the spreadsheets to records and lexicons |
| `tools/codelists.json` | Conversion settings for each code list |
| `tools/spacepub/` | Publishes selected code lists to an atproto space (Go) |
| `docs/conversion-report.md` | What was converted per list, what was adjusted, and which lists are not converted |

## Record format

Every record has a `listEntry` (`nl.agroconnect.codelist.defs#listEntry`), plus extra fields
for some lists. This is code 1 of the nutrient list (CL363):

```json
{
  "$type": "nl.agroconnect.codelist.nutrient",
  "listEntry": {
    "entryId": "1",
    "name": "N-total",
    "added": "2013-01-08T00:00:00Z",
    "localized": [{ "lang": "nl", "name": "N-totaal" }],
    "thirdPartyIds": [{ "content": "1", "schemeId": "cl363" }]
  },
  "unit": { "listId": "nl.agroconnect.codelist.unit", "content": "P1" },
  "parentChild": "parent"
}
```

- `name` is English. When a list has no English names, `name` holds the Dutch name.
- `localized` holds the Dutch, German and French names where the source has them.
- `added`, `modified` and `deleted` are the dates from the source. Deleted codes are kept,
  so existing references keep resolving.
- `thirdPartyIds` holds the original AgroConnect code. Its `schemeId` is the list id in
  lowercase (`cl363`). The original code differs from `entryId` when it is not a valid record key:
  `VBBZ%0` becomes `VBBZpct0`, `I&RMLD` becomes `IandRMLD`, and spaces become `_`.
- References to other code lists use `nl.agroconnect.codelist.defs#codeType`
  (`listId` + `content`), e.g. the `unit` field refers to the units list (CL020).

## Converting the code lists

Requires Python 3 (standard library only).

```sh
python3 tools/convert.py           # all lists, also rewrites docs/conversion-report.md
python3 tools/convert.py CL363     # one or more lists
```

The converter reads the spreadsheets straight from the zip. For each list it replaces
`records/<list>/` and writes the lexicon. The lexicons of `nutrient` (CL363) and `unit`
(CL020) are maintained by hand and are not overwritten.

To read the old `.xls` files (CL762, CL767), the converter needs LibreOffice Calc
(`soffice`).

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
```

## Publishing

Publish the lexicons first (`goat lex publish`), then the records. Records must be written
with their code as record key, e.g. with `com.atproto.repo.putRecord` or batched with
`com.atproto.repo.applyWrites`. There are about 26,000 records, so batch the writes and
stay within the PDS rate limits.

## Space and permission set

- `nl.agroconnect.codelist.space` declares a space type for code list records. The space
  key (`key: any`) names a code list set.
- `nl.agroconnect.codelist.authManage` is a permission set that an app can request. It
  grants read, create, update and delete on those collections in any
  `nl.agroconnect.codelist.space`, and create, update and delete in the user's own
  repository.

For now both are limited to the collections of the code lists in `docs/min clset.txt`.
That list also names mapping tables (CL264, CL290, CL296, CL421, CL510, CL889). They are
not converted, so they have no collection. When a list is added to the set, add its
collection to both files.

## Publishing to a space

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
    points per hour, 35,000 per day; a create costs 3) don't apply to it. The min set is a
    5 MB archive.
  - `-method writes` sends only the changes with `com.atproto.space.applyWrites`, 200 per
    call, and is subject to those limits.
- **An import replaces the whole repo.** Records of collections that were not selected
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
- `go test ./tools/spacepub` runs both methods against an in-memory fake PDS. The fake
  checks each archive the way the reference PDS does.

## Lists that are not converted

Mapping tables (e.g. CL264, CL296, CL421), drafts, files that do not contain one code list,
and the `.xls` lists are not converted. See the last section of `docs/conversion-report.md`
for the full list and reasons.
