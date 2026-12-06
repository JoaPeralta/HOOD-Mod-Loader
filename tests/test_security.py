"""Synthetic checks only: no Steam client, game, real saves, or installer."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "product")]
import carrier
import discovery
import engine
import guard
import local_paths
import schema
import shared
from tools import build_payload


class PathBoundary(unittest.TestCase):
    def test_expected_paths(self):
        for value in (r"C:\Games\Steam", "d:/Steam Games/x86_", "E:/Écosystème/Steam", "c:/"):
            with self.subTest(value=value):
                self.assertTrue(local_paths.drive_path_syntax(value))

    def test_nonlocal_or_ambiguous_paths(self):
        for value in (r"\\server\share\Steam", r"\\?\C:\Steam", r"\\.\C:\Steam", r"C:Steam",
                      r"\Steam", r"C:\Games\..\Steam", r"C:\Games\.\Steam", r"C:\Steam:ads",
                      r"C:\Steam.\library", r"C:\Steam \library", r"C:\AUX .txt", r"C:\COM¹.dll"):
            with self.subTest(value=value):
                self.assertFalse(local_paths.drive_path_syntax(value))

    def test_bad_input_stops_before_mount_query(self):
        with patch.object(local_paths, "_fixed_mount") as check:
            with self.assertRaises(ValueError):
                local_paths.require_local(r"\\server\share\Steam")
            check.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows drive API contract")
    def test_nonfixed_volume_is_rejected(self):
        with patch.object(local_paths, "_fixed_mount", return_value=False) as check:
            with self.assertRaises(ValueError):
                local_paths.require_local("J:/Steam")
            check.assert_called_once_with("J:\\")

    def test_explicit_network_game_never_reaches_filesystem_probe(self):
        with patch.object(discovery.g, "read", return_value={}), patch.object(discovery.g, "check_anchor") as probe:
            with self.assertRaises(ValueError):
                discovery.locate(r"\\server\share\steamapps\common\HOOD")
            probe.assert_not_called()

    def test_managed_child_discards_inherited_slot_routing(self):
        inherited = {"Hood_Native_Slots": "external", "HOOD_NATIVE_LEGACY": "1",
                     "HOOD_SLOT_SESSION": "forged", "hood_slot_extra": "forged", "KEEP_ME": "yes"}
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, inherited, clear=True), \
                patch.object(guard, "tree"), patch.object(guard, "safe", side_effect=lambda path: path):
            result = guard.environment(Path(temp))
        self.assertFalse(any(key.lower().startswith(("hood_native_", "hood_slot_")) for key in result))
        self.assertEqual(result["KEEP_ME"], "yes")


class RecipeBoundary(unittest.TestCase):
    recipes = ROOT / "product/core/recipes"

    def test_stock_only_recipe_has_no_literal_insert(self):
        path = self.recipes / "achievements.json"
        recipe = json.loads(path.read_bytes())
        self.assertTrue(all(isinstance(op, list) for _, _, parts in recipe["edits"] for op in parts))

    def test_missing_recipes_cannot_be_packaged(self):
        incomplete = ROOT / "tests" / "absent-integration-fixture"
        with self.assertRaisesRegex(ValueError, "Missing reviewed integration recipe"):
            build_payload.recipe_inputs(incomplete)

    def test_admitted_recipes_and_adapters_match_overlay(self):
        packaged = build_payload.recipe_inputs(self.recipes)
        self.assertEqual({Path(path).stem for path in packaged}, engine.CORE_RECIPES)
        for target in build_payload.NATIVE.values():
            if target != "scripts/ui/hud.gd":
                self.assertIn(target, engine.GUARDS)
        for name, data in packaged.items():
            recipe = json.loads(data)
            self.assertEqual(recipe["target"], build_payload.NATIVE[Path(name).stem])
            for _, _, parts in recipe["edits"]:
                for fragment in parts:
                    if isinstance(fragment, str) and 'preload("res://hood_loader/' in fragment:
                        adapter = fragment.split('preload("res://hood_loader/')[1].split('"')[0]
                        self.assertIn(adapter, engine.OVERLAY_ASSETS)
                        self.assertIn("core/" + adapter, build_payload.CORE)

    def test_malformed_recipe_fails_before_packaging(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            original = json.loads((self.recipes / "achievements.json").read_bytes())
            path = directory / "achievements.json"
            for changes in ({"target": "scripts/boot.gd"}, {"base": None},
                            {"edits": [[1, 2, [[True, 3]]]]}, {"edits": [[1, 3, []], [2, 3, []]]}):
                path.write_text(json.dumps({**original, **changes}), encoding="utf-8")
                with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "Invalid integration recipe"):
                    build_payload.recipe_inputs(directory)

    def test_stock_span_uses_local_source_and_verifies_hash(self):
        text = "first\nsecond\n"
        expected = "second\nsecond\n"
        contract = {"target": "scripts/example.gd", "base": engine.digest(text.encode()),
                    "result": engine.digest(expected.encode()), "edits": [[0, 6, [[6, 13]]]]}
        self.assertEqual(engine.apply(text, engine.reconstruct(text, contract)), expected)
        with self.assertRaisesRegex(ValueError, "Unrecognized stock source"):
            engine.reconstruct(text.upper(), contract)
        with self.assertRaisesRegex(ValueError, "Reconstructed script mismatch"):
            engine.reconstruct(text, {**contract, "edits": [[0, 6, [[6, 12]]]]})
        with self.assertRaisesRegex(ValueError, "Reconstructed script mismatch"):
            engine.reconstruct(text, {**contract, "result": "0" * 64})

    @unittest.skipUnless(os.environ.get("HOOD_LICENSED_STOCK"), "No licensed stock fixture supplied")
    def test_exact_stock_core_overlay(self):
        game = Path(os.environ["HOOD_LICENSED_STOCK"])
        self.assertEqual({name: engine.sha(game / name) for name in engine.FILES}, engine.FILES)
        stock = engine.Pack(game / "HOOD.pck")
        core = ROOT / "product/core"
        assets = {"hood_loader/" + name: (core / name).read_bytes() for name in engine.OVERLAY_ASSETS}
        for path in sorted(self.recipes.glob("*.json")):
            with self.subTest(recipe=path.name):
                recipe = json.loads(path.read_bytes())
                source = engine.gdtext.to_source(stock.read(recipe["target"] + "c"))
                edits = engine.reconstruct(source, recipe)
                self.assertEqual(engine.digest(engine.apply(source, edits).encode()), recipe["result"])
                with self.assertRaisesRegex(ValueError, "Unrecognized stock source"):
                    engine.reconstruct(source + "\n", recipe)
        code = engine.multiplayer_base([], "a" * 64, schema.GAME_VERSION)
        overlay, footprint = engine.render(ROOT / "product", stock, [], assets, code)
        self.assertFalse(footprint)
        self.assertEqual(len(overlay), len(assets) + 2 * len(engine.CORE_RECIPES) + 1)
        session = json.loads(overlay["hood_loader/session.json"])
        self.assertEqual(session["modules"], [])
        self.assertEqual(session["compatibility_base"], code)


class SaveHeaderWireCompatibility(unittest.TestCase):
    roster = [["mobile-command-center", "1.0.3"]]

    @staticmethod
    def slot(token, extra=b""):
        return (b'{"opaque":1e0,"hood_modular":{"format":"hood-modular.slot","schema":' + token
                + b',"modules":[{"module_id":"mobile-command-center","version":"1.0.3"}]' + extra + b'}}')

    def test_integer_and_godot_decimal_schema_identify_missing_mcc(self):
        for token in (b"1", b"1.0"):
            raw = self.slot(token)
            with self.subTest(token=token):
                self.assertEqual(carrier.scan(raw), ("known", self.roster))
                with patch.object(shared.g, "read", return_value={}), patch.object(shared.g, "atomic") as atomic, \
                        patch.object(shared, "automatic_backup", return_value={"id": "verified"}) as backup:
                    root = Path("synthetic-only")
                    result = shared.slot_risk(root, 4, raw, *carrier.scan(raw), [], [])
                    self.assertEqual(result["missing"], ["mobile-command-center"])
                    self.assertFalse(result["unknown"])
                    self.assertEqual(result["backup"], "verified")
                    backup.assert_called_once_with(root, 4, raw, self.roster, "missing-modules")
                    atomic.assert_called_once_with(root / "provenance/4.json", engine.canon({"header_seen_sha": engine.digest(raw)}))

    def test_only_exact_decimal_spelling_is_recognized(self):
        for token in (b"1e0", b"1.00", b"1.0e0", b"1.00000000000000000000000001", b"0.99999999999999999",
                      b"true", b'"1.0"', b"2", b"2.0"):
            with self.subTest(token=token):
                self.assertEqual(carrier.scan(self.slot(token)), ("protected", []))

    def test_schema_compatibility_preserves_shape_and_duplicate_checks(self):
        for extra in (b',"schema":1', b',"unexpected":1.0'):
            with self.subTest(extra=extra):
                self.assertEqual(carrier.scan(self.slot(b"1.0", extra)), ("protected", []))
        self.assertEqual(carrier.scan(self.slot(b"01")), ("unreadable", []))


if __name__ == "__main__":
    unittest.main()
