# 1.4.3 validation status

For 1.4.4, see the separate [HOOD 27127081 compatibility evidence](COMPATIBILITY-27127081.md). The historical results below are not new 1.4.4 test runs.

Target: Windows x64, HOOD 0.14.31.0 / Steam build 27105890. The proposed online Setup does not bundle the runtime and automatically fetches the verified Python.org archive only when needed during Install / Update. The installed loader is otherwise unchanged.

## Online Setup: changed paths only

The focused compiled test harness verifies runtime acquisition with an inert transport, intermediate progress, installed-runtime reuse, verified cache reuse and offline Backups. It also verifies the cache is available without an installed runtime, damaged installed runtime can fall back to the cache, a wrong archive hash and an interrupted response do not change existing fixture bytes, retry succeeds, and short/oversized bodies are rejected. It does not start Setup's GUI, Steam, HOOD, or Python and does not assert a live TLS transfer. See [network and dependencies](NETWORK-AND-DEPENDENCIES.md).

### Exact online candidate: connected download and offline use

- Original tested candidate ZIP SHA-256: `8c2036eccf8065d96b93090170ebcb8390dd5b75f256c3c0a943ebd4710b4be9`.
- The [public release ZIP](RELEASE-1.4.3.md) adds the project license and updates the wrapper notice and checksums. The embedded installer and its payload are unchanged.
- Setup EXE SHA-256: `0029ccea7eab7d9b1206873d05f3c02b2be8396c239cba9a795b5001310dc5b1`.
- In Windows Sandbox, the exact compiled Setup refused a cold offline install without changing the prior installation. Retrying the same target online downloaded the pinned archive from Python.org, emitted intermediate progress callbacks, and installed the 101 verified owned files.
- With guest networking disabled, the exact provider reused local runtime files or the verified private cache. The compiled BackupRunner restored a different byte-verified checkpoint to disposable slot 4 and then returned it to its original bytes. Slots 1–3 were unchanged.
- This evidence is for the compiled installation and backup paths, not a manual WinForms click-through, gameplay, or remote Steam Cloud synchronization.

## Historical evidence: manual-prerequisite build

These hashes and broader 1.4.3 verification results apply to the earlier unpublished manual-prerequisite Setup, not to the online Setup executable. Gameplay testing and general release audits are outside the runtime-delivery change and were not repeated.

| Artifact | SHA-256 |
| --- | --- |
| `HOOD-Mod-Loader-1.4.3.zip` | `491f91b20bd5aace857d82c7ba728100cf3fa8f1c41610db97830a8032896fb6` |
| `HOOD Mod Loader Setup.exe` from that ZIP | `fb766b2ec7c96da43d06934d4d6b3976852c4b4a3f0ca1d3a0b7e61bbfbbfd64` |
| 65-entry external-runtime payload embedded in Setup | `81e68ca502868727f1f6263bf61fec778fb484d87d56fcf40abb06b8a4f96cb6` |
| Official Python archive obtained separately | `90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159` |

## Scope and results

| Scope | Evidence |
| --- | --- |
| Source and packaging | 21 source tests cover paths, recipe admission, runtime packaging, and save-header compatibility. A clean source extraction reproduced the final payload with the separately obtained archive. The release builder verifies the official Python input while embedding none of its archive or binaries. |
| Stock and integrations | The five licensed stock file fingerprints and all eight loader recipes were checked against build 27105890. Game resources are not included. |
| Private rc.4 | Isolated Steam testing verified that the loader identifies the missing MCC item on a disposable legacy slot, backs it up, and saves the slot with canonical metadata. This did not certify the new external-runtime Setup or new package identity. |
| Installer upgrade | In an authorized Windows Sandbox with the official Steam build, the exact compiled 1.4.3 Setup API upgraded a relocated historical 1.4.2 installation. All 82 original files matched the published 1.4.2 installer payload and its historical ownership receipt. Relocation re-anchored only game and owned-hook paths. The old installer was not executed. |
| Runtime refusal and installed-state checks | The exact final installer refused both a missing and an altered Python archive before writing. After the upgrade it verified 101 owned files and all 37 runtime locks, removed obsolete owned members, and preserved the five stock file hashes, slots 1–4 and a user-owned sentinel. This was a compiled API check, not a GUI click-through. |
| Positive save restoration | The exact final Setup's compiled BackupRunner used the verified external-runtime archive, listed the known disposable slot 4, and restored a checkpoint with different bytes. The restored SHA-256 matched the archived checkpoint. The displaced slot had a verified automatic backup, its provenance remained intact, and the restore journal cleared. Slots 1–3 were unchanged. The same official flow restored the original QA baseline afterward. This was a local API check, not an in-game launch, GUI click-through, or Steam Cloud round trip. |
| Independent modules | Gameplay testing of MCC and Tactical Sliding is deferred to their own releases. Neither is included. |

Checksums identify exact bytes, not a publisher or a malware verdict. A passed local restore is not proof of Steam Cloud upload, another-device recovery, or a public distribution approval.
