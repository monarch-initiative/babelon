# Maintainer notes

## Make a release

Create a release on GitHub with a tag such as `v0.3.7`. The `Publish Python Package`
workflow (`.github/workflows/pypi-publish.yml`) builds the package with the version from the
tag and publishes it to PyPI.

## Change the schema

Edit `src/babelon/schema/babelon.yaml`, then regenerate the derived files:

```bash
poetry install
poetry run make all
cp python/babelon.py src/babelon/dataclasses.py
```

## Documentation website

The website is built with MkDocs from `src/docs/` and deployed to GitHub Pages by
`.github/workflows/deploy-docs.yml` on every push to `main`. It uses the workflow's own
`GITHUB_TOKEN`; no secret is needed. To build it locally:

```bash
poetry install --with docs
make docserve
```

`docs/` is a build directory assembled by `make gendoc`; do not add it to git. See
[Contributing](https://monarch-initiative.github.io/babelon/about/contributing/) for details.
