#!/bin/sh
set -eu

for attempt in $(seq 1 30); do
    if xdpyinfo -display "${DISPLAY:-:99}" >/dev/null 2>&1; then
        break
    fi
    if [ "$attempt" = 30 ]; then
        echo "X display ${DISPLAY:-:99} did not become ready" >&2
        exit 1
    fi
    sleep 1
done

cd /mnt/SDCARD/App/PyUI/main-ui
export PYTHONPATH=/mnt/SDCARD/App/PyUI/main-ui:/mnt/SDCARD/App/PyUI
export DISPLAY=${DISPLAY:-:99}
PYSDL2_DLL_PATH="$(python3 -c 'import sdl2dll; print(sdl2dll.get_dllpath())')"
export PYSDL2_DLL_PATH
export PYUI_SIMULATOR=1
export SDL_AUDIODRIVER=dummy
exec python3 /mnt/SDCARD/App/PyUI/main-ui/mainui.py \
    -device TG4040_SIMULATOR \
    -logDir /mnt/SDCARD/Saves/spruce \
    -pyUiConfig /mnt/SDCARD/Saves/py-ui-config.json \
    -cfwConfig /mnt/SDCARD/Saves/spruce/spruce-config.json
