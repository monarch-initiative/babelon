"""Tests for the babelon command line interface.

Every subcommand is driven through Click's runner so that the argument wiring,
the option defaults and the output paths are covered without network access.
"""

import os
import unittest
from unittest import mock

import pandas as pd
from click.testing import CliRunner

from babelon.cli import babelon
from babelon.translate import Translator
from tests.constants import _create_simple_example_for_testing, test_out_dir
from tests.test_data import data_dir as test_data_dir

ONTOLOGY = f"pronto:{test_data_dir}/hp-testsubset.obo"

SMALL_XLIFF = """<?xml version="1.0" encoding="utf-8"?>
<xliff version="1.2">
  <file original="HPO_classes" source-language="en-US">
    <body>
      <trans-unit id="HP_0001945_label">
        <source xml:lang="en">Fever</source>
        <target xml:lang="nl" state="translated">Koorts</target>
      </trans-unit>
      <trans-unit id="HP_0001297_label">
        <source xml:lang="en">Stroke</source>
        <target xml:lang="nl" state="final">Beroerte</target>
      </trans-unit>
    </body>
  </file>
</xliff>
"""

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

# Ids longer (MONDO) and shorter (EX) than the 10 characters of an HP id.
NON_HP_OBO = """format-version: 1.2
ontology: test

[Term]
id: MONDO:0000001
name: disease

[Term]
id: MONDO:0005015
name: diabetes mellitus
def: "A metabolic disease." []
is_a: MONDO:0000001

[Term]
id: EX:1
name: example disease
is_a: MONDO:0000001
"""


class _StubTranslator(Translator):
    """A backend that translates without leaving the process."""

    def model_name(self):
        """Return the unique name of the model."""
        return "stub-model"

    def translator_id(self):
        """Return the identifier recorded in the translator column."""
        return "test:stub"

    def batch_size(self):
        """Return the configured batch size."""
        return 10

    def translate(self, text, target_language):
        """Translate a single text."""
        return f"{text}|{target_language}"

    def translate_batch(self, texts, target_language):
        """Translate a batch of texts."""
        return [f"{text}|{target_language}" for text in texts]


class CliTestCase(unittest.TestCase):
    """Shared helpers for CLI tests."""

    def setUp(self) -> None:
        """Set up a runner and a scratch input file."""
        self.runner = CliRunner()
        self.input_path = str(test_out_dir / f"cli_{self._testMethodName}.babelon.tsv")
        _create_simple_example_for_testing().to_csv(self.input_path, sep="\t", index=False)

    def out(self, suffix="out.babelon.tsv"):
        """Return a scratch output path unique to this test."""
        return str(test_out_dir / f"cli_{self._testMethodName}_{suffix}")

    def invoke(self, args):
        """Invoke the CLI and fail loudly on a non-zero exit."""
        result = self.runner.invoke(babelon, args)
        if result.exit_code != 0:
            raise AssertionError(
                f"{args} exited {result.exit_code}: {result.output}\n{result.exception}"
            )
        return result


class TestExampleCommand(CliTestCase):
    """Tests for `babelon example`."""

    def test_writes_an_example_profile(self):
        """The example file has the documented two rows."""
        path = self.out()
        self.invoke(["example", path])

        df = pd.read_csv(path, sep="\t")
        self.assertEqual(2, len(df))
        self.assertEqual({"HP:0001945", "HP:0001297"}, set(df["subject_id"]))
        self.assertEqual({"NOT_TRANSLATED"}, set(df["translation_status"]))

    def test_without_a_path_prints_to_stdout(self):
        """Omitting the path echoes the table instead of writing it."""
        result = self.invoke(["example"])
        self.assertIn("HP:0001945", result.output)


class TestConvertCommand(CliTestCase):
    """Tests for `babelon convert`."""

    def test_convert_to_json(self):
        """Converting to JSON writes a parseable document."""
        import json

        path = self.out("converted.json")
        self.invoke(["convert", self.input_path, "--output-format", "json", "-o", path])

        with open(path) as handle:
            self.assertEqual(2, len(json.load(handle)["translations"]))

    def test_convert_to_owl(self):
        """Converting to OWL writes Turtle."""
        path = self.out("converted.owl")
        self.invoke(["convert", self.input_path, "--output-format", "owl", "-o", path])

        with open(path) as handle:
            self.assertIn("owl:Axiom", handle.read())

    def test_unknown_format_fails_cleanly(self):
        """An unsupported format exits non-zero rather than crashing silently."""
        result = self.runner.invoke(
            babelon, ["convert", self.input_path, "--output-format", "yaml"]
        )
        self.assertNotEqual(0, result.exit_code)


class TestStatisticsCommand(CliTestCase):
    """Tests for `babelon statistics`."""

    def test_reports_counts_by_language_and_predicate(self):
        """The three documented breakdowns are printed."""
        result = self.invoke(["statistics", self.input_path])

        self.assertIn("Source Language", result.output)
        self.assertIn("Predicate ID", result.output)
        self.assertIn("Translation Status", result.output)


class TestMergeCommand(CliTestCase):
    """Tests for `babelon merge`."""

    def setUp(self) -> None:
        """Write two profiles to merge."""
        super().setUp()
        self.second_path = self.out("second.babelon.tsv")
        df = _create_simple_example_for_testing()
        df.loc[0, "translation_value"] = "Fieber (neu)"
        df.to_csv(self.second_path, sep="\t", index=False)

    def test_merge_concatenates_and_deduplicates(self):
        """Identical rows across inputs collapse to one."""
        path = self.out()
        self.invoke(["merge", self.input_path, self.input_path, "-o", path])

        df = pd.read_csv(path, sep="\t")
        self.assertEqual(2, len(df))

    def test_merge_without_update_keeps_both_variants(self):
        """By default a changed translation is kept alongside the original."""
        path = self.out()
        self.invoke(["merge", self.input_path, self.second_path, "-o", path])

        df = pd.read_csv(path, sep="\t")
        values = set(df[df["subject_id"] == "HP:0001945"]["translation_value"])
        self.assertEqual({"Fieber", "Fieber (neu)"}, values)

    def test_update_translations_lets_the_later_file_win(self):
        """--update-translations makes the last input authoritative."""
        path = self.out()
        self.invoke(
            [
                "merge",
                self.input_path,
                self.second_path,
                "--update-translations",
                "true",
                "-o",
                path,
            ]
        )

        df = pd.read_csv(path, sep="\t")
        values = set(df[df["subject_id"] == "HP:0001945"]["translation_value"])
        self.assertEqual({"Fieber (neu)"}, values)

    def test_drop_unknown_columns(self):
        """--drop-unknown-columns removes non-schema columns from the merge."""
        df = _create_simple_example_for_testing()
        df["nonsense"] = "x"
        extra_path = self.out("extra.babelon.tsv")
        df.to_csv(extra_path, sep="\t", index=False)

        path = self.out()
        self.invoke(["merge", extra_path, "--drop-unknown-columns", "true", "-o", path])

        self.assertNotIn("nonsense", pd.read_csv(path, sep="\t").columns)


class TestParseCommand(CliTestCase):
    """Tests for `babelon parse`."""

    def test_parses_xliff_into_babelon_and_synonym_tables(self):
        """Parsing writes both the babelon table and its synonym sidecar."""
        xliff_path = self.out("input.xliff")
        with open(xliff_path, "w") as handle:
            handle.write(SMALL_XLIFF)

        out_path = self.out("parsed.babelon.tsv")
        self.invoke(["parse", xliff_path, "-o", out_path])

        df = pd.read_csv(out_path, sep="\t")
        self.assertEqual(2, len(df))
        self.assertEqual({"HP:0001945", "HP:0001297"}, set(df["subject_id"]))

        synonym_path = out_path.replace(".babelon.", ".synonyms.")
        self.assertTrue(os.path.exists(synonym_path))


class TestTranslateCommand(CliTestCase):
    """Tests for `babelon translate`, with the backend stubbed out."""

    def invoke_translate(self, args):
        """Invoke translate with a stub backend in place of a real API."""
        with mock.patch("babelon.translate.get_translator_model", return_value=_StubTranslator()):
            return self.invoke(["translate", *args])

    def test_writes_translations_to_the_output_file(self):
        """Untranslated rows come back filled in."""
        path = self.out()
        self.invoke_translate([self.input_path, "--language-code", "de", "-o", path])

        df = pd.read_csv(path, sep="\t")
        self.assertEqual("Fieber", df.at[0, "translation_value"])
        self.assertTrue(str(df.at[1, "translation_value"]).endswith("|de"))

    def test_update_existing_retranslates_every_row(self):
        """--update-existing overrides translations that are already present."""
        path = self.out()
        self.invoke_translate(
            [self.input_path, "--language-code", "de", "--update-existing", "true", "-o", path]
        )

        df = pd.read_csv(path, sep="\t")
        self.assertEqual("Fever|de", df.at[0, "translation_value"])

    def test_provenance_columns_are_written(self):
        """The output records which backend produced the translation."""
        path = self.out()
        self.invoke_translate([self.input_path, "--language-code", "de", "-o", path])

        df = pd.read_csv(path, sep="\t")
        self.assertEqual("test:stub", df.at[1, "translator"])
        self.assertEqual("stub-model", df.at[1, "comment"])

    def test_help_lists_the_supported_backends(self):
        """The --model help text names every backend the CLI can resolve."""
        result = self.invoke(["translate", "--help"])
        for expected in ("deepl", "claude", "gpt-4"):
            self.assertIn(expected, result.output)


class TestPrepareTranslationCommand(CliTestCase):
    """Tests for `babelon prepare-translation`."""

    def test_seeds_rows_from_the_ontology(self):
        """Missing terms are added from the ontology."""
        path = self.out()
        self.invoke(
            [
                "prepare-translation",
                self.input_path,
                "--oak-adapter",
                ONTOLOGY,
                "--language-code",
                "de",
                "--field",
                "rdfs:label",
                "--include-not-translated",
                "true",
                "-o",
                path,
            ]
        )

        df = pd.read_csv(path, sep="\t")
        self.assertIn("HP:0001695", set(df["subject_id"]))

    def test_writes_the_not_translated_report(self):
        """--output-not-translated produces its own table."""
        path = self.out()
        report = self.out("not_translated.tsv")
        self.invoke(
            [
                "prepare-translation",
                self.input_path,
                "--oak-adapter",
                ONTOLOGY,
                "--language-code",
                "de",
                "--field",
                "rdfs:label",
                "--output-not-translated",
                report,
                "-o",
                path,
            ]
        )

        self.assertTrue(os.path.exists(report))
        self.assertGreater(len(pd.read_csv(report, sep="\t")), 0)

    def test_source_drift_is_reported(self):
        """A profile whose source text drifted from the ontology is flagged."""
        df = _create_simple_example_for_testing()
        df.loc[0, "source_value"] = "Pyrexia"
        drifted_path = self.out("drifted.babelon.tsv")
        df.to_csv(drifted_path, sep="\t", index=False)

        path = self.out()
        report = self.out("source_changed.tsv")
        self.invoke(
            [
                "prepare-translation",
                drifted_path,
                "--oak-adapter",
                ONTOLOGY,
                "--language-code",
                "de",
                "--field",
                "rdfs:label",
                "--output-source-changed",
                report,
                "-o",
                path,
            ]
        )

        self.assertTrue(os.path.exists(report))
        self.assertIn("Pyrexia", set(pd.read_csv(report, sep="\t")["source_value"]))


class TestPrepareOntologyForCrowdinCommand(CliTestCase):
    """Tests for `babelon prepare-ontology-for-crowdin`."""

    def test_emits_xliff_for_descendants_of_a_top_level_term(self):
        """Every descendant contributes its label and definition."""
        from xml.etree.ElementTree import fromstring

        path = self.out("crowdin.xliff")
        self.invoke(
            [
                "prepare-ontology-for-crowdin",
                "--oak-adapter",
                ONTOLOGY,
                "--top-level-term",
                "HP:0000001",
                "-o",
                path,
            ]
        )

        with open(path) as handle:
            root = fromstring(handle.read())

        unit_ids = [unit.get("id") for unit in root.findall("./file/body/trans-unit")]
        self.assertIn("HP_0001945_label", unit_ids)
        self.assertIn("HP_0001945_definition", unit_ids)

    def test_round_trip_through_parse_keeps_non_hp_ids(self):
        """Ids of any length written for Crowdin come back unchanged from `babelon parse`."""
        from xml.etree.ElementTree import SubElement, fromstring, tostring

        ontology_path = self.out("non-hp.obo")
        with open(ontology_path, "w") as handle:
            handle.write(NON_HP_OBO)

        xliff_path = self.out("crowdin.xliff")
        self.invoke(
            [
                "prepare-ontology-for-crowdin",
                "--oak-adapter",
                f"pronto:{ontology_path}",
                "--top-level-term",
                "MONDO:0000001",
                "-o",
                xliff_path,
            ]
        )

        # Stand in for Crowdin: give every unit a translated target.
        with open(xliff_path) as handle:
            root = fromstring(handle.read())
        for unit in root.findall("./file/body/trans-unit"):
            target = SubElement(unit, "target", {XML_LANG: "nl", "state": "translated"})
            target.text = f"nl {unit.findtext('source')}"
        with open(xliff_path, "wb") as handle:
            handle.write(tostring(root, "utf-8"))

        out_path = self.out("parsed.babelon.tsv")
        self.invoke(["parse", xliff_path, "-o", out_path])

        df = pd.read_csv(out_path, sep="\t")
        self.assertEqual(
            {
                ("MONDO:0000001", "rdfs:label"),
                ("MONDO:0005015", "rdfs:label"),
                ("MONDO:0005015", "IAO:0000115"),
                ("EX:1", "rdfs:label"),
            },
            set(zip(df["subject_id"], df["predicate_id"])),
        )


class TestTopLevelCli(unittest.TestCase):
    """Tests for the CLI group itself."""

    def setUp(self) -> None:
        """Set up a runner."""
        self.runner = CliRunner()

    def _levels_after(self, flags, logger_names=("",)):
        """Invoke the CLI with each flag set and return the resulting logger levels."""
        import logging

        loggers = [logging.getLogger(name) for name in logger_names]
        original = [logger.level for logger in loggers]
        try:
            levels = []
            for args in flags:
                self.runner.invoke(babelon, [*args, "example"])
                levels.append(tuple(logger.level for logger in loggers))
        finally:
            for logger, level in zip(loggers, original):
                logger.setLevel(level)
        return levels

    def test_verbosity_flags_do_not_reduce_verbosity(self):
        """More -v never raises the log level."""
        levels = [level for (level,) in self._levels_after([[], ["-v"], ["-vv"], ["-vvv"]])]
        self.assertEqual(
            sorted(levels, reverse=True),
            levels,
            f"more -v should never raise the log level, got {levels}",
        )

    def test_verbosity_flags_map_to_levels(self):
        """No flag is WARNING, -v is INFO, -vv is DEBUG and -q is ERROR."""
        import logging

        levels = [level for (level,) in self._levels_after([[], ["-v"], ["-vv"], ["-q"]])]
        self.assertEqual([logging.WARNING, logging.INFO, logging.DEBUG, logging.ERROR], levels)

    def test_http_client_loggers_are_quiet_below_vvv(self):
        """The HTTP client libraries only log below WARNING with -vvv, and only errors with -q."""
        import logging

        names = ("httpx", "httpcore", "openai", "anthropic", "deepl")
        default, debug, all_logs, quiet = self._levels_after([[], ["-vv"], ["-vvv"], ["-q"]], names)
        self.assertEqual((logging.WARNING,) * len(names), default)
        self.assertEqual((logging.WARNING,) * len(names), debug)
        self.assertEqual((logging.NOTSET,) * len(names), all_logs)
        self.assertEqual((logging.ERROR,) * len(names), quiet)

    def test_help_lists_every_subcommand(self):
        """All registered subcommands are discoverable from --help."""
        result = self.runner.invoke(babelon, ["--help"])
        self.assertEqual(0, result.exit_code)
        for command in (
            "example",
            "merge",
            "parse",
            "prepare-ontology-for-crowdin",
            "prepare-translation",
            "translate",
            "convert",
            "statistics",
        ):
            self.assertIn(command, result.output)


if __name__ == "__main__":
    unittest.main()
