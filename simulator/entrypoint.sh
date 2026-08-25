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

seed_apps() {
	apps_dir=/mnt/SDCARD/App
	simulator_apps_dir=/tmp/simulator-apps

	if [ -L "$apps_dir" ]; then
		if [ "$(readlink "$apps_dir")" != /firmware/App ]; then
			echo "Refusing to replace unexpected symlink $apps_dir" >&2
			exit 1
		fi
		rm "$apps_dir"
	elif [ -e "$apps_dir" ] && [ ! -d "$apps_dir" ]; then
		echo "Refusing to replace non-directory $apps_dir" >&2
		exit 1
	fi

	rm -rf "$simulator_apps_dir"
	mkdir -p "$apps_dir" "$simulator_apps_dir"

	for app_name in GameNursery FileManagement; do
		cp -a "/firmware/App/$app_name" "$simulator_apps_dir/$app_name"
		find "$simulator_apps_dir/$app_name" -type f -name '*.sh' | while IFS= read -r script; do
			if grep -q '^\. /mnt/SDCARD/spruce/scripts/helperFunctions\.sh$' "$script"; then
				if [ "$app_name" = GameNursery ]; then
					sed -i '/^\. \/mnt\/SDCARD\/spruce\/scripts\/helperFunctions\.sh$/a export PLATFORM="BrickPro"\nexport FLAGS_DIR="/mnt/SDCARD/Saves/simulator-flags"\nget_python_path() { echo /usr/bin/python3; }' "$script"
				else
					sed -i '/^\. \/mnt\/SDCARD\/spruce\/scripts\/helperFunctions\.sh$/a export PLATFORM="BrickPro"' "$script"
				fi
			fi
			chmod u+x "$script"
		done
		find "$simulator_apps_dir/$app_name" -type f -name 'vtree.*' -exec chmod u+x {} +
		safe_link "$simulator_apps_dir/$app_name" "$apps_dir/$app_name"
	done

	pyui_dir="$apps_dir/PyUI"
	if [ -L "$pyui_dir" ]; then
		if [ "$(readlink "$pyui_dir")" != /firmware/App/PyUI ]; then
			echo "Refusing to replace unexpected symlink $pyui_dir" >&2
			exit 1
		fi
		rm "$pyui_dir"
	elif [ -e "$pyui_dir" ] && [ ! -d "$pyui_dir" ]; then
		echo "Refusing to replace non-directory $pyui_dir" >&2
		exit 1
	fi
	mkdir -p "$pyui_dir"
	for source in /firmware/App/PyUI/* /firmware/App/PyUI/.[!.]* /firmware/App/PyUI/..?*; do
		[ -e "$source" ] || [ -L "$source" ] || continue
		safe_link "$source" "$pyui_dir/${source##*/}"
	done

	for source in /firmware/App/* /firmware/App/.[!.]* /firmware/App/..?*; do
		[ -e "$source" ] || [ -L "$source" ] || continue
		app_name=${source##*/}
		case "$app_name" in
		GameNursery | FileManagement | PyUI) continue ;;
		esac
		safe_link "$source" "$apps_dir/$app_name"
	done

	chown -R simulator:simulator "$simulator_apps_dir"
}

seed_themes() {
	themes_dir=/mnt/SDCARD/Themes
	if [ -L "$themes_dir" ]; then
		if [ "$(readlink "$themes_dir")" != /firmware/Themes ]; then
			echo "Refusing to replace unexpected symlink $themes_dir" >&2
			exit 1
		fi
		rm "$themes_dir"
	elif [ -e "$themes_dir" ] && [ ! -d "$themes_dir" ]; then
		echo "Refusing to replace non-directory $themes_dir" >&2
		exit 1
	fi

	mkdir -p "$themes_dir"
	for source_dir in /firmware/Themes /opt/simulator-themes; do
		[ -d "$source_dir" ] || continue
		for theme in "$source_dir"/*; do
			[ -d "$theme" ] || continue
			target="$themes_dir/$(basename "$theme")"
			if [ ! -e "$target" ] && [ ! -L "$target" ]; then
				cp -a "$theme" "$target"
			fi
		done
	done
}

seed_emulators() {
	emulators_dir=/mnt/SDCARD/Emu
	if [ -L "$emulators_dir" ]; then
		if [ "$(readlink "$emulators_dir")" != /firmware/Emu ]; then
			echo "Refusing to replace unexpected symlink $emulators_dir" >&2
			exit 1
		fi
		rm "$emulators_dir"
	elif [ -e "$emulators_dir" ] && [ ! -d "$emulators_dir" ]; then
		echo "Refusing to replace non-directory $emulators_dir" >&2
		exit 1
	fi

	mkdir -p "$emulators_dir"
	for source in /firmware/Emu/* /firmware/Emu/.[!.]* /firmware/Emu/..?*; do
		[ -e "$source" ] || [ -L "$source" ] || continue
		source_name=${source##*/}
		target="$emulators_dir/$source_name"
		if [ -d "$source" ]; then
			if [ -L "$target" ] || { [ -e "$target" ] && [ ! -d "$target" ]; }; then
				echo "Refusing to replace non-directory $target" >&2
				exit 1
			fi
			mkdir -p "$target"
			for asset in "$source"/* "$source"/.[!.]* "$source"/..?*; do
				[ -e "$asset" ] || [ -L "$asset" ] || continue
				asset_name=${asset##*/}
				asset_target="$target/$asset_name"
				if [ "$asset_name" = config.json ]; then
					if [ ! -e "$asset_target" ] && [ ! -L "$asset_target" ]; then
						cp -a "$asset" "$asset_target"
					fi
				elif [ ! -e "$asset_target" ] && [ ! -L "$asset_target" ]; then
					ln -s "$asset" "$asset_target"
				fi
			done
		elif [ ! -e "$target" ] && [ ! -L "$target" ]; then
			ln -s "$source" "$target"
		fi
	done
}

mkdir -p /tmp/.X11-unix /mnt/SDCARD/Saves/spruce /mnt/SDCARD/Saves/simulator-config /mnt/SDCARD/Saves/simulator-data /mnt/SDCARD/Saves/simulator-flags /mnt/SDCARD/Collections /mnt/SDCARD/pyui/logs
chmod 1777 /tmp/.X11-unix
for name in BIOS spruce trimui RetroArch RetroArch32; do
	safe_link "/firmware/$name" "/mnt/SDCARD/$name"
done
seed_apps
seed_themes
seed_emulators
safe_link /roms /mnt/SDCARD/Roms

if [ ! -f /mnt/SDCARD/Saves/spruce/spruce-config.json ]; then
	cp /firmware/Saves/spruce/spruce-config.json /mnt/SDCARD/Saves/spruce/spruce-config.json
fi
if [ ! -f /mnt/SDCARD/Saves/py-ui-config.json ]; then
	cp /firmware/App/PyUI/py-ui-config.json /mnt/SDCARD/Saves/py-ui-config.json
fi

find /mnt/SDCARD -xdev -exec chown -h simulator:simulator {} +
exec /usr/bin/supervisord -n -c /etc/supervisor/supervisord.conf
