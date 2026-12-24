# Device Testing Checklist

A passing ZIP validation is necessary but not sufficient. Before a package is listed in `catalog.json`, test it on a physical Android ARM64 device.

- [ ] Confirm Android reports `arm64-v8a` and 64-bit support.
- [ ] Install into PocketServer's app-private runtime directory, not shared storage.
- [ ] Confirm the binary starts without Termux, root, or an external system package.
- [ ] Capture `--version` or equivalent output.
- [ ] Run a minimal foreground smoke test and verify clean shutdown.
- [ ] Verify all required shared libraries and extensions are present and load.
- [ ] For Nginx, serve a static test page on localhost and verify request/response logs.
- [ ] For PHP-FPM, verify the FPM process starts, listens on the configured local socket/port, and serves a PHP test script through the supported web server.
- [ ] Test process death, app backgrounding, restart, and stop behavior.
- [ ] Test upgrade over an older package and rollback after a simulated failed upgrade.
- [ ] Record device model, Android version, package version, test date, and results in release notes.

Never claim a service is operational based only on ZIP validation or a successful `--version` command.
