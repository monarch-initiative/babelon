"""Unit tests for the XLIFF parser internals.

``tests/test_parsers.py`` covers the full HPO Dutch file end to end; this module
pins down the individual helpers and the trans-unit mapping so failures point at
a specific rule rather than a row count.
"""

import unittest

from babelon.parsers.xliff import (
    _get_translation_status,
    _load_xliff_as_xmldoc,
    _remove_redundant_whitespace,
    _synonym_split_value,
    xliff_to_babelon,
)
from babelon.utils import drop_unknown_columns_babelon


def _unit(unit_id, source, target, state="translated", source_lang="en", target_lang="nl"):
    """Build one xmltodict-shaped trans-unit."""
    return {
        "@id": unit_id,
        "source": {"@xml:lang": source_lang, "#text": source},
        "target": {"@xml:lang": target_lang, "@state": state, "#text": target},
    }


def _doc(units):
    """Wrap trans-units in the document shape xmltodict produces."""
    return {"xliff": {"file": {"body": {"trans-unit": units}}}}


class TestTranslationStatus(unittest.TestCase):
    """Tests for mapping XLIFF states onto babelon translation statuses."""

    def test_known_states_are_mapped(self):
        """The three XLIFF states babelon understands are translated."""
        self.assertEqual("NOT_TRANSLATED", _get_translation_status("needs-translation"))
        self.assertEqual("OFFICIAL", _get_translation_status("final"))
        self.assertEqual("CANDIDATE", _get_translation_status("translated"))

    def test_unknown_state_is_passed_through(self):
        """An unrecognised state is preserved rather than silently dropped."""
        self.assertEqual("signed-off", _get_translation_status("signed-off"))

    def test_missing_state_becomes_empty(self):
        """A missing state yields an empty status."""
        self.assertEqual("", _get_translation_status(None))
        self.assertEqual("", _get_translation_status(""))


class TestWhitespaceNormalisation(unittest.TestCase):
    """Tests for the whitespace cleanup applied to every parsed value."""

    def test_newlines_and_tabs_become_spaces(self):
        """Line breaks introduced by XML formatting are flattened."""
        self.assertEqual("a b c", _remove_redundant_whitespace("a\nb\tc"))

    def test_carriage_returns_are_removed(self):
        """Windows line endings do not leave stray characters."""
        self.assertEqual("ab", _remove_redundant_whitespace("a\r\rb"))

    def test_leading_and_trailing_whitespace_is_stripped(self):
        """Values are trimmed."""
        self.assertEqual("Fever", _remove_redundant_whitespace("  Fever  "))

    def test_empty_input_is_safe(self):
        """A missing value normalises to the empty string."""
        self.assertEqual("", _remove_redundant_whitespace(""))
        self.assertEqual("", _remove_redundant_whitespace(None))


class TestSynonymSplit(unittest.TestCase):
    """Tests for unpacking the hash-delimited synonym field."""

    def test_splits_on_hash_and_trims(self):
        """Each synonym comes back separately and trimmed."""
        self.assertEqual(
            ["Pyrexia", "Hyperthermia"], _synonym_split_value("#Pyrexia #Hyperthermia")
        )

    def test_empty_segments_are_dropped(self):
        """Leading delimiters do not produce empty synonyms."""
        self.assertEqual(["Pyrexia"], _synonym_split_value("#Pyrexia"))
        self.assertEqual([], _synonym_split_value(""))


class TestXliffToBabelon(unittest.TestCase):
    """Tests for mapping trans-units onto babelon and synonym tables."""

    def test_label_unit_becomes_a_babelon_row(self):
        """A label unit maps onto rdfs:label with both languages recorded."""
        df_babelon, _df_synonyms = xliff_to_babelon(
            _doc([_unit("HP_0001945_label", "Fever", "Koorts")])
        )

        self.assertEqual(1, len(df_babelon))
        row = df_babelon.iloc[0]
        self.assertEqual("HP:0001945", row["subject_id"])
        self.assertEqual("rdfs:label", row["predicate_id"])
        self.assertEqual("Fever", row["source_value"])
        self.assertEqual("en", row["source_language"])
        self.assertEqual("nl", row["translation_language"])
        self.assertEqual("CANDIDATE", row["translation_status"])

    def test_definition_unit_maps_to_the_definition_predicate(self):
        """A definition unit maps onto IAO:0000115."""
        df_babelon, _ = xliff_to_babelon(
            _doc([_unit("HP_0001945_definition", "Elevated temperature", "Verhoogde temperatuur")])
        )
        self.assertEqual("IAO:0000115", df_babelon.iloc[0]["predicate_id"])

    def test_synonym_unit_is_routed_to_the_synonym_table(self):
        """Synonyms are split out into the ROBOT template frame, not babelon."""
        df_babelon, df_synonyms = xliff_to_babelon(
            _doc([_unit("HP_0001945_synonyms", "#Pyrexia #Hyperthermia", "#Koorts #Hyperthermie")])
        )

        self.assertEqual(0, len(df_babelon))
        values = list(df_synonyms["translation_value"])
        self.assertIn("Koorts", values)
        self.assertIn("Hyperthermie", values)

    def test_synonym_table_carries_a_robot_template_header(self):
        """The first synonym row is the ROBOT template directive."""
        _df_babelon, df_synonyms = xliff_to_babelon(
            _doc([_unit("HP_0001945_label", "Fever", "Koorts")])
        )
        header = df_synonyms.iloc[0]
        self.assertEqual("ID", header["subject_id"])
        self.assertEqual("AL oboInOwl:hasExactSynonym@nl", header["translation_value"])

    def test_multiple_units_are_all_parsed(self):
        """Every trans-unit in the body is represented."""
        df_babelon, _ = xliff_to_babelon(
            _doc(
                [
                    _unit("HP_0001945_label", "Fever", "Koorts"),
                    _unit("HP_0001297_label", "Stroke", "Beroerte"),
                ]
            )
        )
        self.assertEqual(["HP:0001945", "HP:0001297"], list(df_babelon["subject_id"]))

    def test_values_are_whitespace_normalised(self):
        """Values picked out of formatted XML are cleaned up."""
        df_babelon, _ = xliff_to_babelon(
            _doc([_unit("HP_0001945_label", "  Fever\n", "  Koorts\t")])
        )
        self.assertEqual("Fever", df_babelon.iloc[0]["source_value"])

    def test_translation_value_column_is_spelled_correctly(self):
        """The parser emits the schema slot ``translation_value`` with the target text."""
        df_babelon, _ = xliff_to_babelon(_doc([_unit("HP_0001945_label", "Fever", "Koorts")]))
        self.assertIn("translation_value", df_babelon.columns)
        self.assertNotIn("translational_value", df_babelon.columns)
        self.assertEqual("Koorts", df_babelon.iloc[0]["translation_value"])

    def test_translations_survive_unknown_column_filter(self):
        """Every parsed column is a schema slot, so ``convert`` keeps the translations."""
        df_babelon, _ = xliff_to_babelon(_doc([_unit("HP_0001945_label", "Fever", "Koorts")]))
        filtered = drop_unknown_columns_babelon(df_babelon)
        self.assertEqual(list(df_babelon.columns), list(filtered.columns))
        self.assertEqual("Koorts", filtered.iloc[0]["translation_value"])

    def test_identifiers_longer_than_hp_curies_are_parsed(self):
        """A CURIE longer than ``HP_0001945`` is read in full, with its predicate."""
        df_babelon, _ = xliff_to_babelon(
            _doc(
                [
                    _unit("MONDO_0005015_label", "Diabetes", "Suikerziekte"),
                    _unit("MONDO_0005015_definition", "A disease", "Een ziekte"),
                ]
            )
        )
        self.assertEqual(["MONDO:0005015", "MONDO:0005015"], list(df_babelon["subject_id"]))
        self.assertEqual(["rdfs:label", "IAO:0000115"], list(df_babelon["predicate_id"]))

    def test_identifiers_shorter_than_hp_curies_are_parsed(self):
        """A CURIE shorter than ``HP_0001945`` does not swallow part of the element name."""
        df_babelon, _ = xliff_to_babelon(_doc([_unit("EX_1_label", "Thing", "Ding")]))
        row = df_babelon.iloc[0]
        self.assertEqual("EX:1", row["subject_id"])
        self.assertEqual("rdfs:label", row["predicate_id"])

    def test_long_identifier_synonyms_keep_the_full_subject(self):
        """Synonym rows of a long CURIE have the full subject id."""
        _df_babelon, df_synonyms = xliff_to_babelon(
            _doc([_unit("MONDO_0005015_synonyms", "#diabetes", "#suikerziekte")])
        )
        self.assertEqual("MONDO:0005015", df_synonyms.iloc[1]["subject_id"])


class TestLoadXliff(unittest.TestCase):
    """Tests for reading an XLIFF file from disk."""

    def test_missing_file_raises(self):
        """A missing input file is reported clearly."""
        with self.assertRaises(FileNotFoundError):
            _load_xliff_as_xmldoc("definitely/not/here.xliff")


if __name__ == "__main__":
    unittest.main()
