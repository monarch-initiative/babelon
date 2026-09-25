"""Tests for the babelon utility helpers."""

import os
import tempfile
import unittest
from pathlib import Path
from xml.etree.ElementTree import fromstring

import pandas as pd

from babelon.utils import (
    BabelonDataFrame,
    _get_file_extension,
    assemble_xliff_file,
    drop_unknown_columns_babelon,
    generate_translation_units,
    parse_babelon,
    raise_for_bad_path,
    sort_babelon,
)
from tests.constants import _create_simple_example_for_testing, test_out_dir


class TestUtils(unittest.TestCase):
    """A test case for translation profile functionality."""

    def setUp(self) -> None:
        """Set up the test case."""

    def test_drop_unknown_columns_babelon(self):
        """Test update_translation_profile."""
        df_babelon = _create_simple_example_for_testing()
        df_babelon_original = df_babelon.copy()
        df_babelon["irrelevant_column"] = "irrelevant value"

        self.assertNotEqual(list(df_babelon.columns), list(df_babelon_original.columns))
        df_babelon = drop_unknown_columns_babelon(df_babelon)

        self.assertEqual(list(df_babelon.columns), list(df_babelon_original.columns))
        self.assertEqual(df_babelon.shape, df_babelon_original.shape)
        self.assertEqual(list(df_babelon.index), list(df_babelon_original.index))
        self.assertEqual(list(df_babelon.dtypes), list(df_babelon_original.dtypes))

    def test_drop_unknown_columns_keeps_frame_unchanged_when_all_known(self):
        """A profile with only schema columns survives untouched."""
        df = _create_simple_example_for_testing()
        pd.testing.assert_frame_equal(df, drop_unknown_columns_babelon(df))


class TestSortBabelon(unittest.TestCase):
    """Tests for deterministic ordering of babelon tables."""

    def test_sorts_by_subject_then_predicate_then_source(self):
        """Rows come back in a stable, documented key order."""
        df = pd.DataFrame(
            [
                {"subject_id": "HP:2", "predicate_id": "rdfs:label", "source_value": "b"},
                {"subject_id": "HP:1", "predicate_id": "rdfs:label", "source_value": "z"},
                {"subject_id": "HP:1", "predicate_id": "IAO:0000115", "source_value": "a"},
            ]
        )
        result = sort_babelon(df)
        self.assertEqual(
            [("HP:1", "IAO:0000115"), ("HP:1", "rdfs:label"), ("HP:2", "rdfs:label")],
            list(zip(result["subject_id"], result["predicate_id"])),
        )

    def test_sorting_is_idempotent(self):
        """Sorting an already sorted table changes nothing."""
        df = sort_babelon(_create_simple_example_for_testing())
        pd.testing.assert_frame_equal(df, sort_babelon(df))


class TestFileExtension(unittest.TestCase):
    """Tests for guessing a serialisation from a filename."""

    def test_path_suffix(self):
        """A Path with a suffix reports that suffix."""
        self.assertEqual("owl", _get_file_extension(Path("some/file.owl")))
        self.assertEqual("tsv", _get_file_extension(Path("some/file.babelon.tsv")))

    def test_string_suffix(self):
        """A string path reports its last extension."""
        self.assertEqual("json", _get_file_extension("some/file.json"))
        self.assertEqual("tsv", _get_file_extension("some/file.babelon.tsv"))

    def test_path_without_suffix_defaults_to_tsv(self):
        """A suffix-less Path falls back to the documented default."""
        self.assertEqual("tsv", _get_file_extension(Path("some/file")))

    @unittest.expectedFailure
    def test_open_file_handle_reports_its_extension(self):
        """KNOWN BUG: a TextIO always reports 'tsv', so --output-format cannot be inferred.

        ``_get_writer_function`` passes the ``click.File`` handle straight to
        ``_get_file_extension``, which only understands ``str`` and ``Path`` and
        therefore falls through to its ``tsv`` default. The practical effect is
        that ``babelon convert x.tsv -o out.owl`` fails unless ``--output-format``
        is also given. Remove this expectation once the dispatch is fixed.
        """
        path = os.path.join(tempfile.gettempdir(), "babelon_extension_probe.owl")
        with open(path, "w") as handle:
            self.assertEqual("owl", _get_file_extension(handle))


class TestRaiseForBadPath(unittest.TestCase):
    """Tests for input path validation."""

    def test_existing_file_is_accepted(self):
        """A real file passes validation."""
        path = str(test_out_dir / "raise_for_bad_path.tsv")
        Path(path).write_text("x")
        self.assertIsNone(raise_for_bad_path(path))

    def test_missing_string_path_raises(self):
        """A missing path is rejected."""
        with self.assertRaises(FileNotFoundError):
            raise_for_bad_path("definitely/not/here.tsv")

    def test_missing_path_object_raises(self):
        """A missing Path is rejected too."""
        with self.assertRaises(FileNotFoundError):
            raise_for_bad_path(Path("definitely/not/here.tsv"))

    def test_url_is_accepted_without_touching_the_network(self):
        """A well-formed URL is treated as valid without being fetched."""
        self.assertIsNone(raise_for_bad_path("https://example.org/some.babelon.tsv"))


class TestParseBabelon(unittest.TestCase):
    """Tests for reading a babelon TSV from disk."""

    def setUp(self) -> None:
        """Write a small profile to disk for the test."""
        self.path = str(test_out_dir / "parse_babelon.tsv")
        df = _create_simple_example_for_testing()
        df["extra_column"] = "junk"
        df.to_csv(self.path, sep="\t", index=False)

    def test_parse_returns_a_babelon_dataframe(self):
        """Parsing yields a BabelonDataFrame wrapping the table."""
        bdf = parse_babelon(self.path)
        self.assertIsInstance(bdf, BabelonDataFrame)
        self.assertEqual(2, len(bdf.df))
        self.assertIn("extra_column", bdf.df.columns)

    def test_parse_can_drop_unknown_columns(self):
        """drop_unknown_columns removes anything outside the schema."""
        bdf = parse_babelon(self.path, drop_unknown_columns=True)
        self.assertNotIn("extra_column", bdf.df.columns)
        self.assertIn("source_value", bdf.df.columns)


class TestBabelonDataFrame(unittest.TestCase):
    """Tests for the BabelonDataFrame container."""

    def test_default_converter_supplies_a_prefix_map(self):
        """A profile gets the shared SSSOM converter by default."""
        bdf = BabelonDataFrame(df=_create_simple_example_for_testing())
        self.assertIn("HP", bdf.prefix_map)
        self.assertTrue(bdf.prefix_map["HP"].startswith("http"))

    def test_with_converter_round_trips_a_custom_converter(self):
        """An explicit converter is preserved."""
        from curies import Converter

        converter = Converter.from_prefix_map({"EX": "https://example.org/"})
        bdf = BabelonDataFrame.with_converter(
            converter=converter, df=_create_simple_example_for_testing()
        )
        self.assertEqual({"EX": "https://example.org/"}, bdf.prefix_map)


class TestGenerateTranslationUnits(unittest.TestCase):
    """Tests for turning ontology records into XLIFF translation units."""

    def test_label_definition_and_synonyms_each_produce_a_unit(self):
        """Every populated field becomes its own translation unit."""
        units = generate_translation_units(
            "HP:0001945", "Fever", "Body temperature elevated.", ["Pyrexia", "Hyperthermia"]
        )
        self.assertEqual(3, len(units))

    def test_empty_fields_are_omitted(self):
        """Nothing is emitted for a field the ontology does not have."""
        units = generate_translation_units("HP:0000001", "All", None, [])
        self.assertEqual(1, len(units))

    def test_unit_id_combines_normalised_curie_and_element(self):
        """The unit id encodes both the subject and which field it carries."""
        units = generate_translation_units("HP:0001945", "Fever", None, [])
        element = fromstring(units[0].toxml())
        self.assertEqual("HP_0001945_label", element.get("id"))

    def test_source_text_is_stripped_of_trailing_punctuation(self):
        """Definitions lose their trailing period so round trips stay stable."""
        units = generate_translation_units("HP:0001945", "Fever", "Elevated temperature.", [])
        definition_unit = fromstring(units[1].toxml())
        self.assertEqual("Elevated temperature", definition_unit.find("source").text)

    def test_note_records_the_field_and_the_term(self):
        """The translator-facing note names the field, id and label."""
        units = generate_translation_units("HP:0001945", "Fever", None, [])
        note = fromstring(units[0].toxml()).find("note").text
        self.assertIn("label", note)
        self.assertIn("HP:0001945", note)
        self.assertIn("Fever", note)

    def test_missing_label_falls_back_to_a_placeholder(self):
        """A term with no label still produces a usable note."""
        units = generate_translation_units("HP:0001945", None, "Some definition", [])
        note = fromstring(units[0].toxml()).find("note").text
        self.assertIn("no label", note)

    def test_synonyms_are_joined_with_the_hash_delimiter(self):
        """Synonyms travel as one hash-delimited field, as the parser expects."""
        units = generate_translation_units("HP:0001945", "Fever", None, ["Pyrexia", "Hyperthermia"])
        synonym_unit = fromstring(units[-1].toxml())
        self.assertEqual("#Pyrexia #Hyperthermia", synonym_unit.find("source").text)


class TestAssembleXliffFile(unittest.TestCase):
    """Tests for assembling translation units into an XLIFF document."""

    def test_produces_parseable_xliff_with_one_unit_per_input(self):
        """The assembled document is valid XML containing every unit."""
        units = generate_translation_units(
            "HP:0001945", "Fever", "Body temperature elevated.", ["Pyrexia"]
        )
        xliff = assemble_xliff_file(units)

        root = fromstring(xliff)
        self.assertEqual("xliff", root.tag)
        self.assertEqual("1.2", root.get("version"))
        self.assertEqual(3, len(root.findall("./file/body/trans-unit")))

    def test_empty_input_still_produces_a_valid_document(self):
        """Assembling nothing yields an empty but well-formed XLIFF file."""
        root = fromstring(assemble_xliff_file([]))
        self.assertEqual([], root.findall("./file/body/trans-unit"))


if __name__ == "__main__":
    unittest.main()
