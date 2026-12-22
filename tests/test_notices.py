"""The About panel and distributed attribution file use the same package data."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import notices


class NoticeTests(unittest.TestCase):
    def test_offline_index_matches_packaged_notices(self):
        with TemporaryDirectory() as folder:
            ui = Path(folder)
            source = ui / "LICENSE.md"
            source.write_text("Example notice", encoding="utf8")
            item = notices.library("Rust", "example", "1.0", "MIT", [source])
            output = ui / "THIRD-PARTY.txt"
            with (
                patch.object(notices, "UI", ui),
                patch.object(notices, "python_libraries", return_value=[]),
                patch.object(notices, "frontend_libraries", return_value=[]),
                patch.object(notices, "rust_libraries", return_value=[item]),
                patch.object(notices, "revision", return_value=None),
            ):
                notices.write_notices(output)
            about = json.loads((ui / "about.json").read_text(encoding="utf8"))
            self.assertIsNone(about["commit"])
            self.assertTrue(about["version"])
            self.assertEqual(json.loads((ui / "libraries.json").read_text()), [item])
            self.assertIn("example 1.0 MIT", output.read_text())
            self.assertIn("Example notice", output.read_text())
