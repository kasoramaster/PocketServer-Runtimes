#!/usr/bin/env python3
"""Build a relocatable PocketServer service ZIP from Android ARM64 package artifacts."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

PREFIX = "data/data/com.termux/files/usr/"
SYSTEM_DEPS = {
    "android-system", "bionic", "libc", "libm", "libdl", "liblog",
    "libandroid", "libz", "libEGL", "libGLESv2", "libOpenSLES",
}

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def dependency_groups(value):
    groups = []
    for group in (value or "").split(","):
        names = []
        for alternative in group.split("|"):
            match = re.match(r"^\s*([A-Za-z0-9+_.:-]+)", alternative)
            if match:
                names.append(match.group(1))
        if names:
            groups.append(names)
    return groups

def copy_into(source, destination):
    if source.is_symlink():
        resolved = source.resolve(strict=True)
        if resolved.is_dir():
            shutil.copytree(resolved, destination, symlinks=False, dirs_exist_ok=True)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(resolved, destination)
    elif source.is_dir():
        shutil.copytree(source, destination, symlinks=False, dirs_exist_ok=True)
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--debs", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--runtime-id", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--executable", required=True, help="Path relative to runtime root, e.g. bin/httpd")
    parser.add_argument("--config-dir", default="")
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--architecture", default="arm64-v8a")
    args = parser.parse_args()

    debs = list(Path(args.debs).rglob("*.deb"))
    if not debs:
        raise SystemExit("No Android package artifacts found")
    available = {}
    for deb in debs:
        name = run("dpkg-deb", "-f", str(deb), "Package")
        available.setdefault(name, []).append(deb)

    selected = {}
    pending = [args.package]
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        candidates = available.get(name, [])
        if not candidates:
            if name in SYSTEM_DEPS:
                continue
            raise SystemExit(f"Missing standalone runtime dependency package: {name}")
        chosen = sorted(candidates, key=lambda p: run("dpkg-deb", "-f", str(p), "Version"))[-1]
        selected[name] = chosen
        dep = subprocess.run(
            ["dpkg-deb", "-f", str(chosen), "Depends"],
            capture_output=True, text=True
        )
        for group in dependency_groups(dep.stdout if dep.returncode == 0 else ""):
            present = [candidate for candidate in group if candidate in available]
            if present:
                pending.append(present[0])
            elif not any(candidate in SYSTEM_DEPS for candidate in group):
                raise SystemExit("Unresolved dependency alternative: " + " | ".join(group))

    with tempfile.TemporaryDirectory() as temp:
        temp_root = Path(temp)
        root = temp_root / "runtime"
        root.mkdir()
        for name, deb in sorted(selected.items()):
            extracted = temp_root / ("pkg-" + re.sub(r"[^A-Za-z0-9_.-]", "_", name))
            extracted.mkdir()
            subprocess.run(["dpkg-deb", "-x", str(deb), str(extracted)], check=True)
            source = extracted / PREFIX
            if not source.is_dir():
                continue
            for item in source.iterdir():
                copy_into(item, root / item.name)

        executable = root / args.executable
        if not executable.is_file():
            raise SystemExit(f"Runtime executable missing after extraction: {args.executable}")

        # Build relative search paths to every packaged library directory.
        library_dirs = {root / "lib"}
        for candidate in (root / "libexec",):
            if candidate.exists():
                library_dirs.update(p for p in candidate.rglob("*") if p.is_dir())
        library_dirs = [p for p in library_dirs if p.is_dir()]

        for path in root.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                with path.open("rb") as handle:
                    header = handle.read(20)
                if header[:4] != b"\x7fELF":
                    continue
                if header[4] != 2 or header[5] != 1:
                    raise SystemExit(f"Non-ARM64 or non-little-endian ELF found: {path}")
                machine = int.from_bytes(header[18:20], "little")
                if machine != 183:
                    raise SystemExit(f"ELF is not AArch64 (e_machine={machine}): {path}")
                rel_paths = []
                for directory in library_dirs:
                    rel = os.path.relpath(directory, path.parent)
                    rel_paths.append("$ORIGIN" if rel == "." else "$ORIGIN/" + rel)
                if rel_paths:
                    subprocess.run(["patchelf", "--set-rpath", ":".join(rel_paths), str(path)], check=True)
            except OSError as error:
                raise SystemExit(f"Could not inspect ELF runtime path: {path}: {error}")

        executable.chmod(executable.stat().st_mode | 0o111)
        executable_hash = hashlib.sha256(executable.read_bytes()).hexdigest()
        package_version = run("dpkg-deb", "-f", str(selected[args.package]), "Version")
        clean_version = package_version.split(":", 1)[-1]
        manifest = {
            "format_version": 1,
            "id": args.runtime_id,
            "name": args.name,
            "version": clean_version,
            "architecture": args.architecture,
            "executables": {
                args.runtime_id: {
                    "path": args.executable,
                    "sha256": executable_hash
                }
            },
            "entrypoints": {"server": args.executable},
            "packages": sorted(selected),
        }
        if args.config_dir:
            manifest["config_dir"] = args.config_dir
        if args.data_dir:
            manifest["data_dir"] = args.data_dir
        (root / "pocketserver-runtime.json").write_text(json.dumps(manifest, indent=2) + "\n")

        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            output.unlink()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(root).as_posix())
    print(f"Created {output} ({output.stat().st_size} bytes) from {len(selected)} packages")

if __name__ == "__main__":
    main()
