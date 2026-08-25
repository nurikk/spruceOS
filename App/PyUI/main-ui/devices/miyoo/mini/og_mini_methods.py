
import subprocess

from devices.charge.charge_status import ChargeStatus
from utils import throttle


class OgMiniMethods:
    
    @staticmethod
    @throttle.limit_static_refresh(5)
    def get_charge_status():
        try:
            # Read GPIO 59 value
            with open("/sys/devices/gpiochip0/gpio/gpio59/value", "r") as f:
                value = f.read().strip()

            charging = int(value)
                    
            if charging == 0:
                return ChargeStatus.DISCONNECTED
            else:
                return ChargeStatus.CHARGING
        except (OSError, ValueError):
            return ChargeStatus.DISCONNECTED


    @staticmethod
    @throttle.limit_static_refresh(15)
    def get_battery_percent():
        try:
            result = subprocess.run(
                ["read_battery"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2,
                check=False,
            )
            value = int(result.stdout.strip())
            return value
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return 0