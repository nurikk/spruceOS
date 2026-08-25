
import threading
from typing import ClassVar

from menus.games.utils.rom_info import RomInfo
from menus.games.utils.roms_list_manager import RomsListManager


class FavoritesManager:
    _favorites_manager: ClassVar[RomsListManager | None] = None
    _init_event: ClassVar[threading.Event] = threading.Event()

    @classmethod
    def initialize(cls, favorites_path: str) -> None:
        cls._favorites_manager = RomsListManager(favorites_path)
        cls._init_event.set()

    @classmethod
    def _get_manager(cls) -> RomsListManager:
        cls._init_event.wait()
        if cls._favorites_manager is None:
            raise RuntimeError("FavoritesManager initialized without a favorites manager")
        return cls._favorites_manager

    @classmethod
    def add_favorite(cls, rom_info: RomInfo) -> None:
        cls._get_manager().add_game(rom_info)

    @classmethod
    def remove_favorite(cls, rom_info: RomInfo) -> None:
        cls._get_manager().remove_game(rom_info)

    @classmethod
    def is_favorite(cls, rom_info: RomInfo) -> bool:
        return cls._get_manager().is_on_list(rom_info)

    @classmethod
    def get_favorites(cls) -> list[RomInfo]:
        return cls._get_manager().get_games()

    @classmethod
    def sort_favorites_alphabetically(cls) -> None:
        cls._get_manager().sort_alphabetically()
