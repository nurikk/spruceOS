#!/bin/sh

get_python_path() {
	echo /usr/bin/python3
}

get_config_path() {
	echo /mnt/SDCARD/Saves/spruce/spruce-config.json
}

cores_online() { :; }
set_smart() { :; }
set_performance() { :; }
set_overclock() { :; }
set_powersave() { :; }
vibrate() { :; }
rgb_led() { :; }
enable_or_disable_rgb() { :; }
toggle_led() { :; }
display() { :; }
display_kill() { :; }
prepare_for_pyui_launch() { :; }
post_pyui_exit() { :; }
new_execution_loop() { :; }

get_current_volume() {
	jq -r '.vol // 0' "$SYSTEM_JSON" 2>/dev/null || echo 0
}

get_volume_level() {
	get_current_volume
}

set_volume() { :; }
volume_up() { :; }
volume_down() { :; }
brightness_up() { :; }
brightness_down() { :; }
turn_off_screen() { :; }
turn_on_screen() { :; }

device_get_charging_status() {
	echo Discharging
}

device_get_battery_percent() {
	echo 82
}

device_clear_display_before_launch() { :; }
device_restart_background_services() { :; }
device_prepare_for_ports_run() { :; }
device_cleanup_after_ports_run() { :; }
device_enter_sleep() { :; }
device_exit_sleep() { :; }
device_continue_sleep() { :; }
device_specific_wake_from_sleep() { :; }
device_init() { :; }
device_prepare_for_poweroff() { :; }
device_run_reboot_cmd() { :; }
run_poweroff_cmd() { :; }
