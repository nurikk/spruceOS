#!/usr/bin/env python3
import shlex
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

INSTALLER = Path("/mnt/SDCARD/App/GameNursery/download_game.sh")
ALLOWED_HOSTS = {"github.com", "raw.githubusercontent.com"}


def main(selection: str) -> int:
    try:
        args = shlex.split(selection)
    except ValueError:
        return 1
    if len(args) != 4 or args[0] != str(INSTALLER) or args[3] not in {"true", "false"}:
        return 1
    try:
        url = urlparse(args[2])
        parts = unquote(url.path).split("/")[1:]
        valid_url = (
            url.scheme == "https"
            and url.hostname in ALLOWED_HOSTS
            and url.port in {None, 443}
            and url.username is None
            and url.password is None
            and url.path.startswith("/spruceUI/")
            and all(part not in {"", ".", ".."} for part in parts)
        )
    except ValueError:
        return 1
    if not valid_url or not INSTALLER.is_file() or INSTALLER.is_symlink():
        return 1
    return subprocess.run(args, shell=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else 1)
