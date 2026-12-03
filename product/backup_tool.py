"""Installer-only bridge to verified slot backups. Never talks to Steam's remote storage."""
import argparse
import contextlib
import io
import json
import os
import sys
from pathlib import Path

import guard as g
import shared
from engine import req


def process(args):
    path = args.state
    req(path.is_absolute() and ".." not in path.parts and path.name == "HOOD Modular - Private",
        "Invalid HOOD Mod Loader backup location")
    g.check_anchor(path)
    g.DATA = path
    with g.lock():
        g.quiet()
        if args.operation == "list":
            root, native = shared.context()
            slots = [i for i in shared.SLOTS if shared.native(native, i).is_file()]
            unavailable = []
            entries = shared.backups(unavailable=unavailable)
            return {"ok": True, "backups": entries, "slots": slots, "unavailable": len(unavailable),
                    "backup_directory": str(g.safe(root / "blobs")),
                    "message": "Choose a local save or verified recovery point."}
        req(args.sync_settled, "Finish Steam sync and resolve conflicts before changing any slot.")
        if args.operation == "create":
            req(args.slot in shared.SLOTS, "Choose an existing native slot.")
            ident = shared.create_backup(args.slot)
            return {"ok": True, "id": ident, "message": "Verified local backup created."}
        # This reads ownership/login from the existing Steam client; it does not set Cloud preferences.
        g.session(True)
        shared.restore(args.backup)
        return {"ok": True, "message": "Restored locally. Let Steam sync normally."}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("operation", choices=("list", "create", "restore"))
    cli.add_argument("--state", required=True, type=Path)
    cli.add_argument("--slot", type=int)
    cli.add_argument("--backup")
    cli.add_argument("--sync-settled", action="store_true")
    args = cli.parse_args()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            result = process(args)
        print(json.dumps(result))
    except Exception as exc:
        print(json.dumps({"ok": False, "message": str(exc)}, ensure_ascii=True))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
