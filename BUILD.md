# Build and verify locally

The 1.5.0-dev package does not embed Python or Microsoft runtime binaries. When the player selects **Install / Update**, Setup reuses a verified local runtime or downloads and verifies the pinned Python.org archive. There is no separately managed player prerequisite.

## Prerequisites

- Windows x64 with the in-box .NET Framework x64 C# compiler.
- A Python 3.14 build interpreter (standard library only).
- [Python 3.14.10 Windows x64 embeddable ZIP](https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip), SHA-256 `90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159`. Cross-check the [Python.org release page](https://www.python.org/downloads/release/python-31410/). Keep build inputs outside the source tree.

No historical release, private recipe file, game file, save, or Visual Studio install is needed to compile the external-runtime Setup.

## Build the installer and loader ZIP

From the repository root:

```powershell
python -IB -m unittest discover -s tests -v
python -IB tools/build_payload.py --external-runtime --runtime-zip 'C:\input\python-3.14.10-embed-amd64.zip' --output build/hood-payload-1.5.0-dev.zip
.\installer\Build-Shell.ps1 -Version 1.5.0-dev -ExternalRuntime -PayloadZip build/hood-payload-1.5.0-dev.zip -OutputDirectory build/windows-1.5.0-dev
python -IB tools/package_release.py --setup 'build/windows-1.5.0-dev/HOOD Mod Loader Setup.exe' --payload build/hood-payload-1.5.0-dev.zip --output build/HOOD-Mod-Loader-1.5.0-dev.zip
```

Output paths must be new. The packager checks all recipes and runtime member hashes, keeps the pinned upstream notice supplement, and embeds only the loader's Python path configuration and runtime lock. The payload and final ZIP are deterministic given identical inputs and compression implementations. The C# compiler can introduce PE timestamps and module IDs; compare the embedded payload rather than assuming reproducible PE bytes.

The packager retains the exact Setup executable, includes the root [MIT LICENSE](LICENSE) and independent third-party notices, writes `SHA256SUMS.txt` for the ZIP members, and prints the outer ZIP SHA-256. These are private development artifacts. The build commands do not read or replace the independently verified 1.4.5 solo ZIP.

Only the build command needs the archive as a separate input file. Player Setup never looks for a ZIP beside the executable. On a cold install it shows download progress, verifies the complete SHA-256 and every expected runtime member, and preserves upstream `LICENSE.txt` unchanged. Only the loader's verified `python314._pth` is substituted. **Backups** uses the installed runtime or verified private runtime cache, never the network. See [network and dependencies](docs/NETWORK-AND-DEPENDENCIES.md).

Test only the changed runtime-delivery logic with the built Setup and the same official archive as a fixture. This compiles a separate harness that uses inert build-folder fixtures and makes no network calls:

```powershell
.\tests\Test-RuntimeDelivery.ps1 -Setup 'build/windows-1.5.0-dev/HOOD Mod Loader Setup.exe' -OfficialArchive 'C:\input\python-3.14.10-embed-amd64.zip'
```

## Private QA profiles

For local QA only, omit `--external-runtime` and compile `1.5.0-dev-qa` without `-ExternalRuntime`. The default private payload embeds the pinned CPython runtime. The mutually exclusive `--community-redist-dir` option uses the verified Community 2026 replacement DLLs described in [provenance](notices/COMMUNITY-REDIST-14.52.txt) and [third-party notices](THIRD-PARTY.md). Neither profile is cleared for downstream distribution. The 1.5.0-dev packaging command rejects both profiles.

With a separately provisioned official Godot 4.7.2 console executable, test loader-owned GDScript in a synthetic project:

```powershell
python -IB tests/run_native_smoke.py --godot 'C:\input\Godot_v4.7.2-stable_win64_console.exe'
```

The synthetic test checks entitlement denials, UI routing and save metadata; it does not exercise the installed game, Steam, or Setup. See [1.4.5 solo compatibility evidence](docs/COMPATIBILITY-27172461.md) for the stock update, [multiplayer candidate validation](docs/MULTIPLAYER-CANDIDATE.md) for this branch, and [historical validation](docs/VALIDATION.md) for preceding releases.
