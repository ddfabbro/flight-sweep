"""Generate the offline About panel and its matching dependency notices."""

import importlib.metadata
import json
import platform
import sqlite3
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

UI = Path("build/ui")
LICENSE_FILES = ("LICENSE", "NOTICE", "COPYING")


def library(group, name, version, license_id, files):
    texts = [
        file.read_text(encoding="utf8", errors="replace").strip()
        for file in files
        if file.is_file() and file.name.upper().startswith(LICENSE_FILES)
    ]
    return {
        "group": group,
        "name": name,
        "version": version,
        "license": license_id or "",
        "text": "\n\n".join(texts),
    }


def python_libraries():
    root = Path(sys.base_prefix)
    yield library(
        "Runtime",
        "Python",
        platform.python_version(),
        "PSF-2.0",
        [root / "LICENSE.txt", root / "lib/python3.12/LICENSE.txt"],
    )
    yield library("Runtime", "SQLite", sqlite3.sqlite_version, "Public domain", [])
    for dist in importlib.metadata.distributions():
        if dist.name.lower() == "flightsweep":
            continue
        meta = dist.metadata
        license_id = meta.get("License-Expression") or meta.get("License", "")
        if len(license_id) > 80 or "\n" in license_id:
            license_id = ""
        files = (
            Path(dist.locate_file(f))
            for f in dist.files or []
            if f.name.upper().startswith(LICENSE_FILES)
        )
        yield library("Python", dist.name, dist.version, license_id, files)


def rust_libraries():
    triple = next(
        line.split()[1]
        for line in subprocess.check_output(["rustc", "-vV"], text=True).splitlines()
        if line.startswith("host:")
    )
    metadata = json.loads(
        subprocess.check_output(
            ["cargo", "metadata", "--locked", "--format-version", "1", "--filter-platform", triple],
            cwd="src-tauri",
        )
    )
    for package in metadata["packages"]:
        if package["source"]:
            root = Path(package["manifest_path"]).parent
            yield library(
                "Rust", package["name"], package["version"], package["license"], root.iterdir()
            )


def frontend_libraries():
    for name in ["svelte", "@lucide/svelte", "esm-env", "clsx", "devalue"]:
        root = Path("node_modules") / name
        package = json.loads((root / "package.json").read_text(encoding="utf8"))
        yield library("Interface", name, package["version"], package.get("license"), root.iterdir())


def revision():
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        changes = subprocess.check_output(["git", "status", "--porcelain"], text=True)
        return commit + (" (modified)" if changes else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def write_notices(path: Path | None = None):
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))["project"]
    info = {
        "version": project["version"],
        "license": project["license"],
        "platform": platform.system() + " " + platform.machine(),
        "built": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": revision(),
        "changes": Path("CHANGELOG.md").read_text(encoding="utf8"),
    }
    libraries = [*python_libraries(), *frontend_libraries()]
    if path is not None:
        libraries.extend(rust_libraries())
    libraries.sort(key=lambda item: (item["group"], item["name"].casefold(), item["version"]))
    if path is not None:
        with path.open("w", encoding="utf8") as out:
            for item in libraries:
                out.write("{name} {version} {license}\n{text}\n\n".format(**item))
    (UI / "about.json").write_text(json.dumps(info), encoding="utf8")
    (UI / "libraries.json").write_text(json.dumps(libraries), encoding="utf8")


if __name__ == "__main__":
    write_notices()
