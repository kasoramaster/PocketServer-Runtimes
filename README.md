# PocketServer Runtimes

Official distribution point for **tested Android ARM64 (`arm64-v8a`) runtime packages** used by PocketServer.

> **Current status:** repository bootstrap only. No PHP-FPM, Nginx, MariaDB, Node.js, Apache, or Lighttpd runtime binaries are published or declared installable yet. The catalog intentionally starts empty.

## What belongs here

- `catalog.json` — machine-readable list consumed by PocketServer's runtime updater.
- `docs/` — package format, publishing, security, and testing requirements.
- `tools/validate_runtime.py` — offline validation of runtime ZIP packages.
- `.github/workflows/` — package validation and tagged-release automation.
- GitHub Releases — downloadable, versioned runtime ZIP assets.

## Supported package IDs

The current PocketServer 1.1.0 installer accepts only these IDs:

- `nginx`
- `php`

Other services must not be added to the catalog until the PocketServer installer and process supervisor explicitly support them. A PHP CLI executable is **not** a substitute for PHP-FPM.

## Quick start for maintainers

1. Build a standalone Android ARM64 binary in a reproducible build environment.
2. Test it on a real Android ARM64 device in PocketServer's app-private runtime directory.
3. Package the executable and `pocketserver-runtime.json` into a ZIP following [the package format](docs/PACKAGE-FORMAT.md).
4. Validate it locally:

   ```bash
   python3 tools/validate_runtime.py path/to/runtime.zip
   ```

5. Add the validated ZIP under `release-assets/`, open a pull request, and wait for the validation workflow.
6. After review, tag the commit `vX.Y.Z` to publish the ZIP files in `release-assets/` as a GitHub Release.
7. Update `catalog.json` with the release metadata and verified SHA-256. Do not list a package until its release asset exists and its device test record is complete.

See [PUBLISHING.md](docs/PUBLISHING.md) and [TESTING.md](docs/TESTING.md).

## Catalog endpoint

PocketServer should fetch the raw catalog from:

`https://raw.githubusercontent.com/kasoramaster/PocketServer-Runtimes/main/catalog.json`

The catalog is deliberately empty until a real package has passed validation and device testing.

## Security principles

- HTTPS only for catalog and package downloads.
- Verify the package SHA-256 before installation.
- Validate ZIP paths and every executable's ARM64 ELF header.
- Never run an unverified or partially extracted package.
- Stage updates, retain a rollback copy, and only then switch the active runtime.
- Do not enable unattended runtime installation by default.

## License

No runtime binary is included in this repository bootstrap. Each future runtime package must document its upstream source, build recipe, patches, and applicable license notices. The repository's documentation and scripts are MIT-licensed; see `LICENSE`.
