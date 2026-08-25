#!/bin/sh

# Shared button-action dispatch. Requires helperFunctions.sh first.

LAUNCH_DIR=/tmp/spruce-launch
ACTIVE_REQUEST="$LAUNCH_DIR/active.json"
ACTIVE_PID="$LAUNCH_DIR/active-pid.json"
STAGED_REQUEST="$LAUNCH_DIR/request.json"
LASTGAME=/mnt/SDCARD/spruce/flags/lastgame.json
LAUNCH_HELPER=/mnt/SDCARD/App/PyUI/main-ui/utils/launch_request.py

active_field() {
    [ -f "$ACTIVE_REQUEST" ] || return 1
    "$(get_python_path)" "$LAUNCH_HELPER" field "$ACTIVE_REQUEST" "$1" 2>/dev/null
}

clear_launch_state() {
    rm -f "$STAGED_REQUEST" "$ACTIVE_REQUEST" "$ACTIVE_PID" "$LASTGAME"
}

kill_port() {
    system="$(active_field system)"
    content="$(active_field content_path)"
    case "$system:$content" in
        PORTS:*|*:/mnt/SDCARD/Roms/PORTS/*|*:/media/sdcard[01]/Roms/PORTS/*)
            rm -f /tmp/menubtn
            SID=$(cat /tmp/last_port_sid 2>/dev/null)
            [ -n "$SID" ] && kill -TERM -"$SID" 2>/dev/null
            sleep 2
            [ -n "$SID" ] && kill -9 -"$SID" 2>/dev/null
            ;;
    esac
}

pause_drastic() {
    if pgrep -f "./drastic(32|64)?" >/dev/null; then
        log_message "button_actions.sh: Pausing DraStic."
        killall -q -STOP drastic drastic64
    fi
}

resume_drastic() {
    if pgrep -f "./drastic(32|64)?" >/dev/null; then
        log_message "button_actions.sh: Resuming DraStic."
        killall -q -CONT drastic drastic64
    fi
}

kill_drastic() {
    resume_drastic
    log_message "button_actions.sh: Killing DraStic!"
    {
        echo $B_L3 1; echo $B_L3 0; sleep 0.1
        echo $B_MENU 1; echo $B_L1 1; echo $B_L1 0; echo $B_MENU 0; sleep 0.1
        echo $B_MENU 1; echo $B_L1 1; echo $B_L1 0; echo $B_MENU 0; echo 0 0 0
    } | sendevent $EVENT_PATH_SEND_TO_DRASTIC &
    DRASTIC_COMBO_PID=$!
    killall -q -15 drastic drastic64
}

kill_ppsspp() { log_message "button_actions.sh: Killing PPSSPP!"; killall -q -USR1 PPSSPPSDL_TrimUI PPSSPPSDL_SmartProS PPSSPPSDL_Flip PPSSPPSDL_A30 PPSSPPSDL_Pixel2 PPSSPPSDL_h700; }
kill_scummvm() { log_message "button_actions.sh: Saving and killing ScummVM!"; killall -q -USR1 scummvm scummvm.64 scummvm.a30 scummvm.mini; sleep 2; killall -q -15 scummvm scummvm.64 scummvm.a30 scummvm.mini; }
kill_mupen() { log_message "button_actions.sh: Saving and killing mupen64plus!"; killall -q -USR1 mupen64plus; sleep 2; killall -q -15 mupen64plus; }
kill_gvu() { log_message "button_actions.sh: Killing GVU!"; killall -q -15 gvu; }
kill_pcsx() { log_message "button_actions.sh: Saving and killing PCSX-ReARMed!"; killall -q -USR1 pcsx_64 pcsx_a30 pcsx_mini; sleep 2; killall -q -15 pcsx_64 pcsx_a30 pcsx_mini; }
kill_ra_and_standard_emulators() { log_message "button_actions.sh: Killing miscellaneous emulators!"; killall -q -15 ra32.a30 ra32.mini ra32.universal ra64.universal ra64.pixel2 ra64.h700 ra32.h700 retroarch pico8_dyn pico8_64 flycast flycast2024 yabasanshiro yabasanshiro.trimui; }

kill_emulator() {
    if pgrep -f "./drastic(32|64)?" >/dev/null; then kill_drastic
    elif pgrep -f "./PPSSPPSDL" >/dev/null; then kill_ppsspp
    elif pgrep -f "./scummvm" >/dev/null; then kill_scummvm
    elif pgrep -f "mupen64plus" >/dev/null; then kill_mupen
    elif pgrep -f "pcsx_64|pcsx_a30|pcsx_mini" >/dev/null; then kill_pcsx
    elif pgrep gvu >/dev/null; then kill_gvu
    else kill_ra_and_standard_emulators
    fi
}

update_gameswitcher_json() {
    game_system_name="$1"
    rom_file_path="$2"
    gameswitcher_json=/mnt/SDCARD/Saves/gameswitcher.json
    [ -f "$gameswitcher_json" ] || echo '[]' > "$gameswitcher_json"
    if ! head -c 1 "$gameswitcher_json" | grep -q '[\[{]'; then
        ts="$(date +%Y%m%d-%H%M%S)"
        mv "$gameswitcher_json" "${gameswitcher_json}.bak.$ts"
        echo '[]' > "$gameswitcher_json"
    fi
    tmpfile="$(mktemp)"
    jq --arg rom_file_path "$rom_file_path" --arg game_system_name "$game_system_name" '
        map(select(.rom_file_path != $rom_file_path)) |
        ([{rom_file_path: $rom_file_path, game_system_name: $game_system_name}] + .)
    ' "$gameswitcher_json" > "$tmpfile" && mv "$tmpfile" "$gameswitcher_json" || rm -f "$tmpfile"
    log_message "Added $rom_file_path to $gameswitcher_json"
}

capture_screen() {
    game_path="$(active_field content_path)" || return 1
    game_name="${game_path##*/}"
    short_name="${game_name%.*}"
    mkdir -p /mnt/SDCARD/Saves/states/.gameswitcher
    SCREENSHOT_NAME="/mnt/SDCARD/Saves/states/.gameswitcher/${short_name}.state.auto.png"
    take_screenshot "$SCREENSHOT_NAME"
    log_message "button_actions.sh: SCREENSHOT_NAME=$SCREENSHOT_NAME"
}

prepare_game_switcher() {
    if [ -f "$ACTIVE_REQUEST" ]; then
        [ "$(active_field kind)" = "game" ] || { log_message "button_actions.sh: active request is not a game"; return 0; }
        system="$(active_field system)" || return 0
        content="$(active_field content_path)" || return 0
        capture_screen
        update_gameswitcher_json "$system" "$content"
        touch /mnt/SDCARD/App/PyUI/pyui_gs_trigger
        kill_emulator
        kill_port
        clear_launch_state
    elif pgrep MainUI >/dev/null; then
        log_message "button_actions.sh: letting PyUI handle menu button"
    else
        log_message "button_actions.sh: no active JSON request and MainUI is not running, bypassing game switcher."
    fi
}

perform_action() {
    case $1 in
        "Game Switcher") prepare_game_switcher ;;
        "Emulator menu")
            if pgrep -f "./PPSSPPSDL" >/dev/null; then killall -q -USR2 PPSSPPSDL_TrimUI PPSSPPSDL_SmartProS PPSSPPSDL_Flip PPSSPPSDL_A30 PPSSPPSDL_Pixel2 PPSSPPSDL_h700
            elif pgrep -f "pcsx_64|pcsx_a30|pcsx_mini" >/dev/null; then killall -q -USR2 pcsx_64 pcsx_a30 pcsx_mini
            elif pgrep -f mupen64plus >/dev/null; then killall -q -USR2 mupen64plus
            else send_menu_button_to_retroarch
            fi
            ;;
        "Exit game")
            killall -q -CONT MainUI
            kill_emulator
            kill_port
            clear_launch_state
            ;;
        "Toggle LED") toggle_led ;;
        "Screenshot")
            ts="$(date '+_%Y.%m.%d_%H.%M.%S.png')"
            mkdir -p /mnt/SDCARD/Saves/screenshots
            take_screenshot "/mnt/SDCARD/Saves/screenshots/$PLATFORM$ts"
            vibrate &
            ;;
        "Nothing") log_message "button_actions.sh: action 'Nothing', nothing to do" ;;
        *) log_message "button_actions.sh: $1 is an unknown action to perform" ;;
    esac
    [ -n "$DRASTIC_COMBO_PID" ] && wait "$DRASTIC_COMBO_PID" 2>/dev/null
    DRASTIC_COMBO_PID=""
    killall sendevent
}
