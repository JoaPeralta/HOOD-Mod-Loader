# HOOD Steam build 27127081 compatibility

Loader 1.4.3 rejects this game update before installation or overlay composition. Loader 1.4.4 accepts the new verified stock build without changing any integration recipe or relaxing the Steam, file, or install-ownership checks. It does not support both builds simultaneously.

## What changed in HOOD

| Check | 27105890 → 27127081 | Effect on the loader |
| --- | --- | --- |
| Steam manifest and game version | Build `27105890` → `27127081`; product version `0.14.31.0` → `0.14.32.0` | 1.4.3 rejects the new build. 1.4.4 pins it and reports the new version when evaluating module declarations. |
| `HOOD.exe` and `HOOD.pck` | Both changed. The PCK directory grew from 8,134 to 8,137 entries: five added, two removed, 137 retained entries with changed size or directory digest. | The old two whole-file SHA-256 values no longer match. The pack format is still Godot PCK 4 / Godot 4.7.2. |
| Steam integration libraries | `steam_api64.dll` and both GodotSteam template DLLs are byte-identical. | Their three SHA-256 pins are unchanged. |
| Project settings and native integration targets | The only serialized project setting that changed is `application/config/version`. Thirteen compiled scripts elsewhere in the pack changed. All eight loader targets and their remaps are byte-identical. | No recipe, stock-span offsets, recipe hashes, or native adapter edits were required. |

These are measurements from the two licensed stock installations. They do not establish the upstream gameplay intent of the changed resources. No stock files or decoded scripts are included in the release.

## Focused verification

- Compared `achievements`, `boot`, `hud_observer`, `main_menu`, `menu_play_window`, `net_manager`, `save-commit` and `slot-picker` on both stock PCKs. Each compiled target, remap and reconstructed-output hash matched. All eight recipes reject a modified decoded preimage. Core-only composition produced the same 26 overlay entries on both PCKs.
- The exact released 1.4.3 Setup refused the new manifest before writing to a test installation. The compiled 1.4.4 Setup upgraded a 101-file installation reconstructed from the exact verified 1.4.3 payload with a copied unmodified Steam manifest and five matching stock files. It retained the owned startup hook, verified Python runtime and cache, and synthetic profile, backup and module markers. The test used a separate local fixture and did not launch HOOD or modify the live installation or saves.
- Six existing recipe and packaging tests passed. The candidate ZIP was inspected for the exact compiled Setup and text-only payload, including the project MIT license and independent third-party notices. Its ZIP member checksums and payload integrity manifest matched.

This is not a gameplay, save migration, standalone module, or Steam Cloud test. A module's version declaration is advisory; separately distributed modules should be verified on the new game build before being enabled. See the [release notes and hashes](RELEASE-1.4.4.md).
