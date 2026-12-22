"""Exercise the CI dependency policy without registry traffic."""

import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from scripts import check_dependencies as policy


class DependencyTests(unittest.TestCase):
    def test_maturity(self):
        now = datetime.now(UTC)
        with self.assertRaises(ValueError):
            policy.require_mature("new", (now - timedelta(days=7, hours=23)).isoformat())
        policy.require_mature("old", (now - timedelta(days=8)).isoformat())

    def test_direct_versions(self):
        policy.check_manifest()

    def test_mismatched_wheel_digest(self):
        artifact = {"url": "https://files.pythonhosted.org/demo.whl", "hash": "sha256:bad"}
        info = {"url": artifact["url"], "filename": "demo.whl", "digests": {"sha256": "good"}}
        with (
            patch.object(policy, "registry", return_value={"urls": [info]}),
            self.assertRaisesRegex(ValueError, "SHA-256"),
        ):
            policy.check_python(
                {
                    "name": "demo",
                    "version": "1",
                    "source": {"registry": "https://pypi.org/simple"},
                    "wheels": [artifact],
                }
            )

    def test_mismatched_npm_url(self):
        info = {"versions": {"1": {"dist": {"tarball": "https://registry.npmjs.org/example"}}}}
        with (
            patch.object(policy, "registry", return_value=info),
            self.assertRaisesRegex(ValueError, "tarball|Tarball"),
        ):
            policy.check_npm(
                ("node_modules/example", {"resolved": "https://example.org", "version": "1"})
            )
