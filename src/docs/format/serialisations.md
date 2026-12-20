# Serialisations

A Babelon profile can be written in three ways. TSV is the one people edit; JSON and OWL are
produced from it with [`babelon convert`](../reference/cli.md#babelon-convert).

The examples on this page are made from this two-row table:

```tsv title="hp-de.babelon.tsv"
source_language	source_value	subject_id	predicate_id	translation_language	translation_value	translation_status	translator	translator_expertise	translation_date
en	Fever	HP:0001945	rdfs:label	de	Fieber	CANDIDATE	wikidata:Q116709136	ALGORITHM	2026-12-20
en	Stroke	HP:0001297	rdfs:label	de	Schlaganfall	OFFICIAL	https://orcid.org/0000-0000-0000-0000	DOMAIN_EXPERT	2026-12-20
```

## TSV

The primary serialisation: a tab-separated file with a header row of column names from the
[schema](../schema/Translation.md), and one translation per row. Empty cells mean "no value".
There is no metadata block; profile-level information such as the source ontology goes into
the `source` and `source_version` columns.

## JSON

```bash
babelon convert hp-de.babelon.tsv --output-format json -o hp-de.babelon.json
```

The JSON form is a `Profile` object with a `translations` list:

```json title="hp-de.babelon.json"
{
  "translations": [
    {
      "subject_id": "HP:0001945",
      "predicate_id": "rdfs:label",
      "source_value": "Fever",
      "source_language": "en",
      "translation_value": "Fieber",
      "translation_language": "de",
      "translator": "wikidata:Q116709136",
      "translator_expertise": "ALGORITHM",
      "translation_date": "2026-12-20",
      "translation_status": "CANDIDATE"
    },
    {
      "subject_id": "HP:0001297",
      "predicate_id": "rdfs:label",
      "source_value": "Stroke",
      "source_language": "en",
      "translation_value": "Schlaganfall",
      "translation_language": "de",
      "translator": "https://orcid.org/0000-0000-0000-0000",
      "translator_expertise": "DOMAIN_EXPERT",
      "translation_date": "2026-12-20",
      "translation_status": "OFFICIAL"
    }
  ]
}
```

A [JSON Schema](https://github.com/monarch-initiative/babelon/tree/main/jsonschema) for this
form is generated from the LinkML schema.

## OWL

```bash
babelon convert hp-de.babelon.tsv --output-format owl -o hp-de.babelon.owl
```

The OWL form, written as Turtle, is meant to be merged into the translated ontology. For each
row it contains:

1. the translated annotation itself, with a language tag:
   `HP:0001945 rdfs:label "Fieber"@de`;
2. an `owl:Axiom` that annotates that assertion with the rest of the row, using
   `owl:annotatedSource`, `owl:annotatedProperty` and `owl:annotatedTarget` for the subject,
   predicate and translation, and `babelon:` properties for the metadata.

```turtle title="hp-de.babelon.owl"
@prefix HP: <http://purl.obolibrary.org/obo/HP_> .
@prefix babelon: <https://w3id.org/babelon/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

babelon:source_language a owl:AnnotationProperty .
babelon:source_value a owl:AnnotationProperty .
babelon:translation_date a owl:AnnotationProperty .
babelon:translation_language a owl:AnnotationProperty .
babelon:translation_status a owl:AnnotationProperty .
babelon:translator a owl:AnnotationProperty .
babelon:translator_expertise a owl:AnnotationProperty .

HP:0001297 rdfs:label "Schlaganfall"@de .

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

[] a owl:Ontology .

[] a owl:Axiom ;
    owl:annotatedProperty rdfs:label ;
    owl:annotatedSource HP:0001297 ;
    owl:annotatedTarget "Schlaganfall"@de ;
    babelon:source_language "en" ;
    babelon:source_value "Stroke" ;
    babelon:translation_date "2026-12-20" ;
    babelon:translation_language "de" ;
    babelon:translation_status "OFFICIAL" ;
    babelon:translator "https://orcid.org/0000-0000-0000-0000" ;
    babelon:translator_expertise "DOMAIN_EXPERT" .
```

Rows without a `translation_value` produce an axiom but no language-tagged assertion, so
untranslated rows do not add empty labels to the ontology.

Other artefacts generated from the schema, such as ShEx, GraphQL and an OWL rendering of the
schema itself, are in the
[repository](https://github.com/monarch-initiative/babelon/tree/main/owl).
