# Add translations to an ontology

To release translations with an ontology, convert the Babelon table to OWL and merge the
result into the ontology.

## 1. Convert the profile to OWL

```bash
babelon convert hp-de.babelon.tsv --output-format owl -o hp-de.babelon.owl
```

The output is Turtle. For each translated row it holds the language-tagged annotation, such as
`HP:0001945 rdfs:label "Fieber"@de`, and an annotated axiom with the row's metadata. See
[Serialisations](../format/serialisations.md#owl) for a full example.

`convert` drops columns that are not part of the Babelon schema before it converts. With
`--drop-unknown-columns false` it keeps them, and a table with unknown columns then fails to
convert, which is a quick way to find misspelt column names.

## 2. Merge it into the ontology

With [ROBOT](https://robot.obolibrary.org/):

```bash
robot merge \
  --input hp.obo \
  --input hp-de.babelon.owl \
  --output hp-with-de.owl
```

The merged ontology now has both labels:

```xml
<owl:Class rdf:about="http://purl.obolibrary.org/obo/HP_0001945">
    ...
    <rdfs:label xml:lang="de">Fieber</rdfs:label>
    <rdfs:label>Fever</rdfs:label>
</owl:Class>
```

Instead of merging, you can also publish `hp-de.babelon.owl` as a separate file and import it,
so users choose which languages they load. The
[ODK integration](odk.md) releases one such file per language.

## What goes into the ontology

- Only rows with a `translation_value` add an annotation. Untranslated rows only add an
  annotated axiom without a target.
- All statuses are included. If you want to release only reviewed translations, filter the
  table first, for example keep only rows with `translation_status` `OFFICIAL`.
- The `babelon:` metadata properties are declared as annotation properties, so the file is
  valid OWL 2 DL.
