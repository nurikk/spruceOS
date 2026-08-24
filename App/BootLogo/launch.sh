#!/bin/sh

. /mnt/SDCARD/spruce/scripts/helperFunctions.sh

APP_DIR=/mnt/SDCARD/App/BootLogo
IMG_DIR="$APP_DIR/Imgs"
INSTALL="/mnt/SDCARD/App/BootLogo/install_logo.sh"

construct_config() {
    [ -d "$IMG_DIR" ] && [ ! -L "$IMG_DIR" ] || return 1
    "$(get_python_path)" /mnt/SDCARD/App/BootLogo/make_menu.py "$IMG_DIR" "$APP_DIR/bootlogo.json"
}

##### MAIN EXECUTION #####

mv -f /mnt/SDCARD/App/BootLogo/bootlogo.png /mnt/SDCARD/App/BootLogo/bootlogo.png.bak 2>/dev/null

start_pyui_message_writer
log_and_display_message "Preparing boot logo selection menu. Please wait.........."


if ! construct_config; then
    log_and_display_message "Could not find App/BootLogo/Imgs folder. Exiting."
    sleep 3
    exit 1
fi

RESULT_FILE="/mnt/SDCARD/App/PyUI/selection.txt"
rm -f "$RESULT_FILE"

display_option_list "$APP_DIR/bootlogo.json"
while true; do
    if [ -f "$RESULT_FILE" ]; then
        content=$(cat "$RESULT_FILE" 2>/dev/null)
        if [ "$content" = "EXIT" ]; then
            log_and_display_message "No bootlogo selected. Exiting."
            sleep 2
            break
        else
            log_message "$content"
            case "$content" in
                *"/"*|*".."*|"")
                    log_message "BootLogo: refusing to process unrecognized selection" ;;
                *.png|*.bmp|*.PNG|*.BMP)
                    candidate="$IMG_DIR/$content"
                    image_dir="$(readlink -f "$IMG_DIR")"
                    image_path="$(readlink -f "$candidate")"
                    if [ ! -L "$IMG_DIR" ] && [ -f "$candidate" ] && [ ! -L "$candidate" ] && [ "${image_path#"$image_dir"/}" != "$image_path" ]; then
                        cp -f "$candidate" "$APP_DIR/bootlogo.${content##*.}"
                    else
                        log_message "BootLogo: image not found: $content"
                    fi
                    ;;
                *)
                    log_message "BootLogo: refusing to process unrecognized selection" ;;
            esac
            rm -f "$RESULT_FILE"
            "$INSTALL"
            break
        fi
    fi
done

mv -f /mnt/SDCARD/App/BootLogo/bootlogo.png.bak /mnt/SDCARD/App/BootLogo/bootlogo.png 2>/dev/null
