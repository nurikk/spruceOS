"""Validated JSON launch requests shared by PyUI and principal.sh."""
from __future__ import annotations

import argparse
import json
import os
import shlex
import stat
import sys
import tempfile
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

RUNTIME_DIR = Path("/tmp/spruce-launch")
REQUEST_PATH = RUNTIME_DIR / "request.json"
ACTIVE_PATH = RUNTIME_DIR / "active.json"
PID_PATH = RUNTIME_DIR / "active-pid.json"
LASTGAME_PATH = Path("/mnt/SDCARD/spruce/flags/lastgame.json")
MAX_REQUEST_BYTES = 16 * 1024
MAX_ARGS_ENV_BYTES = 8 * 1024
MAX_SCRIPT_BYTES = 1024 * 1024
ALLOWED_ENV = {"LD_PRELOAD", "HOME", "OPEN_SCUMMVM_MENU", "RUN_SCUMMVM_SCAN", "OPEN_GVU_BROWSER"}
LAUNCH_ROOTS = (Path("/mnt/SDCARD/App"), Path("/mnt/SDCARD/Emu"), Path("/mnt/SDCARD/spruce"))
CWD_ROOTS = LAUNCH_ROOTS + (Path("/mnt/SDCARD/Roms"), Path("/mnt/SDCARD/Saves"), Path("/mnt/SDCARD/BIOS"))
ROM_ROOTS = (Path("/mnt/SDCARD/Roms"), Path("/media/sdcard0/Roms"), Path("/media/sdcard1/Roms"))
if os.environ.get("PYUI_SIMULATOR") == "1":
    ROM_ROOTS += (Path("/roms"),)
PRELOAD_ROOTS = (Path("/customer"), Path("/usr/lib"), Path("/lib"), Path("/mnt/SDCARD/miyoo"), Path("/mnt/SDCARD/spruce"))
DANGEROUS_ENV = {"BASH_ENV", "ENV", "PYTHONHOME", "PYTHONPATH", "LD_AUDIT", "LD_DEBUG", "GCONV_PATH", "LD_PRELOAD"}


class LaunchRequestError(ValueError):
    pass


@dataclass(frozen=True)
class Target:
    type: str
    label: str
    app_id: str | None = None
    system: str | None = None
    content_path: str | None = None


@dataclass(frozen=True)
class LaunchRequest:
    schema_version: int
    request_id: str
    created_at: int
    kind: str
    source: str
    parent_request_id: str | None
    cwd: str
    argv: tuple[str, ...]
    env: Mapping[str, str]
    target: Target
    resumable: bool
    resume_once: bool

    def data(self) -> dict[str, Any]:
        target = {"type": self.target.type, "label": self.target.label}
        if self.kind == "app":
            if self.target.app_id is None:
                raise LaunchRequestError("app target is incomplete")
            target["app_id"] = self.target.app_id
        else:
            if self.target.system is None or self.target.content_path is None:
                raise LaunchRequestError("game target is incomplete")
            target["system"] = self.target.system
            target["content_path"] = self.target.content_path
        return {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "created_at": self.created_at,
            "kind": self.kind,
            "source": self.source,
            "parent_request_id": self.parent_request_id,
            "cwd": self.cwd,
            "argv": list(self.argv),
            "env": dict(self.env),
            "target": target,
            "resumable": self.resumable,
            "resume_once": self.resume_once,
        }


def _reject_constant(value: str) -> None:
    raise LaunchRequestError("non-finite JSON value")


def _no_duplicates(pairs: list[Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise LaunchRequestError("duplicate JSON key: " + key)
        result[key] = value
    return result


def _has_controls(value: str) -> bool:
    return any(ord(char) < 32 or ord(char) == 127 for char in value)


def _require_string(value: Any, name: str, maximum: int = 4096) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum or _has_controls(value):
        raise LaunchRequestError("invalid " + name)
    return value


def _uuid4(value: Any, name: str) -> str:
    value = _require_string(value, name, 36)
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as error:
        raise LaunchRequestError("invalid " + name) from error
    if parsed.version != 4 or str(parsed) != value.lower():
        raise LaunchRequestError("invalid " + name)
    return value


def _resolved(path: str, roots: Any, name: str, require_regular: bool = False) -> Path:
    if not os.path.isabs(path):
        raise LaunchRequestError(name + " must be absolute")
    candidate = Path(path)
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as error:
        raise LaunchRequestError("invalid " + name) from error
    for root in roots:
        try:
            resolved_root = root.resolve(strict=True)
        except OSError:
            continue
        if os.path.commonpath((str(resolved), str(resolved_root))) == str(resolved_root):
            if require_regular:
                _safe_regular(candidate, name)
            return resolved
    raise LaunchRequestError(name + " escapes approved roots")


def _safe_regular(path: Path, name: str) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError as error:
        raise LaunchRequestError("missing " + name) from error
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise LaunchRequestError("unsafe " + name)
    if info.st_uid not in (0, os.geteuid()):
        raise LaunchRequestError("unsafe owner for " + name)
    return info


def _validate_preload(value: str) -> None:
    for library in value.split(":"):
        resolved = _resolved(_require_string(library, "LD_PRELOAD path"), PRELOAD_ROOTS, "LD_PRELOAD path")
        _safe_regular(resolved, "LD_PRELOAD path")


def _validate_env(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or any(not isinstance(key, str) or key not in ALLOWED_ENV for key in value):
        raise LaunchRequestError("invalid environment")
    result: dict[str, str] = {}
    for key, item in value.items():
        result[key] = _require_string(item, "environment value")
        if key == "LD_PRELOAD":
            _validate_preload(result[key])
    return result


def _validate_target(value: Any, kind: str) -> Target:
    if not isinstance(value, dict):
        raise LaunchRequestError("invalid target")
    common = {"type", "label"}
    expected = common | ({"app_id"} if kind == "app" else {"system", "content_path"})
    if set(value) != expected or value.get("type") != kind:
        raise LaunchRequestError("invalid target keys")
    label = _require_string(value.get("label"), "target label")
    if kind == "app":
        return Target(kind, label, app_id=_require_string(value.get("app_id"), "app id"))
    system = _require_string(value.get("system"), "system")
    content_path = _require_string(value.get("content_path"), "content path")
    _resolved(content_path, ROM_ROOTS, "content path", True)
    return Target(kind, label, system=system, content_path=content_path)


def validate_data(value: Any) -> LaunchRequest:
    required_keys = {"schema_version", "request_id", "created_at", "kind", "source", "cwd", "argv", "env", "target", "resumable", "resume_once"}
    allowed_keys = required_keys | {"parent_request_id"}
    if not isinstance(value, dict) or set(value) not in (required_keys, allowed_keys):
        raise LaunchRequestError("unknown or missing request keys")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1 or type(value["created_at"]) is not int:
        raise LaunchRequestError("unsupported request schema")
    try:
        now = int(time.time())
    except (OSError, OverflowError) as error:
        raise LaunchRequestError("invalid clock") from error
    if value["created_at"] < 0 or value["created_at"] > now + 300:
        raise LaunchRequestError("invalid created_at")
    request_id = _uuid4(value["request_id"], "request_id")
    kind = value["kind"]
    source = value["source"]
    if kind not in ("app", "game") or source not in ("pyui", "boot", "random", "autoresume"):
        raise LaunchRequestError("invalid kind or source")
    parent = value.get("parent_request_id")
    if parent is not None:
        parent = _uuid4(parent, "parent_request_id")
    if source == "autoresume" and parent is None:
        raise LaunchRequestError("autoresume requires parent_request_id")
    if source != "autoresume" and parent is not None:
        raise LaunchRequestError("parent_request_id is only for autoresume")
    cwd = _require_string(value["cwd"], "cwd")
    resolved_cwd = _resolved(cwd, CWD_ROOTS, "cwd")
    if not resolved_cwd.is_dir():
        raise LaunchRequestError("cwd is not a directory")
    argv = value["argv"]
    if not isinstance(argv, list) or not 1 <= len(argv) <= 32:
        raise LaunchRequestError("invalid argv")
    argv = [_require_string(item, "argv") for item in argv]
    _resolved(argv[0], LAUNCH_ROOTS, "launcher", True)
    launcher_info = _safe_regular(Path(argv[0]), "launcher")
    if launcher_info.st_size == 0:
        raise LaunchRequestError("invalid launcher size")
    env = _validate_env(value["env"])
    if sum(len(item.encode("utf-8")) for item in argv) + sum(len(key.encode("utf-8")) + len(item.encode("utf-8")) for key, item in env.items()) > MAX_ARGS_ENV_BYTES:
        raise LaunchRequestError("argv/environment too large")
    target = _validate_target(value["target"], kind)
    if kind == "game" and target.content_path not in argv[1:]:
        raise LaunchRequestError("game content is not present in argv")
    if type(value["resumable"]) is not bool or type(value["resume_once"]) is not bool:
        raise LaunchRequestError("invalid resume flags")
    if value["resumable"] and kind != "game":
        raise LaunchRequestError("only games are resumable")
    if value["resume_once"] and (kind != "game" or target.system != "NDS"):
        raise LaunchRequestError("resume_once is only for NDS")
    request = LaunchRequest(1, request_id, value["created_at"], kind, source, parent, cwd, tuple(argv), MappingProxyType(dict(env)), target, value["resumable"], value["resume_once"])
    _interpreter_for(request)
    return request


def _runtime_dir() -> None:
    try:
        info = RUNTIME_DIR.lstat()
    except FileNotFoundError:
        RUNTIME_DIR.mkdir(mode=0o700)
        info = RUNTIME_DIR.lstat()
    except OSError as error:
        raise LaunchRequestError("invalid runtime directory") from error
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.geteuid()):
        raise LaunchRequestError("invalid runtime directory")
    os.chmod(RUNTIME_DIR, 0o700)


def load_request(path: Any) -> LaunchRequest:
    file_path = Path(path)
    try:
        descriptor = os.open(file_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid not in (0, os.geteuid()) or info.st_size > MAX_REQUEST_BYTES:
                raise LaunchRequestError("unsafe request")
            raw = os.read(descriptor, MAX_REQUEST_BYTES + 1)
        finally:
            os.close(descriptor)
        if len(raw) > MAX_REQUEST_BYTES:
            raise LaunchRequestError("request is too large")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicates, parse_constant=_reject_constant)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, LaunchRequestError) as error:
        if isinstance(error, LaunchRequestError):
            raise
        raise LaunchRequestError("invalid JSON request") from error
    return validate_data(value)


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    if path.parent == RUNTIME_DIR:
        _runtime_dir()
    else:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(value, output, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        try:
            directory = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except OSError:
            pass
    except (OSError, TypeError, ValueError):
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def write_request(request: LaunchRequest, path: Any = REQUEST_PATH) -> None:
    validate_data(request.data())
    data = request.data()
    if len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > MAX_REQUEST_BYTES:
        raise LaunchRequestError("request is too large")
    _atomic_json(Path(path), data)


def _label_from_path(path: str) -> str:
    return Path(path).name or path


def _parse_env_prefix(value: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for token in shlex.split(value):
        if "=" not in token:
            raise LaunchRequestError("run prefix is not an environment assignment")
        key, item = token.split("=", 1)
        result[key] = item
    return _validate_env(result)


def _request(kind: str, source: str, cwd: str, argv: list[str], env: dict[str, str] | None, target: Target, resumable: bool, resume_once: bool, parent_request_id: str | None = None) -> LaunchRequest:
    try:
        created_at = int(time.time())
        request_id = str(uuid.uuid4())
    except (OSError, OverflowError) as error:
        raise LaunchRequestError("unable to create request") from error
    request = LaunchRequest(1, request_id, created_at, kind, source, parent_request_id, cwd, tuple(argv), MappingProxyType(dict(_validate_env(env or {}))), target, resumable, resume_once)
    validate_data(request.data())
    return request


def _split_launch(launch: str) -> list[str]:
    launch = _require_string(launch, "launch")
    try:
        argv = shlex.split(launch)
        syntax = shlex.shlex(launch, posix=True, punctuation_chars=";&|<>()")
        syntax.whitespace_split = True
        control_tokens = {";", "&", "&&", "|", "||", "<", ">", ">>" , "(", ")"}
        if any(token in control_tokens for token in syntax):
            raise LaunchRequestError("shell syntax is not allowed in app launch")
    except ValueError as error:
        raise LaunchRequestError("invalid app launch arguments") from error
    return argv


def stage_app(folder: str, launch: str, source: str = "pyui", env: dict[str, str] | None = None) -> LaunchRequest:
    argv = _split_launch(launch)
    if not argv:
        raise LaunchRequestError("app launch is empty")
    folder_path = _resolved(_require_string(folder, "folder"), CWD_ROOTS, "folder")
    launcher = argv[0] if os.path.isabs(argv[0]) else str(Path(folder) / argv[0])
    _resolved(launcher, LAUNCH_ROOTS, "launcher", True)
    argv[0] = launcher
    rom_index = None
    content = None
    if str(folder_path).startswith("/mnt/SDCARD/Emu/"):
        for index, item in enumerate(argv[1:], 1):
            if os.path.isabs(item):
                try:
                    content = str(_resolved(item, ROM_ROOTS, "content path", True))
                except LaunchRequestError:
                    continue
                rom_index = index
        if rom_index is not None and content is not None:
            argv[rom_index] = content
    if content is not None:
        system = folder_path.relative_to(Path("/mnt/SDCARD/Emu")).parts[0]
        request = _request("game", source, folder, argv, env, Target("game", _label_from_path(content), system=system, content_path=content), True, system == "NDS")
    else:
        request = _request("app", source, folder, argv, env, Target("app", Path(folder).name, app_id=Path(folder).name), False, False)
    write_request(request)
    return request


def stage_game(
    launcher: str,
    rom_path: str,
    system: str,
    env: dict[str, str] | None = None,
    source: str = "pyui",
    label: str | None = None,
    resume_once: bool | None = None,
    launcher_args: tuple[str, ...] = (),
) -> LaunchRequest:
    launcher = _require_string(launcher, "launcher")
    rom_path = _require_string(rom_path, "rom path")
    system = _require_string(system, "system")
    _resolved(launcher, LAUNCH_ROOTS, "launcher", True)
    rom_path = str(_resolved(rom_path, ROM_ROOTS, "rom path", True))
    argv = [launcher, rom_path]
    argv.extend(_require_string(argument, "launcher argument") for argument in launcher_args)
    request = _request(
        "game",
        source,
        str(Path(launcher).parent),
        argv,
        env,
        Target(
            "game",
            label or _label_from_path(rom_path),
            system=system,
            content_path=rom_path,
        ),
        True,
        system == "NDS" if resume_once is None else resume_once,
    )
    write_request(request)
    return request


def persist_game(request_path: Any, output: Any = LASTGAME_PATH) -> LaunchRequest:
    request = load_request(request_path)
    if request.kind != "game" or not request.resumable:
        raise LaunchRequestError("only resumable games may be persisted")
    write_request(request, output)
    return request


def clone_autoresume(lastgame: Any, output: Any = REQUEST_PATH) -> LaunchRequest:
    original = load_request(lastgame)
    if original.kind != "game" or not original.resumable:
        raise LaunchRequestError("last game is not resumable")
    try:
        created_at = int(time.time())
        request_id = str(uuid.uuid4())
    except (OSError, OverflowError) as error:
        raise LaunchRequestError("unable to clone request") from error
    request = LaunchRequest(1, request_id, created_at, original.kind, "autoresume", original.request_id, original.cwd, original.argv, original.env, original.target, True, original.resume_once)
    write_request(request, output)
    return request


def _start_ticks(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii") as source:
            after_comm = source.read().rsplit(")", 1)[1].split()
        return int(after_comm[19])
    except (OSError, IndexError, ValueError) as error:
        raise LaunchRequestError("unable to read process start ticks") from error


def _scrubbed_environment(overlay: Mapping[str, str]) -> dict[str, str]:
    environment = dict(os.environ)
    for key in DANGEROUS_ENV:
        environment.pop(key, None)
    environment.update(overlay)
    return environment


def _interpreter_for(request: LaunchRequest) -> str | None:
    launcher = Path(request.argv[0])
    info = _safe_regular(launcher, "launcher")
    try:
        descriptor = os.open(launcher, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            opened = os.fstat(descriptor)
            if opened.st_ino != info.st_ino or opened.st_dev != info.st_dev:
                raise LaunchRequestError("launcher changed during validation")
            prefix = os.read(descriptor, 4096)
        finally:
            os.close(descriptor)
    except OSError as error:
        raise LaunchRequestError("unable to read launcher") from error
    first = prefix.splitlines()[0] if prefix else b""
    if first.startswith(b"#!"):
        if info.st_size > MAX_SCRIPT_BYTES:
            raise LaunchRequestError("shell launcher is too large")
        if b"\x00" in prefix:
            raise LaunchRequestError("launcher contains NUL")
        try:
            shebang = first[2:].decode("ascii").strip()
        except UnicodeDecodeError as error:
            raise LaunchRequestError("invalid launcher shebang") from error
        if shebang not in ("/bin/sh", "/bin/bash", "/usr/bin/python", "/usr/bin/python3"):
            raise LaunchRequestError("unapproved launcher interpreter")
        if not os.path.isfile(shebang):
            raise LaunchRequestError("missing launcher interpreter")
        return shebang
    if info.st_mode & 0o111:
        return None
    raise LaunchRequestError("launcher is neither an approved script nor executable binary")


def execute(path: Any) -> None:
    _runtime_dir()
    request = load_request(path)
    _resolved(request.cwd, CWD_ROOTS, "cwd")
    _resolved(request.argv[0], LAUNCH_ROOTS, "launcher", True)
    if request.target.content_path:
        _resolved(request.target.content_path, ROM_ROOTS, "content path", True)
    interpreter = _interpreter_for(request)
    _atomic_json(PID_PATH, {"pid": os.getpid(), "start_ticks": _start_ticks(os.getpid()), "request_id": request.request_id})
    os.chdir(request.cwd)
    environment = _scrubbed_environment(request.env)
    if interpreter:
        os.execve(interpreter, [interpreter, request.argv[0]] + list(request.argv[1:]), environment)
    os.execve(request.argv[0], request.argv, environment)


def _cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("runtime-dir")
    for name in ("validate", "describe", "execute"):
        command = commands.add_parser(name)
        command.add_argument("request")
    field = commands.add_parser("field")
    field.add_argument("request")
    field.add_argument("field", choices=("request_id", "kind", "source", "label", "system", "content_path", "resumable", "resume_once"))
    app = commands.add_parser("stage-app")
    app.add_argument("--source", default="boot")
    app.add_argument("--folder", required=True)
    app.add_argument("--launch", required=True)
    app.add_argument("--env", action="append", default=[])
    game = commands.add_parser("stage-game")
    game.add_argument("--source", default="boot")
    game.add_argument("--launcher", required=True)
    game.add_argument("--rom", required=True)
    game.add_argument("--system", required=True)
    game.add_argument("--label")
    game.add_argument("--resume-once", action="store_true")
    game.add_argument("--env", action="append", default=[])
    persist = commands.add_parser("persist")
    persist.add_argument("request")
    persist.add_argument("output")
    clone = commands.add_parser("clone-autoresume")
    clone.add_argument("lastgame")
    clone.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        if args.command == "runtime-dir":
            _runtime_dir()
        elif args.command == "validate":
            load_request(args.request)
        elif args.command == "field":
            request = load_request(args.request)
            value = getattr(request, args.field, None)
            if value is None:
                value = getattr(request.target, args.field)
            if isinstance(value, bool):
                print("true" if value else "false")
            else:
                print(value)
        elif args.command == "describe":
            print(load_request(args.request).target.label)
        elif args.command == "execute":
            execute(args.request)
        elif args.command == "stage-app":
            stage_app(args.folder, args.launch, args.source, _parse_env_prefix(" ".join(args.env)))
        elif args.command == "stage-game":
            stage_game(args.launcher, args.rom, args.system, _parse_env_prefix(" ".join(args.env)), args.source, args.label, args.resume_once or None)
        elif args.command == "persist":
            persist_game(args.request, args.output)
        else:
            clone_autoresume(args.lastgame, args.output)
    except LaunchRequestError as error:
        print(f"launch request rejected: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
