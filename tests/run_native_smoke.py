"""Run inert Godot fixtures with a separately provisioned official executable."""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


TESTS = Path(__file__).resolve().parent
CORE = TESTS.parent / "product" / "core"
ADAPTERS = ("native_boot.gd", "native_save.gd", "native_solo.gd", "native_ui.gd")
SUCCESS = "PASS: inert Godot adapter smoke checks"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", required=True, type=Path, help="Official Godot console executable, never the game")
    args = parser.parse_args()
    exe = args.godot.resolve(strict=True)
    if not exe.is_file() or not exe.name.lower().startswith("godot"):
        parser.error("Provide a standalone Godot executable")
    with tempfile.TemporaryDirectory(prefix="hood-native-smoke-") as tmp:
        project = Path(tmp)
        for adapter in ADAPTERS:
            shutil.copyfile(CORE / adapter, project / adapter)
        shutil.copyfile(TESTS / "native_smoke.gd", project / "native_smoke.gd")
        (project / "project.godot").write_text(
            'config_version=5\n[application]\nconfig/name="HoodNativeSynthetic"\n'
            '[debug]\nfile_logging/enable_file_logging=false\n', encoding="utf-8"
        )
        env = {key: value for key, value in os.environ.items() if not key.startswith("HOOD_")}
        user = project / "userdata"
        user.mkdir()
        env.update(APPDATA=str(user), LOCALAPPDATA=str(user), XDG_DATA_HOME=str(user))
        def run(*extra):
            return subprocess.run(
                [str(exe), "--headless", "--path", str(project), "--script", "res://native_smoke.gd", "--", *extra],
                cwd=project, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )

        check = run()
        print(check.stdout, end="")
        if check.returncode or check.stderr or SUCCESS not in check.stdout:
            parser.exit(1, check.stderr or f"Inert Godot checks did not complete ({check.returncode}).\n")
        denied = run("--missing-account")
        if (denied.returncode != 23 or "[HoodLoader] NATIVE BOOT entitled=false" not in denied.stdout
                or "verify access" not in denied.stderr):
            parser.exit(1, "Missing the expected native entitlement denial.\n")
        mismatch = run("--wrong-profile")
        if mismatch.returncode != 24 or "[HoodLoader] NATIVE BOOT" in mismatch.stdout:
            parser.exit(1, "Mismatched profile did not stop before the entitlement check.\n")
        print("PASS: verified native denial exit codes and inspector markers")


if __name__ == "__main__":
    main()
