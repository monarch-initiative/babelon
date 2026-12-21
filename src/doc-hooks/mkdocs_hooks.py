"""MkDocs hooks for the Babelon documentation website."""

import re

# Click treats a line holding only a backspace character (written "\b" in a
# docstring) as a marker that stops it from rewrapping the next paragraph, which
# is how the CLI help keeps its examples readable. mkdocs-click copies those
# markers into the generated CLI reference, so they are removed from the HTML.
_CLICK_NO_WRAP_MARKER = re.compile(r"\x08[ \t]*\n?")


def on_page_markdown(markdown, page, **kwargs):
    """Hide the edit button on pages generated from the schema, not written in src/docs."""
    if page.file.src_uri.startswith("schema/"):
        page.edit_url = None
    return markdown


def on_page_content(html, **kwargs):
    """Drop Click's no-rewrap markers from the rendered page."""
    return _CLICK_NO_WRAP_MARKER.sub("", html)
