
import threading
from typing import ClassVar

from apps.app_config import AppConfig
from menus.app.apps_list_manager import AppListManager


class AppsManager:
    _apps_manager: ClassVar[AppListManager | None] = None
    _init_event: ClassVar[threading.Event] = threading.Event()

    @classmethod
    def initialize(cls, apps_config_path: str) -> None:
        cls._apps_manager = AppListManager(apps_config_path)
        cls._init_event.set()

    @classmethod
    def _get_manager(cls) -> AppListManager:
        cls._init_event.wait()
        if cls._apps_manager is None:
            raise RuntimeError("AppsManager initialized without an app list manager")
        return cls._apps_manager

    @classmethod
    def hide_app(cls, app_config: AppConfig) -> None:
        manager = cls._get_manager()
        manager.get_app(app_config).hidden = True
        manager.save_to_file()

    @classmethod
    def show_app(cls, app_config: AppConfig) -> None:
        manager = cls._get_manager()
        manager.get_app(app_config).hidden = False
        manager.save_to_file()

    @classmethod
    def is_hidden(cls, app_config: AppConfig) -> bool:
        app_entry = cls._get_manager().get_app(app_config)
        return app_entry is not None and app_entry.hidden
