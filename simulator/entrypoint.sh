#!/bin/sh
set -eu

safe_link() {
    target=$1
    link=$2
    if [ -e "$link" ] && [ ! -L "$link" ]; then
        echo "Refusing to replace non-symlink $link" >&2
        exit 1
    fi
    ln -sfn "$target" "$link"
}

mkdir -p /tmp/.X11-unix /mnt/SDCARD/Saves/spruce /mnt/SDCARD/Saves/simulator-config /mnt/SDCARD/Saves/simulator-data /mnt/SDCARD/Collections /mnt/SDCARD/pyui/logs
chmod 1777 /tmp/.X11-unix
for name in App Themes Emu BIOS spruce trimui RetroArch RetroArch32; do
    safe_link "/firmware/$name" "/mnt/SDCARD/$name"
done
safe_link /roms /mnt/SDCARD/Roms

if [ ! -f /mnt/SDCARD/Saves/spruce/spruce-config.json ]; then
    cp /firmware/Saves/spruce/spruce-config.json /mnt/SDCARD/Saves/spruce/spruce-config.json
fi
if [ ! -f /mnt/SDCARD/Saves/py-ui-config.json ]; then
    cp /firmware/App/PyUI/py-ui-config.json /mnt/SDCARD/Saves/py-ui-config.json
fi

find /mnt/SDCARD -xdev -exec chown -h simulator:simulator {} +
exec /usr/bin/supervisord -n -c /etc/supervisor/supervisord.conf
