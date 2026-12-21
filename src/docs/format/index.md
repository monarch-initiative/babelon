# The Babelon format

A Babelon file is a table of **translation records**. Each record says: the value of this
annotation property on this term, in this source language, translates to this value in this
target language, plus metadata about how the translation came about.

The format is defined as a [LinkML](https://linkml.io/) schema,
[`babelon.yaml`](https://github.com/monarch-initiative/babelon/blob/main/src/babelon/schema/babelon.yaml).
The [schema reference](../schema/index.md) is generated from that file and is the
authoritative list of elements. This page explains how they fit together.

## Records and profiles

The schema has two classes:

- [`Translation`](../schema/Translation.md): one translated value. In OWL, a translation
  is an annotated axiom (`owl:Axiom`), see [Serialisations](serialisations.md).
- [`Profile`](../schema/Profile.md): a collection of translations that together make up a
  language profile, with optional `profile_id`, `profile_version`, `translation_provider` and
  `comment`.

In the TSV serialisation, a file is a profile and each row is a translation.

## Example

```tsv title="hp-de.babelon.tsv"
source	source_version	source_language	translation_language	subject_id	predicate_id	source_value	translation_value	translator	translator_expertise	translation_date	translation_confidence	translation_precision	translation_type	translation_status
http://purl.obolibrary.org/obo/hp.owl	http://purl.obolibrary.org/obo/hp/releases/2021-04-13/hp.owl	en	de	HP:0001945	rdfs:label	Fever	Fieber	https://orcid.org/0000-0000-0000-0000	DOMAIN_EXPERT	2021-05-21	0.95	EXACT	TRANSLATION	OFFICIAL
http://purl.obolibrary.org/obo/hp.owl	http://purl.obolibrary.org/obo/hp/releases/2021-04-13/hp.owl	en	de	HP:0002615	oboInOwl:hasExactSynonym	Low blood pressure	Niedriger Blutdruck	https://orcid.org/0000-0000-0000-0000	DOMAIN_EXPERT	2021-05-21	0.9	EXACT	TRANSLATION	OFFICIAL
```

Columns can appear in any order. Only the four required columns must be present; the toolkit
writes the others when it has a value for them.

## Columns

### What is translated

| Column | Required | Description |
|--------|----------|-------------|
| [`subject_id`](../schema/subject_id.md) | yes | The term whose annotation is translated, as a CURIE, for example `HP:0001945`. |
| [`predicate_id`](../schema/predicate_id.md) | yes | The annotation property of the translated value, for example `rdfs:label`, `IAO:0000115` (definition) or `oboInOwl:hasExactSynonym`. |
| [`source_value`](../schema/source_value.md) | yes | The value in the source language, for example `Fever`. |
| [`source_language`](../schema/source_language.md) | yes | The language of the source value, for example `en`. |
| [`translation_language`](../schema/translation_language.md) | | The language of the translation, for example `de`. |
| [`translation_value`](../schema/translation_value.md) | | The translation, for example `Fieber`. Empty while the value is not yet translated. |
| [`source`](../schema/source.md) | | The ontology that was translated, for example `http://purl.obolibrary.org/obo/hp.owl`. |
| [`source_version`](../schema/source_version.md) | | The version of the source that was translated. |

### How it was translated

| Column | Description |
|--------|-------------|
| [`translator`](../schema/translator.md) | Who or what made the translation: an ORCID, or an identifier for a tool or model. |
| [`translator_expertise`](../schema/translator_expertise.md) | The expertise of the translator, see below. |
| [`translation_date`](../schema/translation_date.md) | When the translation was made, for example `2026-12-20`. |
| [`translation_type`](../schema/translation_type.md) | Whether the record is a translation, an augmentation or a correction, see below. |
| [`translation_precision`](../schema/translation_precision.md) | How closely the translation matches the meaning of the source, see below. |
| [`translation_confidence`](../schema/translation_confidence.md) | A number between 0 and 1: how sure the translator is of the translation at the given precision. |
| [`translation_status`](../schema/translation_status.md) | How official the translation is, see below. |
| [`comment`](../schema/comment.md) | Free text. Machine translation records the model name here. |

## Controlled values

### `translation_status`

| Value | Meaning |
|-------|---------|
| `NOT_TRANSLATED` | The value still needs a translation. |
| `CANDIDATE` | Suggested by a person or algorithm outside the team that manages the profile. Machine translations start here. |
| `UNDER_REVIEW` | Suggested by a member of the team that manages the profile, but not yet ratified. |
| `OFFICIAL` | Accepted by the team that manages the profile. |

`prepare-translation` moves a translation back to `CANDIDATE` when its source value changes in
the ontology, so that it is reviewed again.

### `translator_expertise`

| Value | Meaning |
|-------|---------|
| `DOMAIN_EXPERT` | An expert in the domain of the ontology, for example an anatomist translating Uberon. |
| `DOMAIN_STUDENT` | A student of the domain of the ontology. |
| `PROFESSIONAL_TRANSLATOR` | A professional translator. |
| `TECHNICAL_SPECIALIST` | A software engineer, bioinformatician, data scientist or similar. |
| `LAYPERSON` | An interested lay person with no specific domain knowledge. |
| `ALGORITHM` | A machine, not a person. |

### `translation_type`

| Value | Meaning |
|-------|---------|
| `TRANSLATION` | A translation of the source value. This is the default reading of a record. |
| `AUGMENTATION` | An extra term in the target language with no corresponding source value, for example a synonym that only exists in that language. |
| `CORRECTION` | A translation that also suggests a change to the source value. |

### `translation_precision`

| Value | Meaning |
|-------|---------|
| `EXACT` | The translation means exactly the same as the source. This is the default reading of a record. |
| `BROADER` | The translation is somewhat broader in meaning than the source. |
| `NARROWER` | The translation is somewhat narrower in meaning than the source. |
| `CLOSE` | The translation is close in meaning, but not exact. |

## Conventions

- **One value per row.** A term with three synonyms has three synonym rows, each with its own
  status and metadata.
- **CURIEs for identifiers.** `subject_id` and `predicate_id` are CURIEs. When converting to
  RDF, the toolkit expands them with the
  [SSSOM default prefix map](https://github.com/mapping-commons/sssom-py), which covers the OBO
  ontologies and common vocabularies such as `rdfs`, `oboInOwl` and `IAO`.
- **Language codes.** Use the same language tags as in RDF, for example `en`, `de`, `fr` or
  `pt-BR`.
- **File names.** Name Babelon files `*.babelon.tsv`. `babelon parse` turns `x.babelon.tsv`
  into `x.synonyms.tsv` for the synonym file it writes next to the output.
- **Unknown columns.** You may add your own columns while you work. `convert` drops columns
  that are not part of the schema by default; `prepare-translation` and `merge` drop them when
  you pass `--drop-unknown-columns true`.
