
import os

from apps.muos.muos_app_config import MuosAppConfig
from utils.logger import PyUiLogger


class MuosAppFinder:

    def __init__(self):
        self.app_dir = "/mnt/mmc/MUOS/application/"

    def get_apps(self):
        app_configs = []
        if os.path.isdir(self.app_dir):
            PyUiLogger.get_logger().info(f"Scanning dir for apps: {self.app_dir}")
            with os.scandir(self.app_dir) as entries:
                for entry in entries:
                    folder_path = entry.path
                    PyUiLogger.get_logger().info(f"Checking dir: {folder_path}")
                    launch_path = os.path.join(folder_path, "mux_launch.sh")

                    if entry.is_dir() and os.path.isfile(launch_path):
                        try:
                            config = MuosAppConfig(folder_path)
                            app_configs.append(config)
                        except (OSError, ValueError, KeyError, TypeError) as e:
                            PyUiLogger.get_logger().error(f"Error processing app dir [{self.app_dir}] : {e}")
        else:            
            PyUiLogger.get_logger().info(f"App directory not found: {self.app_dir}")
        return app_configs