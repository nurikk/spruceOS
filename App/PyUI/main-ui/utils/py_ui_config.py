import json
import os
import tempfile
from typing import ClassVar

from utils.logger import PyUiLogger


class PyUiConfig:
    _data: ClassVar[dict] = {}
    _config_path = None

    @classmethod
    def init(cls, config_path, initial_data=None):
        cls._config_path = config_path
        cls._data = initial_data or {}
        cls.load()

    @classmethod
    def save(cls):
        if not cls._write_to_file(cls._config_path):
            cls.load()

    @classmethod
    def load(cls):
        cls._read_from_file(cls._config_path)

    @classmethod
    def _write_to_file(cls, filepath):
        # Atomic write: dump to a same-directory temp file, fsync, then swap in.
        # open(..., 'w') truncates immediately, so a kill mid-dump would leave a
        # zero-byte settings file. Mirrors roms_list_manager.save_to_file.
        tempname = None
        try:
            dirpath = os.path.dirname(filepath) or "."
            mode = os.stat(filepath).st_mode & 0o7777 if os.path.exists(filepath) else None
            os.makedirs(dirpath, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                'w',
                dir=dirpath,
                prefix=os.path.basename(filepath) + ".",
                suffix=".tmp",
                delete=False
            ) as tmp:
                tempname = tmp.name
                if mode is not None:
                    os.chmod(tempname, mode)
                json.dump(cls._data, tmp, indent=4)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tempname, filepath)
            tempname = None
            try:
                dir_fd = os.open(dirpath, os.O_DIRECTORY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                pass
            PyUiLogger.get_logger().info(f"Settings saved to {filepath}")
            return True
        except (OSError, TypeError) as e:
            PyUiLogger.get_logger().error(f"Failed to write settings to {filepath}: {e}")
            return False
        finally:
            if tempname is not None:
                try:
                    os.remove(tempname)
                except OSError:
                    pass

    @classmethod
    def _read_from_file(cls, filepath):
        try:
            with open(filepath, 'r') as f:
                cls._data = json.load(f)
                #PyUiLogger.get_logger().info(f"Settings loaded from {filepath}")
        except FileNotFoundError:
            PyUiLogger.get_logger().error(f"Settings file not found: {filepath}, using defaults.")
            cls._data = {}
        except json.JSONDecodeError:
            PyUiLogger.get_logger().error(f"Invalid JSON in settings file: {filepath}, using defaults.")
            cls._data = {}

    @classmethod
    def __contains__(cls, key):
        return key in cls._data

    @classmethod
    def get(cls, key, default=None):
        return cls._data.get(key, default)

    @classmethod
    def set(cls, key, value):
        cls._data[key] = value

    @classmethod
    def _set_and_save(cls, key, value):
        if key in cls._data and cls._data[key] == value:
            return
        cls._data[key] = value
        cls.save()

    @classmethod
    def __getitem__(cls, key):
        return cls._data.get(key)

    @classmethod
    def __setitem__(cls, key, value):
        cls._data[key] = value

    @classmethod
    def to_dict(cls):
        return cls._data.copy()

    @classmethod
    def clear(cls):
        cls._data.clear()

    @classmethod
    def get_turbo_delay_ms(cls):
        return cls._data.get("turboDelayMs", 120) / 1000

    @classmethod
    def set_turbo_delay_ms(cls, delay):
        cls._data["turboDelayMs"] = delay

    @classmethod
    def enable_button_watchers(cls):
        return cls._data.get("enableButtonWatchers", True)

    @classmethod
    def enable_wifi_monitor(cls):
        return cls._data.get("enableWifiMonitor", True)

    @classmethod
    def get_main_menu_title(cls):
        return cls._data.get("mainMenuTitle", "PyUI")

    @classmethod
    def get_cfw_name(cls):
        return cls._data.get("mainMenuTitle", "CFW")

    @classmethod
    def use_24_hour_clock(cls):
        return cls.get("use24HourClock",False)

    @classmethod
    def set_use_24_hour_clock(cls, value):
        cls._set_and_save("use24HourClock", value)

    @classmethod
    def show_all_game_systems(cls):
        return cls.get("showAllGameSystems",False)

    @classmethod
    def set_show_all_game_systems(cls, value):
        cls._set_and_save("showAllGameSystems", value)

    @classmethod
    def sync_time_via_network(cls):
        # On by default: these handhelds have no battery-backed RTC, so without
        # this a cold boot sits years in the past and every HTTPS request fails
        # with "certificate is not yet valid". Off is a real choice though -
        # some games read the clock, so a user may want it held where they set it.
        return cls.get("syncTimeViaNetwork",True)

    @classmethod
    def set_sync_time_via_network(cls, value):
        cls._set_and_save("syncTimeViaNetwork", value)

    @classmethod
    def show_am_pm(cls):
        return cls.get("showAmPm",True)

    @classmethod
    def set_show_am_pm(cls, value):
        cls._set_and_save("showAmPm", value)

    @classmethod
    def game_system_sort_mode(cls):
        return cls.get("gameSystemSortMode","Alphabetical")

    @classmethod
    def set_game_system_sort_mode(cls, value):
        cls._set_and_save("gameSystemSortMode", value)

    @classmethod
    def game_system_sort_type_priority(cls):
        return cls.get("gameSystemSortTypePrio",1)

    @classmethod
    def set_game_system_sort_type_priority(cls, value):
        cls._set_and_save("gameSystemSortTypePrio", value)

    @classmethod
    def game_system_sort_brand_priority(cls):
        return cls.get("gameSystemSortBrandPrio",2)

    @classmethod
    def set_game_system_sort_brand_priority(cls, value):
        cls._set_and_save("gameSystemSortBrandPrio", value)

    @classmethod
    def game_system_sort_year_priority(cls):
        return cls.get("gameSystemSortYearPrio",3)
    
    @classmethod
    def set_game_system_sort_year_priority(cls, value):
        cls._set_and_save("gameSystemSortYearPrio", value)

    @classmethod
    def game_system_sort_name_priority(cls):
        return cls.get("gameSystemSortNamePrio",4)
    
    @classmethod
    def set_game_system_sort_name_priority(cls, value):
        cls._set_and_save("gameSystemSortNamePrio", value)

    @classmethod
    def get_language(cls):
        return cls.get("language","English")

    @classmethod
    def set_language(cls, language):
        cls._set_and_save("language", language)

    @classmethod
    def include_stock_os_launch_option(cls):
        return cls.get("includeStockOsLaunchOption",True)

    @classmethod
    def allow_pyui_game_switcher(cls):
        return cls.get("allowPyUiGameSwitcher",True)

    @classmethod
    def get_gameswitcher_path(cls):
        return cls.get("gameSwitcherPath",None)

    @classmethod
    def cfw_tasks_json(cls):
        return cls.get("cfwTasks",None)

    @classmethod
    def get_wpa_supplicant_conf_file_location(cls, default_path):
        return cls.get("wpaSupplicantConfigFileLocation",default_path)

    @classmethod
    def get_activity_log_path(cls):
        return cls.get("activityLogPath",None)
    
    @classmethod
    def get_about_entries(cls):
        return cls.get("aboutEntries",[])
    
    @classmethod
    def get_poweroff_cmd(cls):
        return cls.get("poweroffCmd",None)
    
    @classmethod
    def get_reboot_cmd(cls):
        return cls.get("rebootCmd",None)

    @classmethod
    def mimic_miyoo_mainui_mode(cls):
        return cls.get("mimicMiyooMainUiMode",False)
