"""Assemble a local, external-runtime 1.5.0-dev distribution for review."""
import argparse
import io
import json
import os
import runpy
import stat
import zipfile
from pathlib import Path
from types import SimpleNamespace

build = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().with_name("build_payload.py"))))
SETUP = "HOOD Mod Loader Setup.exe"
OUTPUT_DIR = build.BASE / "build"
START = b"""HOOD Mod Loader 1.5.0-dev - Windows x64 / Early Access
Targets HOOD 0.14.34.0, Steam build 27172461. Experimental Steam co-op; private testing only.

1. Extract this loader ZIP to a local fixed drive.
2. Close HOOD, let Steam finish syncing, and run Setup: Install / Update.
   If there is no verified local runtime, Setup downloads and verifies
   official CPython 3.14.10 x64 from python.org. Keep the connection on for
   this step. If it fails, reconnect and choose Install / Update again.
3. No ZIP is required beside Setup. Subsequent loader and backup operations
   use the verified runtime locally and never download a prerequisite.

This ZIP includes neither Python nor Microsoft runtime binaries. It does not
include HOOD, independent modules, or player data. Recovery and uninstallation
do not download the runtime. See PLAYER-GUIDE.md, KNOWN-LIMITATIONS.md,
MULTIPLAYER-CANDIDATE.md and NETWORK-AND-DEPENDENCIES.md.

The EXE is unsigned. Compare its SHA-256 to SHA256SUMS.txt from a trusted
source. A file hash does not authenticate the publisher. Do not disable
Windows security.
"""


def plain_build_path(path):
    path = Path(os.path.abspath(path))
    parent = path.parent
    if OUTPUT_DIR not in (parent, *parent.parents):
        raise ValueError("Keep the Setup, payload and distribution in ignored build/")
    for item in (parent, *parent.parents):
        if item.exists():
            info = item.lstat()
            if not stat.S_ISDIR(info.st_mode) or (
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise ValueError("Use a regular local build directory")
        if item == OUTPUT_DIR:
            break
    return path


def built_input(path, limit):
    path = plain_build_path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("Expected a regular build file")
    return build.read_bounded(path, limit)


def package(setup_file, payload_file, output):
    setup = built_input(setup_file, 64 * 1024 * 1024)
    payload = built_input(payload_file, 16 * 1024 * 1024)
    output = plain_build_path(output)
    if not setup.startswith(b"MZ") or setup.count(payload) != 1:
        raise ValueError("Setup must embed the exact external-runtime HoodPayload once")

    manifest_name = "notices/UPSTREAM-NOTICES.json"
    manifest = (build.BASE / manifest_name).read_bytes()
    supplemental = {f"notices/{row['path']}" for row in json.loads(manifest)["files"]}
    names = (build.ROOT | build.CORE | build.DOCS | supplemental |
             {f"core/recipes/{name}.json" for name in build.NATIVE} |
             {"core/integrity.json", "README.md", "THIRD-PARTY.md", manifest_name,
              "RUNTIME-NOTICE.txt", "runtime-files.json", "runtime/python314._pth"})
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        if len(archive.namelist()) != len(names) or set(archive.namelist()) != names:
            raise ValueError("Payload does not match the loader-only external-runtime inventory")
        for entry in archive.infolist():
            # Every allowed external-runtime payload member is project/upstream text.
            raw = archive.read(entry)
            if not raw or b"\0" in raw or raw.startswith((b"MZ", b"PK\x03\x04")):
                raise ValueError("Unexpected non-text payload member: " + entry.filename)
            raw.decode("utf-8-sig")
        if b"does not include CPython or the Microsoft runtime" not in archive.read("RUNTIME-NOTICE.txt"):
            raise ValueError("The payload does not declare external-runtime delivery")
        text_members = (build.DOCS | supplemental |
                        {"THIRD-PARTY.md", manifest_name, "RUNTIME-NOTICE.txt"})
        files = {name: archive.read(name) for name in text_members}

    files[SETUP] = setup
    files["LICENSE"] = (build.BASE / "LICENSE").read_bytes()
    files["START-HERE.txt"] = START
    files["NETWORK-AND-DEPENDENCIES.md"] = (build.BASE / "docs/NETWORK-AND-DEPENDENCIES.md").read_bytes()
    files["product/runtime-files.json"] = (build.PRODUCT / "runtime-files.json").read_bytes()
    # Preserve the target of the historical private QA provenance link as text only.
    files[build.COMMUNITY_NOTICE] = (build.BASE / build.COMMUNITY_NOTICE).read_bytes()
    files["SHA256SUMS.txt"] = "".join(
        f"{build.digest(data)}  {name}\n" for name, data in sorted(files.items())
    ).encode("ascii")
    with output.open("xb") as target:
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, data in sorted(files.items()):
                entry = zipfile.ZipInfo(name, (2026, 12, 2, 0, 0, 0))
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, zipfile.ZIP_DEFLATED, compresslevel=9)
    return build.digest(output.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", type=Path, required=True)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(f"Distribution ZIP SHA-256: {package(args.setup, args.payload, args.output)}")
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Packaging failed: {error}\n")


if __name__ == "__main__":
    main()
