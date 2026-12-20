---
hide:
  - navigation
---

# Babelon

**Babelon is a simple, table-based standard for ontology translations and language profiles,
and a Python toolkit for working with them.**

An ontology is usually written in one language, most often English. Babelon describes how to
record its labels, synonyms and definitions in other languages: one row per translated value,
with the source text, the translation, who translated it, how and with what confidence. A
collection of such rows for one ontology and one or more languages is a **language profile**.

| subject_id | predicate_id | source_value | translation_language | translation_value | translation_status | translator_expertise |
|------------|--------------|--------------|----------------------|-------------------|--------------------|----------------------|
| HP:0001945 | rdfs:label   | Fever        | de                   | Fieber            | OFFICIAL           | DOMAIN_EXPERT        |
| HP:0001297 | rdfs:label   | Stroke       | de                   | Schlaganfall      | CANDIDATE          | ALGORITHM            |

Because a Babelon profile is a plain TSV file, translators can work on it in a spreadsheet, and
the `babelon` toolkit turns it into OWL so the translations can be released with the ontology.

## Who is it for?

- **Ontology maintainers** who want to ship their ontology in more than one language, and keep
  the translations in step with the ontology as labels and definitions change.
- **Translation teams** who curate a language profile for an ontology they do not maintain, for
  example a national translation of the Human Phenotype Ontology.
- **Tool builders** who need a predictable format to read and write translations, including
  machine translations from LLMs or DeepL that are later reviewed by people.

## What can you do with it?

<div class="grid cards" markdown>

-   :material-rocket-launch: **Getting started**

    ---

    Install the toolkit and go from an ontology to a translated OWL file in five commands.

    [:octicons-arrow-right-24: Getting started](getting-started.md)

-   :material-table: **The Babelon format**

    ---

    What a Babelon table is, which columns it has, and what the values mean.

    [:octicons-arrow-right-24: The format](format/index.md)

-   :material-robot: **Machine translation**

    ---

    Fill a profile with candidate translations from Claude, OpenAI models or DeepL.

    [:octicons-arrow-right-24: Translate](howto/translate.md)

-   :material-source-merge: **Release translations**

    ---

    Merge a profile into your ontology, or wire it into an ODK repository.

    [:octicons-arrow-right-24: Add to an ontology](howto/add-to-ontology.md)

-   :material-console: **Command line reference**

    ---

    Every `babelon` command and option, generated from the code.

    [:octicons-arrow-right-24: CLI reference](reference/cli.md)

-   :material-language-python: **Python API**

    ---

    Use the toolkit from Python: prepare, translate and convert profiles.

    [:octicons-arrow-right-24: Python API](reference/python-api.md)

</div>

## Goals of the standard

Babelon captures the minimum data needed to:

- serialise a language profile as RDF/OWL, so that translations can sit next to the primary
  language of an ontology;
- translate any annotation property, including labels, synonyms and definitions;
- record metadata about each translation, such as its status, precision, confidence and the
  expertise of the translator;
- support editing across languages: tell profile maintainers about new terms and changed
  labels, and tell ontology maintainers about corrections suggested by translators.

Babelon was first developed for the translations of the
[Human Phenotype Ontology](https://hpo.jax.org/), and the
[Ontology Development Kit](https://github.com/INCATools/ontology-development-kit) uses the
toolkit to release translations together with an ontology.
