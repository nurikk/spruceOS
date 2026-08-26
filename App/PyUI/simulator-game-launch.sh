#!/bin/sh

rom=$1
system=${2:-}
if [ -z "$system" ]; then
    case "$rom" in
        /roms/*)
            relative=${rom#/roms/}
            system=${relative%%/*}
            ;;
        */Roms/*)
            relative=${rom#*/Roms/}
            system=${relative%%/*}
            ;;
    esac
fi

case "$system" in
    GB|GBC) core_names="gambatte" ;;
    GBA) core_names="mgba" ;;
    SFC) core_names="snes9x" ;;
    MD|MS|GG) core_names="genesis_plus_gx" ;;
    PS) core_names="mednafen_psx beetle_psx" ;;
    PCE|PCECD) core_names="mednafen_pce_fast beetle_pce_fast" ;;
    VB) core_names="mednafen_vb beetle_vb" ;;
    WS|WSC) core_names="mednafen_wswan beetle_wswan" ;;
    NDS) core_names="desmume" ;;
    N64) core_names="mupen64plus_next mupen64plus" ;;
    *) core_names="" ;;
esac

core=""
for core_dir in ${LIBRETRO_DIRS:-/usr/lib/*/libretro /usr/lib/libretro}; do
    [ -d "$core_dir" ] || continue
    for core_name in $core_names; do
        candidate="$core_dir/${core_name}_libretro.so"
        if [ -f "$candidate" ]; then
            core=$candidate
            break 2
        fi
    done
done

if [ -z "$core" ]; then
    message="No installed simulator core for ${system:-this ROM path}."
    if command -v xmessage >/dev/null 2>&1; then
        exec xmessage -center -title "spruceOS Simulator" "$message"
    fi
    echo "$message" >&2
    exit 1
fi

exec "${RETROARCH_BIN:-/usr/bin/retroarch}" --fullscreen -L "$core" "$rom"
