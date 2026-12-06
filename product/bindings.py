
"""Persist only native keybindings for an authenticated private Steam profile."""
import json
import os
import re

import guard as g
import schema
from engine import canon, req

# Exact GameConfig.BINDABLE identifiers for the currently pinned native build.
# The native locked menu action is not bindable and must never be seeded.
ACTIONS = frozenset("""
    move_forward move_back move_left move_right look_up look_down look_left look_right
    jump sprint crouch interact reload toggle_inventory toggle_phone drop_item
    use_item alt_use_item ping holster_weapon drag_body customize_store
    drive_gas drive_brake car_horn car_siren car_radio car_radio_next car_radio_prev car_flip car_unstuck
    toggle_build build_rotate build_destroy_mode hotbar_1 hotbar_2 hotbar_3 hotbar_4 hotbar_5 hotbar_6
    hotbar_next hotbar_prev debug_menu toggle_hud toggle_map toggle_camera toggle_chat
""".split())
_EVENT_FIELDS = {"key": {"k"}, "mouse": {"b"}, "pad": {"b"}, "axis": {"a", "v"}}
_SECTION = re.compile(r"(?m)^\[([a-z_]+)\][ \t]*$")
_ENTRY = re.compile(r"([a-z_0-9]+)=[ \t]*")
_PAD = re.compile(r"PackedStringArray\(([^\n]*)\)")
_JSON = json.JSONDecoder(object_pairs_hook=schema.obj)
_MAX_BYTES = 256 * 1024
_IGNORED = (OSError, ValueError, TypeError, KeyError, RecursionError)


def plain_file(path):
    schema.plain(path)
    req(path.is_file(), "Expected a plain bindings file")


def small_file(path):
    plain_file(path)
    with path.open("rb") as source:
        data = source.read(_MAX_BYTES + 1)
    req(0 < len(data) <= _MAX_BYTES, "Invalid bindings file size")
    return data


def checked(state):
    req(type(state) is dict and state.keys() == {"schema", "actions", "pad_unbound"}
        and type(state["schema"]) is int and state["schema"] == 1, "Invalid saved bindings schema")
    actions = state["actions"]
    # The pinned native writer emits every action even when its event array
    # is empty. Never allow a partial write to masquerade as a binding reset.
    req(type(actions) is dict and actions.keys() == ACTIONS, "Incomplete native bindings catalog")
    for events in actions.values():
        req(type(events) is list and len(events) <= 32, "Invalid native event array")
        for event in events:
            req(type(event) is dict and type(event.get("t")) is str and event["t"] in _EVENT_FIELDS,
                "Unsupported native input event")
            fields = _EVENT_FIELDS[event["t"]]
            req(event.keys() == fields | {"t"}, "Invalid native input event")
            for field in fields:
                value = event[field]
                req(type(value) is int and (value in (-1, 1) if field == "v" else 0 <= value <= 0xffffffff),
                    "Invalid native input value")
    pad = state["pad_unbound"]
    req(type(pad) is list and len(pad) <= len(ACTIONS) and all(type(action) is str and action in ACTIONS for action in pad)
        and len(set(pad)) == len(pad), "Invalid explicitly unbound controllers")
    return state


def parse_native(data):
    """Read the final ConfigFile section only; no evaluation of Godot Variants."""
    req(0 < len(data) <= _MAX_BYTES and data.endswith(b"\n") and b"\0" not in data, "Incomplete native settings")
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    sections = list(_SECTION.finditer(text))
    req(sections and sections[-1][1] == "binds" and sum(section[1] == "binds" for section in sections) == 1,
        "No complete native bindings section")
    entries = {}
    section = text[sections[-1].end():]
    while section.strip():
        section = section.lstrip()
        entry = _ENTRY.match(section)
        req(entry is not None and entry[1] not in entries, "Invalid or duplicate native binding")
        action = entry[1]
        value = section[entry.end():]
        if action == "pad_unbound":
            pad = _PAD.match(value)
            req(pad is not None and not value[pad.end():].strip(), "Invalid native controller marker")
            return checked({"schema": 1, "actions": entries, "pad_unbound": _JSON.decode("[" + pad[1] + "]")})
        req(action in ACTIONS, "Unknown bindable action")
        events, end = _JSON.raw_decode(value)
        line, newline, rest = value[end:].partition("\n")
        req(newline and not line.strip(), "Invalid native event terminator")
        entries[action] = events
        section = rest
    raise ValueError("No complete native controller marker")


def native_bytes(state):
    actions = checked(state)["actions"]
    pad = ", ".join(json.dumps(action, ensure_ascii=True) for action in state["pad_unbound"])
    rows = [f"{action}={canon(events).decode('ascii')}" for action, events in sorted(actions.items())]
    return ("[binds]\n\n" + "\n".join(rows) + f"\npad_unbound=PackedStringArray({pad})\n").encode("ascii")


def locations(case, folder, account):
    req(type(account) is int and 0 < account <= 0xffffffff, "Invalid Steam account")
    session, profile = g.safe(case), g.safe(folder)
    req(session.parent == g.safe(g.DATA / "sessions") and re.fullmatch(r"steam-[a-f0-9]{32}", session.name),
        "Not a managed Steam session")
    req(profile.parent == g.safe(g.DATA / "profiles") and len(profile.name) <= 40 and re.fullmatch(schema.ID, profile.name),
        "Not a managed profile")
    native = g.safe(session / "roaming" / "HoodPublicSolo" / "settings.cfg")
    req(native.parent.is_dir(), "Managed user directory is not prepared")
    return native, g.safe(profile / "bindings" / f"steam-{account}.json")


def seed(case, folder, account):
    try:
        native, stored = locations(case, folder, account)
        if os.path.lexists(native):
            return False
        state = checked(schema.readjson(small_file(stored)))
        g.atomic(native, native_bytes(state))
        return True
    except _IGNORED:
        return False  # Missing or bad private state must never prevent startup.


def harvest(case, folder, account):
    try:
        native, stored = locations(case, folder, account)
        state = canon(parse_native(small_file(native)))
        if os.path.lexists(stored):
            plain_file(stored)
            # Size/contents are optional for eliding a write. A valid capture
            # can replace a damaged plain file but never a linked destination.
            if stored.stat().st_size == len(state) and small_file(stored) == state:
                return True
        g.atomic(stored, state)
        return True
    except _IGNORED:
        return False  # Leave the previous known-good bindings intact.
