# Merge translation tables

[`babelon merge`](../reference/cli.md#babelon-merge) combines several Babelon tables into one.
Use it to put machine translations and reviewed translations together, to combine the work of
several translators, or to build one file with all languages of an ontology.

The examples use these two tables:

=== "hp-de.babelon.tsv"

    ```tsv
    source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
    en	Fever	HP:0001945	rdfs:label	de	Fieber	CANDIDATE
    en	Stroke	HP:0001297	rdfs:label	de	Schlaganfall	OFFICIAL
    ```

=== "hp-de-update.babelon.tsv"

    ```tsv
    source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
    en	Fever	HP:0001945	rdfs:label	de	Hohes Fieber	UNDER_REVIEW
    en	Cardiac arrest	HP:0001695	rdfs:label	de	Herzstillstand	CANDIDATE
    ```

## Keep all rows

By default `merge` concatenates the tables and removes rows that are exact duplicates. Two
different translations of the same value are both kept:

```console
$ babelon merge hp-de.babelon.tsv hp-de-update.babelon.tsv
source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
en	Stroke	HP:0001297	rdfs:label	de	Schlaganfall	OFFICIAL
en	Cardiac arrest	HP:0001695	rdfs:label	de	Herzstillstand	CANDIDATE
en	Fever	HP:0001945	rdfs:label	de	Fieber	CANDIDATE
en	Fever	HP:0001945	rdfs:label	de	Hohes Fieber	UNDER_REVIEW
```

## Let newer translations win

With `--update-translations true`, a row in a later file replaces the rows in earlier files
that have the same `source_language`, `translation_language`, `subject_id` and
`predicate_id`. List the files from oldest to newest:

```console
$ babelon merge hp-de.babelon.tsv hp-de-update.babelon.tsv --update-translations true
source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
en	Stroke	HP:0001297	rdfs:label	de	Schlaganfall	OFFICIAL
en	Cardiac arrest	HP:0001695	rdfs:label	de	Herzstillstand	CANDIDATE
en	Fever	HP:0001945	rdfs:label	de	Hohes Fieber	UNDER_REVIEW
```

!!! tip

    The replacement does not look at `translation_status`: a later `CANDIDATE` replaces an
    earlier `OFFICIAL` translation. When you merge machine translations into a profile, only
    pass the rows that were untranslated, as the `--output-not-translated` file of
    [`prepare-translation`](prepare-translation.md) does.

## Other options

- `-o FILE` writes the result to a file instead of standard output.
- `--sort-tables` (default `true`) sorts the result by `subject_id`, `predicate_id` and
  `source_value`.
- `--drop-unknown-columns true` removes columns that are not part of the Babelon schema.

Tables may have different columns; cells for columns a table does not have stay empty.
