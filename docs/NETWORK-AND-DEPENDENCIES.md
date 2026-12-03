# Setup network and dependencies — review notes

The distributed package contains one loader installer and documentation, but no Python, Visual C++ runtime, HOOD binaries, or mods. The player does not manage a separate runtime download. Only an explicit **Install / Update** can make the prerequisite request, and only when neither local runtime candidate passes verification.

## Outbound request

| Property | Behavior |
| --- | --- |
| Process and trigger | `HOOD Mod Loader Setup.exe`, after the player selects **Install / Update**, the local Steam/HOOD preflight succeeds and no verified private runtime is available. |
| Destination | A single HTTPS GET to `www.python.org:443`, path `/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip`. No query string, request body, authentication credentials supplied by Setup, or cookies. No CDN hostname is hardcoded as a second endpoint. |
| Host environment | Windows resolves DNS, applies its TLS certificate validation, and can use a configured system proxy. Resulting network addresses, TLS trust checks and infrastructure traffic are OS- or network-dependent. The endpoint and response are not configurable from Setup. |
| Verification | Requires the exact URI and HTTP 200, refuses redirects, reads exactly **12,619,664 bytes** under time limits, checks SHA-256 `90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159`, then checks inventory and locked member hashes. No payload is executed from the response. |
| Data and retries | No telemetry, update polling, account identifiers, saves, game files, or local paths are sent by this code. An unavailable, incomplete or invalid response stops the operation before installation changes. Retry requires the player to choose **Install / Update** again. |

The archive is the Windows x64 embeddable build from the [Python 3.14.10 release page](https://www.python.org/downloads/release/python-31410/#files). Setup retains the upstream license and original binary bytes. It substitutes the loader's pinned `python314._pth` for application-local import resolution. See `THIRD-PARTY.md` at the root of the distribution or source tree.

## Local use after installation

- **Install / Update** first verifies the existing private installed runtime, then the existing per-installation cache. A verified copy satisfies the prerequisite without a request. A validated snapshot is stored atomically in `python-cache-3.14.10-amd64.zip` in the installation's existing private sibling directory.
- **Backups**, including restore after uninstall if the private cache is retained, only reads the verified installed runtime or revalidates the private cache. Before any successful installation, or if both local copies are gone or invalid, it reports that **Install / Update** must prepare the runtime. Opening Backups cannot fetch it.
- The installed loader uses its own local runtime, not global Python or a system Python installer. Recovery and uninstall do not use the downloader. Setup does not launch a redistributable installer or alter system permissions.
- Starting HOOD through the official Steam client, native ownership checks and Steam Cloud behavior are unchanged. They are separate from Setup's runtime download and depend on Steam and the user's settings; no new Python.org requests are made by the loader or Backups.

For review, compare a cold **Install / Update** with a second run using its verified cache, and test Backups or recovery with networking disabled. This document describes why a cold install needs connectivity under the [Nexus Mods File Submission Guidelines](https://help.nexusmods.com/article/28-file-submission-guidelines); it is not an approval or a submission to Nexus.
