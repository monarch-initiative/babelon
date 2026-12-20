# Prepare a translation table

[`babelon prepare-translation`](../reference/cli.md#babelon-prepare-translation) compares a
Babelon table with the current version of an ontology. It is the command you run before every
round of translation work:

- it adds rows for values in the ontology that have no translation yet;
- it updates `source_value` where the ontology text has changed, and flags those translations
  for review;
- it keeps everything else as it is.

The ontology is read with [OAK](https://incatools.github.io/ontology-access-kit/), so any OAK
adapter works: `pronto:my.obo` or `simpleobo:my.obo` for OBO files, `sqlite:obo:hp` for a
prebuilt SemSQL database, and so on.

## Start a new profile

Without an input table, every value of the chosen fields becomes a `NOT_TRANSLATED` row:

```bash
babelon prepare-translation \
  --oak-adapter pronto:hp-testsubset.obo \
  --language-code de \
  --field rdfs:label --field IAO:0000115 \
  --include-not-translated true \
  -o hp-de.babelon.tsv
```

`--field` is repeatable and takes a CURIE. `rdfs:label` (labels) and `IAO:0000115`
(definitions) work with every adapter, because the toolkit reads them through OAK's label and
definition lookups. Other fields are looked up in the term metadata the adapter returns, so
whether they work depends on the adapter.

!!! warning "Synonyms"

    The `pronto` and `simpleobo` adapters return no synonyms through this lookup. An adapter
    for an OWL file (`--oak-adapter my.owl`) does, under the CURIE `oio:hasExactSynonym`, but
    `babelon convert` does not know the `oio` prefix. Rename the prefix to `oboInOwl:` in the
    `predicate_id` column before you convert such a table to OWL.

Without `--term-list`, every entity the adapter lists is included. With an adapter for an OWL
file that also means annotation properties and synonym types, not just classes. To translate
only some terms, list their identifiers one per line in a file and pass it with
`--term-list`:

```console
$ cat terms.txt
HP:0001945
HP:0001297
$ babelon prepare-translation --oak-adapter pronto:hp-testsubset.obo --language-code fr \
    --field rdfs:label --term-list terms.txt --include-not-translated true -o hp-fr.babelon.tsv
$ cat hp-fr.babelon.tsv
source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
en	Stroke	HP:0001297	rdfs:label	fr		NOT_TRANSLATED
en	Fever	HP:0001945	rdfs:label	fr		NOT_TRANSLATED
```

New rows always get `source_language` `en`.

## Update an existing profile

Say a German profile has three official translations, and since it was made the ontology
renamed "Heart stopped" to "Cardiac arrest" and added "Stroke" and
"Abnormal right ventricle morphology":

```tsv title="hp-de.babelon.tsv"
source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
en	Fever	HP:0001945	rdfs:label	de	Fieber	OFFICIAL
en	Heart stopped	HP:0001695	rdfs:label	de	Herzstillstand	OFFICIAL
en	All	HP:0000001	rdfs:label	de	Alle	OFFICIAL
```

Run `prepare-translation` with the table as input, and ask for the two report files:

```console
$ babelon prepare-translation hp-de.babelon.tsv \
    --oak-adapter pronto:hp-testsubset.obo \
    --language-code de \
    --field rdfs:label \
    --output-source-changed hp-de-changed.babelon.tsv \
    --output-not-translated hp-de-not-translated.babelon.tsv \
    -o hp-de-preprocessed.babelon.tsv
rdfs:label value for HP:0001695 is Heart stopped in the translation table, but Cardiac arrest in the ontology.
```

This writes three files:

=== "hp-de-preprocessed.babelon.tsv"

    The updated profile. The changed label now has the ontology's text as `source_value`, and
    its translation went back to `CANDIDATE` so a reviewer looks at it again.

    ```tsv
    source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
    en	All	HP:0000001	rdfs:label	de	Alle	OFFICIAL
    en	Cardiac arrest	HP:0001695	rdfs:label	de	Herzstillstand	CANDIDATE
    en	Fever	HP:0001945	rdfs:label	de	Fieber	OFFICIAL
    ```

=== "hp-de-changed.babelon.tsv"

    The rows whose source value changed, as they were before the update.

    ```tsv
    source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
    en	Heart stopped	HP:0001695	rdfs:label	de	Herzstillstand	OFFICIAL
    ```

=== "hp-de-not-translated.babelon.tsv"

    The work list: values that still need a translation. Give this file to a translator or to
    [`babelon translate`](translate.md).

    ```tsv
    source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
    en	Stroke	HP:0001297	rdfs:label	de		NOT_TRANSLATED
    en	Abnormal right ventricle morphology	HP:0001707	rdfs:label	de		NOT_TRANSLATED
    ```

## Options that change the behaviour

| Option | Default | Effect |
|--------|---------|--------|
| `--include-not-translated` | `false` | If `true`, `NOT_TRANSLATED` rows, including the new ones, stay in the main output. If `false`, they only go to `--output-not-translated`. |
| `--update-translation-status` | `true` | If `true`, a translation whose source value changed is set to `CANDIDATE`. |
| `--drop-unknown-columns` | `false` | If `true`, columns that are not part of the Babelon schema are removed from all outputs. |
| `--sort-tables` | `true` | Sort all outputs by `subject_id`, `predicate_id` and `source_value`. |

Source values are compared after removing punctuation, case and extra whitespace, so a change
from "Fever." to "fever" does not demote a translation. The ontology's text is still copied
into `source_value`.

## Check progress

[`babelon statistics`](../reference/cli.md#babelon-statistics) counts the rows of a table by
language pair, by `predicate_id` and by `translation_status`:

```console
$ babelon statistics hp-de-preprocessed.babelon.tsv
--------------------------------------------------------------------------------
Number of translations by: Source Language; Target Language; Translation Status
--------------------------------------------------------------------------------
╒═══════════════════╤════════════════════════╤══════════════════════╤═════════╕
│ source_language   │ translation_language   │ translation_status   │   count │
╞═══════════════════╪════════════════════════╪══════════════════════╪═════════╡
│ en                │ de                     │ CANDIDATE            │       1 │
├───────────────────┼────────────────────────┼──────────────────────┼─────────┤
│ en                │ de                     │ OFFICIAL             │       2 │
╘═══════════════════╧════════════════════════╧══════════════════════╧═════════╛
```

The output starts with two more tables, by language pair and by `predicate_id`, omitted here.
