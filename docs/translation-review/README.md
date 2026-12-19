# Generated translations, for review

The lists in `docs/min clset.txt` are maintained in the records, with an English main
`name` and `description` and Dutch, German and French entries in `localized`. Where the
AgroConnect spreadsheet had no English, German or French, the text was generated from the
Dutch (and from the existing English, where there was one). Every generated value is in
`<list>.tsv`, one row per value:

| Column | Content |
|---|---|
| `key` | The record key, e.g. `records/fieldUse/206.json` has key `206` |
| `field` | `name` or `description` |
| `lang` | `en` (the main name or description), `de` or `fr` |
| `source (nl)` | The Dutch text it was generated from |
| `generated` | The generated text, as it is now in the record |

To correct a value, edit the record, not this file.

What was not changed:

- Existing English names were kept, also where they look wrong (e.g. `Tillage` for *Teelt*
  in culturalPractice, `material (Raw)` for *Ensilage* in cropProductionPurpose). Such
  cases are for AgroConnect to decide.
- Names that are the same in every language got no German or French entry: varieties
  (cropVariety, cropTypeVariety), fertilizer product names, nematode taxon codes
  (soilBiologicalParameter), laboratory and system codes (feedAnalysisParameter,
  soilChemicalParameter), and chemical symbols and formulas (nutrient).
- Abbreviations whose meaning is not certain were left as they are (e.g. `vv`, `vrd`,
  `drg` and `hvh` in soilChemicalParameter).
