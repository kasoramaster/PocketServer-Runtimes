#!/usr/bin/env python3
"""Validate a PocketServer runtime ZIP without extracting it to disk."""
import hashlib
import json
import pathlib
import re
import struct
import sys
import zipfile

MANIFEST = "pocketserver-runtime.json"
ALLOWED_IDS = {"nginx", "php"}
SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def safe_member(name: str) -> bool:
    p = pathlib.PurePosixPath(name)
    return not p.is_absolute() and ".." not in p.parts and "" not in p.parts and not name.startswith("/")


def main() -> None:
    if len(sys.argv) != 2:
        fail("usage: validate_runtime.py <runtime-package.zip>")
    archive = pathlib.Path(sys.argv[1])
    if not archive.is_file():
        fail(f"file not found: {archive}")

    try:
        zf = zipfile.ZipFile(archive)
    except zipfile.BadZipFile:
        fail("not a valid ZIP archive")

    with zf:
        infos = zf.infolist()
        names = [i.filename for i in infos]
        if len(names) != len(set(names)):
            fail("ZIP contains duplicate member names")
        for info in infos:
            if not safe_member(info.filename):
                fail(f"unsafe ZIP path: {info.filename}")
            # Reject Unix symlinks and special files based on external attributes.
            mode = (info.external_attr >> 16) & 0xFFFF
            kind = mode & 0o170000
            if kind not in (0, 0o100000, 0o040000):
                fail(f"unsupported special file: {info.filename}")

        if MANIFEST not in names:
            fail(f"missing {MANIFEST} at ZIP root")
        try:
            manifest = json.loads(zf.read(MANIFEST))
        except Exception as exc:
            fail(f"cannot parse manifest JSON: {exc}")

        if not isinstance(manifest, dict):
            fail("manifest must be a JSON object")
        package_id = manifest.get("runtime")
        if package_id not in ALLOWED_IDS:
            fail(f"unsupported package id {package_id!r}; allowed: {sorted(ALLOWED_IDS)}")
        if not isinstance(manifest.get("version"), str) or not manifest["version"].strip():
            fail("manifest.version must be a non-empty string")
        if manifest.get("architecture") != "arm64-v8a":
            fail("manifest.architecture must be exactly 'arm64-v8a'")

        executables = manifest.get("executables")
        checksums = manifest.get("sha256")
        if not isinstance(executables, dict) or not executables:
            fail("manifest.executables must be a non-empty object")
        if not isinstance(checksums, dict):
            fail("manifest.sha256 must be an object")

        for executable_name, relpath in executables.items():
            if not isinstance(executable_name, str) or not isinstance(relpath, str):
                fail("executable names and paths must be strings")
            if not safe_member(relpath) or relpath not in names:
                fail(f"executable path missing or unsafe: {relpath}")
            expected = checksums.get(executable_name)
            if not isinstance(expected, str) or not SHA_RE.fullmatch(expected):
                fail(f"missing/invalid SHA-256 for {relpath}")
            data = zf.read(relpath)
            actual = hashlib.sha256(data).hexdigest()
            if actual.lower() != expected.lower():
                fail(f"SHA-256 mismatch for {relpath}: expected {expected}, got {actual}")
            if len(data) < 20 or data[:4] != b"\x7fELF":
                fail(f"not an ELF executable: {relpath}")
            elf_class, endian = data[4], data[5]
            if elf_class != 2 or endian != 1:
                fail(f"executable must be 64-bit little-endian ELF: {relpath}")
            machine = struct.unpack_from("<H", data, 18)[0]
            if machine != 183:
                fail(f"ELF machine must be AArch64 (183), got {machine}: {relpath}")

        if package_id == "php":
            required = {
                "php": "bin/php",
                "php-fpm": "bin/php-fpm",
            }
            for key, path in required.items():
                if executables.get(key) != path:
                    fail(f"PHP runtime must provide {key} at {path}")
            for path in ("etc/php.ini", "etc/php-fpm.conf", "etc/php-fpm.d/www.conf"):
                if path not in names:
                    fail(f"PHP runtime missing required configuration: {path}")

        print(f"OK: {archive.name} — id={package_id}, version={manifest['version']}, executables={len(executables)}")


if __name__ == "__main__":
    main()
