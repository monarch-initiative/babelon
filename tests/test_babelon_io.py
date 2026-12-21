"""Tests for the parse/convert IO layer."""

import contextlib
import glob
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import pandas as pd
from rdflib import Literal, URIRef

from babelon.babelon_io import (
    _get_writer_function,
    convert_file,
    parse_file,
    to_babelon_linkml_document,
    to_json,
    to_owl_graph,
    write_json,
    write_owl,
)
from babelon.utils import BabelonDataFrame
from tests.constants import (
    _create_empty_example_for_testing,
    _create_simple_example_for_testing,
    test_out_dir,
)


class TestWriterDispatch(unittest.TestCase):
    """Tests for choosing a writer from an output format."""

    def test_known_formats_resolve(self):
        """The supported serialisations map to their writer."""
        func, tag = _get_writer_function(output_format="json", output=io.StringIO())
        self.assertIs(write_json, func)
        self.assertEqual("json", tag)

        func, tag = _get_writer_function(output_format="owl", output=io.StringIO())
        self.assertIs(write_owl, func)
        self.assertEqual("owl", tag)

    def test_unknown_format_raises(self):
        """An unsupported serialisation is rejected with a clear error."""
        with self.assertRaises(ValueError) as ctx:
            _get_writer_function(output_format="yaml", output=io.StringIO())
        self.assertIn("yaml", str(ctx.exception))


class TestWriters(unittest.TestCase):
    """Tests for the individual serialisation writers."""

    def setUp(self) -> None:
        """Build a small profile to serialise."""
        self.bdf = BabelonDataFrame(df=_create_simple_example_for_testing())

    def test_write_json_emits_parseable_json(self):
        """The JSON writer produces a document with the expected shape."""
        out = io.StringIO()
        write_json(self.bdf, out, serialisation="json")
        data = json.loads(out.getvalue())

        self.assertIn("translations", data)
        self.assertEqual(2, len(data["translations"]))
        self.assertEqual("HP:0001945", data["translations"][0]["subject_id"])

    def test_write_json_rejects_other_serialisations(self):
        """Asking the JSON writer for another format is an error."""
        with self.assertRaises(ValueError):
            write_json(self.bdf, io.StringIO(), serialisation="yaml")

    def test_write_owl_emits_turtle(self):
        """The OWL writer produces Turtle carrying the translations."""
        out = io.StringIO()
        write_owl(self.bdf, out, serialisation="owl")
        turtle = out.getvalue()

        self.assertIn("owl:Axiom", turtle)
        self.assertIn("Fieber", turtle)

    def test_write_owl_rejects_other_serialisations(self):
        """Asking the OWL writer for another format is an error."""
        with self.assertRaises(ValueError):
            write_owl(self.bdf, io.StringIO(), serialisation="json")


class TestGraphConversion(unittest.TestCase):
    """Tests for the RDF/OWL conversion."""

    def test_translations_become_language_tagged_literals(self):
        """A translation is attached to its term with the right language tag."""
        graph = to_owl_graph(BabelonDataFrame(df=_create_simple_example_for_testing()))
        literals = [o for o in graph.objects() if isinstance(o, Literal) and o.language == "de"]
        self.assertIn("Fieber", [str(literal) for literal in literals])

    def test_empty_profile_produces_a_minimal_graph(self):
        """An empty profile still yields a well-formed graph."""
        graph = to_owl_graph(BabelonDataFrame(df=_create_empty_example_for_testing()))
        self.assertEqual(1, len(graph))

    def test_linkml_document_round_trips_every_row(self):
        """Each TSV row becomes one translation in the LinkML document."""
        doc = to_babelon_linkml_document(BabelonDataFrame(df=_create_simple_example_for_testing()))
        self.assertEqual(2, len(doc["translations"]))

    def test_to_json_matches_the_linkml_document(self):
        """The JSON projection carries the same translations."""
        data = to_json(BabelonDataFrame(df=_create_simple_example_for_testing()))
        self.assertEqual(2, len(data["translations"]))

    def _round_trip_source_value(self, value: str) -> str:
        """Put ``value`` into the first row's source_value and return it after conversion."""
        df = _create_simple_example_for_testing()
        df.loc[0, "source_value"] = value
        data = to_json(BabelonDataFrame(df=df))
        self.assertEqual(2, len(data["translations"]))
        return data["translations"][0]["source_value"]

    def test_line_break_in_value_survives_conversion(self):
        """A value with a line break does not split the row (#59)."""
        value = "Absence of a region of the retina,\nit is hypoplastic."
        self.assertEqual(value, self._round_trip_source_value(value))

    def test_double_quote_in_value_is_not_wrapped(self):
        """A value with double quotes comes out unchanged (#59)."""
        value = 'Absence of a so-called "bare" sclera.'
        self.assertEqual(value, self._round_trip_source_value(value))

    def test_tab_and_backslash_in_value_survive_conversion(self):
        """Tabs and backslashes are escaped on the way out and restored on the way in."""
        value = "a\tb \\ c"
        self.assertEqual(value, self._round_trip_source_value(value))

    def test_double_quote_survives_owl_conversion(self):
        """The OWL output carries the quoted definition without wrapping quotes (#59)."""
        df = _create_simple_example_for_testing()
        df.loc[0, "translation_value"] = 'Ein sogenanntes "Fieber".'
        graph = to_owl_graph(BabelonDataFrame(df=df))
        literals = [
            str(o) for o in graph.objects() if isinstance(o, Literal) and o.language == "de"
        ]
        self.assertIn('Ein sogenanntes "Fieber".', literals)

    def test_oio_predicate_expands_to_oboinowl(self):
        """The ``oio`` prefix that OAK returns resolves to the oboInOwl namespace."""
        df = _create_simple_example_for_testing()
        df.loc[0, "predicate_id"] = "oio:hasExactSynonym"
        graph = to_owl_graph(BabelonDataFrame(df=df))
        exact_synonym = URIRef("http://www.geneontology.org/formats/oboInOwl#hasExactSynonym")
        fever = URIRef("http://purl.obolibrary.org/obo/HP_0001945")
        self.assertIn(Literal("Fieber", lang="de"), list(graph.objects(fever, exact_synonym)))
        self.assertNotIn(URIRef("oio:hasExactSynonym"), set(graph.predicates()))

    def test_conversion_does_not_leak_temporary_files(self):
        """KNOWN BUG: every conversion leaves a temp file behind.

        ``to_babelon_linkml_document`` writes the frame to a
        ``NamedTemporaryFile(delete=False)`` so LinkML's TSVLoader can read it
        back, but never unlinks it. Remove this expectation once the temp file
        is cleaned up (or replaced with an in-memory load).
        """
        pattern = os.path.join(tempfile.gettempdir(), "tmp*")
        before = set(glob.glob(pattern))
        to_babelon_linkml_document(BabelonDataFrame(df=_create_simple_example_for_testing()))
        self.assertEqual(before, set(glob.glob(pattern)))


class TestConvertFile(unittest.TestCase):
    """End-to-end tests for converting a babelon TSV on disk."""

    def setUp(self) -> None:
        """Write an input profile to disk."""
        self.input_path = str(test_out_dir / "convert_input.babelon.tsv")
        _create_simple_example_for_testing().to_csv(self.input_path, sep="\t", index=False)

    def test_convert_to_json(self):
        """A TSV converts to JSON when the format is given explicitly."""
        out = io.StringIO()
        convert_file(input_path=self.input_path, output=out, output_format="json")
        self.assertEqual(2, len(json.loads(out.getvalue())["translations"]))

    def test_convert_to_owl(self):
        """A TSV converts to OWL when the format is given explicitly."""
        out = io.StringIO()
        convert_file(input_path=self.input_path, output=out, output_format="owl")
        self.assertIn("owl:Axiom", out.getvalue())

    def test_missing_input_is_rejected(self):
        """A non-existent input file raises before any work is done."""
        with self.assertRaises(FileNotFoundError):
            convert_file(
                input_path="definitely/not/here.tsv", output=io.StringIO(), output_format="json"
            )

    def test_logging_level_is_restored(self):
        """Silencing LinkML during conversion does not leak into the caller."""
        import logging

        original = logging.getLogger().getEffectiveLevel()
        convert_file(input_path=self.input_path, output=io.StringIO(), output_format="json")
        self.assertEqual(original, logging.getLogger().getEffectiveLevel())

    def test_conversion_does_not_touch_the_root_logger(self):
        """The root level stays put while the writer runs."""
        import logging

        seen = []

        def writer(df, output, serialisation):
            seen.append(logging.getLogger().level)

        root = logging.getLogger()
        original = root.level
        try:
            root.setLevel(logging.INFO)
            with mock.patch(
                "babelon.babelon_io._get_writer_function", return_value=(writer, "json")
            ):
                convert_file(input_path=self.input_path, output=io.StringIO())
        finally:
            root.setLevel(original)
        self.assertEqual([logging.INFO], seen)

    def test_logging_levels_are_restored_when_the_writer_fails(self):
        """A failing conversion leaves every logger level as it was."""
        import logging

        def writer(df, output, serialisation):
            raise RuntimeError("boom")

        names = ("", "linkml_runtime", "rdflib")
        before = [logging.getLogger(name).level for name in names]
        with mock.patch("babelon.babelon_io._get_writer_function", return_value=(writer, "json")):
            with self.assertRaises(RuntimeError):
                convert_file(input_path=self.input_path, output=io.StringIO())
        self.assertEqual(before, [logging.getLogger(name).level for name in names])


XLIFF_WITH_SYNONYMS = """<?xml version="1.0" encoding="utf-8"?>
<xliff version="1.2">
  <file original="HPO_classes" source-language="en-US">
    <body>
      <trans-unit id="HP_0001945_label">
        <source xml:lang="en">Fever</source>
        <target xml:lang="nl" state="translated">Koorts</target>
      </trans-unit>
      <trans-unit id="HP_0001945_synonyms">
        <source xml:lang="en">Pyrexia</source>
        <target xml:lang="nl" state="translated">Hoge temperatuur#Verhoging</target>
      </trans-unit>
    </body>
  </file>
</xliff>
"""


class TestParseFile(unittest.TestCase):
    """Tests for the parse entry point."""

    def setUp(self) -> None:
        """Write an XLIFF file with one label and two synonyms."""
        self.dir = tempfile.mkdtemp(dir=test_out_dir)
        self.xliff_path = os.path.join(self.dir, "input.xliff")
        with open(self.xliff_path, "w") as handle:
            handle.write(XLIFF_WITH_SYNONYMS)

    def _parse_to(self, out_path):
        """Parse the XLIFF file into ``out_path`` and return the babelon table written."""
        with open(out_path, "w") as handle:
            parse_file(input_path=self.xliff_path, output_path=handle)
        return pd.read_csv(out_path, sep="\t")

    def test_babelon_infix_is_replaced_for_the_synonyms_file(self):
        """``x.babelon.tsv`` gets its synonyms in ``x.synonyms.tsv``."""
        df = self._parse_to(os.path.join(self.dir, "out.babelon.tsv"))
        self.assertEqual(["Koorts"], list(df["translation_value"]))

        synonyms = pd.read_csv(os.path.join(self.dir, "out.synonyms.tsv"), sep="\t")
        self.assertIn("Verhoging", list(synonyms["translation_value"]))

    def test_synonyms_are_kept_without_babelon_infix(self):
        """``x.tsv`` gets its synonyms in ``x.synonyms.tsv`` and keeps its own rows."""
        df = self._parse_to(os.path.join(self.dir, "out.tsv"))
        self.assertEqual(["Koorts"], list(df["translation_value"]))

        synonyms = pd.read_csv(os.path.join(self.dir, "out.synonyms.tsv"), sep="\t")
        self.assertIn("Hoge temperatuur", list(synonyms["translation_value"]))
        self.assertIn("Verhoging", list(synonyms["translation_value"]))

    def test_babelon_in_a_directory_name_is_left_alone(self):
        """Only the file name is rewritten, never a directory on the path."""
        sub = os.path.join(self.dir, "run.babelon.d")
        os.mkdir(sub)
        self._parse_to(os.path.join(sub, "out.tsv"))
        self.assertTrue(os.path.exists(os.path.join(sub, "out.synonyms.tsv")))

    def test_stream_output_warns_instead_of_writing_a_stray_file(self):
        """With no file name (stdout), synonyms are reported, not written to ``<stdout>``."""
        out = io.StringIO()
        out.name = "<stdout>"  # type: ignore[misc]
        err = io.StringIO()
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            with contextlib.redirect_stderr(err):
                parse_file(input_path=self.xliff_path, output_path=out)
        finally:
            os.chdir(cwd)

        self.assertIn("Koorts", out.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.dir, "<stdout>")))
        self.assertIn("2 synonyms", err.getvalue())

    def test_unsupported_extension_is_rejected(self):
        """A format babelon cannot read is reported clearly."""
        out_path = str(test_out_dir / "parse_output.babelon.tsv")
        with open(out_path, "w") as handle:
            with self.assertRaises(ValueError) as ctx:
                parse_file(input_path="something.obo", output_path=handle)
        self.assertIn("obo", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
