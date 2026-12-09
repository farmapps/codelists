# Code list editor (prototype, phase 1: read-only)

A read-only prototype of the generic, lexicon-driven editor described in
[docs/proposals/editor-ui](../docs/proposals/editor-ui/README.md). It is built with
Angular 22 (zoneless, signal forms), Angular Material and the official atproto packages.

It shows the collections of the code list space, the records of a collection, and each
record in a form generated from its lexicon. It reads the public-read code list space
without login. Nothing can be saved yet.

## Running

Requires Node 22.

```sh
cd editor
npm install
npm start          # copies lexicons and records into public/, then http://127.0.0.1:4200
```

`npm start` runs `scripts/dev-data.mjs` first. That script copies the lexicons and records
of this repository into `public/lexicons` and `public/dev-records`; both are git-ignored.
The fertilizer lexicon and records are taken from the
[fertilizer proposal](../docs/proposals/fertilizer-lexicon/README.md), the test case for
the editor, together with the nutrient and unit codes that proposal adds:

```sh
node scripts/dev-data.mjs                                    # proposal lexicon, its 1,609 records and new codes
node scripts/dev-data.mjs --fertilizer-records <dir>         # proposal lexicon, fertilizer records from <dir>
node scripts/dev-data.mjs --published-fertilizer             # the fertilizer lexicon and records of this repository
```

Use 127.0.0.1, not localhost: the OAuth loopback client only accepts the IP address.

## Data sources

Set under **Login and source**:

| Setting | Options |
|---|---|
| Records | **Space** (default): `com.atproto.space.listRecords` at the space host, with a space credential. **Bundled**: `public/dev-records`, no network needed. |
| Space | Default `at:space/did:plc:q3enoeuha5b2zx4p4atxtb7x/nl.agroconnect.codelist.space/min`, repo `did:plc:q3enoeuha5b2zx4p4atxtb7x`. A space URI followed by `/<repo did>` sets both. |
| Lexicons | **Bundled** (default): `public/lexicons`. **Published**: the schema records of the lexicon authority (`com.atproto.repo.getRecord`, collection `com.atproto.lexicon.schema`), with the bundled copy as fallback. |

**Reading needs no login.** The space is a public-read member space, so the app gets a
space credential without a delegation token (`atproto/space-credential.service.ts`):

1. It makes a P-256 key pair for the session.
2. It calls `com.atproto.space.authorizeSpaceSync` at the space host, the PDS of the space
   authority, found through its DID document. The space policy allows anyone to read, so
   the host returns a credential bound to that key.
3. Each read sends `Authorization: Atproto-Space-Credential <jwt>`, the header
   `atproto-space-audience` with the DID of the repo being read, and an HTTP message
   signature (RFC 9421) over both, made with `@atproto/space`. The credential is renewed
   before it expires after 10 minutes.

**Editing will always need a login** (phase 2): OAuth with the scope
`atproto include:nl.agroconnect.codelist.authManage`. A login doesn't help with reading the
authority's records: with an OAuth session the PDS only lets an account read its own repo in
a space. On 127.0.0.1 the app is a loopback client. When hosted, the client id is the URL of
`public/client-metadata.json`, which must be updated for the real domain.

## What a record page shows

Only code lists open: a lexicon whose record has no `listEntry` (`defs#listEntry`) is
shown as "not a code list".

- The list entry first, the same for every code list: code, name, translations,
  description, dates and identifiers. Below it, the properties specific to the list.
- The generated form, read-only. Code references show the name of the referenced entry
  (looked up in the target list), and scaled values are shown as decimals: fertilizer
  composition value 165 with `scaleFactor` -1 is shown as 16.5.
- Three checks:
  - the record is valid according to `Lexicons.validate()`;
  - the record survives the round trip through the edit model unchanged (what a save
    would write);
  - the signal forms rules report no errors.
- The record as published, as edit model, and as it would be saved.

## Code

```
scripts/dev-data.mjs        copies lexicons and records into public/
src/app/
  settings.ts               data source, space and repo (stored in localStorage)
  atproto/
    auth.service.ts         OAuth (@atproto/oauth-client-browser), for editing
    space-credential.service.ts  space credential for reading (@atproto/space)
    did.ts                  DID → PDS, space URI parsing
    lexicon.service.ts      loads lexicons into @atproto/lexicon Lexicons, following refs
    record.service.ts       listRecords per collection (1,000 per call), cached per session
  spec/
    field-spec.ts           lexicon → FieldSpec tree, refs resolved
    edit-model.ts           record ↔ edit model (scaled decimals, empty values)
    apply-spec.ts           FieldSpec → signal forms rules
    dynamic.ts              untyped access to signal forms paths and fields
  fields/                   cl-field (recursive), code picker
  pages/                    collections, record list, record view, settings
```

## Tests

```sh
npm test
```

The edit model test runs every record in `public/dev-records` through the edit model and
back, and validates the result with `@atproto/lexicon`. That is all 212 collections of this
repository, plus the fertilizer records of the proposal.
