
import threading
from typing import ClassVar

from menus.games.utils.rom_info import RomInfo
from menus.games.utils.roms_list_manager import RomsListManager
from utils.py_ui_config import PyUiConfig


class CustomGameSwitcherListManager:
    _recents_manager: ClassVar[RomsListManager | None] = None
    _exists: ClassVar[bool] = False
    _init_event: ClassVar[threading.Event] = threading.Event()

    @classmethod
    def initialize(cls) -> None:
        gameswitcher_path = PyUiConfig.get_gameswitcher_path()
        if gameswitcher_path is not None:
            cls._recents_manager = RomsListManager(gameswitcher_path)
            cls._exists = True
        cls._init_event.set()

    @classmethod
    def _get_manager(cls) -> RomsListManager:
        cls._init_event.wait()
        if not cls._exists:
            raise RuntimeError("Custom game switcher list is unavailable")
        if cls._recents_manager is None:
            raise RuntimeError("Custom game switcher list initialized without a manager")
        return cls._recents_manager

    @classmethod
    def add_game(cls, rom_info: RomInfo) -> None:
        cls._init_event.wait()
        if not cls._exists:
            return
        manager = cls._get_manager()
        manager.add_game(rom_info)
        for game in manager.get_games()[20:]:
            manager.remove_game(game)

    @classmethod
    def get_recents(cls) -> list[RomInfo]:
        cls._init_event.wait()
        return cls._get_manager().get_games() if cls._exists else []

    @classmethod
    def contains_game(cls, rom_info: RomInfo) -> bool:
        cls._init_event.wait()
        return cls._get_manager().is_on_list(rom_info) if cls._exists else False

    @classmethod
    def remove_game(cls, rom_info: RomInfo) -> None:
        cls._init_event.wait()
        if cls._exists:
            cls._get_manager().remove_game(rom_info)