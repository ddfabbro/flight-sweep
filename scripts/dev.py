"""Run FlightSweep in a browser for development, without packaging the desktop app.

Rebuilds build/ui when frontend files change and restarts the service when Python files
change. Reload the page to pick up UI edits. Searches are live, so provider cooldowns apply.
"""

import argparse
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from notices import UI, write_notices

from flightsweep import cache


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8766, help="loopback port (default 8766)")
    parser.add_argument(
        "--cache",
        type=Path,
        default=cache.cache_root() / "FlightSweep" / "dev-fares.sqlite3",
        help="fare cache for this server, kept apart from the desktop app's cache",
    )
    parser.add_argument("--open", action="store_true", help="open the app in the default browser")
    parser.add_argument("--no-watch", action="store_true", help="build once and skip reloading")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    os.chdir(ROOT)
    node = shutil.which("node")
    if not node:
        sys.exit("Node.js is not on PATH. Install it as described in the README.")

    UI.mkdir(parents=True, exist_ok=True)
    build = [node, "frontend/build.js"]
    if args.no_watch:
        subprocess.run(build, check=True)
        watcher = None
    else:
        watcher = subprocess.Popen([*build, "--watch"], stdin=subprocess.PIPE)
    write_notices()

    # The reloaded service runs in a child process, so pass the cache path through the environment.
    os.environ["FLIGHTSWEEP_DEV_CACHE"] = str(args.cache.resolve())
    url = f"http://127.0.0.1:{args.port}/"
    print(f"FlightSweep dev server: {url}\nFare cache: {args.cache}", flush=True)
    if args.open:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    try:
        uvicorn.run(
            "browser:app",
            app_dir=str(ROOT / "scripts"),
            host="127.0.0.1",
            port=args.port,
            reload=not args.no_watch,
            reload_dirs=[str(ROOT / "src" / "flightsweep"), str(ROOT / "scripts")],
            log_level="info",
        )
    finally:
        if watcher:
            watcher.terminate()
            watcher.wait()


if __name__ == "__main__":
    main()
