
import json
import subprocess

from devices.charge.charge_status import ChargeStatus
from utils import throttle


class AxpTestMehthods:
        
    @staticmethod
    @throttle.limit_static_refresh(5)
    def get_charge_status():
        try:
            # Run axp_test and parse JSON
            result = subprocess.run(
                ["/customer/app/axp_test"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2,
                check=False,
            )
            data = json.loads(result.stdout.strip())
            charging = int(data.get("charging", 0))
                
            if charging == 0:
                return ChargeStatus.DISCONNECTED
            else:
                return ChargeStatus.CHARGING
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, ValueError, AttributeError):
            return ChargeStatus.DISCONNECTED

    @staticmethod
    @throttle.limit_static_refresh(15)
    def get_battery_percent():
        try:
            # Run axp_test and capture its JSON output
            result = subprocess.run(
                ["/customer/app/axp_test"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2,
                check=False,
            )
            data = json.loads(result.stdout.strip())
            return data.get("battery", 0)
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, AttributeError):
            return 0