"""Run Python and browser tests with an isolated API, cache and port."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from browser import app

from flightsweep import cache, server
from flightsweep.desktop import local_server


def offline(*args, **kwargs):
    raise RuntimeError("Network lookups are disabled in the test server")


if __name__ == "__main__":
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], check=True)
    server.matched_fares = offline
    with TemporaryDirectory() as tmp, local_server(app) as url:
        cache.DB = Path(tmp) / "test.db"
        files = sorted(str(path) for path in Path("tests/ui").glob("*.test.js"))
        result = subprocess.run(
            ["node", "--test", "--test-concurrency=1", *files],
            check=False,
            env={**os.environ, "FLIGHTSWEEP_TEST_URL": url},
        )
        sys.exit(result.returncode)
