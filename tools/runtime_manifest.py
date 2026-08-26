#!/usr/bin/env python3
import hashlib
import json
import os
import runpy
import stat
import subprocess
import sys
from pathlib import Path


def load_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"cannot read {path}: {error}") from error


def load_manifest(path):
    manifest = load_json(path)
    if manifest.get("schema") != 1 or not isinstance(manifest.get("files"), list):
        raise ValueError("unsupported runtime manifest")
    return manifest["files"]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_python(root, target_prefix, required_paths):
    root = Path(root)
    failures = []
    for relative in required_paths.split("|"):
        path = root / relative
        if not path.exists():
            failures.append(f"missing: {relative}")
    interpreter = root / "bin/python3.10"
    if interpreter.exists() and not interpreter.stat().st_mode & 0o111:
        failures.append("not executable: bin/python3.10")
    files = list((root / "lib/python3.10").glob("_sysconfigdata_*.py"))
    if len(files) != 1:
        failures.append("expected one sysconfig data file")
    elif runpy.run_path(str(files[0]))["build_time_vars"]["prefix"] != target_prefix:
        failures.append("wrong sysconfig prefix")
    for relative in ("include", "share", "lib/pkgconfig", "lib/python3.10/ensurepip"):
        if (root / relative).exists():
            failures.append(f"untrimmed: {relative}")
    if failures:
        raise SystemExit("generated Python verification failed:\n" + "\n".join(failures))
    print(f"verified generated Python: {root}")


def relocate_sysconfig(root, target_prefix):
    files = list(Path(root, "lib/python3.10").glob("_sysconfigdata_*.py"))
    if len(files) != 1:
        raise SystemExit(f"expected one sysconfig data file in {root}, found {len(files)}")
    path = files[0]
    variables = runpy.run_path(str(path))["build_time_vars"]
    source_prefix = variables["prefix"]
    text = path.read_text()
    if source_prefix not in text:
        raise SystemExit(f"sysconfig prefix not found in {path}")
    path.write_text(text.replace(source_prefix, target_prefix))


def verify(root, manifest_path):
    failures = []
    for entry in load_manifest(manifest_path):
        path = Path(root, entry["path"])
        try:
            info = path.lstat()
        except FileNotFoundError:
            failures.append(f"missing: {entry['path']}")
            continue
        if stat.S_IMODE(info.st_mode) != entry["mode"]:
            failures.append(f"mode: {entry['path']}")
        if entry["type"] == "file":
            if not stat.S_ISREG(info.st_mode):
                failures.append(f"type: {entry['path']}")
                continue
            digest = sha256(path)
            if digest != entry["sha256"]:
                failures.append(f"sha256: {entry['path']}")
        elif entry["type"] == "symlink":
            if not stat.S_ISLNK(info.st_mode) or os.readlink(path) != entry["target"]:
                failures.append(f"symlink: {entry['path']}")
        else:
            failures.append(f"unknown type: {entry['path']}")
    if failures:
        raise SystemExit("runtime manifest verification failed:\n" + "\n".join(failures))
    print(f"verified {len(load_manifest(manifest_path))} runtime payload paths")


def config(lock_path):
    lock = load_json(lock_path)
    payload = lock["payload"]
    print("uv-version\t" + lock["uv_version"])
    print("payload-url\t" + payload["url"])
    print("payload-sha256\t" + payload["sha256"])
    print("manifest-url\t" + payload["manifest_url"])
    print("manifest-sha256\t" + payload["manifest_sha256"])
    print("python-version\t" + lock["python"]["version"])
    for target, details in lock["python"]["targets"].items():
        print("target\t" + "\t".join((target, details["request"], details["platform"], details["package_group"], details["prefix"], "|".join(details["required_paths"]))))


def manifest_state_path(root):
    path = subprocess.check_output(
        ["git", "-C", root, "rev-parse", "--git-path", "spruce-runtime-manifest.json"],
        text=True,
    ).strip()
    path = Path(path)
    return path if path.is_absolute() else Path(root, path)


def clean_previous(root):
    state = manifest_state_path(root)
    if not state.exists():
        return
    tracked = set(
        subprocess.check_output(["git", "-C", root, "ls-files", "-z"]).decode().split("\0")
    )
    for entry in load_manifest(state):
        if entry["path"] in tracked:
            continue
        path = Path(root, entry["path"])
        if path.is_symlink() or path.is_file():
            path.unlink()


def save_manifest(root, manifest_path):
    state = manifest_state_path(root)
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_bytes(Path(manifest_path).read_bytes())


def write_exclude(root, manifest_path):
    exclude = Path(subprocess.check_output(["git", "-C", root, "rev-parse", "--git-path", "info/exclude"], text=True).strip())
    if not exclude.is_absolute():
        exclude = Path(root, exclude)
    begin = "# spruce runtime hydration begin\n"
    end = "# spruce runtime hydration end\n"
    current = exclude.read_text() if exclude.exists() else ""
    if begin in current:
        current = current.split(begin, 1)[0] + current.split(end, 1)[1]
    paths = [f"/{entry['path']}\n" for entry in load_manifest(manifest_path)]
    paths.append("/spruce/runtime/python/\n")
    exclude.parent.mkdir(parents=True, exist_ok=True)
    exclude.write_text(current.rstrip("\n") + "\n" + begin + "".join(paths) + end)


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "verify":
        verify(sys.argv[2], sys.argv[3])
    elif command == "verify-python":
        verify_python(sys.argv[2], sys.argv[3], sys.argv[4])
    elif command == "relocate-sysconfig":
        relocate_sysconfig(sys.argv[2], sys.argv[3])
    elif command == "config":
        config(sys.argv[2])
    elif command == "clean-previous":
        clean_previous(sys.argv[2])
    elif command == "save-manifest":
        save_manifest(sys.argv[2], sys.argv[3])
    elif command == "write-exclude":
        write_exclude(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(f"unknown command: {command}")
