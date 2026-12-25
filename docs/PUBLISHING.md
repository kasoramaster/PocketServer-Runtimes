# Publishing PocketServer Runtime Packages

Before a runtime is published:
1. Build it from a pinned Android ARM64 recipe and record its upstream source revision and license.
2. Package all non-system dependencies and rewrite ELF library search paths to relative paths.
3. Run `tools/validate_runtime.py` and verify the archive manifest and checksums.
4. Test the installed runtime on a physical Android ARM64 device without root or an external package manager.
5. Verify foreground startup, logs, clean shutdown, app backgrounding, restart, and upgrade/rollback.
6. Publish a release note with device, Android version, package version, and test results.

Runtime build artifacts are not automatically added to `catalog.json`. Do not publish Apache, PHP, or MariaDB as available until PocketServer's installer and process supervisor support them and the device tests pass. FTP and Scheduler are delivered through the Android app, not the runtime catalog.

The pinned Android package build system is used only to compile Bionic-compatible ARM64 packages. The shipped runtime is extracted, made relocatable, and installed by PocketServer; the end-user app does not depend on that build system.
