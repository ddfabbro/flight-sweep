"""The browser dev server must not share the desktop app's fare cache."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from flightsweep import cache
from scripts.dev import parse_args

ROOT = Path(__file__).resolve().parents[1]


class DevServerTests(unittest.TestCase):
    def test_default_cache_is_separate_from_the_desktop(self):
        args = parse_args([])
        self.assertNotEqual(args.cache, cache.DB)
        self.assertEqual(args.cache.parent, cache.DB.parent)
        self.assertEqual(parse_args(["--cache", "x.sqlite3"]).cache, Path("x.sqlite3"))

    def test_browser_app_uses_the_dev_cache(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "dev.sqlite3"
            printed = subprocess.check_output(
                [sys.executable, "-c", "import browser; print(browser.cache.DB)"],
                cwd=ROOT / "scripts",
                env={**os.environ, "FLIGHTSWEEP_DEV_CACHE": str(target)},
                text=True,
            )
            self.assertEqual(Path(printed.strip()), target)
