"""Build a native Tauri shell and a private Python service on the target OS."""

import hashlib
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import tomllib
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import airportsdata
import resvg_py
from PIL import Image

from flightsweep import catalog

ROOT = Path(__file__).resolve().parents[1]
NAME = "FlightSweep"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
SYSTEM = {"win32": "windows", "darwin": "macos", "linux": "linux"}[sys.platform]
ARCH = {"amd64": "x86_64", "aarch64": "arm64"}.get(
    platform.machine().lower(), platform.machine().lower()
)
SUFFIX = ".exe" if SYSTEM == "windows" else ""
TARGET = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "src-tauri/target")).resolve()
PORTABLE = ROOT / "build" / "desktop"
DIST = ROOT / "dist"
PREFIX = f"{NAME}-{VERSION}-{SYSTEM}-{ARCH}"
APP = PORTABLE / "FlightSweep.app"
BIN = APP / "Contents/MacOS" if SYSTEM == "macos" else PORTABLE
EXE = BIN / (NAME + SUFFIX)


def resources():
    if not Path("build/ui/index.html").exists():
        raise SystemExit("Run npm run build first.")
    image = Image.open(
        BytesIO(resvg_py.svg_to_bytes(svg_path="assets/FlightSweep.svg", width=1024, height=1024))
    ).convert("RGBA")
    image.save("build/icon.ico")
    image.resize((256, 256), Image.Resampling.LANCZOS).save("build/icon.png")
    DIST.mkdir(exist_ok=True)
    BIN.mkdir(parents=True, exist_ok=True)
    if SYSTEM == "macos":
        assets = APP / "Contents/Resources"
        assets.mkdir(exist_ok=True)
        image.save(assets / "icon.icns")
        (APP / "Contents/Info.plist").write_bytes(
            plistlib.dumps(
                {
                    "CFBundleName": NAME,
                    "CFBundleExecutable": NAME,
                    "CFBundleIconFile": "icon.icns",
                    "CFBundleIdentifier": "org.flightsweep.desktop",
                    "CFBundlePackageType": "APPL",
                    "CFBundleShortVersionString": VERSION,
                    "CFBundleVersion": VERSION,
                    "NSHighResolutionCapable": True,
                }
            )
        )


def service():
    # Ship the airport catalog prebuilt. The service then starts without the airport tables.
    prebuilt = ROOT / "build/airports.json"
    prebuilt.write_bytes(catalog.encode(catalog.build()))
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--name",
            "flightsweep-api",
            "--specpath",
            "build",
            "--distpath",
            "build/api",
            "--paths",
            "src",
            "--hidden-import",
            "tzdata",
            "--add-data",
            f"{prebuilt}{os.pathsep}flightsweep",
            "--exclude-module",
            "airportsdata",
            "--collect-data",
            "certifi",
            "--collect-all",
            "curl_cffi",
            "--copy-metadata",
            "flights",
            "--hidden-import",
            "uvicorn.logging",
            # Only curl_cffi's command line and pydantic's debug printer use Rich. Through
            # Pygments it also pulls in Pillow, about 16 MB the service never loads.
            "--exclude-module",
            "rich",
            # cffi reaches setuptools only to compile extensions. curl_cffi ships compiled.
            "--exclude-module",
            "setuptools",
            "--exclude-module",
            "_distutils_hack",
            "--additional-hooks-dir",
            str(ROOT / "scripts/hooks"),
            "--log-level",
            "WARN",
            "src/flightsweep/__main__.py",
        ],
        check=True,
        env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(ROOT / "build/pyinstaller")},
    )

    internal = ROOT / "build/api/flightsweep-api/_internal"
    if not (internal / "flightsweep/airports.json").is_file():
        raise RuntimeError("The service bundle is missing the airport catalog")
    verify_timezones(internal / "tzdata/zoneinfo")


def verify_timezones(zones: Path):
    """Verify every airport zone in the distribution, without using host zone files."""
    required = {airport["tz"] for airport in airportsdata.load("IATA").values()}
    for key in sorted(required):
        with (zones / key).open("rb") as data:
            ZoneInfo.from_file(data, key=key)


def compile_bin(binary, dest, embedded=None, debug=False):
    env = {
        **os.environ,
        "TAURI_CONFIG": json.dumps({"version": VERSION}),
        "CARGO_TARGET_DIR": str(TARGET),
    }
    args = ["cargo", "build", "--locked", "--bin", binary]
    if not debug:
        args.append("--release")
    if embedded:
        args.extend(["--features", "bundled"])
        env.update(embedded, SWEEP_VERSION=VERSION)
    subprocess.run(args, cwd="src-tauri", env=env, check=True)
    profile = TARGET / ("debug" if debug else "release")
    shutil.copy2(profile / (binary + SUFFIX), dest)
    if (
        binary == "flightsweep-desktop"
        and SYSTEM == "windows"
        and "windows-gnu" in subprocess.check_output(["rustc", "-vV"], text=True)
    ):
        arch = {"x86_64": "x64", "arm64": "arm64"}[ARCH]
        shutil.copy2(
            next(profile.glob(f"build/webview2-com-sys-*/out/{arch}/WebView2Loader.dll")),
            dest.parent,
        )


def linux_image():
    if ARCH != "x86_64":
        raise SystemExit("Linux releases currently target x86_64.")
    # Type 2 AppImage = pinned ELF runtime followed by a SquashFS image.
    url = "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64"
    with urlopen(url, timeout=60) as response:
        runtime = response.read()
    if (
        hashlib.sha256(runtime).hexdigest()
        != "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"
    ):
        raise ValueError("Unexpected AppImage runtime checksum")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "FlightSweep.AppDir"
        folder.mkdir()
        shutil.copy2(EXE, folder / "AppRun")
        shutil.copy2("build/icon.png", folder / "flightsweep.png")
        (folder / ".DirIcon").symlink_to("flightsweep.png")
        (folder / "flightsweep.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=FlightSweep\nExec=AppRun\nIcon=flightsweep\nCategories=Utility;\n"
        )
        fs = Path(tmp) / "app.squashfs"
        subprocess.run(
            [
                "mksquashfs",
                folder,
                fs,
                "-noappend",
                "-all-root",
                "-no-progress",
                "-no-xattrs",
                "-noD",
            ],
            check=True,
        )
        output = DIST / f"{PREFIX}.AppImage"
        with output.open("wb") as out, fs.open("rb") as src:
            out.write(runtime)
            shutil.copyfileobj(src, out)
        output.chmod(0o755)
        return output


def mac_image():
    subprocess.run(["codesign", "--force", "--sign", "-", APP], check=True)
    output = DIST / f"{PREFIX}.dmg"
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(APP, Path(tmp) / APP.name, symlinks=True)
        (Path(tmp) / "Applications").symlink_to("/Applications")
        subprocess.run(
            [
                "hdiutil",
                "create",
                "-ov",
                "-volname",
                NAME,
                "-srcfolder",
                tmp,
                "-format",
                "UDZO",
                output,
            ],
            check=True,
        )
    return output


def package():
    from notices import write_notices
    from runtime_bundle import bundle

    with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
        source = Path(tmp)
        shutil.copytree("build/api/flightsweep-api", source / "service", symlinks=True)
        shutil.copy2("LICENSE", source)
        write_notices(source / "THIRD-PARTY.txt")
        if SYSTEM == "windows":
            # Bundle the WebView2 loader alongside the shell, even with GNU Rust.
            compile_bin("flightsweep-desktop", source / "FlightSweep.exe")
        embedded = bundle(source, ROOT / "build")

    if SYSTEM == "windows":
        output = DIST / f"{PREFIX}-Portable.exe"
        compile_bin("portable", output, embedded)
        return output
    compile_bin("flightsweep-desktop", EXE, embedded)
    return mac_image() if SYSTEM == "macos" else linux_image()


def verify(command, folder):
    runtime = folder / "runtime"
    env = {
        **os.environ,
        "WEBVIEW2_USER_DATA_FOLDER": str(folder / "profile"),
        "FLIGHTSWEEP_TEST_RUNTIME": str(runtime),
    }

    def launch():
        subprocess.run([*command, "--smoke-test"], env=env, check=True, timeout=120)

    launch()
    versions = list(runtime.glob(f"{VERSION}-*"))
    if len(versions) != 1:
        raise RuntimeError("Expected one cached runtime")
    service_bin = versions[0] / "service" / ("flightsweep-api" + SUFFIX)
    original = hashlib.sha256(service_bin.read_bytes()).digest()
    # A fixed timestamp distinguishes cache reuse from a successful reinstall.
    os.utime(service_bin, (1000000000, 1000000000))
    launch()
    if service_bin.stat().st_mtime != 1000000000:
        raise RuntimeError("Warm start replaced the service")
    # Alter the same number of bytes to exercise the digest check.
    with service_bin.open("r+b") as f:
        f.write(b"\0\0")
    launch()
    if hashlib.sha256(service_bin.read_bytes()).digest() != original:
        raise RuntimeError("Runtime repair failed")
    print("Verified first launch, cache reuse and corruption repair.")


def check_artifact(artifact):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        if SYSTEM == "macos":
            mount = folder / "mounted"
            subprocess.run(
                ["hdiutil", "attach", artifact, "-mountpoint", mount, "-readonly", "-nobrowse"],
                check=True,
            )
            try:
                verify([mount / APP.name / "Contents/MacOS" / NAME], folder)
            finally:
                subprocess.run(["hdiutil", "detach", mount], check=True)
        else:
            # Isolate the download so a nearby DLL or service cannot mask a missing file.
            copy = Path(shutil.copy2(artifact, folder))
            verify([copy, "--appimage-extract-and-run"] if SYSTEM == "linux" else [copy], folder)


if __name__ == "__main__":
    if Path.cwd() != ROOT:
        raise SystemExit("Run from the repository root.")
    resources()
    service()
    if "--dev" in sys.argv:
        from notices import write_notices

        write_notices(ROOT / "build/THIRD-PARTY.txt")
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            exe = Path(tmp) / (NAME + SUFFIX)
            shutil.copytree("build/api/flightsweep-api", exe.parent / "service", symlinks=True)
            compile_bin("flightsweep-desktop", exe, debug=True)
            subprocess.run([exe], check=True)
    else:
        artifact = package()
        check_artifact(artifact)
        print(artifact)
