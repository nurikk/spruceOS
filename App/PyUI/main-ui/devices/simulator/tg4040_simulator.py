import os
import subprocess
import sys
import time
from glob import glob
from pathlib import Path
from typing import ClassVar

from audio.audio_player_none import AudioPlayerNone
from controller.simulator_controller_interface import SimulatorControllerInterface
from devices.charge.charge_status import ChargeStatus
from devices.miyoo.miyoo_games_file_parser import MiyooGamesFileParser
from devices.trimui.trim_ui_brick_pro import TrimUIBrickPro
from devices.trimui.trim_ui_device import TrimUIDevice
from devices.wifi.wifi_connection_quality_info import WiFiConnectionQualityInfo
from devices.wifi.wifi_scanner import WiFiNetwork, WiFiScanner
from display.display import Display
from utils.logger import PyUiLogger


class SimulatorWiFiScanner(WiFiScanner):
    def __init__(self):
        self.network = WiFiNetwork(
            bssid="02:00:00:00:00:01",
            frequency=5180,
            signal_level=-42,
            flags="[ESS]",
            ssid="spruceOS Simulator",
        )

    def scan_networks(self):
        return [self.network]

    def get_connected_ssid(self):
        return self.network.ssid, self.network.frequency

    def stop(self):
        pass


class TG4040Simulator(TrimUIBrickPro):
    SYSTEM_CONFIG_PATH = "/mnt/SDCARD/Saves/tg4040-simulator-system.json"
    CORE_NAMES: ClassVar[dict] = {
        "GB": ("gambatte",),
        "GBC": ("gambatte",),
        "GBA": ("mgba",),
        "SFC": ("snes9x",),
        "MD": ("genesis_plus_gx",),
        "MS": ("genesis_plus_gx",),
        "GG": ("genesis_plus_gx",),
        "PS": ("mednafen_psx", "beetle_psx"),
        "PCE": ("mednafen_pce_fast", "beetle_pce_fast"),
        "PCECD": ("mednafen_pce_fast", "beetle_pce_fast"),
        "VB": ("mednafen_vb", "beetle_vb"),
        "WS": ("mednafen_wswan", "beetle_wswan"),
        "WSC": ("mednafen_wswan", "beetle_wswan"),
        "NDS": ("desmume",),
        "N64": ("mupen64plus_next", "mupen64plus"),
    }

    def __init__(self, device_name, main_ui_mode):
        self.device_name = device_name
        source = Path(__file__).resolve().parents[1] / "trimui" / "brick-system.json"
        self._load_system_config(self.SYSTEM_CONFIG_PATH, source)
        self.audio_player = AudioPlayerNone()
        self.miyoo_games_file_parser = MiyooGamesFileParser()
        self.simulator_controller = SimulatorControllerInterface()
        TrimUIDevice.__init__(self)

    def startup_init(self, include_wifi=True):
        pass

    def perform_startup_tasks(self):
        pass

    def get_controller_interface(self):  # type: ignore[override]
        return self.simulator_controller

    def get_device_name(self):
        return self.device_name

    def get_audio_system(self):  # type: ignore[override]
        return self.audio_player

    def get_charge_status(self):
        return ChargeStatus.DISCONNECTED

    def get_battery_percent(self):
        return 82

    def supports_qoi(self):  # type: ignore[override]
        return False

    def supports_image_resizing(self):  # type: ignore[override]
        return False

    def supports_wifi(self):  # type: ignore[override]
        return True

    def is_wifi_enabled(self):
        return True

    def get_ip_addr_text(self):
        return "192.168.0.2"

    def get_wifi_connection_quality_info(self):
        return WiFiConnectionQualityInfo(
            noise_level=-90,
            signal_level=-42,
            link_quality=70,
        )

    def get_new_wifi_scanner(self):
        return SimulatorWiFiScanner()

    def wifi_connect(self, ssid: str, password):
        self._log(f"Simulator Wi-Fi remains connected to {ssid}")

    def enable_wifi(self):
        self._log("Simulator Wi-Fi remains connected")

    def disable_wifi(self):
        self._log("Simulator Wi-Fi remains connected")

    def stop_wifi_services(self):
        pass

    def start_wpa_supplicant(self):
        pass

    def is_bluetooth_enabled(self):
        return False

    def enable_bluetooth(self):
        self._log("Bluetooth is unavailable in the simulator")

    def disable_bluetooth(self):
        self._log("Bluetooth is unavailable in the simulator")

    def get_bluetooth_scanner(self):  # type: ignore[override]
        return None

    def sleep(self):
        self._log("Simulator would suspend")

    def apply_timezone(self, timezone):
        self._log(f"Simulator ignoring timezone hardware update: {timezone}")
        return False

    def sync_hw_clock(self):
        pass

    def set_cpu_low_power(self):
        pass

    def set_cpu_normal(self):
        pass

    def power_off_cmd(self):
        return "poweroff"

    def reboot_cmd(self):
        return "reboot"

    def run_cmd(self, args, dir=None, is_power_cmd=False):
        self._show_message("Simulator would run: " + " ".join(map(str, args)))

    def run_app(self, folder, launch):
        app_name = Path(folder).name
        expected_folder = Path("/mnt/SDCARD/App") / app_name
        if app_name not in {"FileManagement", "GameNursery"}:
            self._log(f"Simulator would launch: {launch}")
            return
        if Path(folder) != expected_folder:
            self._log(f"Simulator refused unexpected app folder: {folder}")
            return

        launch_path = Path(launch)
        if not launch_path.is_absolute():
            launch_path = expected_folder / launch_path

        try:
            resolved_folder = expected_folder.resolve(strict=True)
            resolved_launch = launch_path.resolve(strict=True)
            resolved_launch.relative_to(resolved_folder)
        except (OSError, RuntimeError, ValueError) as error:
            self._log(f"Simulator refused app launch {launch_path}: {error}")
            return

        environment = os.environ.copy()
        environment.update(
            {
                "PLATFORM": "BrickPro",
                "PYUI_SIMULATOR": "1",
                "SDL_AUDIODRIVER": "dummy",
            }
        )

        listener = None
        try:
            if app_name == "GameNursery":
                listener = self._start_message_listener(environment)
            self._log(f"Simulator launching app: {launch_path}")
            result = subprocess.run(
                ["/bin/sh", str(resolved_launch)],
                cwd=resolved_folder,
                env=environment,
                check=False,
            )
            self._log(f"Simulator app exited with code {result.returncode}: {app_name}")
        except (OSError, RuntimeError) as error:
            self._log(f"Simulator could not launch {app_name}: {error}")
        finally:
            if listener is not None:
                listener.terminate()
                try:
                    listener.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    listener.kill()
                    listener.wait()

    def _start_message_listener(self, environment):
        listener_file = Path(
            "/mnt/SDCARD/App/PyUI/realtime_message_network_listener.txt"
        )
        listener_file.unlink(missing_ok=True)
        command = [
            sys.executable,
            "/mnt/SDCARD/App/PyUI/main-ui/mainui.py",
            "-device",
            "TG4040_SIMULATOR",
            "-logDir",
            "/mnt/SDCARD/Saves/spruce",
            "-pyUiConfig",
            "/mnt/SDCARD/Saves/py-ui-config.json",
            "-cfwConfig",
            "/mnt/SDCARD/Saves/spruce/spruce-config.json",
            "-msgDisplayRealtimePort",
            "50980",
        ]
        listener = subprocess.Popen(command, env=environment)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if listener_file.exists():
                return listener
            return_code = listener.poll()
            if return_code is not None:
                listener.wait()
                raise RuntimeError(f"message listener exited with code {return_code}")
            time.sleep(0.1)

        listener.terminate()
        try:
            listener.wait(timeout=5)
        except subprocess.TimeoutExpired:
            listener.kill()
            listener.wait()
        raise RuntimeError("message listener did not become ready")

    def run_game(self, rom_info):  # type: ignore[override]
        core = self._find_core(rom_info.game_system.system_name)
        if core is None:
            self._show_message(
                f"No installed simulator core for {rom_info.game_system.system_name}"
            )
            return None
        command = [
            "/usr/bin/retroarch",
            "--fullscreen",
            "-L",
            core,
            rom_info.rom_file_path,
        ]
        self._log("Simulator launching: " + " ".join(command))
        subprocess.run(
            [
                "xdotool",
                "search",
                "--all",
                "--pid",
                str(os.getpid()),
                "--class",
                "^python",
                "windowminimize",
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        game_process = subprocess.Popen(command)
        try:
            subprocess.run(
                [
                    "xdotool",
                    "search",
                    "--all",
                    "--sync",
                    "--pid",
                    str(game_process.pid),
                    "--class",
                    "^retroarch$",
                    "windowactivate",
                    "--sync",
                ],
                check=True,
                timeout=5,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            self._log("Simulator could not focus the RetroArch window")
        return game_process

    def set_theme(self, theme_path):
        self._log(f"Simulator theme selected: {theme_path}")

    def _set_lumination_to_config(self):
        pass

    def _set_contrast_to_config(self):
        pass

    def _set_saturation_to_config(self):
        pass

    def _set_brightness_to_config(self):
        pass

    def _set_hue_to_config(self):
        pass

    def volume_up(self):
        self.system_config.set_volume(min(100, self.system_config.get_volume() + 1))
        self.system_config.save_config()

    def volume_down(self):
        self.system_config.set_volume(max(0, self.system_config.get_volume() - 1))
        self.system_config.save_config()

    def _find_core(self, system_name):
        for core_name in self.CORE_NAMES.get(system_name, ()):
            matches = glob(f"/usr/lib/*/libretro/{core_name}_libretro.so")
            if matches:
                return matches[0]
        return None

    def _show_message(self, message):
        self._log(message)
        Display.display_message(message, duration_ms=2_000)

    def _log(self, message):
        logger = PyUiLogger.get_logger()
        if logger:
            logger.info(message)
