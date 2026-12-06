# HOOD Steam build 27172461 compatibility

The unpublished 1.4.5 candidate targets HOOD 0.14.34.0 on Windows x64. Support remains pinned to one exact Steam build. This is an update to the single-player loader, not a multiplayer or save-format change.

## What changed

| Area | Compatibility change |
| --- | --- |
| Stock identity | Update the build, product version, and SHA-256 pins for `HOOD.exe` and `HOOD.pck`. The three Steam integration DLLs are byte-identical to build 27127081. |
| Loader recipes | Re-anchor `boot`, `hud_observer`, `main_menu`, and `net_manager`. The other four recipes and all eight remaps are unchanged. The Mods row participates in the updated native main menu's keyboard navigation. |
| Mobile Command Center | The separately packaged 1.0.5 candidate updates its HUD recipe. The three catalog/customization recipes and authored resources remain unchanged. |
| Tactical Sliding | The separately packaged 1.0.6 candidate updates the player recipe for the game's native Toggle Sprint. The native sprint latch and its cancellation stay in place; the module reads its intent before crouch and can carry only its own pending slide input through the short run-in window. |

## Local verification

The optional stock check compares all five file hashes, reconstructs all eight loader recipes, checks rejection of unexpected source, and assembles a loader-only overlay in memory. Point it to a legitimate, read-only installation of this exact build; no game files are copied and HOOD is not launched.

```powershell
$env:HOOD_LICENSED_STOCK = 'C:\path\to\steamapps\common\HOOD'
python -IB -m unittest discover -s tests -v
```

Module ZIPs are independent from the loader. They were checked against exact stock in isolation and in combination. Neither file checks nor synthetic adapter tests prove live gameplay, save migration, or Steam Cloud behavior.
