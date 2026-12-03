# Contributing

This repository covers the loader, not independent modules. Start with [Architecture](docs/ARCHITECTURE.md), [Build](BUILD.md), and [Module development](docs/DEVELOPERS.md).

1. Keep changes focused and add synthetic tests for behavior changes. Use the commands in [BUILD.md](BUILD.md) before requesting review.
2. Keep native edits anchored to the verified stock source and output digests. Reference player-local spans; never copy retail code or assets into tracked files, generated artifacts, or fixtures. Verify the provenance of any proposed replacement text.
3. Do not submit game files, runtimes, real saves, credentials, private paths, private module sources, or test output. Describe any change to security or file ownership boundaries and show how it fails safely.
4. Use Conventional Commits. Submit only work you have the right to contribute under the repository's [MIT License](LICENSE); preserve independent third-party terms and attributions.

## Report a bug

For non-security issues, use the GitHub **Issues** tab. Include the loader version, HOOD version and Steam build, Windows version, expected and actual behavior, and short reproduction steps. If a report depends on independent modules, list only the relevant public module names and versions. Share a small redacted log excerpt only if needed; do not attach real saves, protected game content, raw logs, account identifiers, or personal paths.

Report possible vulnerabilities privately as described in [SECURITY.md](SECURITY.md).
