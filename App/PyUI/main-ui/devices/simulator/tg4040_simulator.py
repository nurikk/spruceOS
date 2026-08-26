from pathlib import Path

from audio.audio_player_none import AudioPlayerNone
from controller.simulator_controller_interface import SimulatorControllerInterface
from devices.charge.charge_status import ChargeStatus
from devices.miyoo.miyoo_games_file_parser import MiyooGamesFileParser
from devices.simulator.app_launch import AppLaunchError, resolve_configured_app_launch
from devices.trimui.trim_ui_brick_pro import TrimUIBrickPro
from devices.trimui.trim_ui_device import TrimUIDevice
from devices.wifi.wifi_connection_quality_info import WiFiConnectionQualityInfo
from devices.wifi.wifi_scanner import WiFiNetwork, WiFiScanner
from display.display import Display
from utils.launch_request import LaunchRequestError, stage_app, stage_game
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
        try:
            resolved_folder, resolved_launch, _ = resolve_configured_app_launch(
                folder, launch
            )
            stage_app(str(resolved_folder), str(resolved_launch))
        except (AppLaunchError, LaunchRequestError) as error:
            self._log(f"Simulator refused app launch: {error}")
            return
        self.exit_pyui()

    def run_game(self, rom_info):  # type: ignore[override]
        try:
            stage_game(
                "/mnt/SDCARD/App/PyUI/simulator-game-launch.sh",
                rom_info.rom_file_path,
                rom_info.game_system.system_name,
                launcher_args=(rom_info.game_system.system_name,),
            )
        except LaunchRequestError as error:
            self._show_message(f"Simulator refused game launch: {error}")
            return
        self.exit_pyui()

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

    def _show_message(self, message):
        self._log(message)
        Display.display_message(message, duration_ms=2_000)

    def _log(self, message):
        logger = PyUiLogger.get_logger()
        if logger:
            logger.info(message)
