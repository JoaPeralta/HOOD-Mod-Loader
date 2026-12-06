# HOOD Mod Loader — changelog

## 1.5.0-dev · Experimental multiplayer branch

- Port native Steam co-op and manual mod fingerprint comparison to the exact 27172461 compatibility baseline. See [candidate scope and tests](MULTIPLAYER-CANDIDATE.md).

## 1.4.5 · Unpublished compatibility update

- Retarget to HOOD 0.14.34.0 / Steam build 27172461. Update the exact game file pins and affected native recipes; retain the existing Steam, stock-file and install-ownership checks. See [compatibility evidence](COMPATIBILITY-27172461.md).
- The installer still does not include modules. Mobile Command Center and Tactical Sliding are separately packaged for local verification.

## 1.4.4 · Compatibility update

- Support HOOD 0.14.32.0 / Steam build 27127081. The official game executable and resource pack have changed; the three tracked Steam libraries and all eight native integration preimages are unchanged. This support remains pinned to one exact build.
- No feature, runtime-delivery or save-format changes. Separately distributed modules are not included or certified for the new build. See `docs/COMPATIBILITY-27127081.md` in the source repository.

## 1.4.3 · Released

- **Install / Update** reuses a verified private Python runtime or downloads and verifies the exact official archive from Python.org, with in-window progress. No separate prerequisite file is needed. The loader and backup tools use only the local runtime.
- Preserves the stock-build checks, native save metadata correction, owned startup hook, and independent mod workflow from the development candidates below. Standalone modules are not part of this release; their gameplay checks are deferred.

## 1.4.3-rc.4 · Unreleased compatibility candidate

- Read the exact legacy Godot `1.0` schema token in the reserved save header and write canonical integer schema `1` for newly stamped owned headers. This preserves module provenance and missing-module warnings for existing saves. All other header validation and backup requirements remain unchanged.

## 1.4.3-rc.3 · Unreleased compatibility candidate

- Retarget the installer, runtime fingerprints, and the HUD observer to HOOD 0.14.31.0 / Steam build 27105890. MCC 1.0.3 and Tactical Sliding 1.0.4 realign their stock HUD and player patch preimages without changing their replacements or features.

## 1.4.3-rc.2 · Unreleased compatibility candidate

- Retarget the installer, runtime fingerprints, and native integrations to HOOD 0.14.30.0 / Steam build 27095258. Six recipes use updated stock anchors and hashes; two already match. No loader features changed.
- Core-only composition passes locally. The existing MCC and Tactical Sliding packages have stale stock preimages and are not validated for this build. No save migration or live installation is certified by this candidate.

## 1.4.3-rc.1 · Unreleased development candidate

- Steam discovery rejects nonlocal and redirected Windows paths before reading their contents.
- Backup operations stay active until the worker exits; the wait notice does not end the transaction.
- The build retains the upstream Python license and the version-matched notice supplement.
- Native recipe admission fails closed until the exact eight reviewed integrations are present. This tree is not a validated release.

## 1.4.2 · First public Early Access candidate

- **Public identity:** HOOD Modular is now **HOOD Mod Loader**. The upgrade keeps the historical install and private state paths, module format and IDs, portable save metadata format, and local backup records.
- **Language:** Setup and Backups default to English. The loader's in-game text follows supported HOOD languages and falls back to English. Mod names, descriptions and author strings are displayed as supplied, not machine-translated.
- **Saves:** Native slot cards show recorded mod count, modules unavailable to the current session and an advisory for a declared game-version difference when known. Unverified history is not identified as vanilla.
- **Recovery view:** Save warnings group missing modules, risks and verified backup status. Backup details are collapsed by default; actual filename and location remain available.
- **MODS:** Better contrast for unchecked selectors; no change to the trust or restart flow.

The three standalone modules are unchanged from 1.4.1. MCC's own interface uses English and Spanish with English fallback; Tactical Sliding uses native controls without custom UI strings. The gameplay APIs, Steam integration and save/restore safeguards remain in place. See [Known limitations](KNOWN-LIMITATIONS.md) before sharing the package.
