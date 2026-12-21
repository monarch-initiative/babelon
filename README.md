[![DOI](https://zenodo.org/badge/369423393.svg)](https://zenodo.org/badge/latestdoi/369423393)
[![PyPI](https://img.shields.io/pypi/v/babelon)](https://pypi.org/project/babelon/)
[![Documentation](https://img.shields.io/badge/docs-website-blue)](https://monarch-initiative.github.io/babelon/)

# Babelon - A simple standard for managing ontology translations and language profiles

**Documentation: <https://monarch-initiative.github.io/babelon/>**

Editors:
- @matentzn
- @LLTommy
- @mellybelly
- @drseb
- Anyone that wants to be on here.

Babelon is a simple standard for managing ontology translations and language profiles. Profiles are managed as simple TSV files, for example:

| source                                | source_version                                               | source_language | translation_language | subject_id | predicate_id             | source_value       | translation_value   | translator                            | translation_date | translation_confidence | translation_precision | translation_type | translation_status |
|---------------------------------------|--------------------------------------------------------------|-----------------|----------------------|------------|--------------------------|--------------------|---------------------|---------------------------------------|------------------|------------------------|-----------------------|------------------|--------------------|
| http://purl.obolibrary.org/obo/hp.owl | http://purl.obolibrary.org/obo/hp/releases/2021-04-13/hp.owl | en              | de                   | HP:0001945 | rdfs:label               | Fever              | Fieber              | https://orcid.org/0000-0002-1373-XXXX |       2021-05-21 |                   0.95 | EXACT                 | TRANSLATION      | OFFICIAL           |
| http://purl.obolibrary.org/obo/hp.owl | http://purl.obolibrary.org/obo/hp/releases/2021-04-13/hp.owl | en              | de                   | HP:0002615 | oboInOwl:hasExactSynonym | Low blood pressure | Niedriger Blutdruck | https://orcid.org/0000-0002-1373-XXXX |       2021-05-21 |                    0.9 | EXACT                 | TRANSLATION      | OFFICIAL           |

The goal of Babelon is to capture the minimum data required to enable the following use cases:

- Translate a profile into RDF to enable seamless integration of alternative language alongside the primary ones.
- Support all properties for translation, including labels, synonyms and definitions.
- Capture important metadata such as confidence and precision of translation.
- Enable cross-language editing. For example:
  - Notify language profile maintainers of new terms or changed labels
  - Notify the core ontology teams of changes to translations, with a potential to suggest updating ones own annotations or adding new synonyms.

As a first use case for the format, we capture the French language translations of the Human Phenotype Ontology by the Orphanet team and use them to provide versioned language profiles of HPO.

## The babelon toolkit

```
pip install babelon
babelon --help
```

The toolkit prepares translation tables from an ontology, fills them with machine translations (Claude, OpenAI models or DeepL), merges them, and converts them to OWL and JSON. See [Getting started](https://monarch-initiative.github.io/babelon/getting-started/) and the [command line reference](https://monarch-initiative.github.io/babelon/reference/cli/).

## Development

```
pip install poetry
poetry install
poetry run tox -e lint
poetry run tox -e py
```

To work on the documentation website, see [Contributing](https://monarch-initiative.github.io/babelon/about/contributing/).

# Acknowledgements

This [cookiecutter](https://cookiecutter.readthedocs.io/en/stable/README.html) project was developed from the [monarch-project-template](https://github.com/monarch-initiative/monarch-project-template) template and will be kept up-to-date using [cruft](https://cruft.github.io/cruft/).
