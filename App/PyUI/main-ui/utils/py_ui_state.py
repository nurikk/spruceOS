import json
import os
import tempfile
from typing import ClassVar

from utils.logger import PyUiLogger


class PyUiState:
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
    def clear(cls):
        cls._data = {}
        if not cls._write_to_file(cls._config_path):
            cls.load()

    @classmethod
    def _write_to_file(cls, filepath):
        # Atomic write: dump to a same-directory temp file, fsync, then swap in
        # (mirrors roms_list_manager.save_to_file), so a kill mid-dump cannot
        # leave a zero-byte state file.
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
            return True
        except (OSError, TypeError) as e:
            PyUiLogger.get_logger().error(f"Failed to write state to {filepath}: {e}")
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
        except FileNotFoundError:
            PyUiLogger.get_logger().error(f"State file not found: {filepath}, using defaults.")
            cls._data = {}
        except json.JSONDecodeError as e:
            PyUiLogger.get_logger().error(
                f"Invalid JSON in state file: {filepath}, using defaults. Error: {e}"
            )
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
    def get_last_system_selection(cls):
        return cls.get("lastSystemSelection",None)

    @classmethod
    def set_last_system_selection(cls, value):
        cls._set_and_save("lastSystemSelection", value)

    @classmethod
    def get_last_app_selection(cls):
        return cls._data.get("lastAppSelection", None)

    @classmethod
    def set_last_app_selection(cls, app_label):
        cls._set_and_save("lastAppSelection", app_label)

    @classmethod
    def get_last_game_selection(cls, page_name):
        return cls._data.get(page_name, {}).get("lastGameSelection", None), cls._data.get(page_name, {}).get("subfolder", None)
        
    @classmethod
    def set_last_game_selection(cls, page_name, value, subfolder):
        page_state = cls._data.get(page_name)
        if (page_state is not None and
                "lastGameSelection" in page_state and page_state["lastGameSelection"] == value and
                "subfolder" in page_state and page_state["subfolder"] == subfolder):
            return
        if page_state is None:
            page_state = cls._data[page_name] = {}
        page_state["lastGameSelection"] = value
        page_state["subfolder"] = subfolder
        cls.save()

    @classmethod
    def get_in_game_selection_screen(cls):
        return cls.get("inGameSelectionScreen",False)

    @classmethod
    def set_in_game_selection_screen(cls, value):
        cls._set_and_save("inGameSelectionScreen", value)

    @classmethod
    def get_last_main_menu_selection(cls):
        return cls.get("lastMainMenuSelection",None)

    @classmethod
    def set_last_main_menu_selection(cls, value):
        cls._set_and_save("lastMainMenuSelection", value)

