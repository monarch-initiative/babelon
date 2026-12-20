# Translate with an LLM or DeepL

[`babelon translate`](../reference/cli.md#babelon-translate) fills the `translation_value`
column of a Babelon table with machine translations. It is meant for a first pass: every value
it writes is marked `CANDIDATE`, so it can be told apart from reviewed translations.

## Choose a backend

| `--model` | Backend | API key variable | Requests |
|-----------|---------|------------------|----------|
| `claude`, or a Claude model id such as `claude-sonnet-5` | [Anthropic Claude](https://docs.claude.com/en/docs/about-claude/models) | `ANTHROPIC_API_KEY` | 40 values per request |
| `gpt-4` (the default) | OpenAI `gpt-4o`, through the [`llm`](https://llm.datasette.io/) library | `OPENAI_API_KEY` | one per value |
| `gpt-3.5` | OpenAI `gpt-3.5-turbo` | `OPENAI_API_KEY` | one per value |
| any other `llm` model id, for example `gpt-4o-mini` | OpenAI, through `llm` | `OPENAI_API_KEY` | one per value |
| `deepl` | [DeepL](https://www.deepl.com/pro-api) | `DEEPL_API_KEY` | one per value |

`claude` uses `claude-sonnet-5`. The Claude backend sends values in batches, which makes a run
over a whole ontology much faster and cheaper, and it uses a prompt written for ontology terms:
it keeps the technical register, qualifiers such as "bilateral" or "decreased", and the noun
phrase shape of labels.

!!! note

    The Claude backend and the DeepL 2.x support are on the main branch but not yet in a PyPI
    release. Install from GitHub to use them, see [Install](../getting-started.md#install).

## Run a translation

Prepare a table of values to translate first, for example with
[`prepare-translation`](prepare-translation.md), then:

```bash
export ANTHROPIC_API_KEY="..."
babelon translate hp-de-not-translated.babelon.tsv \
  --model claude \
  --language-code de \
  -o hp-de-translated.babelon.tsv
```

For each row it translates, `translate` sets:

| Column | Value |
|--------|-------|
| `translation_value` | The machine translation. |
| `translation_status` | `CANDIDATE` |
| `translator_expertise` | `ALGORITHM` |
| `translator` | `anthropic:<model id>` for Claude, `wikidata:Q116709136` for the other backends. |
| `comment` | The model name, for example `claude-sonnet-5`, `gpt-4o` or `DeepL`. |
| `translation_date` | Today's date. |

Which rows are translated:

- Each row is translated into the language in its `translation_language` column.
- Rows that already have a `translation_value` are skipped, unless you pass
  `--update-existing true`.
- Rows without a `source_value` are skipped with a warning.

!!! warning "Fill `translation_language` on every row"

    `--language-code` is meant as the fallback for rows with an empty `translation_language`,
    but in the current version such rows are sent to the backend with the language `nan`
    instead. Tables made by `prepare-translation` always have the column filled.

A value the backend returns no translation for stays empty, although the row is still marked
`CANDIDATE`, and the next run picks it up again.

## Long runs

When `-o` is a file, `translate` writes the table to it after every batch. If the run stops,
for example because of a rate limit or a lost connection, the rows done so far are already on
disk. Run the command again on that output file: rows that have a translation are skipped, so
it continues where it stopped.

The Claude and DeepL backends retry rate-limit and connection errors with exponential backoff
before they give up. The OpenAI backend writes an empty translation for a value that fails.

## Review the results

Machine translations are candidates. To bring them into a profile, merge them with the
reviewed table, newer values first, see [Merge translation tables](merge.md):

```bash
babelon merge hp-de-preprocessed.babelon.tsv hp-de-translated.babelon.tsv \
  --update-translations true \
  -o hp-de.babelon.tsv
```

Reviewers can then change `translation_status` to `UNDER_REVIEW` or `OFFICIAL` and set
`translator` and `translator_expertise` for the rows they checked.

## From Python

```python
import pandas as pd

from babelon.translate import AnthropicTranslator, translate_profile

df = pd.read_csv("hp-de-not-translated.babelon.tsv", sep="\t")
translated = translate_profile(df, language_code="de", model="claude-sonnet-5")
translated.to_csv("hp-de-translated.babelon.tsv", sep="\t", index=False)

# Or use a backend directly
translator = AnthropicTranslator()
print(translator.translate_batch(["Fever", "Stroke"], "de"))
```

New backends subclass [`Translator`](../reference/python-api.md#babelon.translate.Translator)
and implement `translate`, and `translate_batch` and `batch_size` if the service can translate
many values per request.
