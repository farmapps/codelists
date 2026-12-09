# Proposal: a generic editor for published code list records

Status: draft, for discussion.

A web application to view and edit the code list records published in the code list
space. It generates its forms from the lexicons, so it works for every code list without
code per list. That includes the fertilizer lexicon with composition
([proposal](../fertilizer-lexicon/README.md)).

Stack: Angular 22 (standalone components, signals, zoneless, signal forms), Angular
Material 22, and the official atproto TypeScript packages.

## Goals and non-goals

Goals:

- Browse the collections of a space and the records in each collection.
- Edit existing records and add new ones. A deleted code is marked with
  `listEntry.deleted`; the record itself is not removed.
- Generate forms from the lexicon of the collection. A new or changed lexicon needs no
  code change.
- Validate before saving: the same lexicon rules as `goat lex validate`, plus the code
  list conventions (see below).
- Work for nested objects, arrays of objects, references to other code lists, decimal
  values and translations. The fertilizer composition needs all of these.

Not in the first version:

- Editing lexicons.
- Bulk import from spreadsheets; that remains `convert.py` and `spacepub`.
- Change history: spaces don't keep old versions.

## Architecture

```mermaid
flowchart LR
  subgraph Browser["Angular app"]
    UI[Material UI] --> Forms[Generated signal forms]
    Forms --> Specs[Field specs]
    Specs --> Lex["Lexicons (@atproto/lexicon)"]
    UI --> Data[Record service]
    Data --> Agent["Agent (@atproto/api)"]
    Agent --> OAuth["OAuth session (@atproto/oauth-client-browser)"]
  end
  Agent -->|com.atproto.space.*| PDS[(PDS: code list space)]
  Lex -->|com.atproto.repo.getRecord| Schemas[(Lexicon schema records)]
```

### atproto packages

| Package | Use |
|---|---|
| `@atproto/oauth-client-browser` | Login with OAuth. The app requests the scope `atproto include:nl.agroconnect.codelist.authManage`, the permission set in this repository. |
| `@atproto/api` | `Agent` on the OAuth session. Calls `com.atproto.space.listRecords`, `getRecord`, `putRecord` and `applyWrites`, and `com.atproto.repo.getRecord` for lexicons. |
| `@atproto/lexicon` | `Lexicons`: holds the loaded lexicon documents, resolves references, and validates a record with `validate(nsid, value)` before saving. |
| `@atproto/syntax` | Checks record keys, NSIDs, DIDs and AT URIs in form fields. |
| `@atproto/space`, `@atproto/crypto` | Read access without login: a P-256 key, the space credential from `authorizeSpaceSync`, and the signed request headers (see "Findings"). |

**Loading lexicons.** `@atproto/lexicon-resolver` doesn't work in a browser, because it
looks up the `_lexicon` DNS record with `node:dns`. The app doesn't need that lookup,
though. The lexicon authority is known (`did:plc:nx3sjjz4dgur3lroujerlh3r`, the account
that publishes the lexicons), so the app reads the schema records directly with
`com.atproto.repo.getRecord` (collection `com.atproto.lexicon.schema`, record key = NSID)
and follows references to other lexicons the same way. The lexicons from this repository
are also bundled at build time, as a fallback and for development.

### Angular setup

- Standalone components, `provideZonelessChangeDetection()`, and signals for state.
- **Signal forms** (`@angular/forms/signals`, stable since 22.0) for the generated forms:
  - `form()` and `schema()` build the form;
  - `required`, `maxLength`, `min`, `max` and `validate` add the rules;
  - `applyEach` handles arrays and `applyWhen` handles unions;
  - the `[formField]` directive binds Material inputs.
- Angular Material with the Material 3 theme, and the CDK for drag and drop in lists.
- `$localize` for the UI texts, in English and Dutch.

## Screens

1. **Login**: enter a handle, then the OAuth flow at the user's PDS. Only needed to edit:
   records are read with a space credential (see "Findings").
2. **Collections**: the collections of the space, from the space declaration
   (`nl.agroconnect.codelist.space`). Each shows its title (from the lexicon description),
   CL number and record count.
3. **Record list**: a `mat-table` with paginator, sorting, and search over code and
   names. Deleted codes are hidden by default and shown with a badge.
   - The columns come from `listEntry`: code, name, Dutch name, added, modified.
   - A list is loaded completely and searched in the browser. `fertilizer` (1,609
     records) takes 2 calls of 1,000. The largest list, `cropVariety` (11,048 records),
     takes 12 calls. That is acceptable once per session with a cache, but it may need
     loading in the background or loading without values (`excludeValues`) first.
4. **Record editor**: the generated form. Beside it, a panel with:
   - the record as JSON and the changes compared with the published version;
   - the validation errors, each linked to its field;
   - the buttons **Save**, **Revert**, **Mark as deleted** and **Copy as new code**.
5. **New record**: the same form, empty. The code (record key) must be unique and valid.

## Generating forms from lexicons

### Step 1: lexicon to field spec

A `FieldSpec` tree is built once per collection from the lexicon. References (`#def` and
`other.nsid#def`) are resolved in this step, so the form code doesn't deal with them:

```ts
type FieldSpec =
  | { kind: 'object'; name: string; required: string[]; fields: Record<string, FieldSpec>; ref?: string; description?: string }
  | { kind: 'array'; name: string; items: FieldSpec; minLength?: number; maxLength?: number }
  | { kind: 'string'; name: string; format?: string; enum?: string[]; knownValues?: string[];
      maxLength?: number; maxGraphemes?: number; description?: string }
  | { kind: 'integer'; name: string; minimum?: number; maximum?: number; enum?: number[] }
  | { kind: 'boolean'; name: string }
  | { kind: 'union'; name: string; refs: string[]; closed: boolean; variants: Record<string, FieldSpec> }
  | { kind: 'unknown'; name: string };   // also blob, bytes, cid-link: shown read-only
```

### Step 2: field spec to controls

| Lexicon | Material control | Rules |
|---|---|---|
| `string` | `matInput`; a `textarea` when `maxGraphemes` > 100 | `maxLength`, plus a grapheme count with `validate` |
| `string` with `enum` | `mat-select` | value from the list |
| `string` with `knownValues` | `mat-autocomplete`; other values allowed | |
| `format: datetime` | `mat-datepicker` (date) plus time | valid datetime |
| `format: language` | autocomplete of language tags | BCP 47 |
| `format: record-key`, `nsid`, `did`, `uri`, `at-uri` | `matInput` | syntax check with `@atproto/syntax` |
| `integer` | `matInput type=number` | `min`, `max`, whole number |
| `boolean` | `mat-slide-toggle` | |
| `object` | a section (`fieldset` / `mat-card`); an optional object gets an "add" button | `required` for its required properties |
| `array` of objects | `mat-expansion-panel` per item, with add, remove and drag to reorder | `maxLength` |
| `array` of strings | `mat-chip-grid` | |
| `union` | `mat-button-toggle-group` to pick the type, then its form | `applyWhen` per type; an unknown `$type` in an open union is kept and shown read-only |
| `unknown` | JSON text field | valid JSON |

The form is rendered by one recursive component that switches on `spec.kind`:

```html
@switch (spec().kind) {
  @case ('string') { <cl-string-field [spec]="spec()" [field]="field()" /> }
  @case ('object') {
    <fieldset>
      <legend>{{ spec().name }}</legend>
      @for (child of children(); track child.key) {
        <cl-field [spec]="child.spec" [field]="field()[child.key]" />
      }
    </fieldset>
  }
  @case ('array') { <cl-array-field [spec]="spec()" [field]="field()" /> }
  ...
}
```

The rules are added dynamically from the same spec:

```ts
function applySpec(path: SchemaPath<any>, spec: FieldSpec): void {
  switch (spec.kind) {
    case 'object':
      for (const [key, child] of Object.entries(spec.fields)) {
        if (spec.required.includes(key)) required(path[key]);
        applySpec(path[key], child);
      }
      break;
    case 'array':
      if (spec.maxLength) maxLength(path, spec.maxLength);
      applyEach(path, (item) => applySpec(item, spec.items));
      break;
    case 'string':
      if (spec.maxLength) maxLength(path, spec.maxLength);
      if (spec.maxGraphemes) validate(path, graphemes(spec.maxGraphemes));
      if (spec.format) validate(path, format(spec.format));
      break;
    // integer, union, ...
  }
}

const record = signal<EditModel>(toEditModel(published, spec));
const recordForm = form(record, (p) => applySpec(p, spec));
```

Before saving, the record is also checked with `Lexicons.validate()`. That check is
authoritative, so a difference between the generated rules and `@atproto/lexicon` can't
lead to an invalid record. Its error messages contain the path (for example
`Record/listEntry/name must not be longer than 100 graphemes`), which is used to show the
error at the right field.

### Step 3: widgets for shared types

Some shared types deserve a better control than the generic one. A small widget registry
maps lexicon references to a widget. It is the only place with knowledge about code lists,
and it applies to every lexicon that uses those types:

| Reference | Widget |
|---|---|
| `nl.agroconnect.codelist.defs#codeType` | **Code picker**: search the target list by code and name, and show the name next to the code. The `listId` comes from the field description or the existing value, and can be fixed per field. A code that doesn't exist in the target list is reported. |
| `nl.agroconnect.codelist.defs#listEntry` | Shown as the record header. `entryId` is read-only after creation, the dates are filled in automatically (see below), and `localized` becomes one tab per language. |
| `defs#scaledValue` with a `scaleFactor` | **Decimal field**: the user types 20.4, and the record stores 204 with scaleFactor -1 (see below). |
| `defs#idType` | Two inputs on one row: scheme and code. |

Without the registry the form still works, just with plain inputs, so a lexicon from
elsewhere can also be edited.

**Decimals.** The form doesn't edit the stored integers. A conversion layer turns the
record into an edit model and back:

- **When loading**, `value × 10^scaleFactor` becomes a decimal number in the edit model.
- **When saving**, the scale factor is recalculated: the smallest exponent among the
  values that share the factor. The values are then converted back to integers.

Which values share a scale factor follows from the lexicon. In `fertilizer`, the record's
`scaleFactor` applies to all `composition[].value`, and `density` has its own
`scaleFactor`. The conversion layer finds these through the `defs#scaledValue` and
`defs#scaleFactor` references, so it works without code specific to fertilizers.

## Code list rules

These come on top of the lexicon. They are the same for every list:

- **Only code lists can be edited.** A code list lexicon has a record with a
  `listEntry` property (`defs#listEntry`). A lexicon without one is not a code list: the
  editor shows it as such and doesn't open it.
- **The list entry is shown first.** It is the same in every code list: code, name,
  translations, description, dates and identifiers, in that order. Below it come the
  properties specific to the list, generated from its lexicon.

- **The code is the record key, and `entryId` equals it.** It can't be changed after
  creation; to change a code, create a new one and mark the old one as deleted.
- **Dates are set automatically:** `added` when the record is created, and `modified` on
  every save.
- **Nothing is removed.** Delete sets `listEntry.deleted`. Removing a record entirely is
  only possible for a code that was created by mistake, after confirmation.
- **The original CL number** in `thirdPartyIds` (`schemeId: clNNN`) is kept.
- **Codes from other lists must exist.** References are checked asynchronously
  (`validateAsync`) against the target list, which is cached per session.
- **Concurrent edits are detected.** `com.atproto.space.putRecord` has no "only if
  unchanged" check (`swapRecord`). Before saving, the app reads the record again, and if
  its CID changed since the form was opened, it shows the differences instead of
  overwriting.

## Walkthrough: fertilizer

What the editor shows for the [draft fertilizer lexicon](../fertilizer-lexicon/lexicons/nl/agroconnect/codelist/fertilizer.json):

| Field | Control |
|---|---|
| `listEntry` | Header: code 2501 (read-only), English name, tabs for the Dutch name and description, dates |
| `fertilizerType` | Autocomplete: organic / anorganic / organoMineral, or another value |
| `unitOfMeasurement` | Code picker on the units list: `KGMTNE` – kilogram per tonne |
| `composition` | A list with one row per nutrient: a code picker on the nutrient list (`1` – N-total) and a decimal field (8.5). Rows can be added, removed and reordered. |
| `scaleFactor` | Not shown; calculated from the composition values when saving |
| `density` | Decimal field in g/l |
| `amountUnit` | Code picker on the units list: `LTR` – litre |
| `compositionText` | Text field |

So adding chlorine to calcium chloride 21% (7605) takes three steps:
1. Add a row to `composition`.
2. Pick `28` – Cl in the code picker.
3. Enter 21.

No lexicon or code change is needed, which is the point of the fertilizer proposal.

For the generated forms, `composition` is an array of objects with a code reference and a
decimal. That is the hardest structure in the current lexicons. If the editor handles it,
it also handles all the other lists, which only have `listEntry` plus a few strings,
booleans, integers and code references.

## Who can edit

The permission set `nl.agroconnect.codelist.authManage` already gives read and write
access to the code list collections in a space, so the app needs no other scope. Writing
also requires the PDS to allow it: the space authority can always write, and other
accounts only if they are members with write access.

There is one property of spaces to decide on. **Every writer has their own repo in a
space.** A record lives at (space, account, collection, code). Consumers read the records
of the space authority (`ecrop.agroconnect.nl`). If editors log in with their own
accounts, their changes end up in their own repo, not in the authority's repo. Two ways to
handle that:

1. **Edit as the authority account.** Editors log in as `ecrop.agroconnect.nl`. This is
   simple, but the account is shared and it isn't recorded who changed what.
2. **Changes as proposals.** Editors write in their own repo in the space, which works as
   a change request. A maintainer reviews the change in the app and copies it to the
   authority's repo. This fits code list management well, but it needs a review screen.

The proposal is option 1 for the first version, with the review flow of option 2 as the
next step.

## Relation to the converter

Today the spreadsheets are the source and `convert.py` with `spacepub` overwrite the
space. That conflicts with an editor:

- `spacepub` with `-method import` replaces the account's whole repo in the space;
- `-method writes` overwrites changed records;

so changes made in the editor would be lost at the next conversion. Before the editor is
used, one of these must be chosen:

- **The space becomes the source.** The editor is the way to make changes, and
  `convert.py` is only used to compare with new spreadsheet versions from AgroConnect.
- **The spreadsheets stay the source.** The editor is then only used to view records, or
  for changes that are also made in the spreadsheet. `spacepub` would then warn about
  records whose space version differs from the last published version.

## Project structure

```
editor/
  src/app/
    app.config.ts            providers: zoneless, router, animations, OAuth, lexicons
    auth/                    OAuth client, login page, session signal
    atproto/
      agent.service.ts       Agent on the OAuth session
      lexicon.service.ts     loads schema records and bundled lexicons into Lexicons
      record.service.ts      list, get, put and mark-deleted for space records, with a cache per collection
    spec/
      field-spec.ts          FieldSpec types and lexicon → spec builder
      edit-model.ts          record ↔ edit model (scaled decimals, defaults)
      apply-spec.ts          spec → signal forms rules
      widgets.ts             widget registry (codeType, listEntry, scaledValue, idType)
    fields/                  cl-field (recursive), string, number, boolean, array, union, json,
                             code picker, decimal, localized tabs
    pages/                   collections, record list, record editor, new record
  public/
    client-metadata.json     OAuth client metadata (client id, redirect URIs, scope)
```

## Risks and open questions

1. **Spaces are new.** `@atproto/space` is at 0.1, and the space methods and OAuth
   permissions for spaces are recent in the PDS. Reading with a space credential works;
   writing with an OAuth session is not tested yet.
2. **Which source is authoritative:** the spreadsheet or the space (see "Relation to the
   converter")?
3. **Who edits:** a shared authority account, or proposals with review (see "Who can
   edit")?
4. **Hosting.** OAuth needs a public client id URL for `client-metadata.json`, so the
   app must be hosted on a fixed domain, e.g. `codelist.agroconnect.nl/editor`.
5. **Dynamic signal forms.** The rules are added to field paths by key at runtime
   (`path[key]`). The prototype confirms that this works for nested objects and arrays,
   with the adjustments under "Findings". Unions are not tested: no code list lexicon has
   one.

## Findings from the read-only prototype

Phase 1 is built in [editor/](../../../editor/README.md). Tested with the bundled records
and lexicons of this repository, and the fertilizer lexicon and all 1,609 converted records
of the fertilizer proposal.

- **The forms are generated from the lexicons as designed.** Every record of the 212
  collections in this repository converts to the edit model and back unchanged, and
  validates with `@atproto/lexicon`. That includes the fertilizer composition with its
  decimals and code references.
- **Dynamic signal forms work, with two adjustments** (risk 5):
  - Signal forms types don't accept an `any` model, because their conditional types
    resolve both ways for `any`. The generated code uses `unknown` paths and fields and
    steps to a child by key in one helper (`spec/dynamic.ts`). For the native inputs, the
    template gets a typed view of the field (string, number or boolean).
  - `form()` creates an effect, so it can't be called in a `computed` directly. It is
    created with `untracked()` and an explicit injector.
- **Material and signal forms:** `matInput` and `mat-checkbox` bind with `[formField]`
  directly. `mat-select` doesn't support it yet, so enum fields need a small wrapper
  component in phase 2. The date picker is not tried yet; dates are shown as text.
- **Reading needs no login; editing does.** The public-read member space
  `at:space/did:plc:q3enoeuha5b2zx4p4atxtb7x/nl.agroconnect.codelist.space/min` gives a
  space credential to anyone:
  - `com.atproto.space.authorizeSpaceSync` at the space host, with a P-256 key of the app
    and no delegation token, returns the credential;
  - reads send it as `Authorization: Atproto-Space-Credential <jwt>`, with the audience
    (the repo DID) and an HTTP message signature made with `@atproto/space`;
  - `listRecords` needs no MAC; `getRecord` does;
  - the space host allows these headers cross-origin, so this works from the browser.

  The prototype reads all 28 collections this way, including `cropVariety` (11,048
  records) in under 20 seconds. A login doesn't help with reading: with an OAuth session
  the PDS lets an account read only its own repo in a space. Without a session or
  credential the PDS answers `AuthMissing`; `getSpace` doesn't accept a credential.
  Login and writing are not tested yet.
- **`Lexicons.add()` changes the document**: it rewrites the refs to `lex:` URIs. The refs
  to other lexicons must be read before adding.
- **Bundle size:** 2.6 MB, 390 kB compressed. Most of it comes from the official packages:
  `@atproto/api` 740 kB (it includes all Bluesky lexicons) and `zod` 540 kB (used by
  `@atproto/lexicon` and the OAuth types). That is acceptable for an internal tool. If
  not, the space calls can be made with `@atproto/xrpc` and only the space lexicons.
- **Large lists:** `cropVariety` (11,048 records) loads from the space in 12 calls, in
  under 20 seconds, and is searched in the browser without problems.
- **The fertilizer records in the space** contain only the list entry, as the current
  converter writes them. The composition test case uses the bundled records of the
  fertilizer proposal for now.

## Suggested phases

1. **Read-only:** login, lexicon loading, collection and record list, generated form in
   read-only mode. This confirms the space access and the form generation.
2. **Editing:** save with validation, the code list rules, the code picker and decimals,
   with the fertilizer lexicon as the test case.
3. **New and deleted codes,** and the conflict check.
4. **Review flow** for changes by other accounts (option 2), if chosen.
