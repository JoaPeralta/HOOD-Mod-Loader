# HOOD Mod Loader 1.5.0-dev — developer guide

HOOD Mod Loader **1.5.0-dev** is an Early Access loader for Windows x64. The installer does not bundle modules. The supported native loader target is Godot 4.7.2, HOOD **0.14.34.0** / Steam **27172461**. Authors declare their own target game version; this is independent of the loader's pinned native build. Module identifiers and manifest schema 1 are unchanged; this branch adds the optional [multiplayer configuration declaration](MULTIPLAYER-CANDIDATE.md). The loader does not build or redistribute the optional modules. The prior public name, HOOD Modular, remains in legacy storage and internal compatibility identifiers; changing it there is not part of the upgrade.

## Mod ZIP layout

Put one directory whose name equals the module ID in the ZIP. Supply one manifest plus the files it refers to. Preserve a stable ID on updates. Place the ZIP in `mods` beside `HOOD.exe`.

Example `my-note/mod.json`:

    {"schema":1,"id":"my-note","version":"1.0.0","name":"My Note","author":"Example Studio","description":"Reports when the managed loader session starts.","game_version":"0.14.34.0","builds":[27172461],"dependencies":{},"resources":{"mods/my-note/note.gd":"note.gd"},"patches":{},"generators":[],"legacy_paths":[],"hooks":[{"event":"session.ready","script":"mods/my-note/note.gd","method":"on_session"}]}

Example `my-note/note.gd`:

    extends Node
    func on_session(_context: Dictionary) -> void:
        print("My Note: session ready")

`game_version` is the exact four-part version reviewed by the author; `builds` remains supported as a declaration for older schema-1 packages. An older, newer or different declaration is advisory. It does not override approval, exact dependency versions, resource/patch ownership or source anchors. If the graph cannot be built safely, no partial package is loaded. Matching versions do not guarantee compatibility. The loader shows manifest names, authors and descriptions exactly as supplied; it does not automatically translate third-party text.

Package `resources` under your module namespace. No DLLs, executables, arbitrary installer commands, linked or escaping paths, or arbitrary native-resource shadows. Discoveries and previews never run packages. Changed content needs explicit approval. A package replacement can keep its requested enabled state but will not execute without new approval. Mod code is not a security sandbox. No automatic downloads, mod-specific save analysis, semantic patch merging, or multiplayer replication is provided.

Hooks (`session.ready`, `hud.ready`) dispatch after native Steam ownership checks, in deterministic dependency order. Hook arguments are isolated data copies. Published 1.4.4 is solo-only. This branch enables [experimental native Steam co-op](MULTIPLAYER-CANDIDATE.md), with no managed LAN/direct-IP support or custom multiplayer protocol. Dispatching a hook does not make it safe to replicate, and co-op has not been verified with two Steam accounts.

## Steam and storage boundaries

- Setup places only an owned, minimal startup `override.cfg` and creates a `mods` input directory beside the stock executable. It does not replace the executable, PCK, or DLLs, alter Steam launch options, or write Cloud preferences. The owned file is published without replacement; recovery removes only exact verified owned bytes.
- The early Godot autoload must decide before target resources are cached. Its local helper verifies the installed build and stock file hashes, prepares the selected trusted graph, and returns a digest-checked overlay. Startup on an unsupported loader build does not attempt a module graph. Keep the smallest bootstrap independent from mod/native class references. A skipped bootstrap is not evidence that all future engine updates are compatible with it; the installer remains the recovery path.
- Native menu requests pass through the helper for fresh ZIP, integrity, trust, dependency, conflict and validation checks. Apply previews the complete proposed graph; a single approval covers only the listed new or changed ZIP contents. The running graph is never hot-reloaded. A restart goes through Steam after the original process has exited; don't bypass Cloud synchronization or choose a conflict programmatically.
- State lives outside the game directory. The historical default install path is `%USERPROFILE%/Games/HOOD Modular`, and its private sibling remains `HOOD Modular - Private`. Updates/uninstall preserve the ZIP inbox, native slots and the local backup vault. The setup's backup panel runs from a verified embedded support payload and does not depend on HOOD booting.
- No game binaries or resource packs sourced from Steam are distributed. Native recipes are locally applied to author-identified resources in the legitimate installed game.

## Save provenance and recovery

The reserved root key is `hood_modular`; v1 shape:

    {"format":"hood-modular.slot","schema":1,"modules":[{"module_id":"example","version":"1.0.0"}]}

The verifier caps 128 unique ASCII IDs / 24 KiB and accepts IDs/versions up to 48 characters. The data is an observation of the approved graph, never approval or an instruction to load modules. No paths, personal identifiers, or approval fingerprints are portable. A managed empty graph is distinct from absent or invalid history. Native vanilla can load the JSON but remove the unknown field on its next complete save.

The native SaveGame path embeds history before committing a save, including autosave. First loader-managed use of a save without known mod history creates a local backup silently. The absence of portable metadata alone does not establish lost history. Native slot badges use only verified metadata and a current installed manifest for any version advisory; they do not reconstruct unknown history. If local evidence indicates a risk or required modules are absent or inactive, the native slot flow displays the verified backup and asks whether to continue. The actual backup filename and folder appear in a collapsed details section to keep the warning compact. Backups are exact bytes in content-addressed local blobs plus separate records; a record's stable opaque ID, not its path, identifies the recovery action. Restore verifies the source, backs up the displaced bytes, uses no-replace publication with checked Windows handles and a recovery journal, and leaves a concurrent newer destination alone. Steam's normal lifecycle owns remote transfer, not this tool. Use only disposable fixture slots for QA.

## Reference mechanisms

- [Godot resource packs](https://docs.godotengine.org/en/stable/tutorials/export/exporting_pcks.html): mount before protected native resources are preloaded.
- [Godot Mod Loader package design](https://wiki.godotmodding.com/guides/modding/mod_structure/): ZIP-based distribution; this does not imply package compatibility.
- [Steam Cloud](https://partner.steamgames.com/doc/features/cloud): pre/post session sync and platform save masks. A local test, both account/app Cloud flags, an exact official download, and a normal second-machine recovery are separate evidence.
