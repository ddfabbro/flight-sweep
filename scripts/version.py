"""Release only stable x.y.z increases relative to the pre-push master commit."""

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path


def parse(text):
    version = tomllib.loads(text)["project"]["version"]
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
        raise ValueError("Expected a stable version such as 0.1.1")
    return tuple(map(int, version.split(".")))


def release_version(before, current):
    new = parse(current)
    if before is None:
        return ".".join(map(str, new))
    old = parse(before)
    if new < old:
        raise ValueError("Version must not decrease")
    return ".".join(map(str, new)) if new > old else ""


if __name__ == "__main__":
    ref = sys.argv[1]
    if not re.fullmatch("[0-9a-f]{40}", ref):
        raise SystemExit("Invalid base commit")
    previous = None
    version = ""
    if ref != "0" * 40:
        target = f"{ref}:pyproject.toml"
        if subprocess.check_output(["git", "ls-tree", ref, "pyproject.toml"]):
            previous = subprocess.check_output(["git", "show", target]).decode()
        version = release_version(previous, Path("pyproject.toml").read_text(encoding="utf8"))
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as output:
        print(f"version={version}", file=output)
