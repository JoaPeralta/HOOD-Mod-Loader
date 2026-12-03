# HOOD Mod Loader 1.4.4

**Windows x64 · HOOD 0.14.32.0 · Steam build 27127081 · Single-player only**

This is a game compatibility update, not a feature release. See [what changed in HOOD and how this candidate was tested](COMPATIBILITY-27127081.md).

Verify and extract `HOOD-Mod-Loader-1.4.4.zip`. Close HOOD, let Steam finish updating and syncing, and choose **Install / Update** in Setup. Use the existing loader folder to upgrade 1.4.3. Before first launch, move previously enabled module ZIPs out of `mods` unless they have been verified on this build. Setup is unsigned; do not disable Windows security.

The existing verified Python runtime is reused when available. Otherwise Setup downloads it from Python.org and checks its pinned SHA-256. The distribution contains no HOOD code or assets, Python or Visual C++ binaries, or separately distributed modules. The project's MIT license and all independent third-party notices are included.

## SHA-256

| File | SHA-256 |
| --- | --- |
| `HOOD-Mod-Loader-1.4.4.zip` | `07a0441a2ebf9e1a9ca48f22dac9ad13803e8eaaf941ae1575602d384272beeb` |
| `HOOD Mod Loader Setup.exe` inside the ZIP | `b52f6277299648fc6713af51fc55c00b87c2e1088a25420e8a284e3c76c1597f` |

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\HOOD-Mod-Loader-1.4.4.zip'
```

The external `.sha256` file identifies the ZIP. `SHA256SUMS.txt` inside the ZIP identifies the extracted files. A hash checks integrity, not publisher identity.
