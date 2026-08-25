#!/usr/bin/env python3
import json
import sys
from pathlib import Path

PREVIEWS = Path("/mnt/SDCARD/Saves/ThemeGarden/previews")
IMAGES = Path("/mnt/SDCARD/Saves/ThemeGarden/Imgs")
OUTPUT = Path("/mnt/SDCARD/Saves/ThemeGarden/garden.json")


def main() -> int:
    if len(sys.argv) != 4 or (Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])) != (PREVIEWS, IMAGES, OUTPUT):
        return 1
    if not PREVIEWS.is_dir() or PREVIEWS.is_symlink() or IMAGES.is_symlink() or OUTPUT.is_symlink() or OUTPUT.parent.is_symlink():
        return 1
    IMAGES.mkdir(parents=True, exist_ok=True)

    menu = {}
    for preview in PREVIEWS.glob("*.png"):
        if preview.is_file() and not preview.is_symlink():
            name = preview.stem
            if "/" not in name and ".." not in name:
                menu[f"{name}/Yes, flash {name}"] = name
                preview.replace(IMAGES / preview.name)
    with OUTPUT.open("w", encoding="utf-8") as output:
        json.dump(menu, output, ensure_ascii=False)
        output.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
