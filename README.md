# HOOD Mod Loader

HOOD Mod Loader manages single-player mods for a legitimate Steam installation of HOOD. Version **1.4.3** targets **Windows x64**, **HOOD 0.14.31.0**, and **Steam build 27105890**.

## Install and play

1. Get `HOOD-Mod-Loader-1.4.3.zip` from the GitHub Releases tab. Verify its [SHA-256](docs/RELEASE-1.4.3.md) and extract it to a local drive. Setup is unsigned; do not disable Windows security.
2. Close HOOD and wait for Steam to finish syncing. Run **HOOD Mod Loader Setup.exe** and select **Install / Update**. If the game is not detected, use **Locate HOOD** to select the folder containing `HOOD.exe` (usually `steamapps/common/HOOD` within your Steam library).
3. Place the ZIPs of any modules you trust in `mods` beside `HOOD.exe`. Start the game normally from Steam. Open **MODS**, select your modules, and choose **Apply & restart**.

Setup reuses a verified private Python runtime or downloads the pinned official Python archive when needed. No separate Python installation or prerequisite ZIP is required. The installed loader and **Backups** use the local runtime; Steam's own connectivity and Cloud behavior are separate.

## What it does

- Approves modules by exact ZIP contents and checks dependencies and conflicts before loading. Modules are not sandboxed.
- Shows save provenance and warns about missing modules. **Backups** lists and restores verified local checkpoints.
- **Recover original** removes the loader-owned startup hook. **Uninstall** also removes its verified installed files without deleting user module ZIPs, saves, or backups.
- Builds native integrations from the exact verified stock resources on the player's machine. Neither the repository nor the download contains copies of the game's code, assets, or binaries.

## Documentation

| Guide | Start here for |
| --- | --- |
| [Player guide](docs/PLAYER-GUIDE.md) · [Español](docs/PLAYER-GUIDE.es.md) | Updates, save recovery and common issues |
| [1.4.3 release notes and SHA-256](docs/RELEASE-1.4.3.md) · [Changelog](docs/CHANGELOG.md) | Changes and exact release artifacts |
| [Known limitations](docs/KNOWN-LIMITATIONS.md) · [Validation](docs/VALIDATION.md) | Compatibility, verified scenarios and coverage limits |
| [Build](BUILD.md) · [Architecture](docs/ARCHITECTURE.md) · [Module development](docs/DEVELOPERS.md) | Build Setup from source, review boundaries, or write a module |
| [Network and dependencies](docs/NETWORK-AND-DEPENDENCIES.md) · [Third-party notices](THIRD-PARTY.md) | Download behavior and upstream terms |
| [Contributing and bug reports](CONTRIBUTING.md) · [Security](SECURITY.md) | Make changes or report issues safely |

## License

The loader's original code and documentation are licensed under the [MIT License](LICENSE). Third-party terms and notices remain independent; see [THIRD-PARTY.md](THIRD-PARTY.md) and [notices](notices/). This grant does not cover HOOD, Steam, or separately distributed modules. **MCC and Tactical Sliding are not included or licensed by this repository.**
