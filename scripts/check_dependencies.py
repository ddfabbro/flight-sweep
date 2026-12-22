"""Verify public registry metadata before installing project dependencies in CI."""

import json
import re
import subprocess
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

AGE = timedelta(days=8)


def require_mature(name, timestamp):
    published = datetime.fromisoformat(timestamp)
    if datetime.now(UTC) - published < AGE:
        raise ValueError(f"{name} was published {timestamp}. Wait at least {AGE.days} days.")


def registry(url):
    for delay in (1, 3):
        try:
            with urlopen(url, timeout=20) as response:
                return json.load(response)
        except OSError:
            time.sleep(delay)
    with urlopen(url, timeout=20) as response:
        return json.load(response)


def check_python(package):
    name, version = package["name"], package["version"]
    if package["source"] != {"registry": "https://pypi.org/simple"}:
        raise ValueError(f"Unexpected source for {name}")
    data = registry(f"https://pypi.org/pypi/{quote(name, safe='')}/{quote(version, safe='')}/json")
    files = {item["url"]: item for item in data["urls"]}
    locked = list(package.get("wheels", []))
    if "sdist" in package:
        locked.append(package["sdist"])
    if not locked:
        raise ValueError(f"No locked artifacts for {name}")
    for artifact in locked:
        item = files[artifact["url"]]
        if artifact["hash"] != "sha256:" + item["digests"]["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {item['filename']}")
        require_mature(item["filename"], item["upload_time_iso_8601"])


def check_npm(entry):
    path, package = entry
    name = path.split("node_modules/")[-1]
    version = package["version"]
    data = registry("https://registry.npmjs.org/" + quote(name, safe=""))
    dist = data["versions"][version]["dist"]
    if (
        package["resolved"] != dist["tarball"]
        or not package["integrity"].startswith("sha512-")
        or package["integrity"] != dist["integrity"]
    ):
        raise ValueError(f"Tarball or SHA-512 mismatch for {name}@{version}")
    require_mature(f"{name}@{version}", data["time"][version])


def github(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


def check_actions():
    refs = set()
    for workflow in Path(".github/workflows").glob("*.y*ml"):
        for line in workflow.read_text(encoding="utf8").splitlines():
            use = re.match(r"^\s*(?:-\s+)?uses:\s*(.+)$", line)
            if not use or use[1].startswith("./"):
                continue
            match = re.fullmatch(r"([\w.-]+/[\w.-]+)@([a-f0-9]{40})\s+# (v[\d.]+)", use[1])
            if not match:
                raise ValueError(f"Expected a full action SHA and release tag in {line}")
            refs.add(match.groups())
    for action, sha, tag in sorted(refs):
        release = github(f"repos/{action}/releases/tags/{tag}")
        require_mature(f"{action}@{tag}", release["published_at"])
        if github(f"repos/{action}/commits/{tag}")["sha"] != sha:
            raise ValueError(f"Action SHA does not match {action}@{tag}")
    return len(refs)


def check_crate(package):
    name, version = package["name"], package["version"]
    if package.get("source") != "registry+https://github.com/rust-lang/crates.io-index":
        raise ValueError(f"Unexpected source for {name}")
    prefix = (
        str(len(name))
        if len(name) < 3
        else f"3/{name[0]}"
        if len(name) == 3
        else f"{name[:2]}/{name[2:4]}"
    )
    url = f"https://index.crates.io/{prefix}/{name}".lower()
    for delay in (1, 3, 0):
        try:
            with urlopen(url, timeout=30) as response:
                for line in response:
                    entry = json.loads(line)
                    if entry["vers"] != version:
                        continue
                    if package["checksum"] != entry["cksum"]:
                        raise ValueError(f"SHA-256 mismatch for {name}@{version}")
                    require_mature(f"{name}@{version}", entry["pubtime"])
                    return
        except OSError:
            if not delay:
                raise
            time.sleep(delay)
    raise ValueError(f"No matching registry entry for {name}@{version}")


def check_manifest():
    cargo = tomllib.loads(Path("src-tauri/Cargo.toml").read_text(encoding="utf8"))
    for group in [cargo, *cargo.get("target", {}).values()]:
        for kind in ["dependencies", "dev-dependencies", "build-dependencies"]:
            for name, spec in group.get(kind, {}).items():
                version = spec if isinstance(spec, str) else spec["version"]
                if not re.fullmatch(r"=\d+\.\d+\.\d+", version):
                    raise ValueError(f"Pin Rust requirement {name}")
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))
    groups = [
        project["project"]["dependencies"],
        project["build-system"]["requires"],
        *project["dependency-groups"].values(),
        *project["project"].get("optional-dependencies", {}).values(),
    ]
    for group in groups:
        for requirement in group:
            if not re.fullmatch(r"[\w.-]+==[\w.]+", requirement.split(";")[0].strip()):
                raise ValueError(f"Pin Python requirement {requirement}")
    manifest = json.loads(Path("package.json").read_text(encoding="utf8"))
    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        for name, version in manifest.get(section, {}).items():
            if not re.fullmatch(r"\d+\.\d+\.\d+", version):
                raise ValueError(f"Pin npm requirement {name}")


def main():
    check_manifest()
    packages = tomllib.loads(Path("uv.lock").read_text(encoding="utf8"))["package"]
    python = [p for p in packages if p["name"] != "flightsweep"]
    npm = json.loads(Path("package-lock.json").read_text(encoding="utf8"))["packages"]
    del npm[""]
    rust = tomllib.loads(Path("src-tauri/Cargo.lock").read_text(encoding="utf8"))["package"]
    crates = [p for p in rust if p["name"] != "flightsweep-desktop"]
    actions = check_actions()
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(check_python, python))
        list(pool.map(check_npm, npm.items()))
        list(pool.map(check_crate, crates))
    print(
        f"Verified {len(python)} Python packages, {len(npm)} npm packages, "
        f"{len(crates)} crates and {actions} actions."
    )


if __name__ == "__main__":
    main()
