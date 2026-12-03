# Security

Report suspected vulnerabilities privately. Use GitHub's **Security → Report a vulnerability** flow if it is enabled for this repository. If it is unavailable, ask the maintainers for a private reporting channel without disclosing vulnerability details. Do not open a public issue with security details or proof-of-concept files.

Include the loader version, target HOOD version and Steam build, the exact artifact SHA-256, affected operation, expected and actual behavior, and a minimal reproduction using disposable data.

## Boundaries

- Native integration requires the exact supported HOOD installation; the loader does not redistribute or replace stock game binaries.
- Independent mods require explicit approval for their exact bytes. Approval is not a security sandbox: never enable a ZIP you do not trust.
- Only **Install / Update** can fetch the pinned archive directly from Python.org. Setup refuses redirects and verifies the entire archive and locked runtime members before installation. [Network and dependencies](docs/NETWORK-AND-DEPENDENCIES.md) describes the request and offline paths.
- Save recovery is local. It does not disable Steam Cloud or resolve remote conflicts. Keep an independent backup and use disposable data in tests.

Do not include credentials, account identifiers, save contents, protected game resources, private paths, or raw logs in reports. A matching hash or antimalware scan is not a security certification. See [Architecture](docs/ARCHITECTURE.md) and [Validation](docs/VALIDATION.md).
