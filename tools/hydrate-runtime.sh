#!/bin/sh
set -eu

repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
lock=$repo/runtime/runtime-lock.json
helper=$repo/tools/runtime_manifest.py
project=$repo/runtime/python
cache_dir=${SPRUCE_RUNTIME_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/spruce-runtime}
force=false

case ${1:-} in
"") ;;
--force | --refresh) force=true ;;
*) echo "usage: $0 [--force]" >&2; exit 2 ;;
esac

config() {
	python3 "$helper" config "$lock" | awk -F '\t' -v key="$1" '$1 == key { print $2; exit }'
}

verify_sha256() {
	printf '%s  %s\n' "$1" "$2" | sha256sum --check --status -
}

download() {
	url=$1
	destination=$2
	hash=$3
	if [ "$force" = true ] || ! verify_sha256 "$hash" "$destination" 2>/dev/null; then
		mkdir -p "$cache_dir"
		curl --fail --location --retry 3 --output "$destination" "$url"
		verify_sha256 "$hash" "$destination"
	fi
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

payload_url=$(config payload-url)
payload_sha256=$(config payload-sha256)
manifest_url=$(config manifest-url)
manifest_sha256=$(config manifest-sha256)
python_version=$(config python-version)
uv_version=$(config uv-version)
[ "$(uv --version | awk '{print $2}')" = "$uv_version" ] || {
	echo "uv $uv_version is required" >&2
	exit 1
}
payload=$cache_dir/spruce-runtime-v3.tar.zst
manifest=$cache_dir/spruce-runtime-v3.files.json

download "$payload_url" "$payload" "$payload_sha256"
download "$manifest_url" "$manifest" "$manifest_sha256"
if git -C "$repo" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
	python3 "$helper" clean-previous "$repo"
fi
tar --zstd -xpf "$payload" -C "$repo"
python3 "$helper" verify "$repo" "$manifest"

runtime_python=$repo/spruce/runtime/python
rm -rf "$runtime_python"
mkdir -p "$runtime_python"
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT HUP INT TERM

python3 "$helper" config "$lock" | while IFS="$(printf '\t')" read -r record target request platform group target_prefix required_paths; do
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
		--python-version "$python_version" --python-platform "$platform" \
		--target "$runtime_python/$target/lib/python3.10/site-packages" "$requirements"
	trim_python "$runtime_python/$target"
	normalize_python_modes "$runtime_python/$target"
	python3 "$helper" verify-python "$runtime_python/$target" "$target_prefix" "$required_paths"
done

if git -C "$repo" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
	python3 "$helper" write-exclude "$repo" "$manifest"
	python3 "$helper" save-manifest "$repo" "$manifest"
fi

printf 'hydrated runtime: %s\n' "$(du -sh "$repo/spruce/runtime" | cut -f1)"
