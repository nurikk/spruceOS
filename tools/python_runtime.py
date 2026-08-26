#!/usr/bin/env python3
import json
import os
import runpy
import sys
from pathlib import Path


def config(lock_path):
    try:
        lock = json.loads(Path(lock_path).read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"cannot read {lock_path}: {error}") from error
    print("uv-version\t" + lock["uv_version"])
    print("python-version\t" + lock["python"]["version"])
    for target, details in lock["python"]["targets"].items():
        print(
            "target\t"
            + "\t".join(
                (
                    target,
                    details["request"],
                    details["platform"],
                    details["package_group"],
                    details["prefix"],
                    "|".join(details["required_paths"]),
                )
            )
        )


def relocate_sysconfig(root, target_prefix):
    files = list(Path(root, "lib/python3.10").glob("_sysconfigdata_*.py"))
    if len(files) != 1:
        raise SystemExit(f"expected one sysconfig data file in {root}, found {len(files)}")
    path = files[0]
    source_prefix = runpy.run_path(str(path))["build_time_vars"]["prefix"]
    text = path.read_text()
    if source_prefix not in text:
        raise SystemExit(f"sysconfig prefix not found in {path}")
    path.write_text(text.replace(source_prefix, target_prefix))


def verify_python(root, target_prefix, required_paths):
    root = Path(root)
    failures = []
    for relative in required_paths.split("|"):
        if not (root / relative).exists():
            failures.append(f"missing: {relative}")
    interpreter = root / "bin/python3.10"
    if interpreter.exists() and not interpreter.stat().st_mode & 0o111:
        failures.append("not executable: bin/python3.10")
    for alias in ("bin/python3", "bin/python"):
        path = root / alias
        if path.exists() and interpreter.exists() and not os.path.samefile(path, interpreter):
            failures.append(f"wrong interpreter alias: {alias}")
    files = list((root / "lib/python3.10").glob("_sysconfigdata_*.py"))
    if len(files) != 1:
        failures.append("expected one sysconfig data file")
    elif runpy.run_path(str(files[0]))["build_time_vars"]["prefix"] != target_prefix:
        failures.append("wrong sysconfig prefix")
    for relative in (
        "include",
        "share",
        "lib/pkgconfig",
        "lib/python3.10/config-*",
        "lib/python3.10/distutils",
        "lib/python3.10/ensurepip",
        "lib/python3.10/idlelib",
        "lib/python3.10/lib2to3",
        "lib/python3.10/test",
        "lib/python3.10/tkinter",
        "lib/python3.10/turtledemo",
        "lib/python3.10/venv",
    ):
        if list(root.glob(relative)):
            failures.append(f"untrimmed: {relative}")
    if list((root / "lib").rglob("*.a")):
        failures.append("untrimmed: static libraries")
    if failures:
        raise SystemExit("generated Python verification failed:\n" + "\n".join(failures))
    print(f"verified generated Python: {root}")


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "config":
        config(sys.argv[2])
    elif command == "relocate-sysconfig":
        relocate_sysconfig(sys.argv[2], sys.argv[3])
    elif command == "verify-python":
        verify_python(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        raise SystemExit(f"unknown command: {command}")
