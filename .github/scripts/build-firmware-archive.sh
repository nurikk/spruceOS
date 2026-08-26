#!/bin/bash
set -euo pipefail

version=${1:?usage: build-firmware-archive.sh VERSION [NOTES_FILE]}
notes_file=${2:-}

case "$version" in
*[!A-Za-z0-9._-]* | "")
	echo "Invalid release version: $version" >&2
	exit 1
	;;
esac

./tools/hydrate-python.sh
printf '%s\n' "$version" >spruce/spruce

miyoo_parts=(spruce/flip/miyoo355_rootfs_32.img_part*)
if [ -e "${miyoo_parts[0]}" ]; then
	cat "${miyoo_parts[@]}" >spruce/flip/miyoo355_rootfs_32.img
	rm -f "${miyoo_parts[@]}"
fi
muos_parts=(spruce/flip/muOS-pixie-reduced.sqsh-part*)
if [ -e "${muos_parts[0]}" ]; then
	cat "${muos_parts[@]}" >spruce/flip/muOS-pixie-reduced.sqsh
	rm -f "${muos_parts[@]}"
fi
scummvm_parts=(RetroArch/.retroarch/cores64/scummvm_libretro.so.part*)
if [ -e "${scummvm_parts[0]}" ]; then
	cat "${scummvm_parts[@]}" >RetroArch/.retroarch/cores64/scummvm_libretro.so
	rm -f "${scummvm_parts[@]}"
fi

archive="spruceV${version}.7z"
exclude_args=(
	-xr!.git
	-xr!.github
	-x!.gitignore
	-x!.gitattributes
	-x!.python-version
	-x!pyproject.toml
	-x!uv.lock
	-x!runtime
	-x!runtime/*
	-x!tools
	-x!tools/*
	-x!OTA
	-x!OTA/*
	-x!simulator
	-x!simulator/*
	-xr!__pycache__
	-xr!*.pyc
	-xr!.pytest_cache
	-x!create_spruce_release.bat
	-x!create_spruce_release.sh
	-x!spruce/flags/developer_mode
	-x!spruce/flags/developer_mode.lock
	-xr!App/adbd
	-x!To-Do.txt
)
if [ -n "$notes_file" ]; then
	[ -f "$notes_file" ] || {
		echo "Missing notes file: $notes_file" >&2
		exit 1
	}
	exclude_args+=("-x!$notes_file")
fi
7z a -t7z -m0=lzma2:d=16m -mx=7 -ms=off -mf- "$archive" \
	./* ./.tmp_update ./.system "${exclude_args[@]}"

7z t "$archive"
if [ -n "${GITHUB_OUTPUT:-}" ]; then
	echo "archive=$archive" >>"$GITHUB_OUTPUT"
fi
printf '%s\n' "$archive"
