import runpy
import unittest
from pathlib import Path

release_version = runpy.run_path(str(Path("scripts/version.py")))["release_version"]


def project(version):
    return f'[project]\nversion = "{version}"'


class VersionTests(unittest.TestCase):
    def test_bootstrap_and_same_version(self):
        self.assertEqual(release_version(None, project("0.1.0")), "0.1.0")
        self.assertFalse(release_version(project("0.1.0"), project("0.1.0")))

    def test_bumps(self):
        self.assertEqual(release_version(project("0.1.0"), project("0.1.1")), "0.1.1")
        self.assertEqual(release_version(project("0.1.9"), project("0.1.10")), "0.1.10")

    def test_reject_regression_and_bad_format(self):
        for value in ("0.0.9", "0.1", "0.1.2+build", "v1.2.3"):
            with self.assertRaises(ValueError):
                release_version(project("0.1.0"), project(value))
