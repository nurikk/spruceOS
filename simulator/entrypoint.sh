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

seed_spruce() {
	spruce_dir=/mnt/SDCARD/spruce

	if [ -L "$spruce_dir" ]; then
		[ "$(readlink "$spruce_dir")" = /firmware/spruce ] || {
			echo "Refusing unexpected spruce symlink $spruce_dir" >&2
			exit 1
		}
		rm "$spruce_dir"
	elif [ -e "$spruce_dir" ] && [ ! -d "$spruce_dir" ]; then
		echo "Refusing unexpected spruce path $spruce_dir" >&2
		exit 1
	fi
	mkdir -p "$spruce_dir"

	for source in /firmware/spruce/* /firmware/spruce/.[!.]* /firmware/spruce/..?*; do
		[ -e "$source" ] || [ -L "$source" ] || continue
		name=${source##*/}
		case "$name" in
		archives | flags | tmp | FIRMWARE_UPDATE)
			target="$spruce_dir/$name"
			if [ -L "$target" ] || { [ -e "$target" ] && [ ! -d "$target" ]; }; then
				echo "Refusing unexpected mutable spruce path $target" >&2
				exit 1
			fi
			mkdir -p "$target"
			cp -au "$source"/. "$target/"
			;;
		*)
			safe_link "$source" "$spruce_dir/$name"
			;;
		esac
	done
}


seed_apps() {
	apps_dir=/mnt/SDCARD/App
	marker="$apps_dir/.simulator-writable-tree"

	if [ -L "$apps_dir" ]; then
		[ "$(readlink "$apps_dir")" = /firmware/App ] || {
			echo "Refusing unexpected app symlink $apps_dir" >&2
			exit 1
		}
		rm "$apps_dir"
	elif [ -e "$apps_dir" ] && [ ! -d "$apps_dir" ]; then
		echo "Refusing unexpected app path $apps_dir" >&2
		exit 1
	fi
	if [ -L "$marker" ]; then
		echo "Refusing unexpected app marker $marker" >&2
		exit 1
	fi
	if [ ! -f "$marker" ]; then
		legacy=/mnt/SDCARD/App.simulator-migration
		if [ -L "$legacy" ] || [ -e "$legacy" ]; then
			echo "Refusing existing app migration path $legacy" >&2
			exit 1
		fi
		if [ -d "$apps_dir" ]; then
			mv "$apps_dir" "$legacy"
		fi
		mkdir -p "$apps_dir"
		cp -a /firmware/App/. "$apps_dir/"
		if [ -d "$legacy" ]; then
			cp -an "$legacy"/. "$apps_dir/"
			rm -rf "$legacy"
		fi
		touch "$marker"
	else
		cp -au /firmware/App/. "$apps_dir/"
	fi

	find "$apps_dir" -type f -name '*.sh' -exec chmod u+x {} +
	find "$apps_dir" -type f -name 'vtree.*' -exec chmod u+x {} +
	chown -R simulator:simulator "$apps_dir"
}

seed_portmaster() {
	persistent_dir=/mnt/SDCARD/Persistent
	portmaster_dir="$persistent_dir/portmaster"
	archive=/firmware/App/PortMaster/portmaster.7z
	seed_dir=/tmp/simulator-portmaster-seed

	if [ -L "$persistent_dir" ] || { [ -e "$persistent_dir" ] && [ ! -d "$persistent_dir" ]; }; then
		echo "Refusing unexpected PortMaster parent $persistent_dir" >&2
		exit 1
	fi
	if [ -L "$portmaster_dir" ] || { [ -e "$portmaster_dir" ] && [ ! -d "$portmaster_dir" ]; }; then
		echo "Refusing unexpected PortMaster path $portmaster_dir" >&2
		exit 1
	fi

	pugwash="$portmaster_dir/PortMaster/pugwash"
	python="$portmaster_dir/bin/python3"
	if [ ! -f "$pugwash" ] || [ ! -f "$python" ]; then
		rm -rf "$portmaster_dir" "$seed_dir"
		mkdir -p "$persistent_dir" "$seed_dir"
		7zr x -y "$archive" -o"$seed_dir" >/dev/null
		if [ -L "$seed_dir/portmaster" ] || [ -L "$seed_dir/portmaster/PortMaster" ] || [ -L "$seed_dir/portmaster/bin" ] ||
			[ -L "$seed_dir/portmaster/PortMaster/pugwash" ] || [ -L "$seed_dir/portmaster/bin/python3" ] ||
			[ ! -f "$seed_dir/portmaster/PortMaster/pugwash" ] || [ ! -f "$seed_dir/portmaster/bin/python3" ]; then
			echo "Refusing invalid PortMaster archive layout" >&2
			exit 1
		fi
		mv "$seed_dir/portmaster" "$portmaster_dir"
		rm -rf "$seed_dir"
	fi

	if [ -L "$pugwash" ] || [ -L "$python" ] || [ ! -f "$pugwash" ] || [ ! -f "$python" ]; then
		echo "Refusing invalid PortMaster runtime" >&2
		exit 1
	fi
	chmod u+x "$python" "$portmaster_dir/bin/python3.10" "$pugwash"
	mkdir -p \
		/mnt/SDCARD/Saves/flip/home/.local/share/PortMaster \
		/mnt/SDCARD/Saves/simulator-data/PortMaster/home \
		/mnt/SDCARD/Saves/simulator-data/PortMaster/ports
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

seed_roms() {
	roms_dir=/mnt/SDCARD/Roms

	if [ -L "$roms_dir" ]; then
		[ "$(readlink "$roms_dir")" = /roms ] || {
			echo "Refusing unexpected ROM symlink $roms_dir" >&2
			exit 1
		}
		rm "$roms_dir"
	elif [ -e "$roms_dir" ] && [ ! -d "$roms_dir" ]; then
		echo "Refusing unexpected ROM path $roms_dir" >&2
		exit 1
	fi
	mkdir -p "$roms_dir"

	for source in /roms/* /roms/.[!.]* /roms/..?*; do
		[ -e "$source" ] || [ -L "$source" ] || continue
		name=${source##*/}
		if [ "$name" = PORTS ]; then
			ports_dir="$roms_dir/PORTS"
			if [ -L "$ports_dir" ] || { [ -e "$ports_dir" ] && [ ! -d "$ports_dir" ]; }; then
				echo "Refusing unexpected ports path $ports_dir" >&2
				exit 1
			fi
			mkdir -p "$ports_dir"
			cp -au "$source"/. "$ports_dir/"
		else
			safe_link "$source" "$roms_dir/$name"
		fi
	done
}


mkdir -p /tmp/.X11-unix /mnt/SDCARD/Saves/spruce /mnt/SDCARD/Saves/simulator-config /mnt/SDCARD/Saves/simulator-data /mnt/SDCARD/Saves/simulator-flags /mnt/SDCARD/Collections /mnt/SDCARD/pyui/logs
chmod 1777 /tmp/.X11-unix
for name in BIOS trimui RetroArch RetroArch32; do
	safe_link "/firmware/$name" "/mnt/SDCARD/$name"
done
seed_spruce
seed_apps
seed_portmaster
seed_themes
seed_emulators
seed_roms

if [ ! -f /mnt/SDCARD/Saves/spruce/spruce-config.json ]; then
	cp /firmware/Saves/spruce/spruce-config.json /mnt/SDCARD/Saves/spruce/spruce-config.json
fi
if [ ! -f /mnt/SDCARD/Saves/py-ui-config.json ]; then
	cp /firmware/App/PyUI/py-ui-config.json /mnt/SDCARD/Saves/py-ui-config.json
fi
if [ ! -f /mnt/SDCARD/Saves/tg4040-simulator-system.json ]; then
	cp /firmware/App/PyUI/main-ui/devices/trimui/brick-system.json /mnt/SDCARD/Saves/tg4040-simulator-system.json
fi

find /mnt/SDCARD -xdev -exec chown -h simulator:simulator {} +
exec /usr/bin/supervisord -n -c /etc/supervisor/supervisord.conf
