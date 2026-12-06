# Multiplayer development candidate

**Target:** 1.5.0-dev on HOOD 0.14.34.0 / Steam build 27172461. This worktree incorporates the independently verified [local 1.4.5 solo compatibility update](COMPATIBILITY-27172461.md); it is not that release ZIP and has not been validated with two Steam accounts.

## Compare before you play

1. Start the candidate through normal Steam Play with the verified permanent loader installed. Keep the same approved mods active on both machines.
2. Open **MODS** and select **Copy multiplayer fingerprint**. Compare the complete SHA-256 value with the other player. This describes the mounted mods, not pending selections. Restart after choosing different mods.
3. Match the code before using the stock Steam host or friend-join screen. Prefer a friends-only test lobby and disposable saves. Matching values do not prove that a mod supports co-op.

The pre-session fingerprint includes the exact stock build and version, loader version and integrity ID, resolved module order, module IDs and versions, dependencies, verified package contents and declared gameplay configuration. It excludes machine-specific paths, accounts, saves and gameplay state. Stock difficulty and friendly fire come from the host; difficulty can come from the selected save rather than the new-game setting. The pre-session code deliberately does not claim to know those values. The copy button always copies the pre-session code. MODS is exposed in the main menu, not as an in-session comparison screen.

The manifest may include `"multiplayer_config": {"enable_rule": true, "difficulty_offset": 1}`. Keys are lowercase identifiers; values are booleans or signed 32-bit integers. This declares the effective gameplay options fixed by the verified package, not arbitrary settings read from disk. Use an empty object only after checking that no external gameplay settings are used. Undeclared configuration in any active mod yields **unavailable**, not a comparable code. A declaration must be truthful: trusted module code is not sandboxed. Existing modules still load without the field; this opt-in field is not recognized by the published 1.4.4 or separate local 1.4.5 solo loader.

## Native behavior and limits

- Managed Steam hosting, discovery and invites use HOOD's existing networking. The loader does not add RPCs, send fingerprints, reject mismatches automatically or make third-party mods multiplayer-aware.
- Steam operations require the verified permanent loader and native entitlement. Steam callbacks are bound after the authenticated managed startup. Hosting also requires a recently approved native slot; the loader rechecks that exact slot when the native lobby is created. A canceled Steam operation must resolve before the next operation; restart the game if Steam never responds.
- The loader keeps its original loopback solo behavior. Managed LAN hosting/direct-IP joins remain disabled, including stock autostart routes that bypass the slot picker. Original game files and existing slot-backup or recovery rules are not replaced by the candidate.
- Mobile Command Center 1.0.5 and Tactical Sliding 1.0.6 are independent, unmodified ZIPs. The loader composes them against this exact stock build, separately and together. Neither declares multiplayer settings, so enabling either makes the copyable fingerprint unavailable; composition does not certify either module in multiplayer. [The separate Imaakaw implementation](https://github.com/Imaakaw/HOOD-Mod-Loader/blob/c144bb0a59b60ae0396929e21639985053607934/README.md#L191-L214) describes a loopback test; that is not Steam P2P evidence for this loader.

## Verify the candidate

- Python: `python -IB -m unittest discover -s tests -v`. Optionally set `HOOD_LICENSED_STOCK` to the directory of a read-only legitimate stock installation to verify all five file pins, eight native recipes, restored native control flows, and preservation of the updated stock disconnect and waiting behavior. The tests do not run the game.
- Godot: `python -IB tests/run_native_smoke.py --godot <official-godot-console-exe>`. Uses inert fixtures for entitlement rejection, solo and save safeguards, host-slot proof and fingerprint behavior.
- In-memory composition was checked for the loader only, each exact module ZIP individually, and both together (26, 43, 28 and 45 resources respectively). The checks do not install anything or open the game.
- Release acceptance still requires two legitimate Steam clients: host an isolated disposable slot, compare codes, invite while in the main menu and with the second client closed, join, disconnect, return to the menu, and retry. Verify the host can save and the client does not write the host's slot; include positive solo and local recovery checks. Do not use the ordinary shared saves for this QA.
