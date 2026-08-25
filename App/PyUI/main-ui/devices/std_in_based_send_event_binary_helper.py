

import subprocess

from utils.logger import PyUiLogger


class StdInBasedSendEventBinaryHelper:
    @staticmethod
    def send_key_down_and_up(path, code):
        try:
            payload = f"1 {code} 1\n1 {code} 0\n0 0 0\n"
            subprocess.run(
                ["sendevent", path],
                input=payload,
                text=True,
                check=False,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            PyUiLogger.get_logger().exception(
                f"Failed to call sendevent : {e}"
            )

