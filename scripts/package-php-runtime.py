#!/usr/bin/env python3
"""Assemble a relocatable, app-private PocketServer PHP runtime from Termux .deb files."""
# Packaging pipeline revision: 1
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile, zipfile
from pathlib import Path

PREFIX = "/data/data/com.termux/files/usr/"
SYSTEM_DEPS = {
    "android-system", "bionic", "libc", "libm", "libdl", "liblog",
    "libandroid", "libz", "libEGL", "libGLESv2", "libOpenSLES",
}
VERSION = "8.5.14"

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def dependencies(value):
    result = []
    for group in (value or "").split(","):
        alternatives = [x.strip() for x in group.split("|")]
        names = []
        for item in alternatives:
            m = re.match(r"^([A-Za-z0-9+_.:-]+)", item)
            if m:
                names.append(m.group(1))
        if names:
            result.append(names)
    return result

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--debs", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    debs = list(Path(args.debs).rglob("*.deb"))
    if not debs:
        raise SystemExit("No .deb packages found")
    packages = {}
    for deb in debs:
        name = run("dpkg-deb", "-f", str(deb), "Package")
        packages.setdefault(name, []).append(deb)
    selected, pending = {}, ["php", "php-fpm"]
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        candidates = packages.get(name, [])
        if not candidates:
            if name in SYSTEM_DEPS:
                continue
            raise SystemExit(f"Missing runtime dependency package: {name}")
        # Prefer the package with the highest Debian version.
        chosen = sorted(candidates, key=lambda p: run("dpkg-deb", "-f", str(p), "Version"))[-1]
        package_version = run("dpkg-deb", "-f", str(chosen), "Version")
        if name in ("php", "php-fpm") and not package_version.startswith(VERSION + "-"):
            raise SystemExit(f"Expected {name} {VERSION}, found {package_version}")
        selected[name] = chosen
        dep_result = subprocess.run(
            ["dpkg-deb", "-f", str(chosen), "Depends"],
            capture_output=True, text=True
        )
        for group in dependencies(dep_result.stdout if dep_result.returncode == 0 else ""):
            available = [n for n in group if n in packages]
            if available:
                pending.append(available[0])
            elif not any(n in SYSTEM_DEPS for n in group):
                raise SystemExit("Unresolved dependency alternative: " + " | ".join(group))

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runtime"
        root.mkdir()
        for name, deb in sorted(selected.items()):
            extract = Path(td) / ("pkg-" + re.sub(r"[^A-Za-z0-9_.-]", "_", name))
            extract.mkdir()
            subprocess.run(["dpkg-deb", "-x", str(deb), str(extract)], check=True)
            source = extract / PREFIX.lstrip("/")
            if source.exists():
                for item in source.iterdir():
                    dest = root / item.name
                    if item.is_dir() and dest.exists():
                        shutil.copytree(item, dest, dirs_exist_ok=True, symlinks=True)
                    elif item.is_symlink():
                        if dest.exists() or dest.is_symlink(): dest.unlink()
                        dest.symlink_to(os.readlink(item))
                    elif item.is_dir():
                        shutil.copytree(item, dest, symlinks=True)
                    else:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(item, dest)
        # Rewrite all ELF search paths so no Termux installation is required.
        for p in root.rglob("*"):
            if not p.is_file() or p.is_symlink():
                continue
            try:
                with p.open("rb") as f: magic = f.read(4)
                if magic != b"\x7fELF": continue
                rel = p.relative_to(root)
                if rel.parts[0] == "bin":
                    rpath = "$ORIGIN/../lib"
                elif rel.parts[0] == "lib" and len(rel.parts) > 1 and rel.parts[1] == "php":
                    rpath = "$ORIGIN/../..:$ORIGIN/..:$ORIGIN"
                elif rel.parts[0] == "lib":
                    rpath = "$ORIGIN"
                else:
                    rpath = "$ORIGIN/../lib:$ORIGIN/../../lib"
                subprocess.run(["patchelf", "--set-rpath", rpath, str(p)], check=True)
            except (OSError, subprocess.CalledProcessError):
                raise SystemExit(f"Could not relocate ELF runtime path: {p}")
        php = root / "bin/php"
        fpm = root / "bin/php-fpm"
        if not php.exists() or not fpm.exists():
            raise SystemExit("PHP or PHP-FPM executable missing after extraction")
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
extension_dir=../lib/php
""")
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
        executable_paths = {"php": "bin/php", "php-fpm": "bin/php-fpm"}
        executable_hashes = {}
        for name, path in (("php", php), ("php-fpm", fpm)):
            path.chmod(path.stat().st_mode | 0o111)
            executable_hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest = {
            "format_version": 1, "runtime": "php", "name": "PHP",
            "version": VERSION, "architecture": "arm64-v8a",
            "executables": executable_paths,
            "sha256": executable_hashes,
            "entrypoints": {"cli": "bin/php", "fpm": "bin/php-fpm"},
            "fpm": {"config": "etc/php-fpm.conf", "listen": "127.0.0.1:9070"},
            "php_ini": "etc/php.ini",
            "packages": sorted(selected),
        }
        (root / "pocketserver-runtime.json").write_text(json.dumps(manifest, indent=2) + "\n")
        if out.exists(): out.unlink()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p in sorted(root.rglob("*")):
                if p.is_file() or p.is_symlink():
                    z.write(p, p.relative_to(root).as_posix())
    print(f"Created {out} ({out.stat().st_size} bytes) from {len(selected)} packages")

if __name__ == "__main__":
    main()
