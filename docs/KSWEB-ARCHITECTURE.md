# KSWEB APK analysis and PocketServer implementation plan

## What the supplied KSWEB APK contains

The supplied KSWEB v4.12 APK contains both `arm64-v8a` and `armeabi-v7a` native libraries. The ARM64 set includes:

- `libapac.so`: Apache HTTP Server engine and linked APR/TLS support.
- `libngx.so`: Nginx engine.
- `libph-*-api24.so`: PHP engine builds for multiple PHP versions.
- `libphcgi-*-api24.so`: PHP CGI/FastCGI engine builds.
- `libsqld-10-4-34-api24.so` and `libsqld-5-7-34-api24.so`: SQL server engines.
- Supporting libraries for compression, TLS, ICU, image processing, LDAP, SQLite, and PHP extensions.

The APK also contains separate ZIP archives under `assets/`:
- `httpd.zip`: Apache configuration, modules' support files, MIME types, and server assets.
- `nginx.zip`: Nginx configuration and HTML support files.
- `php.zip`: PHP configuration and ICU data.
- `mysql-10.4.34-24.zip`: MariaDB-compatible server data, configuration, charsets, and system tables.
- `web.zip`: KSWEB's local web control panel.
- `parts.zip`: shared configuration and certificate files.

This separation is the key pattern: native server engines are distinct from configuration, mutable data, logs, and the document root. PocketServer will keep those concerns separate too. We target ARM64 only.

## FTP and scheduler findings

Static inspection of the APK's DEX strings identifies a KSWEB Android FTP service (`ru.kslabs.ksweb.ftpX.FTPService`) and a local `ftpusers` database table with username, password, document-root, and write-permission fields. This points to an app-managed FTP service and per-user virtual roots rather than a dependency on an external FTP package manager.

The APK also contains scheduler records with cron expressions, task types, commands, enabled state, and logging flags. Android `JobScheduler` / WorkManager components are present. Scheduler therefore belongs in PocketServer's Kotlin layer, with persisted jobs and Android background scheduling, not in the native server runtime catalog.

## PocketServer implementation order

1. **Apache** — build a relocatable Android ARM64 runtime. The app generates Apache configuration using the shared `/storage/emulated/0/pockethtdocs` document root and app-owned logs/configuration.
2. **PHP/PHP-FPM** — keep the proven PHP/FPM package build flow. Apache connects to PHP-FPM over a loopback FastCGI endpoint; no web-server-specific PHP module is required for the first working PHP path.
3. **MariaDB** — build a relocatable Android ARM64 server runtime. Keep mutable database files in `/storage/emulated/0/pocketserver/data/mysql`; generate a device-specific config and initialize the data directory once.
4. **FTP** — implement an Android foreground service with virtual users, per-user document roots, read/write permissions, configurable control port, and a bounded passive-port range. The service must not require root or privileged ports.
5. **Scheduler** — implement in Kotlin with persisted task definitions, cron-expression validation, run-now/enable/disable/history/logging, and Android background scheduling. Service tasks should call PocketServer's process supervisor rather than launching arbitrary shell commands.
6. **Node.js** — only after the four services above have package, install, lifecycle, and device-test paths.

## Shared layout

- Web projects: `/storage/emulated/0/pockethtdocs/`
- Runtime-owned configuration: `/storage/emulated/0/pocketserver/conf/apache/`, `php/`, and `mariadb/`
- Mutable database data: `/storage/emulated/0/pocketserver/data/mysql/`
- Logs: `/storage/emulated/0/pocketserver/logs/`
- Runtime binaries and libraries: app-private storage, installed from verified release ZIPs.

The native runtime ZIPs are build artifacts only. Do not list them as available in the production catalog until the installer supports their manifest IDs and a physical Android device passes the relevant smoke tests.
