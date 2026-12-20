# Getting started

This page takes you from an ontology to a translated OWL file. It uses a five-term extract of
the Human Phenotype Ontology, `hp-testsubset.obo`, which you can download from the repository:

```bash
curl -LO https://raw.githubusercontent.com/monarch-initiative/babelon/main/tests/data/hp-testsubset.obo
```

## Install

Babelon needs Python 3.11 or newer.

=== "pip"

    ```bash
    pip install babelon
    ```

=== "From GitHub (latest)"

    ```bash
    pip install "git+https://github.com/monarch-initiative/babelon.git"
    ```

=== "For development"

    ```bash
    git clone https://github.com/monarch-initiative/babelon.git
    cd babelon
    poetry install
    poetry run babelon --help
    ```

!!! note "PyPI release and main branch"

    The latest PyPI release (0.3.6) does not have the Claude translation backend, batched
    translation, or the fix for DeepL 2.x. Install from GitHub if you need those.

Check that the command is available:

```console
$ babelon --help
Usage: babelon [OPTIONS] COMMAND [ARGS]...

  Babelon: manage ontology translations and language profiles.

Options:
  -v, --verbose  Increase logging output.
  -q, --quiet    Only log errors.
  --help         Show this message and exit.

Commands:
  convert                       Convert a Babelon file into a different...
  example                       Generate an example babelon file for the...
  merge                         Merge multiple babelon TSV files into one.
  parse                         Parse a file in one of the supported...
  prepare-ontology-for-crowdin  Create an XLIFF file from an ontology for...
  prepare-translation           Prepare a babelon TSV file based on an...
  statistics                    Print basic statistics about a babelon...
  translate                     Translate a babelon TSV file.
```

## A first translation with the CLI

### 1. Create a translation table from the ontology

`prepare-translation` reads the ontology with [OAK](https://incatools.github.io/ontology-access-kit/)
and writes one row for every value that still needs a translation. Here we ask for German
(`de`) labels and definitions (`IAO:0000115`):

```bash
babelon prepare-translation \
  --oak-adapter pronto:hp-testsubset.obo \
  --language-code de \
  --field rdfs:label --field IAO:0000115 \
  --include-not-translated true \
  -o hp-de.babelon.tsv
```

The result is a Babelon table with one row per term and field, all marked `NOT_TRANSLATED`:

```tsv title="hp-de.babelon.tsv"
source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status
en	All	HP:0000001	rdfs:label	de		NOT_TRANSLATED
en	Sudden impairment of blood flow to a part of the brain due to occlusion or rupture of an artery to the brain.	HP:0001297	IAO:0000115	de		NOT_TRANSLATED
en	Stroke	HP:0001297	rdfs:label	de		NOT_TRANSLATED
en	An abrupt loss of heart function.	HP:0001695	IAO:0000115	de		NOT_TRANSLATED
en	Cardiac arrest	HP:0001695	rdfs:label	de		NOT_TRANSLATED
en	An abnormality of the right ventricle of the heart.	HP:0001707	IAO:0000115	de		NOT_TRANSLATED
en	Abnormal right ventricle morphology	HP:0001707	rdfs:label	de		NOT_TRANSLATED
en	Body temperature elevated above the normal range.	HP:0001945	IAO:0000115	de		NOT_TRANSLATED
en	Fever	HP:0001945	rdfs:label	de		NOT_TRANSLATED
```

The [prepare-translation guide](howto/prepare-translation.md) explains how to keep a table up to
date when the ontology changes.

### 2. Fill in the translations

Open the file in a spreadsheet editor and fill the `translation_value` column, or let a machine
translation backend do a first pass:

```bash
export ANTHROPIC_API_KEY="..."
babelon translate hp-de.babelon.tsv --model claude --language-code de -o hp-de.babelon.tsv
```

`translate` fills `translation_value` and records how the value was made: `translation_status`
becomes `CANDIDATE`, `translator_expertise` becomes `ALGORITHM`, and `translator`,
`translation_date` and `comment` (the model name) are filled in. See
[Translate with an LLM or DeepL](howto/translate.md) for the available backends.

For the rest of this page we use two hand-curated rows:

```tsv title="hp-de-curated.babelon.tsv"
source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status	translator	translator_expertise	translation_date
en	Fever	HP:0001945	rdfs:label	de	Fieber	CANDIDATE	wikidata:Q116709136	ALGORITHM	2026-12-20
en	Stroke	HP:0001297	rdfs:label	de	Schlaganfall	OFFICIAL	https://orcid.org/0000-0000-0000-0000	DOMAIN_EXPERT	2026-12-20
```

### 3. Check progress

```console
$ babelon statistics hp-de-curated.babelon.tsv
--------------------------------------------------------------------------------
Number of translations by: Source Language; Target Language
--------------------------------------------------------------------------------
╒═══════════════════╤════════════════════════╤═════════╕
│ source_language   │ translation_language   │   count │
╞═══════════════════╪════════════════════════╪═════════╡
│ en                │ de                     │       2 │
╘═══════════════════╧════════════════════════╧═════════╛
...
--------------------------------------------------------------------------------
Number of translations by: Source Language; Target Language; Translation Status
--------------------------------------------------------------------------------
╒═══════════════════╤════════════════════════╤══════════════════════╤═════════╕
│ source_language   │ translation_language   │ translation_status   │   count │
╞═══════════════════╪════════════════════════╪══════════════════════╪═════════╡
│ en                │ de                     │ CANDIDATE            │       1 │
├───────────────────┼────────────────────────┼──────────────────────┼─────────┤
│ en                │ de                     │ OFFICIAL             │       1 │
╘═══════════════════╧════════════════════════╧══════════════════════╧═════════╛
```

### 4. Convert the table to OWL

```bash
babelon convert hp-de-curated.babelon.tsv --output-format owl -o hp-de.babelon.owl
```

Each row becomes a language-tagged annotation on the term, plus an annotated axiom that keeps
the row's metadata:

```turtle title="hp-de.babelon.owl (excerpt)"
HP:0001945 rdfs:label "Fieber"@de .

[] a owl:Axiom ;
    owl:annotatedProperty rdfs:label ;
    owl:annotatedSource HP:0001945 ;
    owl:annotatedTarget "Fieber"@de ;
    babelon:source_language "en" ;
    babelon:source_value "Fever" ;
    babelon:translation_date "2026-12-20" ;
    babelon:translation_language "de" ;
    babelon:translation_status "CANDIDATE" ;
    babelon:translator "wikidata:Q116709136" ;
    babelon:translator_expertise "ALGORITHM" .
```

### 5. Merge the translations into the ontology

Any OWL tool can now merge the translations into the ontology. With
[ROBOT](https://robot.obolibrary.org/):

```bash
robot merge --input hp-testsubset.obo --input hp-de.babelon.owl --output hp-with-de.owl
```

`hp-with-de.owl` now has `rdfs:label "Fieber"@de` next to `rdfs:label "Fever"` for HP:0001945.
[Add translations to an ontology](howto/add-to-ontology.md) covers this step in more detail.

## The same steps in Python

Every CLI command is a thin layer over functions you can call directly. This script prepares a
French table for two terms, fills it in, and writes it as TSV and OWL:

```python
from oaklib import get_adapter

from babelon.babelon_io import convert_file
from babelon.translate import prepare_translation_for_ontology

ontology = get_adapter("pronto:hp-testsubset.obo")

# Returns the updated profile, the rows whose source value changed in the
# ontology, and the rows that still need a translation.
profile, source_changed, not_translated = prepare_translation_for_ontology(
    ontology=ontology,
    language_code="fr",
    df_babelon=None,
    terms=["HP:0001945", "HP:0001297"],
    fields=["rdfs:label"],
    include_not_translated=True,
)
print(profile[["subject_id", "predicate_id", "source_value", "translation_status"]])

profile.loc[profile.subject_id == "HP:0001945", "translation_value"] = "Fièvre"
profile.loc[profile.subject_id == "HP:0001297", "translation_value"] = "Accident vasculaire cérébral"
profile["translation_status"] = "CANDIDATE"
profile.to_csv("hp-fr.babelon.tsv", sep="\t", index=False)

with open("hp-fr.babelon.owl", "w") as output:
    convert_file("hp-fr.babelon.tsv", output=output, output_format="owl")
```

```console
   subject_id predicate_id source_value translation_status
0  HP:0001945   rdfs:label        Fever     NOT_TRANSLATED
1  HP:0001297   rdfs:label       Stroke     NOT_TRANSLATED
```

`hp-fr.babelon.owl` then contains `HP:0001945 rdfs:label "Fièvre"@fr` and
`HP:0001297 rdfs:label "Accident vasculaire cérébral"@fr`.

To machine-translate a table from Python, pass it to
[`translate_profile`](reference/python-api.md#babelon.translate.translate_profile):

```python
import pandas as pd

from babelon.translate import translate_profile

df = pd.read_csv("hp-de.babelon.tsv", sep="\t")
translated = translate_profile(df, language_code="de", model="claude")  # needs ANTHROPIC_API_KEY
```

## Next steps

- Learn what each column means in [The Babelon format](format/index.md).
- Look up every option in the [command line reference](reference/cli.md).
