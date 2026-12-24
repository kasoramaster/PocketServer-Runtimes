# PocketServer Runtime Package Format

This format is intended for PocketServer's app-private runtime installer. The current installer foundation (PocketServer 1.1.0) accepts package IDs `nginx` and `php` and requires a manifest named exactly `pocketserver-runtime.json` at the ZIP root.

## ZIP layout

```text
runtime-package.zip
├── pocketserver-runtime.json
└── bin/
    └── <executable>
```

All paths must be relative. Do not include absolute paths, `..` path segments, symlinks, device nodes, or files that escape the extraction root.

## Manifest

```json
{
  "runtime": "nginx",
  "version": "1.26.3-pocketserver.1",
  "architecture": "arm64-v8a",
  "executables": {
    "nginx": "bin/nginx"
  },
  "sha256": {
    "nginx": "REPLACE_WITH_64_HEX_SHA256_OF_bin_nginx"
  }
}
```

Field requirements:

| Field | Requirement |
|---|---|
| `runtime` | `nginx` or `php` for the current installer foundation |
| `version` | Non-empty package version string |
| `architecture` | Exactly `arm64-v8a` |
| `executables` | Non-empty object mapping executable names to ZIP-relative paths |
| `sha256` | Object mapping each executable-map key (for example `nginx`) to the 64-character SHA-256 digest of the corresponding file |

The executable map values must point to files inside the ZIP. The checksum map key must match the executable-map key (for example `nginx`), not the file path. Every executable must be a 64-bit, little-endian ARM AArch64 ELF (`e_machine=183`). The PocketServer installer sets executable permissions after extraction.

## Runtime-specific expectations

### Nginx

The `nginx` package must contain an Android-compatible Nginx binary plus any required modules, libraries, and configuration support. A Linux glibc binary is not acceptable. The binary must be tested on Android without relying on a Termux installation or Termux prefix.

### PHP

The native Android ARM64 package must include both `bin/php` and `bin/php-fpm`, plus `etc/php.ini`, `etc/php-fpm.conf`, and `etc/php-fpm.d/www.conf`. Both executables must be built against Android's Bionic system libraries with the Android NDK. Linux/glibc and Termux-prefix-dependent binaries are not acceptable.

The initial core package enables PHP's bundled core extensions and PDO SQLite. Optional third-party extensions must only be listed in the manifest after they have been built for Android ARM64 and verified to load on-device. A package passing ZIP validation is not proof that PHP-FPM runs on Android; physical-device FastCGI testing remains mandatory.

## Compatibility note

This document captures the current package-installer contract. It does not imply that the current app already supervises or runs Nginx/PHP processes. Process supervision, generated server configuration, and real website execution must be implemented and tested in PocketServer before runtime packages are exposed as operational.
