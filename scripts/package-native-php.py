#!/usr/bin/env python3
"""Package native Android NDK PHP CLI and PHP-FPM binaries for PocketServer."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binaries", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    source = Path(args.binaries)
    output = Path(args.output)
    php = source / "php"
    fpm = source / "php-fpm"
    for binary in (php, fpm):
        if not binary.is_file():
            raise SystemExit(f"Required native Android executable missing: {binary}")
        if binary.read_bytes()[:4] != b"\x7fELF":
            raise SystemExit(f"Not an ELF executable: {binary}")

    config = {
        "etc/php.ini": """[PHP]
engine=On
short_open_tag=Off
expose_php=Off
display_errors=Off
log_errors=On
error_log=/dev/stderr
file_uploads=On
upload_max_filesize=32M
post_max_size=32M
memory_limit=128M
max_execution_time=30
date.timezone=UTC
cgi.fix_pathinfo=0
""",
        "etc/php-fpm.conf": """[global]
daemonize=no
error_log=/dev/stderr
include=etc/php-fpm.d/*.conf
""",
        "etc/php-fpm.d/www.conf": """[www]
listen=127.0.0.1:9070
pm=ondemand
pm.max_children=4
pm.process_idle_timeout=10s
clear_env=no
catch_workers_output=yes
decorate_workers_output=no
""",
    }
    payload = {
        "bin/php": php.read_bytes(),
        "bin/php-fpm": fpm.read_bytes(),
        **{name: value.encode() for name, value in config.items()},
    }
    manifest = {
        "format_version": 1,
        "runtime": "php",
        "name": "PHP",
        "version": args.version,
        "architecture": "arm64-v8a",
        "executables": {"php": "bin/php", "php-fpm": "bin/php-fpm"},
        "sha256": {
            name: hashlib.sha256(payload[path]).hexdigest()
            for name, path in (("php", "bin/php"), ("php-fpm", "bin/php-fpm"))
        },
        "entrypoints": {"cli": "bin/php", "fpm": "bin/php-fpm"},
        "fpm": {"config": "etc/php-fpm.conf", "listen": "127.0.0.1:9070"},
        "php_ini": "etc/php.ini",
        "build": {"toolchain": "Android NDK", "abi": "arm64-v8a", "api": 28},
        "extensions": [
            "ctype", "fileinfo", "filter", "hash", "json", "PDO",
            "posix", "session", "sockets", "tokenizer", "zlib"
        ],
        "limitations": [
            "Initial native build includes PHP core extensions only; PDO SQLite is not enabled in this build.",
            "Third-party extensions such as GD, LDAP, PostgreSQL, and sodium are not included yet."
        ],
    }
    payload["pocketserver-runtime.json"] = (json.dumps(manifest, indent=2) + "\n").encode()

    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name in sorted(payload):
            info = zipfile.ZipInfo(name)
            mode = 0o100755 if name in ("bin/php", "bin/php-fpm") else 0o100644
            info.external_attr = mode << 16
            archive.writestr(info, payload[name])
    print(f"Created {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
