# HOOD Mod Loader 1.5.0-dev — known limitations

**Experimental development candidate.** This branch targets Windows x64 with HOOD **0.14.34.0 / Steam build 27172461**. See [multiplayer limits](MULTIPLAYER-CANDIDATE.md); live Steam co-op is not yet validated.

| Topic | What to expect |
| --- | --- |
| Game updates | Loader support is pinned to tested native files and build. A new build may skip the loader or require a loader update. If HOOD does not start, use **Recover original** in Setup. A matching mod declaration is not a compatibility guarantee. |
| Community mods | ZIPs are discovered, not downloaded. Changed package bytes require approval before they can run; there is no security sandbox. A package conflict, invalid dependency or unverifiable patch prevents unsafe partial loading. Another mod's startup file is not merged. |
| Independent modules | MCC and Tactical Sliding are separate from the loader. Their current gameplay checks are deferred until their own release; native recipe reconstruction is not a live gameplay test. |
| Language | Loader UI follows the game's supported languages and falls back to English; author-provided metadata is shown as supplied. Setup's interface is English. Windows-owned dialogs and date formatting can still reflect system settings. |
| Older or vanilla saves | If valid module history is unavailable, the loader cannot reconstruct prior mods or their versions. Vanilla can discard the history on its next full save. A missing-mod warning allows continuing but cannot promise that gameplay state survives. The copy-only migration certifications for the old target build do not certify migrating to build 27172461. |
| Native slot deletion | The game's explicit delete confirmation is unchanged. The loader's backup checks for loading a slot do not create a separate pre-delete backup. |
| Steam Cloud | Steam handles the normal transfer and any conflicts. Local backups, module ZIPs and approvals are not synchronized by the loader. Account/app Cloud flags and a local save test are not evidence of a fresh transfer or recovery on another device. |
| Backup storage | Restore changes the local slot only. You need a valid local copy to restore. If there is an existing slot, the tool attempts to verify a backup before replacing it and refuses unsafe writes. |
| Setup | The EXE is unsigned. If no valid local runtime exists, **Install / Update** needs internet access to fetch the pinned official Python archive. **Backups** needs a verified installed or cached runtime; it does not download one. Recovery and uninstallation do not need the runtime. Verify the Setup checksum and leave Windows security enabled. Setup does not change Windows permissions or replace a foreign startup file. |
