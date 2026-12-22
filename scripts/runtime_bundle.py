"""Build a deterministic manifest and a single compressed stream in path order."""

import hashlib
import json
import os
import zlib
from pathlib import Path


def bundle(source: Path, output: Path):
    manifest = {}
    payload = output / "runtime.zlib"
    index = output / "runtime.json"
    compressor = zlib.compressobj(6)
    files = {p.relative_to(source).as_posix(): p for p in source.rglob("*")}
    with payload.open("wb") as stream:
        for name, path in sorted(files.items()):
            if path.is_symlink():
                target = os.readlink(path)
                if (
                    os.name == "nt"
                    or Path(target).is_absolute()
                    or not path.resolve(strict=True).is_relative_to(source.resolve())
                ):
                    raise ValueError(f"Unexpected link in service: {name}")
                manifest[name] = (0, target, 0)
            elif path.is_dir():
                manifest[name] = (0, "", 0)
            elif path.is_file():
                mode = 0o700 if path.stat().st_mode & 0o111 else 0o600
                digest = hashlib.sha256()
                with path.open("rb") as f:
                    while chunk := f.read(1024 * 1024):
                        digest.update(chunk)
                        stream.write(compressor.compress(chunk))
                manifest[name] = (path.stat().st_size, digest.hexdigest(), mode)
            else:
                raise ValueError(f"Unsupported runtime entry: {name}")
        stream.write(compressor.flush())
    index.write_bytes(json.dumps(manifest, separators=(",", ":")).encode())
    return {"SWEEP_PAYLOAD": str(payload.resolve()), "SWEEP_MANIFEST": str(index.resolve())}
