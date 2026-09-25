"""Tests for seeding and reconciling a translation profile against an ontology.

These run entirely offline against the bundled HPO test subset, so
``prepare_translation_for_ontology`` -- previously untested -- is exercised on
every run.
"""

import unittest

import pandas as pd
from oaklib import get_adapter

from babelon.translate import _get_metadata_for_term, prepare_translation_for_ontology
from tests.test_data import data_dir as test_data_dir

LABEL = "rdfs:label"
DEFINITION = "IAO:0000115"

FEVER = "HP:0001945"
STROKE = "HP:0001297"
CARDIAC_ARREST = "HP:0001695"

FEVER_DEFINITION = "Body temperature elevated above the normal range."


def _row(subject_id, source_value, predicate_id=LABEL, **overrides):
    """Build a single babelon row, with sensible defaults."""
    row = {
        "source_language": "en",
        "source_value": source_value,
        "subject_id": subject_id,
        "predicate_id": predicate_id,
        "translation_language": "de",
        "translation_value": "",
        "translation_status": "NOT_TRANSLATED",
    }
    row.update(overrides)
    return row


class TestGetMetadataForTerm(unittest.TestCase):
    """Tests for the ontology metadata lookup helper."""

    @classmethod
    def setUpClass(cls):
        """Load the test ontology once for the whole class."""
        cls.ontology = get_adapter(f"pronto:{test_data_dir}/hp-testsubset.obo")

    def test_label_and_definition_are_exposed_under_curies(self):
        """Labels and definitions are keyed by the predicates babelon uses."""
        metadata = _get_metadata_for_term(self.ontology, FEVER)
        self.assertEqual(["Fever"], metadata[LABEL])
        self.assertEqual([FEVER_DEFINITION], metadata[DEFINITION])

    def test_term_without_definition_has_no_definition_key(self):
        """A term with no definition simply omits the key."""
        metadata = _get_metadata_for_term(self.ontology, "HP:0000001")
        self.assertEqual(["All"], metadata[LABEL])
        self.assertNotIn(DEFINITION, metadata)


class TestPrepareTranslationForOntology(unittest.TestCase):
    """Tests for reconciling an existing profile against an ontology."""

    @classmethod
    def setUpClass(cls):
        """Load the test ontology once for the whole class."""
        cls.ontology = get_adapter(f"pronto:{test_data_dir}/hp-testsubset.obo")

    def _prepare(self, df, terms=None, fields=(LABEL,), **kwargs):
        """Call prepare_translation_for_ontology with test defaults."""
        return prepare_translation_for_ontology(
            ontology=self.ontology,
            language_code="de",
            df_babelon=df,
            terms=terms,
            fields=list(fields),
            **kwargs,
        )

    def test_seeds_rows_for_requested_terms_when_no_profile_exists(self):
        """With no input profile, rows are created from the ontology."""
        profile, _changed, not_translated = self._prepare(
            None, terms=[FEVER, STROKE], include_not_translated=True
        )

        self.assertEqual({FEVER, STROKE}, set(profile["subject_id"]))
        self.assertEqual({"Fever", "Stroke"}, set(profile["source_value"]))
        self.assertEqual({"de"}, set(profile["translation_language"]))
        self.assertEqual({"NOT_TRANSLATED"}, set(profile["translation_status"]))
        self.assertEqual(2, len(not_translated))

    def test_untranslated_rows_are_excluded_by_default(self):
        """include_not_translated=False keeps placeholder rows out of the profile."""
        profile, _changed, not_translated = self._prepare(None, terms=[FEVER, STROKE])

        self.assertEqual(0, len(profile))
        self.assertEqual(2, len(not_translated))

    def test_seeds_multiple_fields(self):
        """Each requested field becomes its own row."""
        profile, _changed, _nt = self._prepare(
            None, terms=[FEVER], fields=(LABEL, DEFINITION), include_not_translated=True
        )

        self.assertEqual({LABEL, DEFINITION}, set(profile["predicate_id"]))
        definition_row = profile[profile["predicate_id"] == DEFINITION].iloc[0]
        self.assertEqual(FEVER_DEFINITION, definition_row["source_value"])

    def test_missing_field_is_skipped_rather_than_invented(self):
        """A term without the requested field produces no row."""
        profile, _changed, _nt = self._prepare(
            None, terms=["HP:0000001"], fields=(DEFINITION,), include_not_translated=True
        )
        self.assertEqual(0, len(profile))

    def test_all_ontology_entities_are_used_when_no_terms_given(self):
        """Passing terms=None walks the whole ontology."""
        profile, _changed, _nt = self._prepare(None, terms=None, include_not_translated=True)

        subjects = set(profile["subject_id"])
        self.assertIn(FEVER, subjects)
        self.assertIn(CARDIAC_ARREST, subjects)

    def test_existing_translation_is_preserved(self):
        """A row that is already translated is left untouched."""
        df = pd.DataFrame(
            [
                _row(
                    FEVER,
                    "Fever",
                    translation_value="Fieber",
                    translation_status="OFFICIAL",
                )
            ]
        )
        profile, changed, _nt = self._prepare(df, terms=[FEVER])

        self.assertEqual(1, len(profile))
        self.assertEqual("Fieber", profile.iloc[0]["translation_value"])
        self.assertEqual("OFFICIAL", profile.iloc[0]["translation_status"])
        self.assertEqual(0, len(changed))

    def test_drifted_source_value_is_reported_and_realigned(self):
        """When the ontology label changes, the row is flagged and resynced."""
        df = pd.DataFrame(
            [
                _row(
                    FEVER,
                    "Pyrexia",
                    translation_value="Fieber",
                    translation_status="OFFICIAL",
                )
            ]
        )
        profile, changed, _nt = self._prepare(df, terms=[FEVER])

        self.assertEqual("Fever", profile.iloc[0]["source_value"])
        self.assertEqual("CANDIDATE", profile.iloc[0]["translation_status"])
        self.assertEqual(1, len(changed))

    def test_drift_reporting_can_leave_the_status_alone(self):
        """update_translation_status=False reports drift without downgrading status."""
        df = pd.DataFrame(
            [
                _row(
                    FEVER,
                    "Pyrexia",
                    translation_value="Fieber",
                    translation_status="OFFICIAL",
                )
            ]
        )
        profile, changed, _nt = self._prepare(df, terms=[FEVER], update_translation_status=False)

        self.assertEqual("Fever", profile.iloc[0]["source_value"])
        self.assertEqual("OFFICIAL", profile.iloc[0]["translation_status"])
        self.assertEqual(1, len(changed))

    def test_cosmetic_source_difference_is_not_reported_as_drift(self):
        """Case and trailing punctuation differences are silently realigned."""
        df = pd.DataFrame(
            [
                _row(
                    FEVER,
                    "fever.",
                    translation_value="Fieber",
                    translation_status="OFFICIAL",
                )
            ]
        )
        profile, changed, _nt = self._prepare(df, terms=[FEVER])

        self.assertEqual("Fever", profile.iloc[0]["source_value"])
        self.assertEqual(0, len(changed))
        self.assertEqual("OFFICIAL", profile.iloc[0]["translation_status"])

    def test_term_absent_from_ontology_keeps_its_source_value(self):
        """A row for a term the ontology does not know is kept as-is."""
        df = pd.DataFrame(
            [
                _row(
                    "HP:9999999",
                    "Not in ontology",
                    translation_value="Nicht vorhanden",
                    translation_status="OFFICIAL",
                )
            ]
        )
        profile, changed, _nt = self._prepare(df, terms=[])

        self.assertEqual(1, len(profile))
        self.assertEqual("Not in ontology", profile.iloc[0]["source_value"])
        self.assertEqual(0, len(changed))

    def test_already_processed_rows_are_not_duplicated(self):
        """A term/field pair present in the input is not seeded a second time."""
        df = pd.DataFrame(
            [_row(FEVER, "Fever", translation_value="Fieber", translation_status="OFFICIAL")]
        )
        profile, _changed, _nt = self._prepare(
            df, terms=[FEVER, STROKE], include_not_translated=True
        )

        fever_rows = profile[(profile["subject_id"] == FEVER) & (profile["predicate_id"] == LABEL)]
        self.assertEqual(1, len(fever_rows))

    def test_returns_three_frames_with_babelon_columns_even_when_empty(self):
        """Empty report frames still carry the expected schema."""
        profile, changed, not_translated = self._prepare(None, terms=[])

        for frame in (profile, changed, not_translated):
            self.assertIsInstance(frame, pd.DataFrame)
        self.assertIn("subject_id", changed.columns)
        self.assertIn("translation_status", not_translated.columns)


if __name__ == "__main__":
    unittest.main()
