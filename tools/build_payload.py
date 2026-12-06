"""Build an external-runtime release or a private bundled QA HoodPayload."""
import argparse
import hashlib
import io
import json
import os
import re
import stat
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
PRODUCT = BASE / "product"
RUNTIME_SHA = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
UPSTREAM_PTH_SHA = "2ed7ccda80e9e28ab5877902a9a325586c8a7b7b3e6731d944565bee082e216c"
COMMUNITY_REDIST_SHA = {
    "vcruntime140.dll": "eb1ee979bf02324712346e5bdbfc59c785388bc50d18cc2688aae4b0734915a0",
    "vcruntime140_1.dll": "a14b4a42a2c6df04d6d53a8340816023d953406f7f3d94996c7cab30c414ff63",
}
COMMUNITY_NOTICE = "notices/COMMUNITY-REDIST-14.52.txt"
ROOT = set(
    "backup_tool.py bindings.py carrier.py direct.py discovery.py engine.py guard.py inbox.py loader.py local_paths.py "
    "menu.py migration.py packages.py permanent.py schema.py shared.py slot_tx.py steamlaunch.py watch.py".split()
)
CORE = {"core/" + name for name in (
    "bootstrap.gd bus.gd early_bootstrap.gd finish.py gate.gd gate.tscn gdtext.py menu.gd "
    "migration-1.0.1.json migration.json visual_probe.gd native_boot.gd native_solo.gd native_ui.gd native_save.gd"
).split()}
NATIVE = {
    "achievements": "scripts/autoload/achievements.gd",
    "boot": "scripts/boot.gd",
    "hud_observer": "scripts/ui/hud.gd",
    "main_menu": "scripts/ui/main_menu.gd",
    "menu_play_window": "scripts/ui/menu_play_window.gd",
    "net_manager": "scripts/autoload/net_manager.gd",
    "save-commit": "scripts/autoload/save_game.gd",
    "slot-picker": "scripts/ui/menu_save_slots_window.gd",
}
DOCS = set("PLAYER-GUIDE.md PLAYER-GUIDE.es.md DEVELOPERS.md CHANGELOG.md KNOWN-LIMITATIONS.md MULTIPLAYER-CANDIDATE.md COMPATIBILITY-27172461.md".split())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(data, expected, label):
    if digest(data) != expected:
        raise ValueError(label + " failed SHA-256 verification")
    return data


def stable_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def read_bounded(path, limit):
    with path.open("rb") as source:
        data = source.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("Missing or oversized input: " + path.name)
    return data


def valid_edits(edits):
    if not isinstance(edits, list) or not 0 < len(edits) <= 2500:
        return False
    preceding = -1
    size = 0
    for edit in edits:
        if not isinstance(edit, list) or len(edit) != 3:
            return False
        left, right, parts = edit
        if (type(left) is not int or type(right) is not int or not preceding < left <= right
                or not isinstance(parts, list) or len(parts) > 15000):
            return False
        preceding = right
        for part in parts:
            if isinstance(part, str):
                size += len(part)
            elif (isinstance(part, list) and len(part) == 2 and all(type(i) is int for i in part)
                    and 0 <= part[0] < part[1]):
                size += part[1] - part[0]
            else:
                return False
            if size > 4_000_000:
                return False
    return True


def recipe_inputs(directory):
    result = {}
    for ident, target in sorted(NATIVE.items()):
        path = directory / (ident + ".json")
        if not path.is_file():
            raise ValueError("Missing reviewed integration recipe: " + ident)
        content = read_bounded(path, 65536)
        recipe = json.loads(content)
        if (not isinstance(recipe, dict) or set(recipe) != {"target", "base", "result", "edits"}
                or recipe["target"] != target
                or any(not isinstance(recipe[k], str) or not re.fullmatch(r"[a-f0-9]{64}", recipe[k])
                       for k in ("base", "result"))
                or not valid_edits(recipe["edits"])):
            raise ValueError("Invalid integration recipe: " + ident)
        result["core/recipes/" + path.name] = content
    if {path.stem for path in directory.glob("*.json")} != set(NATIVE):
        raise ValueError("Unexpected integration recipe")
    return result


def add_runtime(data, runtime_zip, community_redist_dir=None, *, external_runtime=False):
    if external_runtime and community_redist_dir is not None:
        raise ValueError("External-runtime packaging cannot include Community REDIST files")
    lock = json.loads(data["runtime-files.json"])
    vendor = checked(read_bounded(runtime_zip, 32 * 1024 * 1024), RUNTIME_SHA, "Official CPython archive")
    with zipfile.ZipFile(io.BytesIO(vendor)) as archive:
        names = archive.namelist()
        if len(names) != len(lock) or set(names) != set(lock):
            raise ValueError("CPython archive members do not match the original runtime lock")
        for name, expected in lock.items():
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
                raise ValueError("Unexpected runtime lock entry")
            raw = checked(archive.read(name), UPSTREAM_PTH_SHA if name == "python314._pth" else expected,
                          "Official runtime " + name)
            if name == "python314._pth":
                raw = checked((PRODUCT / "runtime" / name).read_bytes(), expected, "Project " + name)
            if not external_runtime or name == "python314._pth":
                data["runtime/" + name] = raw

    if external_runtime:
        data["RUNTIME-NOTICE.txt"] = (
            b"This distribution does not include CPython or the Microsoft runtime.\n"
            b"Install / Update obtains the official pinned Python archive directly from Python.org\n"
            b"only if there is no verified local runtime. No separate player download is required.\n"
            b"https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip\n"
            + b"Archive SHA-256: " + RUNTIME_SHA.encode("ascii") + b"\n"
            b"Setup verifies the complete archive and locked members before installation. It retains upstream\n"
            b"LICENSE.txt and substitutes only the loader's python314._pth. No endorsement is implied.\n"
        )
        return {"RUNTIME-NOTICE.txt"}
    if community_redist_dir is None:
        return set()
    if not COMMUNITY_REDIST_SHA.keys() <= lock.keys():
        raise ValueError("The original CPython lock must include both Visual C++ runtime DLLs")
    replacements = {
        name: checked(read_bounded(community_redist_dir / name, 1024 * 1024), expected,
                      "Community REDIST " + name)
        for name, expected in COMMUNITY_REDIST_SHA.items()
    }
    for name, raw in replacements.items():
        data["runtime/" + name] = raw
    lock.update(COMMUNITY_REDIST_SHA)
    data["runtime-files.json"] = stable_json(lock)
    data[COMMUNITY_NOTICE] = (BASE / COMMUNITY_NOTICE).read_bytes()

    # Retain the original PSF archive and LICENSE verbatim as inputs; do not let
    # the packaged loader notice mistake this combination for the upstream set.
    original = b"Only python314._pth is customized to include the application directory. All vendor binaries are unmodified."
    if data["RUNTIME-NOTICE.txt"].count(original) != 1:
        raise ValueError("Expected the CPython-only provenance statement in the runtime notice")
    data["RUNTIME-NOTICE.txt"] = data["RUNTIME-NOTICE.txt"].replace(
        original, b"python314._pth is customized to include the application directory. This private QA build "
        b"also replaces two unmodified CRT files with matching Visual Studio Community REDIST files. "
        b"See notices/COMMUNITY-REDIST-14.52.txt for the exact provenance delta.")
    return {"RUNTIME-NOTICE.txt", COMMUNITY_NOTICE}


def package(runtime_zip, recipe_dir, *, community_redist_dir=None, external_runtime=False):
    data = {name: (PRODUCT / name).read_bytes() for name in ROOT | CORE | {"RUNTIME-NOTICE.txt", "runtime-files.json"}}
    recipes = recipe_inputs(recipe_dir)
    data.update(recipes)
    runtime_provenance = add_runtime(data, runtime_zip, community_redist_dir, external_runtime=external_runtime)
    data.update({name: (BASE / "docs" / name).read_bytes() for name in DOCS})
    data["README.md"] = data["PLAYER-GUIDE.md"]
    notice_manifest = (BASE / "notices/UPSTREAM-NOTICES.json").read_bytes()
    data["notices/UPSTREAM-NOTICES.json"] = notice_manifest
    for details in json.loads(notice_manifest)["files"]:
        name = "notices/" + details["path"]
        if not re.fullmatch(r"notices/upstream/[A-Za-z0-9_.-]+", name):
            raise ValueError("Unexpected supplemental notice path")
        data[name] = checked((BASE / name).read_bytes(), details["sha256"], name)
    data["THIRD-PARTY.md"] = (BASE / "THIRD-PARTY.md").read_bytes()
    verified = (ROOT - {"loader.py"}) | CORE | recipes.keys() | {"runtime-files.json"} | runtime_provenance
    data["core/integrity.json"] = stable_json({name: digest(data[name]) for name in sorted(verified)})
    pin = digest(data["core/integrity.json"]).encode("ascii")
    data["loader.py"], count = re.subn(rb'CORE_PIN="[a-f0-9]{64}"', b'CORE_PIN="' + pin + b'"', data["loader.py"])
    if count != 1:
        raise ValueError("Expected one application integrity pin")
    for name, raw in data.items():
        if name.endswith(".py"):
            compile(raw, name, "exec")  # Syntax-check only; never execute payload source.
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, raw in sorted(data.items()):
            entry = zipfile.ZipInfo(name, (2026, 12, 2, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, raw, zipfile.ZIP_DEFLATED, compresslevel=9)
    return output.getvalue(), len(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-zip", type=Path, required=True, help="Official pinned CPython archive")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--community-redist-dir", type=Path,
                        help="Opt-in private QA only: pinned x64 Microsoft.VC145.CRT directory from Community 2026")
    profile.add_argument("--external-runtime", action="store_true",
                         help="External-runtime delivery: verify upstream CPython but embed no vendor runtime files")
    parser.add_argument("--output", type=Path, required=True, help="New payload path under ignored build/")
    args = parser.parse_args()
    try:
        build = BASE / "build"
        output = Path(os.path.abspath(args.output))
        if output.parent != build:
            raise ValueError("Keep build payloads in the ignored build/ directory")
        try:
            destination = build.lstat()
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISDIR(destination.st_mode) or (
                getattr(destination, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise ValueError("Linked build directory is not supported")
        data, entries = package(args.runtime_zip, PRODUCT / "core/recipes",
                                community_redist_dir=args.community_redist_dir, external_runtime=args.external_runtime)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as file:
            file.write(data)
        print(f"{entries} entries, SHA-256 {digest(data)}")
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Build failed: {error}\n")


if __name__ == "__main__":
    main()
