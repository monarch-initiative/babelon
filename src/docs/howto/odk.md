# Use Babelon in an ODK repository

The [Ontology Development Kit](https://github.com/INCATools/ontology-development-kit) (ODK)
has Babelon built in. When it is switched on, the ODK runs `prepare-translation`, optionally
`translate`, then `convert` and ROBOT for every language profile, and can release an
`international` version of the ontology that contains all translations.

This page describes ODK 1.7, checked against its Makefile template. The ODK documentation is
the reference for your version.

## Configure the translations

In `src/ontology/<ont>-odk.yaml`:

```yaml
use_translations: true

release_artefacts:
  - base
  - full
  - international            # <ont>-international.owl: the full release plus all translations

babelon_translation_group:
  predicates:                # the fields to translate (default: IAO:0000115, rdfs:label)
    - rdfs:label
    - IAO:0000115
  release_merged_translations: true   # also release all profiles as one TSV and one JSON file
  products:
    - id: myont-de           # kept in the repository as src/translations/myont-de.babelon.tsv
      language: de
    - id: myont-fr           # downloaded from a URL on every build
      language: fr
      maintenance: mirror
      mirror_babelon_from: https://example.org/translations/myont-fr.babelon.tsv
```

Then let the ODK regenerate the Makefile:

```bash
sh run.sh odk update
```

## What the ODK does with it

For a product with id `myont-de`, the generated Makefile:

1. checks that `src/translations/myont-de.babelon.tsv` exists or, for `maintenance: mirror`,
   downloads it from `mirror_babelon_from`;
2. runs `babelon prepare-translation` against the ontology and writes
   `myont-de-preprocessed.babelon.tsv`, `myont-de-changed.babelon.tsv` and
   `myont-de-not-translated.babelon.tsv`
   (see [Prepare a translation table](prepare-translation.md));
3. with `auto_translate: true`, runs `babelon translate` on the untranslated rows and merges
   the results into the preprocessed table (see [Translate with an LLM or DeepL](translate.md));
4. runs `babelon convert --output-format owl` and annotates the result with ROBOT, giving
   `src/translations/myont-de.babelon.owl`.

The `international` release merges the full release with every `*.babelon.owl` file, and the `*.synonyms.owl` files if you have them
(see [Add translations to an ontology](add-to-ontology.md)). With
`release_merged_translations: true`, the release also contains `<ont>-all.babelon.tsv` and
`<ont>-all.babelon.json`, made with `babelon merge` and `babelon convert`.

## Product options

| Option | Default | Meaning |
|--------|---------|---------|
| `language` | `en` | The target language of the profile. |
| `maintenance` | `manual` | `manual`: the profile is a file in the repository. `mirror`: it is downloaded from `mirror_babelon_from`. |
| `mirror_babelon_from` | | The URL of the profile, for `maintenance: mirror`. |
| `include_robot_template_synonyms` | `false` | Also build `<id>.synonyms.owl` from a ROBOT template of synonyms, `<id>.synonyms.tsv`, as written by [`babelon parse`](xliff.md). |
| `mirror_synonyms_from` | | The URL of the synonym template, for `maintenance: mirror`. |
| `include_not_translated` | `false` | Passed to `prepare-translation --include-not-translated`. |
| `update_translation_status` | `true` | Passed to `prepare-translation --update-translation-status`. |
| `drop_unknown_columns` | `true` | Passed to `prepare-translation --drop-unknown-columns`. |
| `auto_translate` | `false` | Machine-translate missing values. The ODK calls `babelon translate` with its default model, so it needs `OPENAI_API_KEY`. |

Group options: `predicates`, `release_merged_translations`, `oak_adapter` (default
`pronto:$(ONT).obo`) and `translate_ontology` (default `$(ONT).obo`).
