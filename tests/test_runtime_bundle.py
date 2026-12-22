"""Ensure the portable payload and its manifest always describe the same files."""

import hashlib
import json
import os
import tempfile
import unittest
import zlib
from pathlib import Path

from scripts.runtime_bundle import bundle


class RuntimeTests(unittest.TestCase):
    def test_deterministic_stream_and_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "app"
            (source / "service").mkdir(parents=True)
            (source / "service/api").write_bytes(b"test")
            (source / "service/api").chmod(0o755)
            (source / "README").write_bytes(b"readme")
            paths = bundle(source, folder)
            manifest = json.loads(Path(paths["SWEEP_MANIFEST"]).read_bytes())
            self.assertEqual(list(manifest), ["README", "service", "service/api"])
            self.assertEqual(manifest["service/api"][:2], [4, hashlib.sha256(b"test").hexdigest()])
            if os.name != "nt":
                self.assertEqual(manifest["service/api"][2], 0o700)
            data = Path(paths["SWEEP_PAYLOAD"]).read_bytes()
            self.assertEqual(zlib.decompress(data), b"readmetest")
            bundle(source, folder)
            self.assertEqual(data, Path(paths["SWEEP_PAYLOAD"]).read_bytes())

    @unittest.skipIf(os.name == "nt", "Unix service symlinks")
    def test_external_links_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "app"
            source.mkdir()
            (folder / "outside").touch()
            (source / "alias").symlink_to("../outside")
            with self.assertRaises(ValueError):
                bundle(source, folder)
