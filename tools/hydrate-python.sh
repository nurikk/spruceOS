#!/bin/sh
set -eu

repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
lock=$repo/runtime/runtime-lock.json
helper=$repo/tools/python_runtime.py
project=$repo/runtime/python
runtime_python=$repo/spruce/runtime/python

config() {
	python3 "$helper" config "$lock" | awk -F '\t' -v key="$1" '$1 == key { print $2; exit }'
}

trim_python() {
	trim_target=$1
	stdlib=$trim_target/lib/python3.10
	rm -rf \
		"$trim_target/include" \
		"$trim_target/share" \
		"$trim_target/lib/pkgconfig" \
		"$stdlib"/config-* \
		"$stdlib"/distutils \
		"$stdlib"/ensurepip \
		"$stdlib"/idlelib \
		"$stdlib"/lib2to3 \
		"$stdlib"/test \
		"$stdlib"/tkinter \
		"$stdlib"/turtledemo \
		"$stdlib"/venv
	find "$trim_target/lib" -type f -name '*.a' -delete
	rm -f "$trim_target/bin"/2to3* "$trim_target/bin"/idle* "$trim_target/bin"/pip* \
		"$trim_target/bin"/pydoc* "$trim_target/bin"/python*-config
}

normalize_python_modes() {
	normalize_target=$1
	find "$normalize_target" -type d -exec chmod 755 {} +
	find "$normalize_target" -type f -exec chmod 644 {} +
	find "$normalize_target/bin" -type f -exec chmod 755 {} +
	find "$normalize_target/lib" -type f \( -name '*.so' -o -name '*.so.*' \) -exec chmod 755 {} +
}

uv_version=$(config uv-version)
[ "$(uv --version | awk '{print $2}')" = "$uv_version" ] || {
	echo "uv $uv_version is required" >&2
	exit 1
}

rm -rf "$runtime_python"
mkdir -p "$runtime_python"
targets=$(mktemp)
requirements=$(mktemp)
trap 'rm -f "$targets" "$requirements"' EXIT HUP INT TERM
python3 "$helper" config "$lock" >"$targets"

while IFS="$(printf '\t')" read -r record target request platform group target_prefix required_paths; do
	[ "$record" = target ] || continue
	staging=$(mktemp -d "$runtime_python/.uv-install.XXXXXX")
	uv python install --install-dir "$staging" --no-bin "$request"
	installed=$(find "$staging" -mindepth 1 -maxdepth 1 -type d -name 'cpython-*' -print -quit)
	[ -n "$installed" ] || { echo "uv did not install $request" >&2; exit 1; }
	mv "$installed" "$runtime_python/$target"
	rm -rf "$staging"
	python3 "$helper" relocate-sysconfig "$runtime_python/$target" "$target_prefix"
	uv --quiet --directory "$project" export --locked --only-group "$group" --no-emit-project --output-file "$requirements"
	uv pip sync --require-hashes --only-binary=:all: \
		--python-version "$(config python-version)" --python-platform "$platform" \
		--target "$runtime_python/$target/lib/python3.10/site-packages" "$requirements"
	trim_python "$runtime_python/$target"
	normalize_python_modes "$runtime_python/$target"
	python3 "$helper" verify-python "$runtime_python/$target" "$target_prefix" "$required_paths"
done <"$targets"

printf 'hydrated Python runtime: %s\n' "$(du -sh "$runtime_python" | cut -f1)"
