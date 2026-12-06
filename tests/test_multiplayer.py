"""Manual compatibility and exact-stock recipe checks; never launch the game."""
import copy
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "product"))
import engine
import schema

STOCK_FIXTURE = os.environ.get("HOOD_LICENSED_STOCK")


class CompatibilityTests(unittest.TestCase):
    def make_module(self, account_root, mid, config=None, requires=None):
        folder = Path(account_root) / mid
        folder.mkdir(parents=True)
        manifest = {
            "schema": 1, "name": "Test module", "id": mid, "version": "1.0.0",
            "builds": [engine.BUILD], "dependencies": requires or {},
            "resources": {f"mods/{mid}/data.gd": "data.gd"},
            "patches": {}, "generators": [], "legacy_paths": [], "hooks": [],
        }
        if config is not None:
            manifest["multiplayer_config"] = config
        (folder / "mod.json").write_bytes(engine.canon(manifest))
        (folder / "data.gd").write_bytes(b"extends Node\n")
        return folder, schema.snapshot(folder)

    def fingerprint(self, modules, integrity="a" * 64, game=schema.GAME_VERSION):
        return engine.multiplayer_base(modules, integrity, game)

    def test_identical_trusted_bytes_match_across_paths_and_input_order(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = Path(directory)
            first, second = {}, {}
            for catalog, machine in ((first, "alice"), (second, "bob")):
                _, catalog["support"] = self.make_module(paths / machine, "support", {})
                _, catalog["feature"] = self.make_module(paths / machine, "feature", {"hard_mode": True}, {"support": "1.0.0"})
            approved = {mid: module["_digest"] for mid, module in first.items()}
            a = schema.resolve(first, ["feature"], approved)
            b = schema.resolve(second, ["feature", "support"], approved)
            self.assertEqual([m["id"] for m in a], ["support", "feature"])
            self.assertRegex(self.fingerprint(a), r"^[a-f0-9]{64}$")
            self.assertEqual(self.fingerprint(a), self.fingerprint(b))

    def test_effective_order_bytes_versions_dependencies_and_config_differ(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = Path(directory)
            _, a = self.make_module(paths, "first", {})
            folder, b = self.make_module(paths, "second", {"mode": 0})
            original = self.fingerprint([a, b])
            self.assertNotEqual(original, self.fingerprint([b, a]))
            self.assertNotEqual(original, self.fingerprint([a]))
            self.assertNotEqual(original, self.fingerprint([a, b], game="0.14.34.1"))
            self.assertNotEqual(original, self.fingerprint([a, b], integrity="b" * 64))
            with patch.object(engine, "BUILD", engine.BUILD + 1):
                self.assertNotEqual(original, self.fingerprint([a, b]))
            with patch.object(engine, "LOADER_VERSION", "9.0.0"):
                self.assertNotEqual(original, self.fingerprint([a, b]))
            for field, value in (
                ("version", "1.0.1"), ("dependencies", {"first": "1.0.0"}),
                ("multiplayer_config", {"mode": 1}),
            ):
                altered = copy.deepcopy(b)
                altered[field] = value
                self.assertNotEqual(original, self.fingerprint([a, altered]), field)
            (folder / "data.gd").write_bytes(b"extends RefCounted\n")
            self.assertNotEqual(original, self.fingerprint([a, schema.snapshot(folder)]))

    def test_undeclared_configuration_never_produces_a_code(self):
        self.assertRegex(self.fingerprint([]), r"^[a-f0-9]{64}$")
        with tempfile.TemporaryDirectory() as directory:
            _, unknown = self.make_module(directory, "legacy")
            self.assertFalse(self.fingerprint([unknown]))

    def test_config_admits_only_bounded_booleans_and_integers(self):
        with tempfile.TemporaryDirectory() as directory:
            _, base = self.make_module(directory, "fixture", {})
            del base["_digest"], base["_files"]
            schema.validate({**base, "multiplayer_config": {"friendly_fire": False, "level": -3}})
            for value in ([], {"path": "C:/Users/one"}, {"speed": 1.0}, {"speed": 2**31}, {"Bad-Key": 0}):
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "multiplayer gameplay"):
                    schema.validate({**base, "multiplayer_config": value})


@unittest.skipUnless(STOCK_FIXTURE, "set HOOD_LICENSED_STOCK to a read-only, licensed HOOD installation")
class StockMultiplayerWiring(unittest.TestCase):
    def test_candidate_restores_steam_only_and_retains_pinned_guards(self):
        path = Path(STOCK_FIXTURE) / "HOOD.pck"
        self.assertEqual(engine.sha(path), engine.FILES["HOOD.pck"], "not the exact supported stock pack")
        pack = engine.Pack(path)
        product = ROOT / "product"
        assets = {f"hood_loader/{name}": (product / "core" / name).read_bytes()
                  for name in engine.OVERLAY_ASSETS}
        data, _ = engine.render(product, pack, [], assets, "b" * 64)
        target = "scripts/autoload/net_manager.gd"
        net = data[target].decode()
        bootstrap = (product / "core" / "bootstrap.gd").read_text(encoding="utf-8")

        def method(name, source=net):
            return re.search(rf"(?ms)^func {name}\(.*?(?=^func |\Z)", source)[0].rstrip()

        stock_net = engine.gdtext.to_source(pack.read(target + "c"))
        for name in ("nudge_host", "_rpc_client_waiting", "_on_peer_disconnected"):
            self.assertEqual(method(name), method(name, stock_net), name)
        self.assertEqual(method("leave").replace("\t_hood_pending_host_slot.clear()\n", ""), method("leave", stock_net))

        self.assertNotIn("_bind_steam()", method("_ready"))
        self.assertLess(bootstrap.index("active=true"), bootstrap.index('net.call("_bind_steam")'))
        self.assertLess(method("host_steam").index("take_host_slot"), method("host_steam").index("Steam.createLobby"))
        self.assertLess(method("_on_steam_lobby_created").index("current_slot_proof"),
                        method("_on_steam_lobby_created").index("SteamMultiplayerPeer.new"))
        self.assertLess(method("join_steam_lobby").index("steam_allowed"), method("join_steam_lobby").index("Steam.joinLobby"))
        self.assertIn("start_loopback", method("host_game"))
        self.assertIn("DENIAL", method("join_game"))
        self.assertNotIn("create_client", method("join_game"))
        host_request=method("host_steam")
        join_request=method("join_steam_lobby")
        join_callback=method("_on_steam_lobby_joined")
        host_callback=method("_on_steam_lobby_created")
        self.assertIn("_hood_join_lobby_in_flight != 0", host_request)
        self.assertIn("_hood_lobby_creation_in_flight", join_request)
        self.assertNotIn("connection_failed", host_request.split("if hood_slot.is_empty()", 1)[0])
        self.assertNotIn("connection_failed", join_request.split("if not HoodNativeCoop.steam_allowed", 1)[0])
        self.assertLess(join_callback.index("lobby_id != _hood_join_lobby_in_flight"),
                        join_callback.index("steam_lobby_id = lobby_id"))
        self.assertLess(join_callback.index("_pending_steam_join_lobby != lobby_id"),
                        join_callback.index("steam_lobby_id = lobby_id"))
        self.assertIn("lobby_id != steam_lobby_id", join_callback)
        self.assertLess(host_callback.index("not _hood_lobby_creation_in_flight"),
                        host_callback.index("steam_lobby_id = lobby_id"))
        self.assertIn("join_steam_lobby", method("_consume_steam_launch_invite"))
        self.assertIn("PLAY_TILES[2]", data["scripts/ui/menu_play_window.gd"].decode())
        session = json.loads(data["hood_loader/session.json"])
        self.assertEqual(session["compatibility_base"], "b" * 64)
        self.assertIn(target, engine.GUARDS)
        self.assertIn("scripts/ui/menu_play_window.gd", engine.GUARDS)


if __name__ == "__main__":
    unittest.main()
