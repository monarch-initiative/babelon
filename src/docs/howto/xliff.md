# Exchange translations as XLIFF

Translation platforms such as [Crowdin](https://crowdin.com/) work with
[XLIFF 1.2](https://docs.oasis-open.org/xliff/v1.2/os/xliff-core.html) files. Babelon can
write an XLIFF file from an ontology for translators to work on, and read the translated XLIFF
file back into a Babelon table. This is how the Human Phenotype Ontology translations were
collected.

```mermaid
flowchart LR
    A[ontology] -->|babelon prepare-ontology-for-crowdin| B[XLIFF file]
    B -->|translators on Crowdin| C[translated XLIFF file]
    C -->|babelon parse| D[Babelon TSV]
    C -->|babelon parse| E[synonym ROBOT template]
```

## Create an XLIFF file from an ontology

[`prepare-ontology-for-crowdin`](../reference/cli.md#babelon-prepare-ontology-for-crowdin)
writes a translation unit for the label, the definition and the exact synonyms of every
descendant of the terms you pass with `--top-level-term` (repeatable):

```bash
babelon prepare-ontology-for-crowdin \
  --oak-adapter simpleobo:hp-testsubset.obo \
  --top-level-term HP:0000001 \
  -o hp-translation.xliff
```

```xml title="hp-translation.xliff (excerpt)"
<?xml version="1.0" ?>
<xliff version="1.2">
  <file original="HPO_classes" source-language="en-US">
    <body>
      <trans-unit id="HP_0001707_label">
        <source xml:lang="en">Abnormal right ventricle morphology</source>
        <note>label of HP:0001707 (Abnormal right ventricle morphology)</note>
      </trans-unit>
      <trans-unit id="HP_0001707_definition">
        <source xml:lang="en">An abnormality of the right ventricle of the heart</source>
        <note>definition of HP:0001707 (Abnormal right ventricle morphology)</note>
      </trans-unit>
      <trans-unit id="HP_0001707_synonyms">
        <source xml:lang="en">#Abnormality of the right ventricle</source>
        <note>synonyms of HP:0001707 (Abnormal right ventricle morphology)</note>
      </trans-unit>
      ...
```

- The unit id is the term id with `_` instead of `:`, followed by `_label`, `_definition` or
  `_synonyms`.
- All exact synonyms of a term go into one unit, each prefixed with `#`. Translators keep the
  `#` separators.
- A trailing full stop is removed from definitions.
- The `<file>` element is always named `HPO_classes`.

## Read a translated XLIFF file

Download the translated file from the platform and parse it:

```bash
babelon parse hp-nl.xliff -o hp-nl.babelon.tsv
```

This writes two files:

=== "hp-nl.babelon.tsv"

    Labels and definitions as a Babelon table. The XLIFF `state` of each unit becomes the
    `translation_status`.

    ```tsv
    source_language	translation_language	subject_id	predicate_id	source_value	translation_value	translation_status
    en	nl	HP:0000001	rdfs:label	All	Alle	CANDIDATE
    en	nl	HP:0000002	rdfs:label	Abnormality of body height	Afwijking van de lichaamslengte	CANDIDATE
    en	nl	HP:0000002	IAO:0000115	Deviation from the norm of height with respect to that which is expected according to age and gender norms	Afwijking van de norm van hoogte met betrekking tot wat de verwachting is volgens leeftijds en geslachtsnormen	CANDIDATE
    en	nl	HP:0000003	rdfs:label	Multicystic kidney dysplasia	Multicysteuze nierdysplasie	CANDIDATE
    en	nl	HP:0000003	IAO:0000115	Multicystic dysplasia of the kidney is characterized by multiple cysts of varying size in the kidney and the absence of a normal pelvicaliceal system. The condition is associated with ureteral or ureteropelvic atresia, and the affected kidney is nonfunctional	Multicystic dysplasia of the kidney is characterized by multiple cysts of varying size in the kidney and the absence of a normal pelvicaliceal system. The condition is associated with ureteral or ureteropelvic atresia, and the affected kidney is nonfunctional	NOT_TRANSLATED
    ```

=== "hp-nl.synonyms.tsv"

    The synonyms, one per row, as a [ROBOT template](https://robot.obolibrary.org/template)
    that adds them as `oboInOwl:hasExactSynonym` with the language tag of the file. The
    `comment` column holds the translation status.

    ```tsv
    subject_id	translation_value	comment
    ID	AL oboInOwl:hasExactSynonym@nl	
    HP:0000003	Multicystic dysplastic kidney	NOT_TRANSLATED
    HP:0000003	Multicystic kidneys	NOT_TRANSLATED
    HP:0000003	Multicystic renal dysplasia	NOT_TRANSLATED
    ```

    Turn it into OWL with
    `robot template --template hp-nl.synonyms.tsv --output hp-nl.synonyms.owl`.
    Rows marked `NOT_TRANSLATED` still hold the English text, and ROBOT would tag it as Dutch:
    remove them first.

| XLIFF `state` | `translation_status` |
|---------------|----------------------|
| `needs-translation` | `NOT_TRANSLATED` |
| `translated` | `CANDIDATE` |
| `final` | `OFFICIAL` |
| anything else | copied as is |

!!! note "Synonym file name"

    The synonym file name is made by replacing `.babelon.` in the output name with
    `.synonyms.`. If the output name has no `.babelon.`, `.synonyms` goes before the extension:
    `-o hp-nl.tsv` writes `hp-nl.synonyms.tsv`. Standard output has no file name, so without
    `-o` the synonyms are not written and `babelon parse` prints a warning with their number.

!!! warning "Term ids must have ten characters"

    The parser takes the term id from the first ten characters of the unit id, so it only
    reads ids as long as `HP_0000001`. Ids from ontologies with longer prefixes or numbers,
    such as `MONDO_0000001`, come out truncated.
