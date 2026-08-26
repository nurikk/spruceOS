from devices.abstract_device import AbstractDevice


class Device:
    _impl: AbstractDevice | None = None

    @staticmethod
    def init(impl: AbstractDevice) -> None:
        Device._impl = impl

    @staticmethod
    def get_device() -> AbstractDevice:
        if Device._impl is None:
            raise RuntimeError("Device.init() has not been called")
        return Device._impl

    @staticmethod
    def supports_device(devices: list[str] | None) -> bool:
        """Whether the running device matches a config "devices" list.

        An absent or empty list means "every device", which is how most
        entries are written. Otherwise the list is matched against every
        name the device answers to, not just its model name: a device may
        also report a family token shared by its whole hardware line, so
        one config entry can cover the line instead of naming each model.
        See get_device_names() on DeviceCommon.
        """
        if not devices:
            return True
        device = Device.get_device()
        if device.get_device_name().endswith("_SIMULATOR"):
            return True
        return any(name in devices for name in device.get_device_names())
