# System architecture and ownership

The loader is additive. Its installer verifies an exact supported local Steam game and installs a loader-owned configuration hook. It does not replace the game executable, stock pack or vendor libraries.

| Zone | Responsibility | Boundary |
| --- | --- | --- |
| `installer/` | WinForms Setup, app-owned installation receipt, recovery and local backup UI | Runs as the caller; passes read-only checked local paths to discovery. Never deliberately follows a network drive, device alias or reparse point. |
| `product/core/` | Godot bootstrap, facade, guarded local overlay | Exact stock fingerprint and pinned contract. Only data and reviewed mod code are admitted. |
| `product/*.py` | Trust, module graph, reproducible overlay, Steam handoff, save history | Program data is external to original game files; no automatic changes to Steam Cloud. |
| `product/core/recipes/` | Pinned integration targets and same-target stock span references | No game GDScript is stored. The engine verifies both the canonical stock source and rendered result, and rejects incomplete integration. |
| `product/core/native_*.gd` | Loader-owned boot, session, UI, and save adapters mounted under `res://hood_loader/` | Use the existing Steam service and loader facade; no replacement entitlement service, custom multiplayer protocol, or Cloud changes. |
| `notices/` | Runtime notice evidence | Separate from project licensing or acknowledgement of publisher rights. |

## Startup

1. Setup validates an absolute directly mounted fixed drive before any Steam path probe; root-down attribute checks reject redirected Windows filesystem components. A mounted network drive, UNC path, device path and drive-relative path are not alternatives.
2. Steam launches retail HOOD normally. The exact owned configuration references the external loader; the launcher validates both the stock build and actual local process.
3. The host validates the loader manifest and exact module ZIP approvals, then materializes integration against verified stock. Generated stock/native output stays on the player's machine.
4. The game mounts a local overlay subject to native startup and session guards. Version selection and approval use exact identities; an accepted module is not certified for multiplayer.

The eight recipes cover boot authorization, achievements, HUD observation, the MODS row, play selection, networking restrictions, numbered save commits, and slot selection. The boot adapter checks both the isolated profile and genuine Steam ownership. Published 1.4.4 is solo-only and confines its peer to loopback. This branch retains loopback solo and exposes [experimental native Steam hosting and joins](MULTIPLAYER-CANDIDATE.md) only after authenticated managed startup. Hosting requires the previously authorized native save slot. Managed LAN/direct-IP remain disabled; there is no custom protocol or two-account certification. The ownership receipt is unchanged.

The 1.4.4 download carries no Python or Microsoft runtime binaries. Setup verifies the embedded payload and the exact runtime member lock. It prefers a verified installed runtime, then the per-target private runtime cache. Only **Install / Update** may fetch the pinned official Python archive if neither local copy verifies, and Setup rechecks the game and install ownership before writing the installation. A fully verified local runtime snapshot is cached atomically for the backup window. See [network and dependencies](NETWORK-AND-DEPENDENCIES.md).

## Backup and recovery

The save window remains busy while its child owns a potentially live transaction. A slow-worker notice does not release the session, enable conflicting operations, or clean scratch files early. The worker's own shared lock and checked file replacement remain in force. Steam Cloud remains independent: a successful local restore is not a claim about future synchronization.

Recovery only removes the exact loader-owned startup hook. Uninstall uses the receipt to remove unchanged loader files and keeps independent modules and backup data. To test this contract, use generated fixtures or a separate licensed guest profile—not an active player save.

Native save commits preserve unknown or protected `hood_modular` metadata. A numbered-slot receipt is published only after a successful native write and a matching readback hash; it is not itself authorization to write or overwrite a save.
