# HOOD Mod Loader 1.4.3

**Windows x64 · HOOD 0.14.31.0 · Steam build 27105890 · Single-player only**

Download `HOOD-Mod-Loader-1.4.3.zip`, verify the SHA-256, extract it, close HOOD, and select **Install / Update** in Setup. Use your legitimate Steam installation. Setup is unsigned; do not disable Windows security.

## What changed

- Setup reuses verified private Python files when available. Otherwise it fetches the official pinned Python archive from Python.org, verifies it, and shows download progress. If it fails, choose **Install / Update** again. No manual prerequisite ZIP is required.
- Loader, local backups and restoration use the verified local runtime after installation. Setup does not download community modules.
- Steam discovery rejects redirected installation paths before probing them. Backup sessions stay active until their worker exits.
- Eight native integrations combine loader-authored adapters with verified stock spans from the player's installation. Save metadata preserves legacy compatibility and missing-module warnings.
- The loader's original code and documentation are licensed under MIT. Third-party notices remain separate. No game resources, Python or Visual C++ payloads, MCC, or Tactical Sliding are bundled.

## SHA-256

| File | SHA-256 |
| --- | --- |
| `HOOD-Mod-Loader-1.4.3.zip` | `2196e0018bdb627f831e09376dac83c3c9ae8e7e22dd390fa128d68b2d5b8125` |
| `HOOD Mod Loader Setup.exe` inside the ZIP | `0029ccea7eab7d9b1206873d05f3c02b2be8396c239cba9a795b5001310dc5b1` |

On Windows, verify the ZIP with:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\HOOD-Mod-Loader-1.4.3.zip'
```

The external `HOOD-Mod-Loader-1.4.3.zip.sha256` identifies the ZIP; `SHA256SUMS.txt` inside it identifies the extracted files. Hashes check integrity, not publisher identity.

The distribution wrapper adds the MIT license, clarifies the third-party notice and refreshes checksums. Its Setup executable is byte-identical to the validated online candidate. Validation of the exact Setup covered official download and retry, runtime reuse with networking disabled, and local save restoration. It did not certify module gameplay or remote Steam Cloud synchronization. See `docs/VALIDATION.md` in the source for full scope.
