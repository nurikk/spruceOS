#!/bin/sh

. /mnt/SDCARD/spruce/scripts/helperFunctions.sh

LAUNCH_DIR=/tmp/spruce-launch
REQUEST="$LAUNCH_DIR/request.json"
ACTIVE="$LAUNCH_DIR/active.json"
ACTIVE_PID="$LAUNCH_DIR/active-pid.json"
LASTGAME="$FLAGS_DIR/lastgame.json"
LAUNCH_HELPER=/mnt/SDCARD/App/PyUI/main-ui/utils/launch_request.py

launch_request() {
    "$(get_python_path)" "$LAUNCH_HELPER" "$@"
}

quarantine_legacy() {
    legacy="$1"
    if [ -e "$legacy" ]; then
        backup="${legacy}.legacy.$(date +%s).$$"
        if mv "$legacy" "$backup"; then
            log_message "principal.sh: rejected legacy launch artifact: $backup"
        else
            log_message "principal.sh: rejected legacy launch artifact but could not quarantine: $legacy"
        fi
    fi
}

proc_start_ticks() {
    [ -r "/proc/$1/stat" ] || return 1
    sed 's/^.*) //' "/proc/$1/stat" 2>/dev/null | awk '{print $20}'
}

active_is_live() {
    [ -f "$ACTIVE" ] && [ -f "$ACTIVE_PID" ] || return 1
    request_id="$(launch_request field "$ACTIVE" request_id 2>/dev/null)" || return 1
    pid="$(jq -r '.pid // empty' "$ACTIVE_PID" 2>/dev/null)"
    ticks="$(jq -r '.start_ticks // empty' "$ACTIVE_PID" 2>/dev/null)"
    pid_request_id="$(jq -r '.request_id // empty' "$ACTIVE_PID" 2>/dev/null)"
    case "$pid:$ticks" in
        *[!0-9:]*|:*) return 1 ;;
    esac
    [ "$request_id" = "$pid_request_id" ] && kill -0 "$pid" 2>/dev/null && [ "$(proc_start_ticks "$pid")" = "$ticks" ]
}

clear_claimed_state() {
    request_id="$1"
    pid_request_id="$(jq -r '.request_id // empty' "$ACTIVE_PID" 2>/dev/null)"
    [ "$pid_request_id" = "$request_id" ] && rm -f "$ACTIVE_PID"
    rm -f "$ACTIVE"
}

mkdir -p "$LAUNCH_DIR"
active_pid_grace=0
quarantine_legacy /tmp/cmd_to_run.sh
quarantine_legacy "$FLAGS_DIR/lastgame.lock"

while [ 1 ]; do
    log_message "Starting new loop of principal.sh"
    set_smart

    while active_is_live; do
        active_pid_grace=0
        log_message "principal.sh: waiting for active launch to finish"
        sleep 1
    done
    if [ -f "$ACTIVE" ] && [ ! -f "$ACTIVE_PID" ] && launch_request validate "$ACTIVE" >/dev/null 2>&1; then
        active_pid_grace=$((active_pid_grace + 1))
        if [ "$active_pid_grace" -le 5 ]; then
            log_message "principal.sh: active request has no PID state yet; waiting ($active_pid_grace/5)"
            sleep 1
            continue
        fi
    else
        active_pid_grace=0
    fi
    if [ -f "$ACTIVE" ] || [ -f "$ACTIVE_PID" ]; then
        active_pid_grace=0
        log_message "principal.sh: removed stale active launch state"
        rm -f "$ACTIVE" "$ACTIVE_PID"
    fi

    stop_pyui_message_writer
    enable_or_disable_rgb
    set_rgb_in_menu
    set_network_proxy

    if [ ! -f "$REQUEST" ]; then
        display_kill &
        flag_remove "lastgame"
        rm -f "$LASTGAME"
        flag_add "in_menu" --tmp
        low_battery_check
        finish_unpacking "pre_menu_unpacking"
        prepare_for_pyui_launch
        log_activity_event "PyUI" "START"
        /mnt/SDCARD/App/PyUI/launch.sh
        log_activity_event "PyUI" "STOP"
        post_pyui_exit
        finish_unpacking "pre_cmd_unpacking"
        flag_remove "in_menu"
    fi

    [ -f "$REQUEST" ] || continue
    touch /tmp/fbdisplay_exit
    cat /dev/zero > /dev/fb0 2>/dev/null

    if ! mv "$REQUEST" "$ACTIVE"; then
        log_message "principal.sh: failed to claim staged launch request"
        continue
    fi
    if ! launch_request validate "$ACTIVE" >/dev/null 2>&1; then
        rejected="$LAUNCH_DIR/rejected.$(date +%s).$$.json"
        mv "$ACTIVE" "$rejected" 2>/dev/null || rm -f "$ACTIVE"
        rm -f "$ACTIVE_PID"
        flag_remove "autoresume_staged"
        rm -f /tmp/spruce-launch/autoresume-request-id
        log_message "principal.sh: rejected invalid launch request; returning to menu"
        continue
    fi

    request_id="$(launch_request field "$ACTIVE" request_id)"
    source="$(launch_request field "$ACTIVE" source)"
    kind="$(launch_request field "$ACTIVE" kind)"
    label="$(launch_request describe "$ACTIVE")"
    is_autoresume_launch=0
    if [ "$source" = "autoresume" ]; then
        is_autoresume_launch=1
        staged_id="$(cat /tmp/spruce-launch/autoresume-request-id 2>/dev/null)"
        if flag_check "autoresume_consumed" && [ "$staged_id" = "$request_id" ]; then
            log_message "principal.sh: rejected duplicate autoresume request $request_id"
            clear_claimed_state "$request_id"
            flag_remove "autoresume_staged"
            rm -f /tmp/spruce-launch/autoresume-request-id
            continue
        fi
        flag_add "autoresume_consumed" --tmp
    fi

    resume_once="$(launch_request field "$ACTIVE" resume_once)"
    if [ "$kind" = "game" ] && [ "$(launch_request field "$ACTIVE" resumable)" = "true" ] && { [ "$source" != "autoresume" ] || [ "$resume_once" != "true" ]; }; then
        if ! launch_request persist "$ACTIVE" "$LASTGAME" >/dev/null 2>&1; then
            log_message "principal.sh: could not persist resumable game; launch rejected"
            clear_claimed_state "$request_id"
            if [ "$is_autoresume_launch" -eq 1 ]; then
                flag_remove "autoresume_staged"
                rm -f /tmp/spruce-launch/autoresume-request-id
            fi
            continue
        fi
    fi

    sync
    log_activity_event "$label" "START"
    set_performance
    udpbcast -f /tmp/host_msg 2>/dev/null &
    touch /tmp/miyoo_inputd/enable_turbo_input 2>/dev/null
    log_message "principal.sh: running $label ($request_id)"
    launch_request execute "$ACTIVE" >/dev/null 2>&1 &
    launch_pid=$!
    wait "$launch_pid"
    launch_exit_code=$?

    clear_claimed_state "$request_id"
    rm -f /tmp/host_msg /tmp/miyoo_inputd/enable_turbo_input
    killall -9 udpbcast 2>/dev/null
    if [ "$is_autoresume_launch" -eq 1 ]; then
        flag_remove "autoresume_staged"
        rm -f /tmp/spruce-launch/autoresume-request-id
        log_message "principal.sh: autoresume consumed request=$request_id exit_code=$launch_exit_code"
    fi
    log_activity_event "$label" "STOP"
    sync

    if flag_check "tmp_update_repair_attempted"; then
        flag_remove "tmp_update_repair_attempted"
        log_message ".tmp_update folder repair appears to have been successful. Removing tmp_update_repair_attempted flag."
    fi
    /mnt/SDCARD/spruce/scripts/applySetting/idlemon_mm.sh &
    if [ "$(jq -r '.wifi // 0' "$SYSTEM_JSON")" -eq 1 ]; then
        /mnt/SDCARD/spruce/scripts/networkservices.sh &
    fi
done
