from glob import glob
from pathlib import Path
import subprocess

from audio.audio_player_none import AudioPlayerNone
from controller.controller_inputs import ControllerInput
from controller.simulator_controller_interface import SimulatorControllerInterface
from devices.charge.charge_status import ChargeStatus
from devices.miyoo.miyoo_games_file_parser import MiyooGamesFileParser
from devices.trimui.trim_ui_brick_pro import TrimUIBrickPro
from devices.trimui.trim_ui_device import TrimUIDevice
from display.display import Display
from utils.logger import PyUiLogger


class TG4040Simulator(TrimUIBrickPro):
    SYSTEM_CONFIG_PATH = "/mnt/SDCARD/Saves/tg4040-simulator-system.json"
    CORE_NAMES = {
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

    def supports_wifi(self):  # type: ignore[override]
        return False

    def is_wifi_enabled(self):
        return False

    def enable_wifi(self):
        self._log("Wi-Fi is unavailable in the simulator")

    def disable_wifi(self):
        self._log("Wi-Fi is unavailable in the simulator")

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
        self._show_message(f"Simulator would launch: {folder}/{launch}")

    def run_game(self, rom_info):  # type: ignore[override]
        core = self._find_core(rom_info.game_system.system_name)
        if core is None:
            self._show_message(f"No installed simulator core for {rom_info.game_system.system_name}")
            return None
        command = ["/usr/bin/retroarch", "--fullscreen", "-L", core, rom_info.rom_file_path]
        self._log("Simulator launching: " + " ".join(command))
        return subprocess.Popen(command)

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
