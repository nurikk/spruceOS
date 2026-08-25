#!/bin/sh

LAUNCH_DIR=/tmp/spruce-launch
ACTIVE_REQUEST="$LAUNCH_DIR/active.json"
ACTIVE_PID="$LAUNCH_DIR/active-pid.json"
LAUNCH_HELPER=/mnt/SDCARD/App/PyUI/main-ui/utils/launch_request.py


##### IMPORTS AND CONSTANTS ###################

. /mnt/SDCARD/spruce/scripts/helperFunctions.sh
. /mnt/SDCARD/spruce/scripts/network/syncthingFunctions.sh

FLAGS_DIR="/mnt/SDCARD/spruce/flags"
BG_TREE="/mnt/SDCARD/spruce/imgs/tree_sm_close_crop.png"
SAVE_IMG="/mnt/SDCARD/spruce/imgs/save.png"

EMU_PROCESSES="ra32.a30 ra32.mini ra32.universal ra64.universal ra64.pixel2 \
ra64.h700 ra32.h700 \
retroarch drastic drastic32 drastic64 pico8_dyn pico8_64 \
flycast flycast2024 yabasanshiro yabasanshiro.trimui \
mupen64plus PPSSPPSDL PPSSPPSDL_TrimUI PPSSPPSDL_$PLATFORM"

STAGE_2_SD_PATH=/mnt/SDCARD/spruce/scripts/save_poweroff_stage2.sh
STAGE_2_TMP_PATH=/tmp/save_poweroff_stage2.sh

if [ "$1" = "--reboot" ]; then
    s2_arg="--reboot";
else
    s2_arg=""
fi

##### FUNCTION DEFINITIONS ####################

blink_led_if_applicable() {
    [ "$LED_PATH" != "not applicable" ] && echo heartbeat > "$LED_PATH"/trigger
}

# This script's own pid plus every process it is running inside of, up to init.
own_process_chain() {
    local p="$$"
    local chain=""
    while [ -n "$p" ] && [ "$p" != "0" ] && [ "$p" != "1" ]; do
        chain="$chain $p"
        p="$(awk '/^PPid:/ {print $2}' "/proc/$p/status" 2>/dev/null)"
    done
    echo "$chain"
}

active_pid_is_current() {
    [ -f "$ACTIVE_REQUEST" ] && [ -f "$ACTIVE_PID" ] || return 1
    "$(get_python_path)" "$LAUNCH_HELPER" validate "$ACTIVE_REQUEST" >/dev/null 2>&1 || return 1
    request_id="$("$(get_python_path)" "$LAUNCH_HELPER" field "$ACTIVE_REQUEST" request_id 2>/dev/null)"
    pid="$(jq -r '.pid // empty' "$ACTIVE_PID" 2>/dev/null)"
    ticks="$(jq -r '.start_ticks // empty' "$ACTIVE_PID" 2>/dev/null)"
    pid_request_id="$(jq -r '.request_id // empty' "$ACTIVE_PID" 2>/dev/null)"
    case "$pid:$ticks" in *[!0-9:]*|:*) return 1 ;; esac
    current_ticks="$(sed 's/^.*) //' "/proc/$pid/stat" 2>/dev/null | awk '{print $20}')"
    [ "$request_id" = "$pid_request_id" ] && kill -0 "$pid" 2>/dev/null && [ "$ticks" = "$current_ticks" ]
}

kill_current_process() {
    active_pid_is_current || return 1
    pid="$(jq -r '.pid' "$ACTIVE_PID")"
    ppid=$pid
    while child="$(pgrep -P "$ppid" | head -n1)" && [ -n "$child" ]; do
        ppid=$child
    done

    # Do not kill the shutdown process or one of its ancestors when a launched
    # updater asks us to power off.
    local protected=" $(own_process_chain) "
    case "$protected" in
        *" $ppid "*)
            log_message "save_poweroff.sh: not killing $ppid, shutdown is running inside the launch tree"
            return 0
            ;;
    esac
    log_message "save_poweroff.sh: killing active launch process $ppid"
    kill -9 "$ppid"
}

unmount_all() {
    sync
    log_message "save_poweroff.sh: Scanning for SD card related mounts..."
    MOUNTS=$(awk '
        {
            target = $5
            split($0, parts, " - ")
            device = parts[2]
            sub(/^[^ ]+ /, "", device)
            sub(/ .*/, "", device)

            # Match by block device, mount point under SD, source file on SD,
            # or overlay options referencing SD paths
            if (device == "'"$SD_DEV"'" ||
                target ~ "^'"$SD_MOUNTPOINT"'(/|$)" ||
                device ~ "^'"$SD_MOUNTPOINT"'/" ||
                device ~ "^/mnt/SDCARD/" ||
                ($0 ~ "/mnt/SDCARD" && device == "overlay")) {
                print target
            }
        }
    ' /proc/self/mountinfo)

    # Unmount deepest paths first, but skip the main SD mount (stage2 handles that)
    echo "$MOUNTS" | sort -r | while read -r TARGET; do
        [ -z "$TARGET" ] && continue
        if [ "$TARGET" != "$SD_MOUNTPOINT" ]; then
            log_message "save_poweroff.sh: Attempting to unmount $TARGET"
            umount "$TARGET" 2>/dev/null || umount -l "$TARGET" 2>/dev/null || \
                log_message "save_poweroff.sh: Failed to unmount $TARGET"
        fi
    done
}

attempt_to_close_emu_gracefully() {
    if pgrep -f "PPSSPPSDL" >/dev/null; then
        close_gracefully_ppsspp
    elif pgrep -f "drastic32" >/dev/null; then
        close_gracefully_drastic_steward
    else
        close_gracefully_all_emus
    fi
}

close_gracefully_ppsspp() {
    {
        # send autosave hot key
        echo 1 314 1 # SELECT down
        echo 1 311 1 # R1 down
        echo 1 311 0 # R1 up
        echo 1 314 0 # SELECT up
        echo 0 0 0   # tell sendevent to exit
    } | sendevent $EVENT_PATH_SEND_TO_RA_AND_PPSSPP || \
    log_message "Warning: sendevent failed during PPSSPP autosave"
    sleep 1
    killall -q -15 PPSSPPSDL_TrimUI 2>/dev/null
    killall -q -15 PPSSPPSDL_$PLATFORM 2>/dev/null
}

close_gracefully_drastic_steward() {
    {
        echo $B_L3 1    # Fn1 press
        echo $B_L3 0    # Fn1 release
        sleep 0.1
        echo $B_MENU 1  # MENU press
        echo $B_L1 1    # L1 press
        echo $B_L1 0    # L1 release
        echo $B_MENU 0  # MENU release
        sleep 0.1
        echo $B_MENU 1  # MENU press
        echo $B_L1 1    # L1 press
        echo $B_L1 0    # L1 release
        echo $B_MENU 0  # MENU release
        echo 0 0 0      # tell sendevent to exit
    } | sendevent $EVENT_PATH_SEND_TO_DRASTIC || \
    log_message "Warning: sendevent failed during DraStic-Steward autosave"
    sleep 1
    killall -q -15 drastic32 2>/dev/null
}

close_gracefully_all_emus() {
    for process in $EMU_PROCESSES; do
        killall -q -15 "$process" 2>/dev/null
    done
}

wait_for_graceful_emu_exit() {
    MAX_LOOPS=200   # ~10 seconds at 0.05s
    COUNT=0
    while :; do
        for process in $EMU_PROCESSES; do
            if killall -q -0 "$process" 2>/dev/null; then
                sleep 0.05
                COUNT=$((COUNT + 1))
                [ "$COUNT" -ge "$MAX_LOOPS" ] && break 2
                continue 2
            fi
        done
        break
    done
}

close_forcefully_all_emus() {
    for process in $EMU_PROCESSES; do
        killall -q -0 "$process" 2>/dev/null && killall -q -9 "$process" 2>/dev/null
    done
}

close_non_emu_active() {
    active_pid_is_current || return 1
    [ "$("$(get_python_path)" "$LAUNCH_HELPER" field "$ACTIVE_REQUEST" kind 2>/dev/null)" = "app" ] || return 1
    kill_current_process
    rm -f -- "${FLAGS_DIR}/lastgame.json"
}

stop_problematic_scripts() {
    # kill principal and runtime first so no new app / MainUI will be loaded anymore
    killall -q -15 runtime.sh
    killall -q -15 principal.sh

    # Ensure PyUI message writer can run
    killall -q -9 MainUI
    sleep 0.5

    # kill lid watchdog so that closing the lid doesn't interrupt the save/shutdown procedure
    for pid in $(pgrep -f "lid_watchdog_v2.sh" 2>/dev/null); do
        kill "$pid" 2>/dev/null
    done

    # kill enforceSmartCPU first so no CPU setting is changed during shutdown
    killall -q -15 enforceSmartCPU.sh

    # explicitly kill other watchdogs, etc. that might be keeping the SD card from unmounting.
    killall -q -9 homebutton_watchdog.sh
    killall -q -9 buttons_watchdog.sh
    killall -q -9 idlemon_mm.sh
    killall -q -9 low_power_warning.sh
    killall -q -9 theme_watchdog.sh
    killall -q -9 volume_sync_watchdog.sh
    killall -q -9 inotifywait
    killall -q -9 inotifywatch
    killall -q -9 getevent
    killall -q -9 sendevent
}

display_appropriate_icon_and_message() {
    if flag_check "forced_shutdown"; then
        start_pyui_message_writer
        display_image_and_text "$SAVE_IMG" 33 10 "Battery level is below 1%. Shutting down to prevent progress loss." 60 50
        flag_remove "forced_shutdown"
        sleep 1.5 # Let user read message
    elif ! flag_check "in_menu"; then
        start_pyui_message_writer
        display_image_and_text "$SAVE_IMG" 33 10 "Saving and shutting down... Please wait a moment." 60 50
        sleep 1.5 # Let user read message
    fi
}

dim_screen_and_do_syncthing_check() {
    syncthing_enabled="$(get_config_value '.menuOptions."Network Settings".enableSyncthing.selected' "False")"
    if [ "$syncthing_enabled" = "True" ] && flag_check "emulator_launched"; then
        log_message "Syncthing is enabled, WiFi connection needed"

        if check_and_connect_wifi; then
            start_syncthing_process
            # Dimming screen before syncthing sync check
            dim_screen &
            DIM_SCREEN_PID=$!
            /mnt/SDCARD/spruce/scripts/syncthing_sync_check.sh --shutdown
        fi

        flag_remove "syncthing_startup_synced"
    else
        dim_screen &
        DIM_SCREEN_PID=$!
    fi
}

kill_remaining_background_processes() {
    # Stop the PyUI message writer — it has file handles open on the SD card
    stop_pyui_message_writer

    # Kill dim_screen if it's still running (writes to sysfs, but inherits SD fds)
    if [ -n "$DIM_SCREEN_PID" ]; then
        kill "$DIM_SCREEN_PID" 2>/dev/null
        wait "$DIM_SCREEN_PID" 2>/dev/null
    fi

    # Kill syncthing if still alive — it actively writes to SD card
    killall -q -9 syncthing 2>/dev/null
    killall -q -9 wpa_supplicant 2>/dev/null

    # Brief pause for file descriptor cleanup
    sleep 0.2
}

clean_up_flags() {
    # Set flag to trigger autoresume on boot if appropriate
    if flag_check "in_menu"; then
        flag_remove "save_active"
        log_message "save_active cleared by save_poweroff: shutdown initiated from menu"
    else
        flag_add "save_active"
        log_message "save_active set by save_poweroff: shutdown initiated outside menu"
    fi
    flag_remove "sleep.powerdown"
    flag_remove "emulator_launched"
    flag_remove "setting_cpu" # in case one of the set_cpu_mode() functions got interrupted
}

exec_shutdown_stage_2() {
    log_message "Running stage 2 of save_poweroff from /tmp."
    sync
    if [ -e "$STAGE_2_SD_PATH" ]; then
        cp $STAGE_2_SD_PATH $STAGE_2_TMP_PATH
        chmod +x $STAGE_2_TMP_PATH
        # Reset environment BEFORE exec so the new shell interpreter
        # doesn't load shared libraries from the SD card
        export PATH=/usr/bin:/usr/sbin:/bin:/sbin
        unset LD_LIBRARY_PATH
        # Stage 2 runs from /tmp with the card gone, so it cannot source the
        # device layer to ask this itself. Answer it here, while we still can,
        # and hand the answer over in the environment.
        if device_needs_strict_unmount; then
            export SPRUCE_STRICT_UNMOUNT=1
        else
            export SPRUCE_STRICT_UNMOUNT=0
        fi
        exec "$STAGE_2_TMP_PATH" "$s2_arg"
    else
        log_message "ERROR: Stage 2 script missing! Executing run_poweroff_cmd() instead."
        run_poweroff_cmd
    fi
}

    #######################################
##### PREVENT RE-ENTRY IF ALREADY RUNNING #####
    #######################################

PIDFILE="/tmp/save_poweroff.pid"
if [ -f "$PIDFILE" ]; then
    oldpid="$(cat "$PIDFILE")"
    if [ -n "$oldpid" ] && kill -0 "$oldpid" 2>/dev/null; then
    log_message "save_poweroff.sh called in duplicate. Ignoring second call."
        exit 0
    fi
fi
echo $$ > "$PIDFILE"
trap 'rm -f "$PIDFILE"' EXIT INT TERM



                  ########
################### MAIN ######################
                  ########

# BaseOS runs the frontend session from an inittab respawn entry, so killing
# runtime.sh below only makes init start another one - and that fresh session
# races this shutdown. It is not merely noise: its read_only_check sees the card
# we just remounted read-only and runs `mount -o remount,rw` to "repair" it,
# undoing the clean unmount seconds before the power command. Observed exactly
# that - the respawned session logged two lines, went silent as the card went
# read-only, and the next boot still reported a dirty filesystem.
#
# Raise a flag runtime.sh checks on startup so the respawned session exits at
# once. It lives in /tmp, so a real boot never sees it.
#
# Only where the strict path applies. Nothing else in the fleet respawns its
# frontend from init, so the flag would never be read there - and a flag that is
# never read is still a flag that can be left behind by an aborted shutdown and
# make the next runtime.sh exit for no reason.
if device_needs_strict_unmount; then
    flag_add "shutting_down" --tmp
fi

blink_led_if_applicable
device_prepare_for_poweroff
log_activity_event "$(get_current_app)" "STOP"
stop_problematic_scripts

if ! flag_check "in_menu"; then
    attempt_to_close_emu_gracefully
    wait_for_graceful_emu_exit
    sync
    close_forcefully_all_emus
    close_non_emu_active
    if active_pid_is_current; then
        kill_current_process
    fi
    rm -f "$LAUNCH_DIR/request.json" "$ACTIVE_REQUEST" "$ACTIVE_PID"
fi

display_appropriate_icon_and_message
dim_screen_and_do_syncthing_check
clean_up_flags
alsactl store 2>/dev/null
kill_remaining_background_processes

# Systemd handles graceful shutdown on the pixel2
if device_system_handles_sdcard_unmount; then

    if [ "$s2_arg" = "--reboot" ]; then
        device_run_reboot_cmd
    else
        run_poweroff_cmd
    fi

    exit 0
fi

unmount_all
sleep 0.1
unmount_all

exec_shutdown_stage_2
