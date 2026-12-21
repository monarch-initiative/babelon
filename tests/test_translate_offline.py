"""Offline tests for the translation backends and the profile translation loop.

Everything here runs without network access or API keys: the concrete backends
are patched out, so the batching, retry, checkpointing and bookkeeping logic can
be exercised on every test run rather than only when a ``.env`` file is present.
"""

import json
import os
import unittest
from unittest import mock

import anthropic
import deepl
import pandas as pd

from babelon.translate import (
    AnthropicTranslator,
    DeepLTranslator,
    Translator,
    _get_translation_language,
    _is_equivalent_string,
    _is_legal_string,
    get_translator_model,
    translate_profile,
)
from tests.constants import _create_simple_example_for_testing, test_out_dir


def _rate_limit_error():
    """Build a real RateLimitError without depending on the SDK's vendored HTTP client."""
    response = mock.Mock(status_code=429)
    return anthropic.RateLimitError("rate limited", response=response, body=None)


def _connection_error():
    """Build a real APIConnectionError without touching the network."""
    return anthropic.APIConnectionError(request=mock.Mock())


def _anthropic_response(payload, stop_reason="end_turn"):
    """Fake a structured Claude response carrying ``payload`` as its text block."""
    block = mock.Mock()
    block.type = "text"
    block.text = json.dumps(payload) if not isinstance(payload, str) else payload
    response = mock.Mock()
    response.content = [block]
    response.stop_reason = stop_reason
    response.stop_details = None
    return response


class _RecordingTranslator(Translator):
    """A fake backend that records what it was asked to translate."""

    def __init__(self, batch_size=2, fixed=None):
        self.batch_calls = []
        self.single_calls = []
        self._batch_size = batch_size
        self._fixed = fixed or {}

    def model_name(self):
        """Return the unique name of the model."""
        return "recording-model"

    def translator_id(self):
        """Return the identifier recorded in the translator column."""
        return "test:recording"

    def batch_size(self):
        """Return the configured batch size."""
        return self._batch_size

    def translate(self, text, target_language):
        """Translate a single text."""
        self.single_calls.append((text, target_language))
        return self._fixed.get(text, f"{text}|{target_language}")

    def translate_batch(self, texts, target_language):
        """Translate a batch of texts."""
        self.batch_calls.append((list(texts), target_language))
        return [self._fixed.get(t, f"{t}|{target_language}") for t in texts]


class _ExplodingTranslator(_RecordingTranslator):
    """A fake backend that fails after ``succeed_for`` batches."""

    def __init__(self, succeed_for=1, batch_size=1):
        super().__init__(batch_size=batch_size)
        self._succeed_for = succeed_for

    def translate_batch(self, texts, target_language):
        """Translate a batch, blowing up once the quota of good batches is spent."""
        if len(self.batch_calls) >= self._succeed_for:
            raise RuntimeError("backend exploded")
        return super().translate_batch(texts, target_language)


class TestStringHelpers(unittest.TestCase):
    """Tests for the small string helpers used throughout translation."""

    def test_is_equivalent_string_ignores_case_punctuation_whitespace(self):
        """Normalisation folds case, punctuation and repeated whitespace."""
        self.assertTrue(_is_equivalent_string("Fever", "fever"))
        self.assertTrue(_is_equivalent_string("Fever.", "Fever"))
        self.assertTrue(_is_equivalent_string("Cardiac  arrest", "cardiac arrest"))
        self.assertTrue(_is_equivalent_string(" Fever ", "Fever"))
        self.assertTrue(_is_equivalent_string("Abnormal, gait", "abnormal gait"))

    def test_is_equivalent_string_still_distinguishes_real_differences(self):
        """Normalisation does not collapse genuinely different terms."""
        self.assertFalse(_is_equivalent_string("Fever", "Stroke"))
        self.assertFalse(_is_equivalent_string("Absent thumb", "Thumb"))

    def test_is_legal_string(self):
        """Only non-empty, non-nan strings count as a real translation."""
        self.assertTrue(_is_legal_string("Fieber"))
        self.assertFalse(_is_legal_string(""))
        self.assertFalse(_is_legal_string("nan"))
        self.assertFalse(_is_legal_string("NaN"))
        self.assertFalse(_is_legal_string(None))
        self.assertFalse(_is_legal_string(float("nan")))
        self.assertFalse(_is_legal_string(3))

    def test_get_translation_language_prefers_row_value(self):
        """A per-row language wins over the run-wide default."""
        self.assertEqual("nl", _get_translation_language("nl", "de"))
        self.assertEqual("de", _get_translation_language("", "de"))
        self.assertEqual("de", _get_translation_language(None, "de"))
        self.assertEqual("de", _get_translation_language("nan", "de"))
        self.assertEqual("de", _get_translation_language(float("nan"), "de"))


class TestGetTranslatorModel(unittest.TestCase):
    """Tests for resolving a model string to a backend."""

    def setUp(self) -> None:
        """Set up the test case."""
        self.env = mock.patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "test", "DEEPL_API_KEY": "test", "ANTHROPIC_API_KEY": "test"},
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_resolves_claude_aliases_and_ids(self):
        """'claude', 'anthropic' and any claude-* id map to the Anthropic backend."""
        for model in ("claude", "anthropic", "claude-sonnet-5", "claude-opus-5"):
            self.assertIsInstance(get_translator_model(model), AnthropicTranslator)

    def test_claude_model_id_is_passed_through_verbatim(self):
        """A future Claude id is forwarded to the backend unchanged."""
        translator = get_translator_model("claude-something-not-invented-yet")
        self.assertEqual("claude-something-not-invented-yet", translator.model_name())

    def test_claude_alias_uses_the_default_model(self):
        """The bare alias picks the configured default rather than an empty id."""
        self.assertEqual("claude-sonnet-5", get_translator_model("claude").model_name())

    def test_resolves_deepl(self):
        """'deepl' maps to the DeepL backend."""
        with mock.patch.object(deepl, "DeepLClient"):
            self.assertIsInstance(get_translator_model("deepl"), DeepLTranslator)

    def test_unknown_model_raises_value_error(self):
        """An unresolvable model string is rejected."""
        with mock.patch("babelon.translate.llm.get_model", side_effect=Exception("nope")):
            with self.assertRaises(ValueError):
                get_translator_model("definitely-not-a-model")


class TestTranslatorBaseClass(unittest.TestCase):
    """Tests for the default behaviour supplied by Translator."""

    def test_translate_batch_defaults_to_one_call_per_text(self):
        """A backend with no batch endpoint still satisfies the batch interface."""

        class _Simple(Translator):
            def model_name(self):
                return "simple"

            def translate(self, text, target_language):
                return f"{text}-{target_language}"

        translator = _Simple()
        self.assertEqual(["a-de", "b-de"], translator.translate_batch(["a", "b"], "de"))

    def test_default_batch_size_is_one(self):
        """The conservative default keeps non-batching backends correct."""
        self.assertEqual(1, _RecordingTranslator(batch_size=1).batch_size())

    def test_default_translator_id_is_the_shared_wikidata_id(self):
        """Existing backends keep emitting the historical translator id."""

        class _Simple(Translator):
            def model_name(self):
                return "simple"

            def translate(self, text, target_language):
                return text

        self.assertEqual("wikidata:Q116709136", _Simple().translator_id())

    def test_translate_is_abstract(self):
        """The base class refuses to translate on its own."""
        with self.assertRaises(NotImplementedError):
            Translator().translate("fever", "de")


class TestAnthropicTranslator(unittest.TestCase):
    """Tests for the Claude backend with the SDK patched out."""

    def setUp(self) -> None:
        """Set up the test case with a patched Anthropic client."""
        patcher = mock.patch("babelon.translate.anthropic.Anthropic")
        self.client_cls = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = self.client_cls.return_value
        self.translator = AnthropicTranslator()

    def test_translator_id_records_the_model(self):
        """The translator column distinguishes which Claude model was used."""
        self.assertEqual("anthropic:claude-sonnet-5", self.translator.translator_id())
        self.assertEqual(
            "anthropic:claude-opus-5", AnthropicTranslator("claude-opus-5").translator_id()
        )

    def test_default_and_custom_batch_size(self):
        """Batch size defaults to the module constant and can be overridden."""
        self.assertEqual(40, self.translator.batch_size())
        self.assertEqual(7, AnthropicTranslator(batch_size=7).batch_size())

    def test_empty_batch_short_circuits_without_calling_the_api(self):
        """Translating nothing costs nothing."""
        self.assertEqual([], self.translator.translate_batch([], "de"))
        self.client.messages.create.assert_not_called()

    def test_translate_batch_returns_translations_in_input_order(self):
        """Results are mapped back onto the batch by index."""
        self.client.messages.create.return_value = _anthropic_response(
            {"translations": [{"n": 0, "translation": "Fieber"}, {"n": 1, "translation": "Hirn"}]}
        )
        self.assertEqual(["Fieber", "Hirn"], self.translator.translate_batch(["a", "b"], "de"))

    def test_translate_batch_realigns_out_of_order_responses(self):
        """A model that answers out of order is still mapped correctly."""
        self.client.messages.create.return_value = _anthropic_response(
            {"translations": [{"n": 1, "translation": "zwei"}, {"n": 0, "translation": "eins"}]}
        )
        self.assertEqual(["eins", "zwei"], self.translator.translate_batch(["a", "b"], "de"))

    def test_missing_entries_become_empty_strings(self):
        """A skipped term yields an empty translation, leaving the row for a later run."""
        self.client.messages.create.return_value = _anthropic_response(
            {"translations": [{"n": 0, "translation": "eins"}]}
        )
        self.assertEqual(["eins", "", ""], self.translator.translate_batch(["a", "b", "c"], "de"))

    def test_malformed_json_yields_empty_translations(self):
        """An unparseable response degrades to empty results rather than crashing."""
        self.client.messages.create.return_value = _anthropic_response("not json at all")
        self.assertEqual(["", ""], self.translator.translate_batch(["a", "b"], "de"))

    def test_response_without_translations_key_yields_empty_translations(self):
        """A structurally wrong response is handled like a malformed one."""
        self.client.messages.create.return_value = _anthropic_response({"something_else": []})
        self.assertEqual(["", ""], self.translator.translate_batch(["a", "b"], "de"))

    def test_malformed_entries_are_ignored(self):
        """Entries missing the expected keys do not derail the whole batch."""
        self.client.messages.create.return_value = _anthropic_response(
            {"translations": [{"n": 0, "translation": "eins"}, {"oops": True}, "junk"]}
        )
        self.assertEqual(["eins", ""], self.translator.translate_batch(["a", "b"], "de"))

    def test_refusal_returns_empty_translations(self):
        """A refused batch does not raise and does not invent translations."""
        self.client.messages.create.return_value = _anthropic_response(
            {"translations": []}, stop_reason="refusal"
        )
        self.assertEqual(["", ""], self.translator.translate_batch(["a", "b"], "de"))

    def test_translate_delegates_to_translate_batch(self):
        """The single-text path reuses the batch implementation."""
        self.client.messages.create.return_value = _anthropic_response(
            {"translations": [{"n": 0, "translation": "Fieber"}]}
        )
        self.assertEqual("Fieber", self.translator.translate("fever", "de"))

    def test_transient_error_is_retried_then_succeeds(self):
        """A rate limit is retried rather than failing the run."""
        self.client.messages.create.side_effect = [
            _rate_limit_error(),
            _connection_error(),
            _anthropic_response({"translations": [{"n": 0, "translation": "Fieber"}]}),
        ]
        with mock.patch("babelon.translate.time.sleep") as sleep:
            self.assertEqual(["Fieber"], self.translator.translate_batch(["fever"], "de"))
        self.assertEqual(3, self.client.messages.create.call_count)
        self.assertEqual(2, sleep.call_count)

    def test_backoff_grows_and_is_capped(self):
        """Successive retries wait longer, but never beyond the configured ceiling."""
        self.client.messages.create.side_effect = _rate_limit_error()
        with mock.patch("babelon.translate.time.sleep") as sleep:
            with self.assertRaises(anthropic.RateLimitError):
                self.translator.translate_batch(["fever"], "de")
        waits = [call.args[0] for call in sleep.call_args_list]
        self.assertEqual(sorted(waits), waits, "backoff should be non-decreasing")
        self.assertLessEqual(max(waits), 60)

    def test_exhausted_retries_reraise_the_last_error(self):
        """Once retries run out the caller sees the real API error."""
        self.client.messages.create.side_effect = _rate_limit_error()
        with mock.patch("babelon.translate.time.sleep"):
            with self.assertRaises(anthropic.RateLimitError):
                self.translator.translate_batch(["fever"], "de")
        self.assertEqual(5, self.client.messages.create.call_count)

    def test_non_transient_errors_are_not_retried(self):
        """A bad request fails immediately instead of burning retries."""
        self.client.messages.create.side_effect = ValueError("bad request")
        with mock.patch("babelon.translate.time.sleep") as sleep:
            with self.assertRaises(ValueError):
                self.translator.translate_batch(["fever"], "de")
        self.assertEqual(1, self.client.messages.create.call_count)
        sleep.assert_not_called()


class TestDeepLTranslator(unittest.TestCase):
    """Tests for the DeepL backend with the SDK patched out."""

    def setUp(self) -> None:
        """Set up the test case with a patched DeepL client."""
        env = mock.patch.dict(os.environ, {"DEEPL_API_KEY": "test"})
        env.start()
        self.addCleanup(env.stop)
        patcher = mock.patch("babelon.translate.deepl.DeepLClient")
        self.client_cls = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = self.client_cls.return_value
        self.translator = DeepLTranslator()

    def test_model_name(self):
        """The DeepL backend reports a stable model name."""
        self.assertEqual("DeepL", self.translator.model_name())

    def test_language_code_is_upper_cased_for_the_api(self):
        """DeepL expects upper-case target languages."""
        self.client.translate_text.return_value = mock.Mock(text="Fieber")
        self.translator.translate("fever", "de")
        self.assertEqual("DE", self.client.translate_text.call_args.kwargs["target_lang"])

    def test_empty_result_returns_empty_string(self):
        """An empty translation is passed through rather than retried."""
        self.client.translate_text.return_value = mock.Mock(text="")
        self.assertEqual("", self.translator.translate("fever", "de"))
        self.assertEqual(1, self.client.translate_text.call_count)

    def test_too_many_requests_is_retried_then_succeeds(self):
        """Throttling is retried, which is what makes large batches survivable."""
        self.client.translate_text.side_effect = [
            deepl.exceptions.TooManyRequestsException("slow down"),
            mock.Mock(text="Fieber"),
        ]
        with mock.patch("babelon.translate.time.sleep") as sleep:
            self.assertEqual("Fieber", self.translator.translate("fever", "de"))
        self.assertEqual(1, sleep.call_count)

    def test_connection_errors_are_retried(self):
        """A dropped connection is transient and retried."""
        self.client.translate_text.side_effect = [
            deepl.exceptions.ConnectionException("boom"),
            mock.Mock(text="Fieber"),
        ]
        with mock.patch("babelon.translate.time.sleep"):
            self.assertEqual("Fieber", self.translator.translate("fever", "de"))

    def test_exhausted_retries_reraise(self):
        """Persistent throttling surfaces to the caller after the retry budget."""
        self.client.translate_text.side_effect = deepl.exceptions.TooManyRequestsException("no")
        with mock.patch("babelon.translate.time.sleep"):
            with self.assertRaises(deepl.exceptions.TooManyRequestsException):
                self.translator.translate("fever", "de")
        self.assertEqual(8, self.client.translate_text.call_count)

    def test_quota_errors_are_not_retried(self):
        """A quota failure will not fix itself, so it propagates immediately."""
        self.client.translate_text.side_effect = deepl.exceptions.QuotaExceededException("spent")
        with mock.patch("babelon.translate.time.sleep") as sleep:
            with self.assertRaises(deepl.exceptions.QuotaExceededException):
                self.translator.translate("fever", "de")
        self.assertEqual(1, self.client.translate_text.call_count)
        sleep.assert_not_called()

    def test_authorization_errors_are_not_retried(self):
        """A bad API key fails fast rather than retrying eight times."""
        self.client.translate_text.side_effect = deepl.exceptions.AuthorizationException("bad key")
        with mock.patch("babelon.translate.time.sleep"):
            with self.assertRaises(deepl.exceptions.AuthorizationException):
                self.translator.translate("fever", "de")
        self.assertEqual(1, self.client.translate_text.call_count)


class TestTranslateProfile(unittest.TestCase):
    """Tests for the profile-level translation loop, using a fake backend."""

    def _run(self, df, translator, **kwargs):
        """Run translate_profile with a patched backend."""
        with mock.patch("babelon.translate.get_translator_model", return_value=translator):
            return translate_profile(babelon_df=df, **kwargs)

    def test_untranslated_rows_are_translated_and_existing_ones_kept(self):
        """Only rows without a usable translation are sent to the backend."""
        df = _create_simple_example_for_testing()
        translator = _RecordingTranslator()
        out = self._run(df, translator, language_code="de")

        self.assertEqual("Fieber", out.at[0, "translation_value"])
        self.assertTrue(out.at[1, "translation_value"].endswith("|de"))
        sent = [text for texts, _ in translator.batch_calls for text in texts]
        self.assertEqual(1, len(sent))
        self.assertIn("Sudden impairment", sent[0])

    def test_update_existing_retranslates_everything(self):
        """update_existing=True overrides rows that already have a translation."""
        df = _create_simple_example_for_testing()
        translator = _RecordingTranslator()
        out = self._run(df, translator, language_code="de", update_existing=True)

        sent = [text for texts, _ in translator.batch_calls for text in texts]
        self.assertEqual(2, len(sent))
        self.assertEqual("Fever|de", out.at[0, "translation_value"])

    def test_translation_metadata_is_recorded(self):
        """Every translated row gets provenance columns filled in."""
        df = _create_simple_example_for_testing()
        translator = _RecordingTranslator()
        out = self._run(df, translator, language_code="de", update_existing=True)

        self.assertEqual("test:recording", out.at[0, "translator"])
        self.assertEqual("ALGORITHM", out.at[0, "translator_expertise"])
        self.assertEqual("recording-model", out.at[0, "comment"])
        self.assertEqual("CANDIDATE", out.at[0, "translation_status"])
        self.assertRegex(out.at[0, "translation_date"], r"^\d{4}-\d{2}-\d{2}$")

    def test_input_dataframe_is_not_mutated(self):
        """translate_profile works on a copy."""
        df = _create_simple_example_for_testing()
        before = df.copy()
        self._run(df, _RecordingTranslator(), language_code="de", update_existing=True)
        pd.testing.assert_frame_equal(before, df)

    def test_rows_are_chunked_by_batch_size(self):
        """The backend's batch size controls how many terms go per request."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": f"term {i}",
                    "subject_id": f"HP:{i:07d}",
                    "predicate_id": "rdfs:label",
                    "translation_language": "de",
                    "translation_value": "",
                    "translation_status": "NOT_TRANSLATED",
                }
                for i in range(5)
            ]
        )
        translator = _RecordingTranslator(batch_size=2)
        self._run(df, translator, language_code="de")
        self.assertEqual([2, 2, 1], [len(texts) for texts, _ in translator.batch_calls])

    def test_rows_are_grouped_by_target_language(self):
        """A batch only ever carries one target language."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": f"term {i}",
                    "subject_id": f"HP:{i:07d}",
                    "predicate_id": "rdfs:label",
                    "translation_language": lang,
                    "translation_value": "",
                    "translation_status": "NOT_TRANSLATED",
                }
                for i, lang in enumerate(["de", "nl", "de", "nl"])
            ]
        )
        translator = _RecordingTranslator(batch_size=10)
        self._run(df, translator, language_code="de")

        languages = [lang for _, lang in translator.batch_calls]
        self.assertEqual({"de", "nl"}, set(languages))
        self.assertEqual(2, len(translator.batch_calls))
        for texts, _ in translator.batch_calls:
            self.assertEqual(2, len(texts))

    def test_rows_without_source_value_are_skipped(self):
        """A row with nothing to translate is left alone."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": "",
                    "subject_id": "HP:0000001",
                    "predicate_id": "rdfs:label",
                    "translation_language": "de",
                    "translation_value": "",
                    "translation_status": "NOT_TRANSLATED",
                }
            ]
        )
        translator = _RecordingTranslator()
        self._run(df, translator, language_code="de")
        self.assertEqual([], translator.batch_calls)

    def test_checkpoint_file_is_written(self):
        """Progress is persisted to the checkpoint path."""
        df = _create_simple_example_for_testing()
        path = str(test_out_dir / "checkpoint_success.babelon.tsv")
        if os.path.exists(path):
            os.remove(path)

        self._run(df, _RecordingTranslator(), language_code="de", checkpoint_path=path)

        self.assertTrue(os.path.exists(path))
        written = pd.read_csv(path, sep="\t")
        self.assertEqual(2, len(written))
        self.assertEqual("Fieber", written.at[0, "translation_value"])

    def test_partial_progress_survives_a_backend_failure(self):
        """When the backend dies mid-run, completed rows are already on disk."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": f"term {i}",
                    "subject_id": f"HP:{i:07d}",
                    "predicate_id": "rdfs:label",
                    "translation_language": "de",
                    "translation_value": "",
                    "translation_status": "NOT_TRANSLATED",
                }
                for i in range(3)
            ]
        )
        path = str(test_out_dir / "checkpoint_failure.babelon.tsv")
        if os.path.exists(path):
            os.remove(path)

        with self.assertRaises(RuntimeError):
            self._run(
                df,
                _ExplodingTranslator(succeed_for=1, batch_size=1),
                language_code="de",
                checkpoint_path=path,
            )

        written = pd.read_csv(path, sep="\t")
        self.assertEqual("term 0|de", written.at[0, "translation_value"])
        self.assertEqual("CANDIDATE", written.at[0, "translation_status"])
        self.assertTrue(pd.isna(written.at[1, "translation_value"]))

    def test_no_checkpoint_path_writes_nothing(self):
        """Without a checkpoint path the function stays purely in memory."""
        df = _create_simple_example_for_testing()
        before = set(os.listdir(test_out_dir))
        self._run(df, _RecordingTranslator(), language_code="de")
        self.assertEqual(before, set(os.listdir(test_out_dir)))


class TestOpenAITranslator(unittest.TestCase):
    """Tests for the OpenAI backend with the llm library patched out."""

    def setUp(self) -> None:
        """Set up the test case with a patched llm model."""
        env = mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test"})
        env.start()
        self.addCleanup(env.stop)
        patcher = mock.patch("babelon.translate.llm.get_model")
        self.get_model = patcher.start()
        self.addCleanup(patcher.stop)
        self.model = self.get_model.return_value
        self.model.model_id = "gpt-4o"

    def test_model_name_reports_the_resolved_model(self):
        """The backend reports the id the llm library resolved."""
        from babelon.translate import OpenAITranslator

        self.assertEqual("gpt-4o", OpenAITranslator().model_name())

    def test_translate_returns_the_model_response(self):
        """A successful call returns the model's text."""
        from babelon.translate import OpenAITranslator

        self.model.prompt.return_value.text.return_value = "Fieber"
        self.assertEqual("Fieber", OpenAITranslator().translate("fever", "de"))

    def test_prompt_carries_the_text_and_language(self):
        """Both the term and the target language reach the model."""
        from babelon.translate import OpenAITranslator

        self.model.prompt.return_value.text.return_value = "Fieber"
        OpenAITranslator().translate("fever", "de")
        prompt = self.model.prompt.call_args.args[0]
        self.assertIn("fever", prompt)
        self.assertIn("de", prompt)

    @unittest.expectedFailure
    def test_translate_does_not_silence_the_root_logger(self):
        """KNOWN BUG: the backend pins the root logger to CRITICAL and never restores it.

        ``OpenAITranslator.translate`` calls
        ``logging.getLogger().setLevel(logging.CRITICAL)`` on every invocation
        with no save/restore, so after the first translation all logging in the
        process is dead -- including the warnings ``translate_profile`` and
        ``prepare_translation_for_ontology`` emit about skipped rows. Remove this
        expectation once the level is scoped or removed.
        """
        import logging

        from babelon.translate import OpenAITranslator

        self.model.prompt.return_value.text.return_value = "Fieber"
        original = logging.getLogger().getEffectiveLevel()
        try:
            # Pin a known, non-CRITICAL level so the assertion cannot pass by accident
            # just because an earlier test already silenced the root logger.
            logging.getLogger().setLevel(logging.WARNING)
            OpenAITranslator().translate("fever", "de")
            self.assertEqual(logging.WARNING, logging.getLogger().getEffectiveLevel())
        finally:
            logging.getLogger().setLevel(original)

    @unittest.expectedFailure
    def test_api_failure_is_not_reported_as_an_empty_translation(self):
        """KNOWN BUG: any exception becomes an empty string, indistinguishable from success.

        ``translate`` catches bare ``Exception`` and returns ``""``, so a network
        outage or an auth failure looks exactly like "this term has no
        translation" and the row is silently left blank. Remove this expectation
        once failures are surfaced to the caller.
        """
        from babelon.translate import OpenAITranslator

        self.model.prompt.side_effect = RuntimeError("API is down")
        with self.assertRaises(RuntimeError):
            OpenAITranslator().translate("fever", "de")


class TestProfileLanguageAndFailures(unittest.TestCase):
    """Tests for the language fallback and failed rows in the profile translation loop."""

    def _run(self, df, translator, **kwargs):
        """Run translate_profile with a patched backend."""
        with mock.patch("babelon.translate.get_translator_model", return_value=translator):
            return translate_profile(babelon_df=df, **kwargs)

    def test_missing_translation_language_falls_back_to_the_default(self):
        """A row without translation_language is translated into language_code."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": "Fever",
                    "subject_id": "HP:0001945",
                    "predicate_id": "rdfs:label",
                    "translation_language": None,
                    "translation_value": "",
                    "translation_status": "NOT_TRANSLATED",
                }
            ]
        )
        translator = _RecordingTranslator()
        out = self._run(df, translator, language_code="de")

        self.assertEqual(["de"], [lang for _, lang in translator.batch_calls])
        self.assertEqual("de", out.at[0, "translation_language"])
        self.assertEqual("Fever|de", out.at[0, "translation_value"])

    def test_missing_translation_language_read_from_tsv_falls_back(self):
        """An empty translation_language cell in a TSV (read as NaN) uses language_code.

        Empty cells of a row whose translation fails stay empty and are not written as "nan".
        """
        path = str(test_out_dir / "missing_language.babelon.tsv")
        with open(path, "w") as f:
            f.write(
                "source_language\tsource_value\tsubject_id\tpredicate_id\t"
                "translation_language\ttranslation_value\ttranslation_status\n"
                "en\tFever\tHP:0001945\trdfs:label\t\t\tNOT_TRANSLATED\n"
                "en\tStroke\tHP:0001297\trdfs:label\t\t\tNOT_TRANSLATED\n"
            )
        df = pd.read_csv(path, sep="\t")
        translator = _RecordingTranslator(fixed={"Stroke": ""})
        with self.assertLogs(level="WARNING"):
            out = self._run(df, translator, language_code="nl")

        self.assertEqual([(["Fever", "Stroke"], "nl")], translator.batch_calls)
        self.assertEqual("nl", out.at[0, "translation_language"])
        self.assertEqual("Fever|nl", out.at[0, "translation_value"])
        self.assertEqual("", out.at[1, "translation_language"])
        self.assertEqual("", out.at[1, "translation_value"])
        self.assertEqual("NOT_TRANSLATED", out.at[1, "translation_status"])

    def test_none_translation_value_is_translated(self):
        """A translation_value of None is missing, not an existing translation "None"."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": "Fever",
                    "subject_id": "HP:0001945",
                    "predicate_id": "rdfs:label",
                    "translation_language": "de",
                    "translation_value": None,
                    "translation_status": "NOT_TRANSLATED",
                }
            ]
        )
        translator = _RecordingTranslator()
        out = self._run(df, translator, language_code="de")

        self.assertEqual([(["Fever"], "de")], translator.batch_calls)
        self.assertEqual("Fever|de", out.at[0, "translation_value"])

    def test_missing_source_value_is_skipped(self):
        """A row with an empty or missing source_value is never sent as "nan"."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": source_value,
                    "subject_id": f"HP:{i:07d}",
                    "predicate_id": "rdfs:label",
                    "translation_language": "de",
                    "translation_value": "",
                    "translation_status": "NOT_TRANSLATED",
                }
                for i, source_value in enumerate([None, float("nan"), "", "Fever"])
            ]
        )
        translator = _RecordingTranslator(batch_size=10)
        with self.assertLogs(level="WARNING") as logs:
            out = self._run(df, translator, language_code="de")

        self.assertEqual([(["Fever"], "de")], translator.batch_calls)
        for index in range(3):
            self.assertEqual("NOT_TRANSLATED", out.at[index, "translation_status"])
        self.assertEqual(3, sum("No source_value" in message for message in logs.output))

    def test_failed_translation_leaves_the_row_untouched(self):
        """A row the backend returns nothing for is not marked as a CANDIDATE translation."""
        df = pd.DataFrame(
            [
                {
                    "source_language": "en",
                    "source_value": source_value,
                    "subject_id": f"HP:{i:07d}",
                    "predicate_id": "rdfs:label",
                    "translation_language": "de",
                    "translation_value": "",
                    "translation_status": "NOT_TRANSLATED",
                }
                for i, source_value in enumerate(["Fever", "Stroke"])
            ]
        )
        translator = _RecordingTranslator(batch_size=2, fixed={"Stroke": ""})
        with self.assertLogs(level="WARNING") as logs:
            out = self._run(df, translator, language_code="de")

        self.assertEqual("CANDIDATE", out.at[0, "translation_status"])
        self.assertEqual("NOT_TRANSLATED", out.at[1, "translation_status"])
        self.assertEqual("", out.at[1, "translation_value"])
        self.assertNotEqual("ALGORITHM", out.at[1, "translator_expertise"])
        self.assertNotEqual("test:recording", out.at[1, "translator"])
        self.assertTrue(any("Stroke" in message for message in logs.output))


if __name__ == "__main__":
    unittest.main()
