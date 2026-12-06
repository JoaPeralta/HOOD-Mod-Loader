"""Invisible host bound to the Steam-started HOOD process; never writes Steam files."""
from __future__ import annotations

import os
import json
from pathlib import Path
import re
import sys
import time
import traceback

import bindings
import guard as g
import inbox
import loader as l
import menu
import shared
import steamlaunch
from engine import canon, req, sha
from local_paths import require_local

PREFIXES = ("HOOD_LOADER_", "HOOD_NATIVE_", "HOOD_SLOT_")


def atomic_text(path, value):
    g.atomic(path, canon(value))


def verify_owned_hook():
    hook = g.STEAM / "override.cfg"
    g.check_anchor(hook)
    req(hook.is_file() and hook.stat().st_size <= 8192, "The loader startup file is missing or changed")
    raw = hook.read_bytes().decode("utf-8")
    prefix = '; HOOD Modular permanent bootstrap v1\n[autoload_prepend]\nHoodLoader='
    req(raw.startswith(prefix) and raw.endswith("\n") and raw.count("\n") == 3,
        "Another configuration owns this game startup")
    value = json.loads(raw[len(prefix):-1])
    path = g.ROOT / "core/early_bootstrap.gd"
    req(type(value) is str and value.startswith("*"), "The startup file refers to a different loader")
    requested = require_local(value[1:])
    g.check_anchor(requested)
    g.check_anchor(path)
    req(requested.samefile(path), "The startup file refers to a different loader")


def assemble_session(case, profile):
    folder, desired = l.selection(profile)
    trust = g.read(g.DATA / "trust.json", {})
    inbox.sync()
    found = inbox.snapshot()
    roots, _ = inbox.activation(found, desired, trust)
    warnings = []
    # Never persist effective roots. Missing/changed user ZIPs are pending
    # intent, and only exact content can gain execution authorization.
    try:
        composition = l.assemble(found, roots, trust)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        warnings = [{"name": "Selected modules", "message": f"Mods not loaded: {exc}"}]
        composition = l.assemble(found, [], trust)
    graph, resolution, pack, fingerprint, targets = composition
    env = g.environment(case)
    slot = shared.prepare(case, graph, found=found)
    slot["names"] = {mid: mod["name"] for mid, mod in found.items()}
    for risk in slot["risk"].values():
        risk["names"] = [slot["names"].get(mid, name) for mid, name in zip(risk["missing"], risk["names"], strict=True)]
    atomic_text(case / "slot-session.json", slot)
    env.update(
        HOOD_LOADER_INSTALL_MODE="steam-permanent",
        HOOD_LOADER_OVERLAY=str(pack), HOOD_LOADER_HASH=fingerprint,
        HOOD_LOADER_PROFILE=profile, HOOD_LOADER_RESOLUTION=resolution,
        HOOD_LOADER_MODE="play", HOOD_LOADER_CASE=str(case),
        HOOD_LOADER_TARGETS="|".join("res://" + t for t in targets),
        HOOD_SLOT_SESSION=slot["id"], HOOD_NATIVE_SLOTS=str(slot["source"]).replace("\\", "/"),
        HOOD_NATIVE_LEGACY="1" if slot.get("legacy") else "",
    )
    menu.write_state(case, profile, resolution, graph, desired, found, env, warnings)
    return folder, env, ["res://" + t for t in targets]


def finalize_session(case, folder, token, pid, steam_session, returncode):
    auth = g.read(case / "permanent-auth.json", {})
    if auth != {"token": token, "pid": pid}:
        return False
    req(g.session(True) == steam_session, "The active Steam account changed")
    if returncode == 0:
        # Controls and slot recovery are independent on a normal exit.
        bindings.harvest(case, folder, steam_session[1])
    shared.finish(case, g.read(case / "slot-session.json"))
    if returncode != 42:
        return False
    menu.complete(case, folder)
    bindings.harvest(case, folder, steam_session[1])
    return True


def run(token, pid, exe):
    req(re.fullmatch(r"[0-9a-f]{32}", token) and 0 < pid < 2**32, "Invalid HOOD process request")
    exe = require_local(exe)
    req(exe.name.lower() == "hood.exe", "Not a retail HOOD executable")
    g.STEAM = exe.parent
    g.check_anchor(exe)
    g.private()
    case = g.safe(g.DATA / "sessions" / ("steam-" + token))
    case.mkdir(parents=True, exist_ok=False)
    result = case / "startup.json"
    proc = None
    restart = False
    active_start = time.monotonic()
    try:
        with g.lock():
            g.verify_steam()
            verify_owned_hook()
            l.integrity()
            proc = steamlaunch.Process(pid, exe)
            steam_session = g.session(True)
            folder, env, targets = assemble_session(case, "default")
            bindings.seed(case, folder, steam_session[1])
            env["HOOD_LOADER_PERMANENT_TOKEN"] = token
            # Re-read installed build and account before publishing. The
            # process itself verifies the exact pack and performs native auth.
            g.verify_steam()
            req(g.session(True) == steam_session, "The active Steam account changed")
            req(time.monotonic() - active_start < 27 and proc.poll() is None, "Steam startup timed out")
            descriptor = {
                "ok": True, "token": token, "pid": pid, "core_sha": sha(g.ROOT / "core/bootstrap.gd"),
                "private_roaming": str(case / "roaming"), "targets": targets,
                "env": {k: v for k, v in env.items() if k.startswith(PREFIXES)},
            }
            atomic_text(result, descriptor)
            state = {}
            while proc.poll() is None:
                if (case / "permanent-auth.json").is_file():
                    menu.tick(case, state)
                # A fallback game can stay open indefinitely, but no helper
                # should remain attached if the bootstrap never accepted us.
                if time.monotonic() - active_start > 33 and g.read(case / "permanent-mounted.json", {}) != {"token":token,"pid":pid}:
                    return
                time.sleep(.22)
            restart = finalize_session(case, folder, token, pid, steam_session, proc.returncode)
    except Exception as exc:
        if not result.exists():
            atomic_text(result, {"ok": False, "token": token, "pid": pid, "reason": str(exc)})
        else:
            atomic_text(case / "helper-error.json", {"error": str(exc), "details": traceback.format_exc()[-4000:]})
    finally:
        if proc:
            proc.close()
    if restart:
        try:
            # Steam owns save sync and any applicable conflict UI. Do not
            # change its config, call remote APIs or start the EXE directly.
            # Let Steam notice the normal process exit before requesting
            # the next session; Steam, not this launcher, resolves Cloud.
            time.sleep(1.5)
            verify_owned_hook()
            g.verify_steam()
            req(g.session(True) == steam_session, "The active Steam account changed")
            child = steamlaunch.reopen_from_client()
            atomic_text(case / "steam-restart.json", {"dispatch": True, "client_pid": child.pid})
        except Exception as exc:
            atomic_text(case / "helper-error.json", {"error": f"Could not reopen in Steam: {exc}"})


def main(argv):
    req(len(argv) == 4 and argv[0] == "prepare", "Invalid startup request")
    run(argv[1], int(argv[2]), argv[3])


if __name__ == "__main__":
    main(sys.argv[1:])
