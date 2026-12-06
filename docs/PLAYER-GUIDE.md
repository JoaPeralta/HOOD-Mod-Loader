# HOOD Mod Loader 1.5.0-dev — player guide

**Early Access · Windows x64 · HOOD 0.14.34.0 / Steam build 27172461.** Steam co-op is [experimental](MULTIPLAYER-CANDIDATE.md) and has not been verified with two Steam accounts. The installer includes no mods. It uses the official embeddable Python ZIP, not a system Python install. Steam Cloud can stay enabled.

[Guía en español](PLAYER-GUIDE.es.md) · [Known limitations](KNOWN-LIMITATIONS.md)

## Install and play

1. Close HOOD. In **HOOD Mod Loader Setup.exe**, choose **Install / Update**. Setup uses a verified local runtime if possible. Otherwise it downloads and verifies official Python from Python.org and shows progress. If the download fails, reconnect and select **Install / Update** again.
2. If Setup does not detect the game, use **Locate HOOD** and select the game's folder in your Steam library. If Windows denies access, use Steam to move HOOD to a writable library. Setup does not change permissions.
3. Put the standalone mod ZIPs you want in **mods** next to **HOOD.exe**. Leave them zipped. To update one, replace the old ZIP instead of keeping two copies of the same module.
4. Start HOOD normally from Steam and open **MODS**. Select the modules and choose **Apply & restart**. A single approval covers new or changed packages listed on the confirmation. Approve only authors you trust: a mod can execute code and is not sandboxed. A game-version warning is advisory, not proof that a module works or fails.

To play without modules, turn them off in **MODS** and restart. To start the completely original game, use **Recover original** or **Uninstall** in Setup.

## Save slots and backups

| In your slot | Meaning |
| --- | --- |
| **Vanilla** | The recorded save explicitly lists no mods. |
| **2 mods · 1 missing** | Two modules were recorded; one is unavailable to this session. An installed but inactive module is also unavailable. |
| **Mod history unknown** | The loader cannot verify the saved module history. This does not mean that the save is vanilla. |
| **Version mismatch** | An installed module used by the save declares a different game version. Its label is a warning, not a block. |

The first loader-managed use of a save with no known mod history can create a local backup without a warning. A save with missing modules or previously known but now absent or unreadable history can show a prompt. Read the risks; **Go back** returns to the slot chooser. **Continue** may affect your progress. If a backup was verified, the prompt shows the slot, local time and reason. Choose **Show backup details** to see its actual filename and folder.

After a successful installation, **Backups** uses the verified local runtime, even after uninstalling as long as its private cache remains intact. **Backups** never downloads a dependency. If both copies are missing or invalid, use **Install / Update** to set up or repair the runtime first. Before restoring, close HOOD on all devices and wait until Steam finishes syncing. If Steam reports a conflict, stop until you know which copy you want. An occupied slot is backed up before replacement. Steam may upload the restored save during its next normal sync.

## Update, recover and verify

- For a 1.4.4 upgrade, use the same loader folder. Before the first 1.5.0-dev launch, move previously enabled module ZIPs out of `mods` if they have not been verified on the new build.
- Run **Install / Update** to upgrade an existing HOOD Modular installation. The public name is now **HOOD Mod Loader**, but existing storage, backups and approvals are reused. The rename alone does not make you approve unchanged ZIPs again.
- **Recover original** removes only the verified owned startup hook. **Uninstall** also removes verified loader files. Both keep your ZIPs, saves and backups. Setup does not replace or merge another mod's startup file.
- Match the downloaded file's SHA-256 against **SHA256SUMS.txt**. In PowerShell you can run `Get-FileHash -Algorithm SHA256 -LiteralPath '.\HOOD Mod Loader Setup.exe'` in the release folder. The hashes check file integrity, not who published them. Setup is unsigned; verify its source and do not disable Windows security.
