#!/bin/sh
set -eu

export DISPLAY="${DISPLAY:-:99}"
for attempt in $(seq 1 30); do
	if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
		break
	fi
	if [ "$attempt" = 30 ]; then
		echo "X display $DISPLAY did not become ready" >&2
		exit 1
	fi
	sleep 1
done

export HOME="${HOME:-/home/simulator}"
export PYUI_SIMULATOR=1
export SDL_AUDIODRIVER=dummy
export XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-/mnt/SDCARD/Saves/simulator-config}"
export XDG_DATA_HOME="${XDG_DATA_HOME:-/mnt/SDCARD/Saves/simulator-data}"
export PYTHONPATH=/mnt/SDCARD/App/PyUI/main-ui:/mnt/SDCARD/App/PyUI
PYSDL2_DLL_PATH="$(python3 -c 'import sdl2dll; print(sdl2dll.get_dllpath())')"
export PYSDL2_DLL_PATH

cd /mnt/SDCARD/spruce/scripts
exec /bin/sh /mnt/SDCARD/spruce/scripts/principal.sh
