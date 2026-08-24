import os
import threading

from utils.logger import PyUiLogger

class FileWatcher():

    def watch_file(self, path, callback, interval, repeat_trigger_for_mtime_granularity_issues, stop_event=None):
        stop_event = stop_event or threading.Event()
        last_mtime = None
        seen_file = False
        missing_logged = False
        while not stop_event.is_set():
            try:
                mtime = os.stat(path).st_mtime_ns
                if last_mtime is None:
                    if seen_file:
                        PyUiLogger.get_logger().info(f"{path} detection changed.")
                        callback()
                    last_mtime = mtime
                    seen_file = True
                    missing_logged = False
                elif mtime != last_mtime:
                    PyUiLogger.get_logger().info(f"{path} detection changed.")
                    last_mtime = mtime
                    callback()
            except FileNotFoundError:
                if not missing_logged:
                    PyUiLogger.get_logger().warning(f"{path} not found for file watcher.")
                    missing_logged = True
                last_mtime = None
            stop_event.wait(interval)

    def start_file_watcher(self, path, callback, interval=1.0, repeat_trigger_for_mtime_granularity_issues=False):
        stop_event = threading.Event()
        thread = threading.Thread(
            target=self.watch_file,
            args=(path, callback, interval, repeat_trigger_for_mtime_granularity_issues, stop_event),
            daemon=True
        )
        thread.start()
        return thread, stop_event