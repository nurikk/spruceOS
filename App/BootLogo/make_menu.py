#!/usr/bin/env python3
import json
import sys
from pathlib import Path

IMAGES = Path("/mnt/SDCARD/App/BootLogo/Imgs")
OUTPUT = Path("/mnt/SDCARD/App/BootLogo/bootlogo.json")


def main() -> int:
    if len(sys.argv) != 3 or Path(sys.argv[1]) != IMAGES or Path(sys.argv[2]) != OUTPUT:
        return 1
    if not IMAGES.is_dir() or IMAGES.is_symlink() or OUTPUT.is_symlink() or OUTPUT.parent.is_symlink():
        return 1

    menu = {}
    for image in IMAGES.iterdir():
        if image.is_file() and not image.is_symlink() and image.suffix.lower() in {".png", ".bmp"} and not image.name.startswith("Yes, flash "):
            name = image.stem
            menu[f"{name}/Yes, flash {name}"] = image.name
    with OUTPUT.open("w", encoding="utf-8") as output:
        json.dump(menu, output, ensure_ascii=False)
        output.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
