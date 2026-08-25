
import threading
from typing import ClassVar

from menus.games.utils.rom_info import RomInfo
from menus.games.utils.roms_list_manager import RomsListManager


class RecentsManager:
    _recents_manager: ClassVar[RomsListManager | None] = None
    _init_event: ClassVar[threading.Event] = threading.Event()

    @classmethod
    def initialize(cls, recents_path: str) -> None:
        cls._recents_manager = RomsListManager(recents_path)
        cls._init_event.set()

    @classmethod
    def _get_manager(cls) -> RomsListManager:
        cls._init_event.wait()
        if cls._recents_manager is None:
            raise RuntimeError("RecentsManager initialized without a recents manager")
        return cls._recents_manager

    @classmethod
    def add_game(cls, rom_info: RomInfo) -> None:
        manager = cls._get_manager()
        manager.add_game(rom_info)
        for game in manager.get_games()[20:]:
            manager.remove_game(game)

    @classmethod
    def get_recents(cls) -> list[RomInfo]:
        return cls._get_manager().get_games()

    @classmethod
    def remove_game(cls, rom_info: RomInfo) -> None:
        cls._get_manager().remove_game(rom_info)

    @classmethod
    def is_recent(cls, rom_info: RomInfo) -> bool:
        return cls._get_manager().is_on_list(rom_info)
