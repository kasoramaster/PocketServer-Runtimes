# PocketServer Runtime and Service Testing

## Native runtime ZIPs
- [ ] Confirm manifest ID, version, ARM64 architecture, executable paths, and SHA-256 values.
- [ ] Confirm every ELF is 64-bit little-endian AArch64.
- [ ] Confirm all non-system shared libraries are included and RPATH is relative.
- [ ] Install into PocketServer's app-private runtime directory.
- [ ] Start the server without root or an external package manager.
- [ ] Capture version output and startup logs.
- [ ] Verify clean stop, restart, app backgrounding, and process-death recovery.
- [ ] Verify upgrade and rollback without deleting user data.

## Apache and PHP
- [ ] Serve a static page from `/storage/emulated/0/pockethtdocs`.
- [ ] Start PHP-FPM on loopback.
- [ ] Execute a PHP test page through Apache FastCGI.
- [ ] Verify uploads, sessions, extensions, and error logs.

## MariaDB
- [ ] Initialize the shared data directory only once.
- [ ] Start on TCP port 3306 and loopback only by default.
- [ ] Connect with a local client and create/read/drop a test database.
- [ ] Stop/restart and verify persistence of the test database.
- [ ] Verify backup and restore.

## FTP
- [ ] Create virtual users with separate home directories and read/write permissions.
- [ ] Verify authentication, upload, download, rename, delete, and path traversal protection.
- [ ] Verify passive-mode ports and stop/restart behavior.

## Scheduler
- [ ] Validate once/daily/weekly/monthly/custom cron expressions.
- [ ] Verify enable/disable, run-now, history, and task logs.
- [ ] Verify persistence across app restart and device reboot.
- [ ] Verify Android background restrictions and exact-alarm permission behavior.
