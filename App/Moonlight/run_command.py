#!/usr/bin/env python3
import ipaddress
import shlex
import subprocess
import sys
from pathlib import Path

MOONLIGHT = Path("/mnt/SDCARD/App/Moonlight/ports/moonlightnew/moonlight/moonlight")
COMMAND_FILE = MOONLIGHT.parent / "command.txt"
KEY_DIR = MOONLIGHT.parent.parent / "keys"


def main(binary: str, command_file: str) -> int:
    if len(sys.argv) != 3 or Path(binary) != MOONLIGHT or Path(command_file) != COMMAND_FILE:
        return 1
    if not MOONLIGHT.is_file() or MOONLIGHT.is_symlink() or not COMMAND_FILE.is_file() or COMMAND_FILE.is_symlink() or not KEY_DIR.is_dir() or KEY_DIR.is_symlink():
        return 1
    try:
        args = shlex.split(COMMAND_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 1
    if len(args) != 21 or args[0] != "stream" or args[1::2] != ["-platform", "-app", "-keydir", "-bitrate", "-width", "-height", "-fps", "-codec", "-remote", "-quitappafter"]:
        return 1
    if args[2] != "sdl" or args[6] != "$GAMEDIR/keys" or any(".." in value or "/" in value for value in (args[4], args[16], args[18])):
        return 1
    try:
        for value in args[8:15:2]:
            int(value)
        ipaddress.ip_address(args[20])
    except ValueError:
        return 1
    args[6] = str(KEY_DIR)
    return subprocess.run([str(MOONLIGHT), *args], shell=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]) if len(sys.argv) == 3 else 1)
