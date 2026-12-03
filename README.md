<p align="center">
  <img src="docs/assets/banner.svg" alt="HOOD Mod Loader — Play. Mod. Stay in control." width="100%">
</p>

<h1 align="center">HOOD Mod Loader</h1>

<p align="center">
  <strong>Play with mods. Keep control of your game.</strong><br>
  An open-source, non-intrusive mod loader for HOOD — built for players and mod developers.
</p>

<p align="center">
  <a href="https://github.com/JoaPeralta/HOOD-Mod-Loader/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/JoaPeralta/HOOD-Mod-Loader?style=flat-square&color=E2A14B"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-3B82F6?style=flat-square"></a>
  <a href="https://github.com/JoaPeralta/HOOD-Mod-Loader/releases"><img alt="Total release downloads" src="https://img.shields.io/github/downloads/JoaPeralta/HOOD-Mod-Loader/total?style=flat-square&color=64748B"></a>
  <img alt="Windows x64" src="https://img.shields.io/badge/platform-Windows%20x64-64748B?style=flat-square">
  <img alt="Single-player Early Access" src="https://img.shields.io/badge/status-Early%20Access-E2A14B?style=flat-square">
</p>

<p align="center">
  <a href="https://github.com/JoaPeralta/HOOD-Mod-Loader/releases"><img alt="Download — GitHub Releases" src="https://img.shields.io/badge/DOWNLOAD-GitHub%20Releases-E2A14B?style=for-the-badge&logo=github&logoColor=white"></a>
</p>

<p align="center">
  <a href="#getting-started">Getting started</a> · <a href="#features">Features</a> · <a href="#screenshots">Screenshots</a> · <a href="#for-mod-developers">For developers</a> · <a href="docs/PLAYER-GUIDE.es.md">Guía en español</a>
</p>

---

## Features

| | |
| --- | --- |
| **One-click setup** | Detect your Steam installation and install with a single action. No manual Python installation. |
| **In-game mod manager** | Enable or disable independent mod ZIPs from the **MODS** menu. Apply changes and restart through Steam. |
| **Non-intrusive loading** | The original game executable, PCK and DLLs remain unmodified. Native integrations are built locally from verified stock resources. |
| **Modular by design** | Independent packages, dependency checks, conflict detection and explicit approval of new or changed mod contents. |
| **Save awareness** | Records mod history in saves, warns when previously used mods are missing and creates local backups in supported scenarios. |
| **Backup and recovery** | Manage and restore verified local checkpoints from Setup, or recover the original game startup without deleting your mod ZIPs or saves. |

## Screenshots

<p align="center">
  <img src="docs/assets/mods-menu.png" alt="In-game MODS menu showing Mobile Command Center and Tactical Sliding" width="100%">
  <br><sub><strong>In-game mod manager</strong> — enable and disable independent modules without leaving HOOD.</sub>
</p>

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/assets/main-menu.png" alt="HOOD main menu with the integrated MODS entry" width="100%"></td>
    <td width="50%" align="center"><img src="docs/assets/setup.png" alt="Windows Setup with install, update, recovery and backup controls" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><strong>Native menu integration</strong><br>Launch normally through Steam.</sub></td>
    <td align="center"><sub><strong>Simple setup</strong><br>Install, update, recover and manage backups.</sub></td>
  </tr>
</table>

*Screenshots from earlier builds are shown for illustration. The current release may look slightly different. Modules pictured are separate from the loader and are not bundled.*

## Compatibility

> [!IMPORTANT]
> **Early Access · Single-player only · Windows x64**
>
> Version **1.4.4** targets **HOOD 0.14.32.0 / Steam build 27127081**. Newer game builds have not been verified by this release and may require a loader update. If the game cannot start, use **Recover original** in Setup. See [known limitations](docs/KNOWN-LIMITATIONS.md) for details.

A legitimate Steam installation of HOOD is required. Steam Cloud can remain enabled; Steam manages synchronization and conflicts independently of the loader.

## Getting started

### 1. Install

Download [HOOD-Mod-Loader-1.4.4.zip](https://github.com/JoaPeralta/HOOD-Mod-Loader/releases/download/v1.4.4/HOOD-Mod-Loader-1.4.4.zip), verify its [SHA-256](docs/RELEASE-1.4.4.md), and extract it to a local drive.

Close HOOD and wait for Steam to finish syncing. Run **HOOD Mod Loader Setup.exe** and choose **Install / Update**. If the game is not detected, use **Locate HOOD** to select the directory containing `HOOD.exe`.

Setup reuses a verified private Python runtime or downloads the pinned official archive from Python.org if needed. Internet is required for that download, but not by the installed loader or backup tool. No separate Python installation or manual prerequisite ZIP is required.

### 2. Add mods

Place trusted, compatible mod ZIPs in the `mods` folder next to `HOOD.exe`. Leave the packages zipped.

```text
HOOD/
├── HOOD.exe
└── mods/
    └── your-mod.zip
```

The installer does not include any mods.

### 3. Play

Start HOOD normally from Steam, open **MODS**, select your modules, and choose **Apply & restart**. Approve only new or changed packages from authors you trust.

To play without modules, disable them in the menu and restart. To return to the original game startup, use **Recover original** or **Uninstall** in Setup.

[Full player guide](docs/PLAYER-GUIDE.md) · [Guía en español](docs/PLAYER-GUIDE.es.md)

## Your saves, your choice

The loader uses HOOD's original save slots. It records which modules were active and can warn you if a previously used module is missing.

When prompted, review the warning and backup details before continuing. Removing mods may affect gameplay state; a warning or backup does not guarantee that modded content can be recovered.

The **Backups** panel is available through Setup and does not require the game to launch. It uses the verified local runtime to list and restore local checkpoints. Steam Cloud synchronization is separate.

## For mod developers

Build independent ZIP modules without requiring a custom loader release for every new mod. The schema-1 module contract supports manifests, resources, patch declarations, dependencies and event hooks.

- [Module development guide](docs/DEVELOPERS.md) — package structure, examples and hooks.
- [Architecture](docs/ARCHITECTURE.md) — integration, startup and storage boundaries.
- [Build from source](BUILD.md) — reproduce the installer payload and review the build process.
- [Contributing](CONTRIBUTING.md) — report bugs and propose improvements.

A matching game-version declaration does not guarantee compatibility. Packages are checked for integrity, dependencies and conflicts; module code is **not sandboxed**.

## Trust and transparency

The original loader code is open source under MIT. The loader does not distribute HOOD's original code, game resource files or binaries. The screenshots above illustrate its interface. Setup is unsigned: verify the published checksums and keep Windows security enabled.

Setup downloads the official pinned Python runtime only during **Install / Update** when no valid local copy is available, and verifies its SHA-256 before use. It does not download community mods.

| Documentation | Details |
| --- | --- |
| [Release notes and SHA-256](docs/RELEASE-1.4.4.md) · [Changelog](docs/CHANGELOG.md) | Version history and release integrity |
| [Known limitations](docs/KNOWN-LIMITATIONS.md) · [Validation](docs/VALIDATION.md) | Compatibility, tested scenarios and coverage limits |
| [Network and dependencies](docs/NETWORK-AND-DEPENDENCIES.md) · [Third-party notices](THIRD-PARTY.md) | Download behavior, runtime and upstream terms |
| [Security policy](SECURITY.md) · [Issues](https://github.com/JoaPeralta/HOOD-Mod-Loader/issues) | Security reporting and community feedback |

## License

The loader's original code and documentation are licensed under the [MIT License](LICENSE). Third-party terms remain independent; see [THIRD-PARTY.md](THIRD-PARTY.md) and [notices](notices/). MIT does not cover HOOD, Steam or separately distributed modules.

HOOD Mod Loader is an independent community project and is not affiliated with the developers of HOOD.

---

<p align="center">
  <sub>Built for the HOOD modding community. Contributions and feedback are welcome.</sub>
</p>
