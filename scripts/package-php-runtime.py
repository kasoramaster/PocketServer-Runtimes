#!/usr/bin/env python3
"""Assemble a relocatable, app-private PocketServer PHP runtime from Termux packages."""
import argparse
import bz2
import gzip
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PREFIX = "/data/data/com.termux/files/usr/"
VERSION = "8.5.14"
REPO_BASE = "https://packages.termux.dev/apt/termux-main"
SYSTEM_DEPS = {
    "android-system", "bionic", "libc", "libm", "libdl", "liblog",
    "libandroid", "libz", "libEGL", "libGLESv2", "libOpenSLES",
}

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def parse_control(text):
    fields = {}
    current = None
    for line in text.splitlines():
        if line.startswith((" ", "\t")) and current:
            fields[current] += " " + line.strip()
        elif ":" in line:
            current, value = line.split(":", 1)
            fields[current] = value.strip()
    return fields

def dependency_groups(value):
    groups = []
    for group in (value or "").split(","):
        names = []
        for alternative in group.split("|"):
            match = re.match(r"^\s*([A-Za-z0-9+_.:-]+)", alternative)
            if match:
                names.append(match.group(1).split(":", 1)[0])
        if names:
            groups.append(names)
    return groups

def load_repository_index():
    directory = REPO_BASE + "/dists/stable/main/binary-aarch64/"
    content_bytes = None
    last_error = None
    for filename in ("Packages", "Packages.gz", "Packages.bz2"):
        url = directory + filename
        request = urllib.request.Request(url, headers={"User-Agent": "PocketServer-Runtime-Packager/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read()
            if filename.endswith(".gz"):
                content_bytes = gzip.decompress(raw)
            elif filename.endswith(".bz2"):
                content_bytes = bz2.decompress(raw)
            else:
                content_bytes = raw
            break
        except Exception as error:
            last_error = error
    if content_bytes is None:
        raise SystemExit(f"Could not download Termux package index: {last_error}")
    content = content_bytes.decode("utf-8", "replace")
    index = {}
    for stanza in content.split("\n\n"):
        fields = parse_control(stanza)
        name = fields.get("Package")
        filename = fields.get("Filename")
        if name and filename and fields.get("Architecture") in ("aarch64", "all"):
            index[name] = fields
    if not index:
        raise SystemExit("Termux aarch64 package index was empty")
    return index

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--debs", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    local_debs = list(Path(args.debs).rglob("*.deb"))
    if not local_debs:
        raise SystemExit("No locally built .deb packages found")
    available = {}
    for deb in local_debs:
        name = run("dpkg-deb", "-f", str(deb), "Package")
        available.setdefault(name, []).append(deb)

    index = load_repository_index()
    downloaded_dir = Path(tempfile.mkdtemp(prefix="pocketserver-php-deps-"))
    selected = {}
    # These extensions are split into separate Termux packages.
    pending = [
        "php", "php-fpm", "ca-certificates",
        "php-gd", "php-ldap", "php-pgsql", "php-sodium",
    ]

    while pending:
        name = pending.pop()
        if name in selected:
            continue
        if name in available:
            candidates = available[name]
            chosen = sorted(candidates, key=lambda p: run("dpkg-deb", "-f", str(p), "Version"))[-1]
        elif name in index:
            package = index[name]
            filename = package["Filename"]
            destination = downloaded_dir / (name + ".deb")
            request = urllib.request.Request(
                REPO_BASE + "/" + filename,
                headers={"User-Agent": "PocketServer-Runtime-Packager/1.0"}
            )
            with urllib.request.urlopen(request, timeout=120) as response, destination.open("wb") as out:
                shutil.copyfileobj(response, out)
            expected_sha = package.get("SHA256", "").lower()
            actual_sha = hashlib.sha256(destination.read_bytes()).hexdigest()
            if not expected_sha or actual_sha != expected_sha:
                raise SystemExit(f"SHA-256 verification failed while downloading {name}")
            chosen = destination
            available[name] = [chosen]
        else:
            if name in SYSTEM_DEPS:
                continue
            raise SystemExit(f"Missing runtime dependency package: {name}")

        version = run("dpkg-deb", "-f", str(chosen), "Version")
        if name in ("php", "php-fpm") and version.split("-", 1)[0] != VERSION:
            raise SystemExit(f"Expected {name} {VERSION}, found {version}")
        selected[name] = chosen

        dep_result = subprocess.run(
            ["dpkg-deb", "-f", str(chosen), "Depends"],
            capture_output=True, text=True
        )
        for alternatives in dependency_groups(dep_result.stdout if dep_result.returncode == 0 else ""):
            found = next((candidate for candidate in alternatives
                          if candidate in available or candidate in index), None)
            if found:
                pending.append(found)
            elif not any(candidate in SYSTEM_DEPS for candidate in alternatives):
                raise SystemExit("Unresolved dependency: " + " | ".join(alternatives))

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pocketserver-php-stage-") as td:
        root = Path(td) / "runtime"
        root.mkdir()
        for name, deb in sorted(selected.items()):
            extract = Path(td) / ("pkg-" + re.sub(r"[^A-Za-z0-9_.-]", "_", name))
            extract.mkdir()
            subprocess.run(["dpkg-deb", "-x", str(deb), str(extract)], check=True)
            source = extract / PREFIX.lstrip("/")
            if not source.exists():
                continue
            for item in source.iterdir():
                dest = root / item.name
                if item.is_symlink():
                    target = os.readlink(item)
                    if target.startswith(PREFIX):
                        target_path = root / target[len(PREFIX):]
                        target = os.path.relpath(target_path, dest.parent)
                    if dest.exists() or dest.is_symlink():
                        dest.unlink()
                    dest.symlink_to(target)
                elif item.is_dir() and dest.exists():
                    shutil.copytree(item, dest, dirs_exist_ok=True, symlinks=True)
                elif item.is_dir():
                    shutil.copytree(item, dest, symlinks=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, dest)

        # Keep only PHP executables, shared libraries, certificates and runtime configs.
        for directory in ("include", "share", "var"):
            shutil.rmtree(root / directory, ignore_errors=True)
        bin_dir = root / "bin"
        if bin_dir.exists():
            for item in bin_dir.iterdir():
                if item.name not in ("php", "php-fpm"):
                    if item.is_dir() and not item.is_symlink():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
        lib_dir = root / "lib"
        if lib_dir.exists():
            for item in lib_dir.iterdir():
                if item.name == "php" and item.is_dir():
                    continue
                if item.is_dir() and not item.is_symlink():
                    shutil.rmtree(item)
                elif not item.is_symlink() and not re.search(r"\.so(?:\.\d+)*$", item.name):
                    item.unlink()

        # Collapse byte-identical shared-library aliases into manifest-restored symlinks.
        seen_libraries = {}
        if lib_dir.exists():
            for path in sorted(lib_dir.iterdir()):
                if path.is_symlink() or not path.is_file() or not re.search(r"\.so(?:\.\d+)*$", path.name):
                    continue
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest in seen_libraries:
                    target = seen_libraries[digest]
                    path.unlink()
                    path.symlink_to(os.path.relpath(target, path.parent))
                else:
                    seen_libraries[digest] = path

        for path in root.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            with path.open("rb") as stream:
                if stream.read(4) != b"\x7fELF":
                    continue
            relative = path.relative_to(root)
            if relative.parts[0] == "bin":
                rpath = "$ORIGIN/../lib"
            elif relative.parts[0] == "lib" and len(relative.parts) > 1 and relative.parts[1] == "php":
                rpath = "$ORIGIN/../..:$ORIGIN/..:$ORIGIN"
            elif relative.parts[0] == "lib":
                rpath = "$ORIGIN"
            else:
                rpath = "$ORIGIN/../lib:$ORIGIN/../../lib"
            subprocess.run(["patchelf", "--set-rpath", rpath, str(path)], check=True)

        php = root / "bin/php"
        fpm = root / "bin/php-fpm"
        if not php.is_file() or not fpm.is_file():
            raise SystemExit("PHP or PHP-FPM executable missing after extraction")

        # Do not ship a runtime with silently missing shared extensions.
        required_extensions = {
            "gd": "gd.so",
            "ldap": "ldap.so",
            "pgsql": "pgsql.so",
            "pdo_pgsql": "pdo_pgsql.so",
            "sodium": "sodium.so",
        }
        extension_dir = root / "lib/php"
        scan_dir = root / "etc/php/conf.d"
        missing = [
            module for module, filename in required_extensions.items()
            if not (extension_dir / filename).is_file()
            or not (scan_dir / (module + ".ini")).is_file()
        ]
        if missing:
            raise SystemExit(
                "Required PHP extensions or INI files missing: " + ", ".join(missing)
            )

        (root / "etc/php/conf.d").mkdir(parents=True, exist_ok=True)
        (root / "etc/php.ini").write_text("""[PHP]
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
extension_dir=lib/php
openssl.cafile=etc/tls/cert.pem
curl.cainfo=etc/tls/cert.pem
""")
        (root / "etc/php/conf.d").mkdir(parents=True, exist_ok=True)
        (root / "lib/php").mkdir(parents=True, exist_ok=True)
        (root / "etc/php-fpm.d").mkdir(parents=True, exist_ok=True)
        (root / "etc/php-fpm.d/www.conf").write_text("""[www]
listen=127.0.0.1:9070
pm=dynamic
pm.max_children=4
pm.start_servers=1
pm.min_spare_servers=1
pm.max_spare_servers=2
clear_env=no
catch_workers_output=yes
decorate_workers_output=no
""")
        (root / "etc/php-fpm.conf").write_text("""[global]
daemonize=no
error_log=/dev/stderr
include=etc/php-fpm.d/*.conf
""")

        for default_config in root.rglob("*.default"):
            default_config.unlink()

        executable_paths = {"php": "bin/php", "php-fpm": "bin/php-fpm"}
        executable_hashes = {}
        for name, path in (("php", php), ("php-fpm", fpm)):
            path.chmod(path.stat().st_mode | 0o111)
            executable_hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        symlink_records = []
        for path in root.rglob("*"):
            if not path.is_symlink():
                continue
            relative_link = path.relative_to(root).as_posix()
            if relative_link == "etc/tls/certs":
                continue
            try:
                target = path.resolve(strict=True)
                target_relative = target.relative_to(root).as_posix()
            except (FileNotFoundError, ValueError):
                print(f"Skipping external or dangling symlink: {relative_link}")
                continue
            if target.is_file():
                symlink_records.append({"path": relative_link, "target": target_relative})

        manifest = {
            "format_version": 1,
            "runtime": "php",
            "name": "PHP",
            "version": VERSION,
            "architecture": "arm64-v8a",
            "executables": executable_paths,
            "sha256": executable_hashes,
            "symlinks": symlink_records,
            "entrypoints": {"cli": "bin/php", "fpm": "bin/php-fpm"},
            "fpm": {"config": "etc/php-fpm.conf", "listen": "127.0.0.1:9070"},
            "php_ini": "etc/php.ini",
            "packages": sorted(selected),
        }
        (root / "pocketserver-runtime.json").write_text(json.dumps(manifest, indent=2) + "\n")

        if out.exists():
            out.unlink()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(root.rglob("*")):
                if path.is_file() and not path.is_symlink():
                    archive.write(path, path.relative_to(root).as_posix())

    print(f"Created {out} ({out.stat().st_size} bytes) from {len(selected)} packages")
    print("Included packages: " + ", ".join(sorted(selected)))

if __name__ == "__main__":
    main()
