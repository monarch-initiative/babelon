"""Tests for the translation profile statistics report."""

import io
import unittest
from contextlib import redirect_stdout

import pandas as pd

from babelon.translation_profile import statistics_translation_profile, table_print
from tests.constants import _create_simple_example_for_testing, test_out_dir


class TestTablePrint(unittest.TestCase):
    """Tests for the grouped-count table renderer."""

    def test_renders_title_and_values(self):
        """The title and the grouped counts both appear in the output."""
        grouped = (
            _create_simple_example_for_testing()
            .groupby(["source_language", "translation_language"])
            .size()
            .to_frame("count")
        )

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            table_print("My Title", grouped)
        output = buffer.getvalue()

        self.assertIn("My Title", output)
        self.assertIn("count", output)
        self.assertIn("en", output)
        self.assertIn("de", output)


class TestStatisticsTranslationProfile(unittest.TestCase):
    """Tests for the statistics entry point."""

    def setUp(self) -> None:
        """Write a profile with a known shape to disk."""
        self.path = str(test_out_dir / "statistics_profile.babelon.tsv")
        df = pd.concat(
            [_create_simple_example_for_testing(), _create_simple_example_for_testing()],
            ignore_index=True,
        )
        df.loc[2:, "translation_language"] = "nl"
        df.to_csv(self.path, sep="\t", index=False)

    def _run(self):
        """Capture the printed report."""
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            statistics_translation_profile(self.path)
        return buffer.getvalue()

    def test_reports_all_three_breakdowns(self):
        """The documented language, predicate and status breakdowns are printed."""
        output = self._run()

        self.assertIn("Number of translations by: Source Language; Target Language", output)
        self.assertIn("Predicate ID", output)
        self.assertIn("Translation Status", output)

    def test_counts_every_target_language(self):
        """Both target languages present in the file are reported."""
        output = self._run()

        self.assertIn("de", output)
        self.assertIn("nl", output)

    def test_counts_every_predicate(self):
        """Both predicates present in the file are reported."""
        output = self._run()

        self.assertIn("rdfs:label", output)
        self.assertIn("IAO:0000115", output)


if __name__ == "__main__":
    unittest.main()
