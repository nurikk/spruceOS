
import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Protocol, cast

from apps.miyoo.miyoo_app_config import MiyooAppConfig
from devices.device import Device
from devices.utils.process_runner import ProcessRunner
from games.utils.game_system import GameSystem
from menus.app.app_utils import AppUtils
from menus.games.file_based_game_system_config import FileBasedGameSystemConfig
from menus.games.game_system_select_menu import GameSystemSelectMenu
from menus.games.utils.rom_info import RomInfo
from menus.games.utils.rom_select_options_builder import get_rom_select_options_builder
from themes.theme import Theme
from utils.launch_request import LaunchRequestError, stage_app, stage_game
from utils.logger import PyUiLogger


class Refreshable(Protocol):
    def force_refresh(self) -> None:
        pass


class MiyooTrimCommon:
        
    @staticmethod
    def convert_game_path_to_miyoo_path(original_path, remap_sdcard_path):
        # Define the base directories we want to convert
        # (currently do not update/map secondary sdcards)
        base_dirs = {
            "/mnt/SDCARD/": "/media/sdcard0/"
        }
        for base_dir, sdcard_mount in base_dirs.items():
            # Check if the original path starts with the base directory
            if original_path.startswith(base_dir):
                # Extract the subdirectory after Roms/
                subdirectory = original_path[len(base_dir+"/Roms"):].split(os.sep, 1)[0]

                # Construct the new path using the desired format
                new_path = original_path.replace(f"Roms{os.sep}{subdirectory}", f"Emu{os.sep}{subdirectory}{os.sep}..{os.sep}..{os.sep}Roms{os.sep}{subdirectory}")
                if(remap_sdcard_path):
                    new_path = new_path.replace(base_dir, sdcard_mount)

                PyUiLogger.get_logger().info(f"Converted {original_path} to {new_path}")
                return new_path        
            
        # If no matching base directory found
        PyUiLogger.get_logger().error(f"Unable to convert {original_path} to miyoo path")
        return original_path


                
    @staticmethod
    def _run_prefix_env(run_prefix):
        if not run_prefix:
            return {}
        try:
            assignments = shlex.split(run_prefix)
        except ValueError as error:
            raise LaunchRequestError("invalid launch environment") from error
        env = {}
        for assignment in assignments:
            if "=" not in assignment:
                raise LaunchRequestError("launch prefix is not an environment assignment")
            key, value = assignment.split("=", 1)
            env[key] = value
        return env

    @staticmethod
    def run_game(device, rom_info: RomInfo, remap_sdcard_path = True, run_prefix ="") -> None:
        Theme.check_and_create_ra_assets()
        launch_path = os.path.join(str(rom_info.game_system.game_system_config.get_emu_folder()), str(rom_info.game_system.game_system_config.get_launch()))
        stage_game(launch_path, rom_info.rom_file_path, rom_info.game_system.folder_name, MiyooTrimCommon._run_prefix_env(run_prefix))
        Device.get_device().fix_sleep_sound_bug()
        Device.get_device().exit_pyui()
        
    @staticmethod
    def run_cmd(device, args, dir = None, is_power_cmd = False):
        if not is_power_cmd:
            Device.get_device().fix_sleep_sound_bug()
        PyUiLogger.get_logger().debug(f"About to launch app {args} from dir {dir}")
        subprocess.run(args, cwd = dir, check=False)

    @staticmethod
    def run_app(device, folder, launch, run_prefix =""):
        Device.get_device().fix_sleep_sound_bug()
        stage_app(folder, launch, env=MiyooTrimCommon._run_prefix_env(run_prefix))
        Device.get_device().exit_pyui()

    @staticmethod
    def stop_wifi_services(device):
        PyUiLogger.get_logger().info("Stopping WiFi Services")
        ProcessRunner.run(['killall', '-15', 'wpa_supplicant'])
        time.sleep(0.1)  
        ProcessRunner.run(['killall', '-9', 'wpa_supplicant'])
        time.sleep(0.1)  
        ProcessRunner.run(['killall', '-15', 'udhcpc'])
        time.sleep(0.1)  
        ProcessRunner.run(['killall', '-9', 'udhcpc'])
        time.sleep(0.1)  
        Device.get_device().set_wifi_power(0)


    @staticmethod
    def start_wpa_supplicant(device):
        try:
            # Check if wpa_supplicant is running using ps -f
            result = Device.get_device().get_running_processes()
            if 'wpa_supplicant' in result.stdout:
                return

            # If not running, start it in the background
            subprocess.Popen([
                'wpa_supplicant',
                '-B',
                '-D', 'nl80211',
                '-i', 'wlan0',
                '-c', Device.get_device().get_wpa_supplicant_conf_path()
            ])
            time.sleep(0.5)  # Wait for it to initialize
            PyUiLogger.get_logger().info("wpa_supplicant started.")
        except (OSError, subprocess.SubprocessError) as e:
            PyUiLogger.get_logger().error(f"Error starting wpa_supplicant: {e}")

    @staticmethod
    def wpa_conf_problem(text):
        """Describe why this wpa_supplicant.conf is unusable, or None if fine.

        Deliberately conservative: a false positive costs the user every saved
        network, so this only flags damage that genuinely breaks things. Each
        check below was verified against the wpa_supplicant on the device.

        Notably absent: any check on quoting. wpa_supplicant takes everything
        between the first quote and the LAST quote on the line, verbatim, with no
        backslash unescaping - so ssid="my"net" is valid and yields my"net. An
        earlier version of this flagged that as "unbalanced quotes" and moved the
        user's perfectly good config aside, destroying their saved networks.
        """
        if not text.strip():
            # wpa_supplicant itself accepts an empty file, but with no
            # ctrl_interface there is no control socket, so wpa_cli cannot scan -
            # which is the "scanning forever" symptom this is here to break.
            return "file is empty"
        if "ctrl_interface" not in text:
            return "no ctrl_interface line, so wpa_cli would have no socket to talk to"

        depth = 0
        for number, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("network={"):
                depth += 1
                continue
            if line == "}":
                depth -= 1
                if depth < 0:
                    return f"stray closing brace on line {number}"
                continue

        if depth != 0:
            return "a network block is never closed"
        return None

    @staticmethod
    def ensure_wpa_supplicant_conf(wpa_supplicant_path):
        # Existence is not enough. wpa_supplicant reads the whole file at startup
        # and exits on the first parse error, so one malformed line takes the
        # radio down completely - and the symptom is the menu scanning forever,
        # not an error. Because this file lives in Saves/ and no update replaces
        # it, a broken one used to stay broken through every nightly.
        try:
            conf_path = Path(wpa_supplicant_path)
            conf_content = (
                "ctrl_interface=/var/run/wpa_supplicant\n"
                "update_config=1\n\n"
            )

            if conf_path.exists():
                problem = MiyooTrimCommon.wpa_conf_problem(
                    conf_path.read_text(errors="replace")
                )
                if problem is None:
                    return
                # Move it aside rather than delete it: the saved networks are
                # the user's, and the file is the evidence for why this happened.
                broken = conf_path.with_name(conf_path.name + ".broken")
                try:
                    conf_path.replace(broken)
                    PyUiLogger.get_logger().error(
                        f"wpa_supplicant.conf could not be parsed ({problem}); "
                        f"kept it as {broken.name} and starting a fresh one. "
                        "Saved networks will need re-entering."
                    )
                except OSError as e:
                    PyUiLogger.get_logger().error(
                        f"wpa_supplicant.conf is broken ({problem}) and could not "
                        f"be moved aside: {e}"
                    )
                    return
            else:
                PyUiLogger.get_logger().info("Created missing wpa_supplicant.conf.")

            conf_path.parent.mkdir(parents=True, exist_ok=True)  # Ensure /userdata/cfg exists
            with conf_path.open("w") as f:
                f.write(conf_content)
        except OSError as e:
            PyUiLogger.get_logger().error(f"Error creating {wpa_supplicant_path}: {e}")

    
    @staticmethod
    def disable_wifi(device):
        Device.get_device().system_config.reload_config()
        Device.get_device().system_config.set_wifi(0)
        ProcessRunner.run(["ifconfig","wlan0","down"])
        Device.get_device().stop_wifi_services()
        Device.get_device().stop_network_services()
        cast(Refreshable, Device.get_device().get_wifi_status).force_refresh()
        cast(Refreshable, Device.get_device().get_ip_addr_text).force_refresh()

    @staticmethod
    def enable_wifi(device):
        Device.get_device().system_config.reload_config()
        Device.get_device().system_config.set_wifi(1)
        ProcessRunner.run(["ifconfig","wlan0","up"])
        Device.get_device().start_wifi_services(foreground_call=True)
        Device.get_device().start_network_services()
        cast(Refreshable, Device.get_device().get_wifi_status).force_refresh()
        cast(Refreshable, Device.get_device().get_ip_addr_text).force_refresh()

    @staticmethod
    def run_analog_stick_calibration(device, stick_name, joystick, file_path, leftOrRight):
        from display.display import Display
        
        Display.clear("Stick Calibration")
        Display.display_message(f"Rotate {stick_name}")
        Display.present()
       
        rotate_stats = joystick.sample_axes_stats()
        
        Display.clear("Stick Calibration")
        Display.display_message(f"Leave {stick_name} Still")
        Display.present()

        centered_stats = joystick.sample_axes_stats()
        PyUiLogger.get_logger().info(
            "rotate_stats keys: %s",
            list(rotate_stats.keys())
        )

        PyUiLogger.get_logger().info(
            "centered_stats keys: %s",
            list(centered_stats.keys())
        )        
        x_min = f"x_min={round(rotate_stats['axisX'+leftOrRight]['min'])}"
        x_max = f"x_max={round(rotate_stats['axisX'+leftOrRight]['max'])}"
        x_zero = f"x_zero={round(centered_stats['axisX'+leftOrRight]['avg'])}"

        y_min = f"y_min={round(rotate_stats['axisY'+leftOrRight]['min'])}"
        y_max = f"y_max={round(rotate_stats['axisY'+leftOrRight]['max'])}"
        y_zero = f"y_zero={round(centered_stats['axisY'+leftOrRight]['avg'])}" 

        # Log each
        PyUiLogger.get_logger().info(x_min)
        PyUiLogger.get_logger().info(x_max)
        PyUiLogger.get_logger().info(y_min)
        PyUiLogger.get_logger().info(y_max)
        PyUiLogger.get_logger().info(x_zero)
        PyUiLogger.get_logger().info(y_zero)
        with open(file_path, 'w') as f:
            # Write to file
            f.write(x_min + "\n")
            f.write(x_max + "\n")
            f.write(y_min + "\n")
            f.write(y_max + "\n")
            f.write(x_zero + "\n")
            f.write(y_zero + "\n")
        PyUiLogger.get_logger().info("Calibration Complete")

    @staticmethod
    def set_theme(json_path, theme_path: str):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                content = f.read()

            # Regex to match: "theme": "anything"
            theme_pattern = r'("theme"\s*:\s*")[^"]*(")'

            if re.search(theme_pattern, content):
                # Replace existing theme value
                content = re.sub(
                    theme_pattern,
                    rf'\1{theme_path}\2',
                    content
                )
            else:
                # Insert theme before the first closing brace
                insert_pattern = r'\}'
                replacement = f'    "theme": "{theme_path}",\n}}'
                content = re.sub(insert_pattern, replacement, content, count=1)

            with open(json_path, "w", encoding="utf-8") as f:
                f.write(content)

        except OSError as e:
            PyUiLogger.get_logger().error(
                f"Could not set theme in {json_path} : {e}"
            )


    @staticmethod
    def get_image_for_activity(activity):
        # TODO this is assuming all defaults
        # We can create a mapping the first time this is called from config files
        # to account for this in the future
        if(activity.startswith("App")):
            config_path = "/mnt/SDCARD/" + activity.replace("launch.sh", "config.json")
            app = MiyooAppConfig(config_path)
            return AppUtils.get_icon(app.get_folder(),app.get_icon())
        elif(activity.startswith("Rom")):
            # TODO handle multiple sdcard
            img = get_rom_select_options_builder().get_image_path(get_rom_select_options_builder().build_fake_game_system("/mnt/SDCARD/"+activity))
            if(img is None):
                # Should only do miyoo flip but can handle later
                return get_rom_select_options_builder().get_image_path(get_rom_select_options_builder().build_fake_game_system("/mnt/sdcard1/"+activity))
            else:
                return img
        else: # it's a console ?
            try:
                game_system_config = FileBasedGameSystemConfig(activity)
                game_system = None
                if(game_system_config is not None):
                    display_name = game_system_config.get_label()
                    game_system = GameSystem([activity],display_name, game_system_config)

                if(game_system is not None):
                    _, image_path_selected = GameSystemSelectMenu.get_images(game_system)
                    PyUiLogger.get_logger().info(f"activity is {activity}, display name is {game_system.display_name.lower()}, icon is {image_path_selected}")
                    return image_path_selected
                else:
                    PyUiLogger.get_logger().warning(f"Unrecognized activity : {activity}")
                    return None
            except (OSError, ValueError, KeyError, AttributeError):
                PyUiLogger.get_logger().warning("Error getting game system config (likely mapped name, TODO): ", exc_info=True)
                return None