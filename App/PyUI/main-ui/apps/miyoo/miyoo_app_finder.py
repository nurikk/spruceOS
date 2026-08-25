
import os

from apps.miyoo.miyoo_app_config import MiyooAppConfig
from utils.cached_exists import CachedExists


class MiyooAppFinder:

    def __init__(self, app_dir= "/mnt/SDCARD/App/"):
        self.app_dir = app_dir
        if(not CachedExists.exists(self.app_dir)):
            self.app_dir = "/mnt/SDCARD/Apps/"

    def get_apps(self):
        app_configs = []
        if os.path.isdir(self.app_dir):
            with os.scandir(self.app_dir) as entries:
                for entry in entries:
                    folder_path = entry.path
                    config_path = os.path.join(folder_path, "config.json")

                    if entry.is_dir() and os.path.isfile(config_path):
                        try:
                            config = MiyooAppConfig(config_path)
                        except (OSError, ValueError, AttributeError):
                            config = None
                        if config is not None:
                            app_configs.append(config)
        return app_configs