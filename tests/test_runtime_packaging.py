"""Synthetic packaging checks; neither the runtime fixture nor Setup is executed."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_payload as build


POWERSHELL = shutil.which("pwsh")
WINDOWS_COMPILER = Path(os.environ.get("SystemRoot", "")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"


class RuntimePackaging(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="hood-runtime-qa-")))
        self.product = work / "product"
        shutil.copytree(ROOT / "product", self.product)
        self.redist = work / "redist"
        self.redist.mkdir()
        self.runtime_zip = work / "python.zip"
        self.vendor = {
            "LICENSE.txt": b"original upstream legal text\r\n",
            "python314._pth": b"official pth\r\n",
            "python.cat": b"original catalog",
            "vcruntime140.dll": b"original CRT",
            "vcruntime140_1.dll": b"original CRT auxiliary",
        }
        self.original_lock = {name: build.digest(raw) for name, raw in self.vendor.items()}
        self.project_pth = b"project pth\r\n"
        self.original_lock["python314._pth"] = build.digest(self.project_pth)
        # Lock formatting is part of the byte identity of default packages.
        self.lock_path = self.product / "runtime-files.json"
        self.lock_path.write_text(json.dumps(self.original_lock, indent=2), encoding="utf-8")
        (self.product / "runtime/python314._pth").write_bytes(self.project_pth)
        self.replacements = {name: ("Community QA fixture: " + name).encode() for name in build.COMMUNITY_REDIST_SHA}
        self.new_lock = {name: build.digest(raw) for name, raw in self.replacements.items()}
        for name, raw in self.replacements.items():
            (self.redist / name).write_bytes(raw)
        self.write_runtime(self.vendor)
        self.enterContext(patch.object(build, "PRODUCT", self.product))
        self.enterContext(patch.object(build, "RUNTIME_SHA", build.digest(self.runtime_zip.read_bytes())))
        self.enterContext(patch.object(build, "UPSTREAM_PTH_SHA", build.digest(self.vendor["python314._pth"])))
        self.enterContext(patch.object(build, "COMMUNITY_REDIST_SHA", self.new_lock))

    def write_runtime(self, files):
        with zipfile.ZipFile(self.runtime_zip, "w") as archive:
            for name, raw in files.items():
                archive.writestr(name, raw)

    def pack(self, **kwargs):
        return build.package(self.runtime_zip, self.product / "core/recipes", **kwargs)

    def test_default_and_redist_are_distinct_deterministic_and_auditable(self):
        default, default_count = self.pack()
        self.assertEqual(self.pack(), (default, default_count))
        alternate, alternate_count = self.pack(community_redist_dir=self.redist)
        self.assertEqual(self.pack(community_redist_dir=self.redist), (alternate, alternate_count))
        self.assertNotEqual(default, alternate)
        self.assertEqual(alternate_count, default_count + 1)
        with zipfile.ZipFile(io.BytesIO(default)) as original, zipfile.ZipFile(io.BytesIO(alternate)) as changed:
            self.assertNotIn(build.COMMUNITY_NOTICE, original.namelist())
            self.assertEqual(original.read("runtime-files.json"), self.lock_path.read_bytes())
            self.assertEqual(json.loads(changed.read("runtime-files.json")), self.original_lock | self.new_lock)
            self.assertIn(build.COMMUNITY_NOTICE.encode(), changed.read("RUNTIME-NOTICE.txt"))
            for name, raw in self.vendor.items():
                expected = self.project_pth if name == "python314._pth" else raw
                self.assertEqual(original.read("runtime/" + name), expected)
                self.assertEqual(changed.read("runtime/" + name), self.replacements.get(name, expected))
            integrity = changed.read("core/integrity.json")
            for name in ("runtime-files.json", "RUNTIME-NOTICE.txt", build.COMMUNITY_NOTICE):
                self.assertEqual(json.loads(integrity)[name], build.digest(changed.read(name)))
            self.assertIn(b'CORE_PIN="' + build.digest(integrity).encode() + b'"', changed.read("loader.py"))

    def test_wrong_community_bytes_refused_in_either_dll(self):
        for name, expected in self.replacements.items():
            with self.subTest(name=name):
                path = self.redist / name
                path.write_bytes(b"incorrect CRT bytes")
                with self.assertRaisesRegex(ValueError, "Community REDIST " + name.replace(".", r"\.")):
                    self.pack(community_redist_dir=self.redist)
                path.write_bytes(expected)

    def test_external_delivery_contains_only_the_project_runtime_configuration(self):
        packed, count = self.pack(external_runtime=True)
        self.assertEqual((packed, count), self.pack(external_runtime=True))
        with zipfile.ZipFile(io.BytesIO(packed)) as archive:
            self.assertEqual([name for name in archive.namelist() if name.startswith("runtime/")],
                             ["runtime/python314._pth"])
            self.assertEqual(archive.read("runtime/python314._pth"), self.project_pth)
            self.assertEqual(archive.read("runtime-files.json"), self.lock_path.read_bytes())
            self.assertNotIn(build.COMMUNITY_NOTICE, archive.namelist())
            self.assertTrue(all(not name.lower().endswith((".exe", ".dll", ".pyd", ".zip", ".cat", ".pck"))
                                for name in archive.namelist()))
            self.assertIn(b"does not include CPython or the Microsoft runtime", archive.read("RUNTIME-NOTICE.txt"))
            self.assertEqual(json.loads(archive.read("core/integrity.json"))["RUNTIME-NOTICE.txt"],
                             build.digest(archive.read("RUNTIME-NOTICE.txt")))

    def test_external_delivery_still_requires_the_pinned_whole_archive_and_each_member(self):
        self.runtime_zip.write_bytes(self.runtime_zip.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "Official CPython archive"):
            self.pack(external_runtime=True)
        self.write_runtime(self.vendor | {"vcruntime140.dll": b"wrong CRT"})
        with patch.object(build, "RUNTIME_SHA", build.digest(self.runtime_zip.read_bytes())):
            with self.assertRaisesRegex(ValueError, r"Official runtime vcruntime140\.dll"):
                self.pack(external_runtime=True)

    def test_external_delivery_cannot_be_combined_with_community_redist(self):
        with self.assertRaisesRegex(ValueError, "cannot include Community REDIST"):
            self.pack(community_redist_dir=self.redist, external_runtime=True)

    def build_setup(self, packed, work, version="1.5.0-dev", external=True):
        installer = work / "installer"
        shutil.copytree(ROOT / "installer", installer)
        payload = work / "test-payload.zip"
        payload.write_bytes(packed)
        dest = work / "build" / "setup"
        args = [POWERSHELL, "-NoProfile", "-File", str(installer / "Build-Shell.ps1"),
                "-Version", version, "-PayloadZip", str(payload), "-OutputDirectory", str(dest)]
        if external:
            args.append("-ExternalRuntime")
        result = subprocess.run(args, cwd=work, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=60)
        return result, dest

    @unittest.skipUnless(os.name == "nt" and POWERSHELL and WINDOWS_COMPILER.is_file(),
                         "PowerShell 7 and the Windows .NET x64 compiler required")
    def test_build_shell_accepts_candidate_identity_in_both_runtime_modes(self):
        for external, version in ((True, "1.5.0-dev"), (False, "1.5.0-dev-qa")):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                packed, _ = self.pack(external_runtime=external)
                result, dest = self.build_setup(packed, Path(tmp), version, external)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                setup = (dest / "HOOD Mod Loader Setup.exe").read_bytes()
                self.assertEqual(setup.count(packed), 1)

    @unittest.skipUnless(os.name == "nt" and POWERSHELL, "PowerShell 7 on Windows required")
    def test_build_shell_rejects_old_product_and_unbound_candidate_version_before_compilation(self):
        packed, _ = self.pack(external_runtime=True)
        with zipfile.ZipFile(io.BytesIO(packed)) as original:
            files = {name: original.read(name) for name in original.namelist()}
        current = files["engine.py"]
        for old_identity in (True, False):
            with self.subTest(old_identity=old_identity), tempfile.TemporaryDirectory() as tmp:
                altered = files.copy()
                if old_identity:
                    altered["engine.py"] = current.replace(b'LOADER_VERSION="1.5.0-dev"', b'LOADER_VERSION="1.4.5"')
                    contract = json.loads(altered["core/integrity.json"])
                    contract["engine.py"] = build.digest(altered["engine.py"])
                    altered["core/integrity.json"] = build.stable_json(contract)
                    altered["loader.py"] = altered["loader.py"].replace(
                        build.digest(files["core/integrity.json"]).encode(),
                        build.digest(altered["core/integrity.json"]).encode())
                    expected = "Payload product version does not match"
                else:
                    altered["engine.py"] = current + b"\n# The manifest does not authorize this edit.\n"
                    expected = "Payload product version is not bound"
                self.assertNotEqual(altered["engine.py"], current)
                changed = io.BytesIO()
                with zipfile.ZipFile(changed, "w") as fixture:
                    for name, raw in altered.items():
                        fixture.writestr(name, raw)
                result, dest = self.build_setup(changed.getvalue(), Path(tmp))
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(expected, result.stderr)
                self.assertFalse(dest.exists(), "reject input before creating the compiler output directory")

    def test_full_upstream_archive_is_verified_before_redist_read(self):
        self.runtime_zip.write_bytes(self.runtime_zip.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "Official CPython archive"):
            self.pack(community_redist_dir=self.redist / "not-present")

    def test_original_crt_and_pth_members_verified_before_overrides(self):
        for name in (*self.replacements, "python314._pth"):
            with self.subTest(name=name):
                self.write_runtime(self.vendor | {name: b"unexpected original bytes"})
                with patch.object(build, "RUNTIME_SHA", build.digest(self.runtime_zip.read_bytes())):
                    with self.assertRaisesRegex(ValueError, "Official runtime " + name.replace(".", r"\.")):
                        self.pack(community_redist_dir=self.redist / "not-present")
