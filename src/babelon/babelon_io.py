"""babelon.io."""

import csv
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Callable, Dict, Optional, TextIO, Tuple

from jsonasobj2 import JsonObj
from linkml_runtime.dumpers import JSONDumper, rdflib_dumper
from linkml_runtime.linkml_model.meta import SlotDefinitionName
from linkml_runtime.loaders.tsv_loader import TSVLoader
from linkml_runtime.utils.schemaview import SchemaView
from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF

from babelon.constants import SCHEMA_YAML
from babelon.parsers.xliff import xliff_path_to_babelon
from babelon.utils import BabelonDataFrame, _get_file_extension, parse_babelon, raise_for_bad_path


def _synonyms_path(output_path: TextIO) -> Optional[Path]:
    """Return the path of the synonyms ROBOT template that goes next to ``output_path``.

    ``x.babelon.tsv`` becomes ``x.synonyms.tsv``; any other name gets ``.synonyms``
    before its extension (``x.tsv`` becomes ``x.synonyms.tsv``). Streams without a
    file name, such as stdout, return None.
    """
    name = getattr(output_path, "name", None)
    if not isinstance(name, str) or name.startswith("<"):
        return None
    path = Path(name)
    if ".babelon." in path.name:
        return path.with_name(path.name.replace(".babelon.", ".synonyms."))
    return path.with_name(f"{path.stem}.synonyms{path.suffix}")


def parse_file(input_path: str, output_path: TextIO) -> None:
    """Parse a file in another format, currently XLIFF, into a Babelon TSV file.

    Synonyms are written to a ROBOT template next to the output: ``.babelon.`` in
    the output file name is replaced by ``.synonyms.``, or, if the name has no
    ``.babelon.``, ``.synonyms`` is inserted before the extension. When the output
    is a stream without a file name (stdout), the synonyms are not written and a
    warning is printed to stderr.

    Args:
        input_path (str): The path to the input file.
        output_path (TextIO): The output stream.

    Raises:
        ValueError: If the file type is not supported.
    """
    file_extension = input_path.split(".")[-1]
    if file_extension == "xliff":
        df_babelon, df_synonym = xliff_path_to_babelon(input_file_path=input_path)
        df_babelon.to_csv(output_path, sep="\t", index=False)
        output_path_synonym = _synonyms_path(output_path)
        if output_path_synonym is not None:
            df_synonym.to_csv(output_path_synonym, sep="\t", index=False)
        else:
            # The first row of the synonyms table is the ROBOT template header.
            n_synonyms = len(df_synonym) - 1
            if n_synonyms > 0:
                print(
                    f"WARNING: {n_synonyms} synonyms were not written because the output "
                    "is not a file. Use -o/--output to write them to a .synonyms.tsv "
                    "file next to the output.",
                    file=sys.stderr,
                )
    else:
        raise ValueError(f"File type: {file_extension} not supported.")


def convert_file(
    input_path: str,
    output: TextIO,
    drop_unknown_columns: bool = True,
    output_format: Optional[str] = None,
) -> None:
    """Convert a Babelon TSV file to another format.

    Args:
        input_path (str): The path to the input Babelon TSV file.
        output (TextIO): The stream to write the result to.
        drop_unknown_columns (bool): If true, columns unknown to the Babelon format
            are dropped before conversion.
        output_format (str): ``owl`` or ``json``. If not given, it is guessed from
            the output file extension.
    """
    raise_for_bad_path(input_path)
    babelon_df: BabelonDataFrame = parse_babelon(
        input_path, drop_unknown_columns=drop_unknown_columns
    )
    write_func, fileformat = _get_writer_function(output_format=output_format, output=output)

    # LinkML and rdflib log prefix and namespace warnings on every conversion.
    noisy = [logging.getLogger(name) for name in ("linkml_runtime", "rdflib")]
    original_levels = [logger.level for logger in noisy]
    for logger in noisy:
        logger.setLevel(logging.CRITICAL)
    try:
        write_func(babelon_df, output, serialisation=fileformat)  # type: ignore
    finally:
        for logger, level in zip(noisy, original_levels):
            logger.setLevel(level)


DFWriter = Callable[[BabelonDataFrame, TextIO], None]

RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
BABELON_URI_PREFIX = "https://w3id.org/babelon/"
URI_BABELON_TRANSLATIONS = f"{BABELON_URI_PREFIX}translations"


def to_owl_graph(bdf: BabelonDataFrame) -> Graph:
    """Convert a mapping set dataframe to OWL in an RDF graph."""
    graph = to_rdf_graph(bdf=bdf)

    for _s, _p, o in graph.triples((None, URIRef(URI_BABELON_TRANSLATIONS), None)):
        graph.add((o, URIRef(RDF_TYPE), OWL.Axiom))

    for axiom in graph.subjects(RDF.type, OWL.Axiom):
        for p in graph.objects(subject=axiom, predicate=OWL.annotatedProperty):
            for s in graph.objects(subject=axiom, predicate=OWL.annotatedSource):
                for o in graph.objects(subject=axiom, predicate=OWL.annotatedTarget):
                    graph.add((s, p, o))

    sparql_prefixes = """
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX IAO: <http://purl.obolibrary.org/obo/IAO_>
PREFIX oboInOwl: <http://www.geneontology.org/formats/oboInOwl#>
PREFIX babelon: <https://w3id.org/babelon/>

"""
    queries = []

    queries.append(sparql_prefixes + """
        DELETE {
          ?o rdf:type babelon:Profile .
        }
        INSERT {
          ?o rdf:type owl:Ontology .
        }
        WHERE {
         ?o rdf:type babelon:Profile .
        }
        """)

    queries.append(sparql_prefixes + """
    DELETE {
      ?o babelon:translations ?translations .
    }
    WHERE {
     ?o babelon:translations ?translations .
    }
    """)

    # Add annotation assertions to known properties
    queries.append(sparql_prefixes + """
        INSERT {
            ?property rdf:type owl:AnnotationProperty .
        }
        WHERE {
            VALUES ?property { <http://purl.obolibrary.org/obo/IAO_0000115> oboInOwl:hasExactSynonym }
            ?ax a owl:Axiom ;
            owl:annotatedProperty ?property .
        }
        """)

    queries.append(sparql_prefixes + """
            INSERT {
                ?p rdf:type owl:AnnotationProperty .
            }
            WHERE {
                ?o a owl:Axiom ;
                ?p ?v .
                FILTER(?p!=rdf:type && ?p!=owl:annotatedProperty && ?p!=owl:annotatedTarget && ?p!=owl:annotatedSource)
            }
        """)

    queries.append(sparql_prefixes + """
            # Turn language in annotation to LANG(string), i.e abc@fr

            DELETE {
              ?ax owl:annotatedTarget ?translation .
              ?term ?property ?translation .
            }

            INSERT {
              ?term ?property ?translation_lang .
              ?ax owl:annotatedTarget ?translation_lang .
            }

            WHERE {

              ?ax a owl:Axiom ;
                owl:annotatedProperty ?property ;
                owl:annotatedSource ?term ;
                owl:annotatedTarget ?translation ;
                babelon:source_language ?source_language ;
                babelon:source_value ?source_value ;
                babelon:translation_language ?language_tag .

              OPTIONAL {
                ?ax babelon:translation_status ?translation_status .
              }

              OPTIONAL {
                ?term ?property ?translation .
              }

              BIND(STRLANG(STR(?translation),STR(?language_tag)) as ?translation_lang)
            }
                """)

    for query in queries:
        graph.update(query)

    return graph


def to_babelon_linkml_document(bdf: BabelonDataFrame):
    """Load a LinkML YAML representation from a BabelonDataFrame."""
    from babelon.dataclasses import Profile

    df = bdf.df
    if df.empty:
        return Profile()

    # TSVLoader reads through json_flattener, which uses csv.QUOTE_NONE with a
    # backslash escapechar. Write the temp file the same way: pandas' default
    # QUOTE_MINIMAL would wrap values with quotes, tabs or line breaks in double
    # quotes, which the reader keeps verbatim or splits into broken rows.
    with tempfile.NamedTemporaryFile(mode="w", suffix=".tsv", delete=False) as temp_file:
        df.to_csv(temp_file, sep="\t", index=False, quoting=csv.QUOTE_NONE, escapechar="\\")
        temp_file_path = temp_file.name

    try:
        return TSVLoader().loads(
            input=temp_file_path,
            target_class=Profile,
            index_slot=SlotDefinitionName("translations"),
            schemaview=SchemaView(SCHEMA_YAML),
        )
    finally:
        os.unlink(temp_file_path)


def to_rdf_graph(bdf: BabelonDataFrame) -> Graph:
    """Convert a mapping set dataframe to an RDF graph."""
    # The dumper only sees the converter's canonical prefixes, so a synonym such as
    # ``oio`` (which OAK returns for oboInOwl) would not be expanded. Rewrite the
    # CURIEs to their canonical prefix first.
    df = bdf.df.copy()
    for column in ("subject_id", "predicate_id"):
        if column in df.columns:
            df[column] = df[column].map(
                lambda v: (
                    bdf.converter.standardize_curie(v, passthrough=True)
                    if isinstance(v, str)
                    else v
                )
            )
    bdf = BabelonDataFrame(df=df, converter=bdf.converter)
    doc = to_babelon_linkml_document(bdf)
    graph = rdflib_dumper.as_rdf_graph(
        element=doc,
        schemaview=SchemaView(SCHEMA_YAML),
        prefix_map=bdf.converter.bimap,
    )
    return graph


def to_json(bdf: BabelonDataFrame) -> JsonObj:
    """Convert a mapping set dataframe to a JSON object."""
    doc = to_babelon_linkml_document(bdf)
    data = JSONDumper().dumps(doc, inject_type=False)
    json_obj = json.loads(data)
    return json_obj


def write_json(bdf: BabelonDataFrame, output: TextIO, serialisation="json") -> None:
    """Write a mapping set dataframe to the file as JSON.

    Args:
        bdf (BabelonDataFrame): The path to the input file in one of the legal formats, eg obographs, aligmentapi-xml
        output (TextIO): The path or stream of the output.
        serialisation (str): the target serialisation (must be 'json')

    Raises:
        ValueError: [description]
    """
    if serialisation == "json":
        data = to_json(bdf)
        json.dump(data, output, indent=2)
    else:
        raise ValueError(f"Unknown json format: {serialisation}, currently only json supported")


def write_owl(bdf: BabelonDataFrame, output: TextIO, serialisation="owl") -> None:
    """Write a mapping set dataframe to the file as OWL.

    Args:
        bdf (BabelonDataFrame): The path to the input file in one of the legal formats, eg obographs, aligmentapi-xml
        output (TextIO): The path or stream of the output.
        serialisation (str): the target serialisation (must be 'json')

    Raises:
        ValueError: [description]
    """
    if serialisation == "owl":
        graph = to_owl_graph(bdf)
        t = graph.serialize(format="ttl", encoding="utf-8")
        print(t.decode(), file=output)
    else:
        raise ValueError(f"Unknown json format: {serialisation}, currently only OWL supported")


def _get_writer_function(
    *, output_format: Optional[str] = None, output: TextIO
) -> Tuple[DFWriter, str]:
    """
    Get appropriate writer function based on file format.

    Args:
        output_format: The format of the file to be written
        output: The handle of the file to be written (TextIO)

    Raises:
        ValueError: If the provided file path is not a valid file or URL.

    """
    func: DFWriter
    tag: str

    if output_format is None:
        output_format = _get_file_extension(output)
    if output_format not in WRITER_FUNCTIONS:
        raise ValueError(f"Unknown output format: {output_format}")

    func, tag = WRITER_FUNCTIONS[output_format]
    return func, tag or output_format


# Adjust WRITER_FUNCTIONS to map to tuples of (function, tag)
WRITER_FUNCTIONS: Dict[str, Tuple[Callable, str]] = {
    "owl": (write_owl, "owl"),
    "json": (write_json, "json"),
}
