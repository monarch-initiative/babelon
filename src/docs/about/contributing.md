# Contributing

Bug reports, feature requests and questions about the standard go to the
[issue tracker](https://github.com/monarch-initiative/babelon/issues). Please describe the
steps that reproduce a problem, what you expected, and what happened instead. Changes to the
format itself are discussed in issues before they are made.

## Set up a development environment

```bash
git clone https://github.com/monarch-initiative/babelon.git
cd babelon
poetry install
```

## Run the checks

These are the checks CI runs on every pull request:

```bash
poetry run tox -e lint    # black and ruff
poetry run tox -e py      # the test suite
```

`poetry run tox -e lint-fix` applies the formatting fixes.

## Change the schema

The schema, `src/babelon/schema/babelon.yaml`, is the source of truth. After editing it,
regenerate the derived files:

```bash
make all          # Python, JSON Schema, OWL, ShEx, GraphQL and CSV versions of the schema
cp python/babelon.py src/babelon/dataclasses.py
```

The toolkit uses the Python data classes in `src/babelon/dataclasses.py`, a copy of
`python/babelon.py`. Never edit the generated files by hand.

## Work on this website

The pages are Markdown files in `src/docs/`. The site is built with
[MkDocs](https://www.mkdocs.org/) and the
[Material](https://squidfunk.github.io/mkdocs-material/) theme:

```bash
poetry install --with docs
make docserve     # builds docs/ and serves the site on http://127.0.0.1:8000/babelon/
make docs-build   # the strict build that CI runs
```

`make gendoc` copies `src/docs/` into `docs/` and adds the schema reference, generated from
the LinkML schema with `gen-doc`. The command line reference is generated from the Click
commands in `src/babelon/cli.py`, and the Python API reference from the docstrings. `docs/`
is a build directory: edit `src/docs/` instead.

The site is deployed to GitHub Pages by the `Deploy documentation` workflow on every push to
`main`.

## Make a release

Create a release on GitHub with a tag such as `v0.3.7`. The `Publish Python Package` workflow
builds the package with the version from the tag and publishes it to PyPI.
