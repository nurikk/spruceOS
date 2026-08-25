
from abc import ABC, abstractmethod

from controller.controller_inputs import ControllerInput


class ControllerInterface(ABC):
    @abstractmethod
    def init_controller(self) -> None:
        pass

    @abstractmethod
    def re_init_controller(self) -> None:
        pass

    @abstractmethod
    def close(self) -> None:
        pass

    @abstractmethod
    def still_held_down(self) -> bool:
        pass

    @abstractmethod
    def force_refresh(self) -> None:
        pass

    @abstractmethod
    def get_input(self, timeout: float) -> ControllerInput | None:
        pass

    @abstractmethod
    def clear_input(self) -> None:
        pass

    @abstractmethod
    def clear_input_queue(self) -> None:
        pass

    @abstractmethod
    def cache_last_event(self) -> None:
        pass

    @abstractmethod
    def restore_cached_event(self) -> None:
        pass

    def print_key_state_changes(self) -> None:
        pass