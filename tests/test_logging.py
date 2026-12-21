"""Tests that importing babelon leaves the application's logging alone."""

import subprocess  # noqa: S404
import sys
import unittest

# Run in a fresh interpreter: the test process has already imported babelon and
# pytest installs its own handlers on the root logger.
CHECK_ROOT_LOGGER = """
import logging
root = logging.getLogger()
before = (root.level, list(root.handlers))
import babelon
import babelon.babelon_io
import babelon.cli
import babelon.parsers.xliff
import babelon.translate
import babelon.translation_profile
import babelon.utils
after = (root.level, list(root.handlers))
assert before == after, f"root logger changed on import: {before} -> {after}"
"""

# The module-level logging.info()/warning() helpers call basicConfig() on the
# root logger the first time they run, so library code must use its own logger.
CHECK_LIBRARY_LOG_CALL = """
import logging
root = logging.getLogger()
from babelon.utils import raise_for_bad_path
raise_for_bad_path(123)
assert root.handlers == [], f"library log call added root handlers: {root.handlers}"
"""


def _run(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
    )


class TestImportDoesNotConfigureLogging(unittest.TestCase):
    """Library imports must not touch the root logger."""

    def test_import_keeps_root_logger_level_and_handlers(self):
        """Importing every babelon module keeps the root level and handlers unchanged."""
        result = _run(CHECK_ROOT_LOGGER)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_library_log_call_does_not_configure_root_logger(self):
        """A log message from library code does not install a root handler."""
        result = _run(CHECK_LIBRARY_LOG_CALL)
        self.assertEqual(0, result.returncode, result.stderr)
