
"""Synthetic, private-only binding round-trips; never invoke Steam or HOOD."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "product"))
import bindings
import guard as g
import local_paths
import permanent

TOKEN = "a" * 32
STEAM_SESSION = (123, 456)
PROFILE = "default"

NATIVE = b"""[game]

player_name="not copied"
language="en"
save_slot=2

[binds]

move_forward=[{
"k": 17,
"t": "key"
}, {
"b": 3,
"t": "mouse"
}, {
"b": 4,
"t": "pad"
}, {
"a": 1,
"t": "axis",
"v": -1
}]
sprint=[]
pad_unbound=PackedStringArray("sprint")
"""


# The licensed writer emits every pinned action, including intentionally
# empty rows. Keep the four modeled event kinds as exact native-style text.
NATIVE = NATIVE.replace(b"pad_unbound=", b"".join(
    (action + "=[]\n").encode("ascii")
    for action in sorted(bindings.ACTIONS - {"move_forward", "sprint"})
) + b"pad_unbound=", 1)
RESET_STATE = {"schema": 1, "actions": {action: [] for action in bindings.ACTIONS}, "pad_unbound": []}
PARTIAL = NATIVE.replace(b"look_left=[]\n", b"", 1)


class Controls(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="hood-private-bindings-")))
        self.data = tmp / "data"
        self.profile = self.data / "profiles" / PROFILE
        self.profile.mkdir(parents=True)
        self.enterContext(patch.object(g, "DATA", self.data))
        self.enterContext(patch.object(local_paths, "_fixed_mount", return_value=True))

    def new_case(self, token):
        case = self.data / "sessions" / ("steam-" + token)
        user = case / "roaming" / "HoodPublicSolo"
        (user / "saves").mkdir(parents=True)
        (user / "saves" / "slot_2.json").write_bytes(b"synthetic slot sentinel")
        return case, user

    def state_file(self, account=STEAM_SESSION[1]):
        return self.profile / "bindings" / f"steam-{account}.json"

    def test_round_trip_protects_account_scope_and_native_settings(self):
        first, user = self.new_case(TOKEN)
        settings = user / "settings.cfg"
        settings.write_bytes(NATIVE)
        self.assertTrue(bindings.harvest(first, self.profile, STEAM_SESSION[1]))
        stored = self.state_file().read_bytes()
        self.assertNotIn(b"player_name", stored)
        self.assertNotIn(b"language", stored)
        self.assertNotIn(b"save_slot", stored)

        second, next_user = self.new_case("b" * 32)
        next_settings = next_user / "settings.cfg"
        self.assertFalse(bindings.seed(second, self.profile, 999))
        self.assertFalse(next_settings.exists())
        self.assertTrue(bindings.seed(second, self.profile, STEAM_SESSION[1]))
        seeded = next_settings.read_bytes()
        self.assertTrue(seeded.startswith(b"[binds]\n"))
        self.assertEqual(bindings.parse_native(seeded), bindings.parse_native(NATIVE))
        self.assertEqual(bindings.parse_native(seeded)["actions"]["sprint"], [])
        self.assertEqual(bindings.parse_native(seeded)["pad_unbound"], ["sprint"])
        self.assertEqual(len(bindings.parse_native(seeded)["actions"]["move_forward"]), 4)
        self.assertEqual((next_user / "saves" / "slot_2.json").read_bytes(), b"synthetic slot sentinel")
        self.assertEqual(settings.read_bytes(), NATIVE)

        next_settings.write_bytes(b"[game]\nlanguage=\"es\"\n")
        self.assertFalse(bindings.seed(second, self.profile, STEAM_SESSION[1]))
        self.assertEqual(next_settings.read_bytes(), b"[game]\nlanguage=\"es\"\n")

    def test_reset_or_explicit_empty_replaces_previous_bindings(self):
        first, user = self.new_case(TOKEN)
        cfg = user / "settings.cfg"
        cfg.write_bytes(NATIVE)
        self.assertTrue(bindings.harvest(first, self.profile, STEAM_SESSION[1]))
        cfg.write_bytes(bindings.native_bytes(RESET_STATE))
        self.assertTrue(bindings.harvest(first, self.profile, STEAM_SESSION[1]))
        seeded_case, seeded_user = self.new_case("b" * 32)
        self.assertTrue(bindings.seed(seeded_case, self.profile, STEAM_SESSION[1]))
        self.assertEqual(
            bindings.parse_native((seeded_user / "settings.cfg").read_bytes()),
            RESET_STATE,
        )

    def test_partial_or_invalid_settings_do_not_replace_last_good_state(self):
        case, user = self.new_case(TOKEN)
        cfg = user / "settings.cfg"
        cfg.write_bytes(NATIVE)
        self.assertTrue(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
        saved = self.state_file().read_bytes()
        for bad in (
            b"[game]\nplayer_name=\"irrelevant\"\n",
            NATIVE[:-1],
            NATIVE.replace(b"move_forward=[{", b"ui_pause=[{"),
            NATIVE.replace(b"\"t\": \"mouse\"", b"\"t\": \"unknown\""),
            NATIVE.replace(b"\"v\": -1", b"\"v\": 0"),
            NATIVE.replace(b"\"k\": 17", b"\"k\": 17,\n\"k\": 14"),
            NATIVE.replace(b"pad_unbound=PackedStringArray(\"sprint\")", b"pad_unbound=[\"sprint\"]"),
            NATIVE + b"[game]\nlanguage=\"en\"\n",
            b"\0" + NATIVE,
        ):
            with self.subTest(size=len(bad)):
                cfg.write_bytes(bad)
                self.assertFalse(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
                self.assertEqual(self.state_file().read_bytes(), saved)
        cfg.unlink()
        self.assertFalse(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
        self.assertEqual(self.state_file().read_bytes(), saved)

    def test_valid_capture_recovers_corrupt_plain_store_but_not_partial_state(self):
        case, user = self.new_case(TOKEN)
        cfg = user / "settings.cfg"
        cfg.write_bytes(NATIVE)
        store = self.state_file()
        store.parent.mkdir()
        for corrupted in (b"", b"?" * (256 * 1024 + 1), b"not a JSON pool"):
            store.write_bytes(corrupted)
            self.assertTrue(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
            self.assertEqual(json.loads(store.read_bytes()), bindings.parse_native(NATIVE))
        previous = store.read_bytes()
        cfg.write_bytes(PARTIAL)
        self.assertFalse(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
        self.assertEqual(store.read_bytes(), previous, "a partial capture must not lose known actions")

    def test_incomplete_native_or_durable_snapshot_is_not_seeded(self):
        case, user = self.new_case(TOKEN)
        self.assertNotEqual(PARTIAL, NATIVE)
        (user / "settings.cfg").write_bytes(PARTIAL)
        self.assertFalse(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
        self.assertFalse(self.state_file().exists())
        damaged = bindings.parse_native(NATIVE)
        del damaged["actions"]["look_left"]
        self.state_file().parent.mkdir()
        self.state_file().write_text(json.dumps(damaged), encoding="utf-8")
        case, user = self.new_case("b" * 32)
        self.assertFalse(bindings.seed(case, self.profile, STEAM_SESSION[1]))
        self.assertFalse((user / "settings.cfg").exists())

    def test_normal_authenticated_exit_saves_controls_even_if_slots_fail(self):
        case, user = self.new_case(TOKEN)
        (user / "settings.cfg").write_bytes(NATIVE)
        (case / "permanent-auth.json").write_text(json.dumps({"token": TOKEN, "pid": 88}), encoding="utf-8")
        with patch.object(g, "session", return_value=STEAM_SESSION), \
                patch.object(permanent.shared, "finish", side_effect=ValueError("unrelated slot check")):
            with self.assertRaisesRegex(ValueError, "unrelated slot check"):
                permanent.finalize_session(case, self.profile, TOKEN, 88, STEAM_SESSION, 0)
        self.assertEqual(json.loads(self.state_file().read_bytes()), bindings.parse_native(NATIVE))

    @unittest.skipUnless(hasattr(os, "link"), "hardlink checks require a local filesystem")
    def test_linked_native_output_and_profile_state_are_not_used(self):
        case, user = self.new_case(TOKEN)
        cfg = user / "settings.cfg"
        outsider = self.data / "unexpected.txt"
        outsider.write_bytes(NATIVE)
        try:
            os.link(outsider, cfg)
        except OSError as error:
            self.skipTest(f"hardlink fixture unavailable: {type(error).__name__}")
        self.assertFalse(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
        self.assertFalse(self.state_file().exists())
        cfg.unlink()
        cfg.write_bytes(NATIVE)
        self.assertTrue(bindings.harvest(case, self.profile, STEAM_SESSION[1]))
        another_name = self.data / "unexpected-link.json"
        os.link(self.state_file(), another_name)
        seeded_case, seeded_user = self.new_case("b" * 32)
        self.assertFalse(bindings.seed(seeded_case, self.profile, STEAM_SESSION[1]))
        self.assertFalse((seeded_user / "settings.cfg").exists())

    def test_finish_requires_exact_token_pid_account_and_successful_exit(self):
        case, user = self.new_case(TOKEN)
        cfg = user / "settings.cfg"
        cfg.write_bytes(NATIVE)
        receipt = case / "permanent-auth.json"
        receipt.write_text(json.dumps({"token": TOKEN, "pid": 87}), encoding="utf-8")
        with patch.object(g, "session", return_value=STEAM_SESSION), \
                patch.object(permanent.shared, "finish"), patch.object(permanent.menu, "complete") as complete:
            self.assertFalse(permanent.finalize_session(case, self.profile, TOKEN, 88, STEAM_SESSION, 0))
            self.assertFalse(self.state_file().exists(), "wrong native process must not authorize the write")
            receipt.write_text(json.dumps({"token": TOKEN, "pid": 88}), encoding="utf-8")
            self.assertFalse(permanent.finalize_session(case, self.profile, TOKEN, 88, STEAM_SESSION, 26))
            self.assertFalse(self.state_file().exists(), "failed process must not authorize the write")
            with patch.object(g, "session", return_value=(123, 999)), self.assertRaisesRegex(ValueError, "account changed"):
                permanent.finalize_session(case, self.profile, TOKEN, 88, STEAM_SESSION, 0)
            self.assertFalse(self.state_file().exists(), "changed Steam account must not authorize the write")
            self.assertFalse(permanent.finalize_session(case, self.profile, TOKEN, 88, STEAM_SESSION, 0))
            self.assertTrue(self.state_file().exists(), "an authenticated normal exit publishes controls")
            before = self.state_file().read_bytes()
            cfg.write_bytes(bindings.native_bytes(RESET_STATE))
            complete.side_effect = ValueError("restart not approved")
            with self.assertRaisesRegex(ValueError, "restart not approved"):
                permanent.finalize_session(case, self.profile, TOKEN, 88, STEAM_SESSION, 42)
            self.assertEqual(self.state_file().read_bytes(), before)
            complete.side_effect = None
            self.assertTrue(permanent.finalize_session(case, self.profile, TOKEN, 88, STEAM_SESSION, 42))
            self.assertNotEqual(self.state_file().read_bytes(), before, "approved restart publishes before relaunch")
