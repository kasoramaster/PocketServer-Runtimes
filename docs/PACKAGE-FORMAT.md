# PocketServer Runtime Package Format

PocketServer installs each runtime into app-private storage. Website projects and mutable database data remain in the shared storage locations managed by the app.

## ZIP layout

Each runtime ZIP has a manifest at its root and only relative paths:

```text
runtime-package.zip
├── pocketserver-runtime.json
├── bin/
├── lib/
├── libexec/       # when required by the server
├── etc/           # default configuration templates
└── share/         # server data, modules, charset files, and support assets
```

The packager dereferences package symlinks and rewrites ELF RPATH entries to relative `$ORIGIN` paths. Every ELF must be little-endian AArch64 (e_machine 183) and must resolve its libraries inside the runtime ZIP or Android's Bionic system libraries. No installed package manager, root access, or external runtime environment may be required.

## Manifest

```json
{
  "format_version": 1,
  "id": "apache",
  "name": "Apache",
  "version": "2.4.x",
  "architecture": "arm64-v8a",
  "executables": {
    "apache": {
      "path": "bin/httpd",
      "sha256": "64-character-sha256"
    }
  },
  "entrypoints": {
    "server": "bin/httpd"
  },
  "packages": ["apache2", "apr", "apr-util"]
}
```

PHP retains its PHP-specific manifest with `php` and `php-fpm` entrypoints. The Android app must validate the manifest, executable hashes, architecture, and all extracted paths before installing a runtime.

## Runtime-specific requirements

### Apache
- Include the Apache executable, required APR/TLS libraries, loadable modules, MIME data, and configuration templates.
- PocketServer generates the active config at runtime. It must use the shared `pockethtdocs` document root, app-managed logs, and a non-privileged HTTP port.
- PHP requests are forwarded to PHP-FPM using FastCGI.

### PHP
- Include both PHP CLI and PHP-FPM, plus `php.ini`, FPM config, and required shared libraries/extensions.
- PHP-FPM listens only on loopback (or a private Unix socket when supported).

### MariaDB
- Include the server executable, shared libraries, plugins, charset/message data, and initialization support files.
- Keep mutable database files outside the runtime ZIP and outside the app-private runtime directory. PocketServer uses `/storage/emulated/0/pocketserver/data/mysql` and port 3306.

### FTP and Scheduler
- These are Kotlin/Android app services, not native runtime ZIPs. FTP uses virtual users and per-user roots. Scheduler persists cron-based task definitions and delegates actions to the service supervisor.

A passing ZIP validation is not proof of runtime operation. Physical-device testing is mandatory before release publication.
