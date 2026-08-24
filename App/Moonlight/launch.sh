#!/bin/sh
. /mnt/SDCARD/spruce/scripts/helperFunctions.sh

APPDIR="$(dirname "$0")"

GAMEDIR="$APPDIR/ports/moonlightnew"
MOONDIR="$GAMEDIR/moonlight"

cd "$GAMEDIR"

export XDG_DATA_HOME="$GAMEDIR/conf/"
export LD_LIBRARY_PATH="$MOONDIR/libs:$LD_LIBRARY_PATH"

echo 1 > /tmp/stay_awake

chmod +x ./love
chmod +x ./moonlight/moonlight
./love gui

cd "$MOONDIR" || exit 1

export GAMEDIR
/mnt/SDCARD/spruce/bin64/gptokeyb "moonlight" &
"$(get_python_path)" "$APPDIR/run_command.py" "$MOONDIR/moonlight" "$MOONDIR/command.txt"
kill -9 $(pidof gptokeyb) 2>/dev/null

rm -f command.txt
rm -f /tmp/stay_awake

printf "\033c" > /dev/tty0
