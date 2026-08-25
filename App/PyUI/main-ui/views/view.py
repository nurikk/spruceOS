

from abc import ABC
from collections.abc import Sequence
from itertools import pairwise, starmap
from operator import le
from typing import Protocol

from controller.controller_inputs import ControllerInput
from views.selection import Selection


class ViewOption(Protocol):
    def get_primary_text(self) -> str: ...

    def get_primary_text_long(self) -> str: ...

    def get_description(self) -> str | None: ...

    def get_image_path(self) -> str | None: ...

    def get_image_path_selected(self) -> str | None: ...

    def get_image_path_ideal(self, target_width: int | None, target_height: int | None) -> str | None: ...

    def get_image_path_selected_ideal(self, target_width: int | None, target_height: int | None) -> str | None: ...

    def get_icon(self) -> str | None: ...

    def get_value_text(self) -> str | None: ...

    def contains_potential_icon(self) -> bool: ...


class SelectableView(Protocol):
    def get_selection(self, select_controller_inputs: Sequence[ControllerInput] = ()) -> "Selection": ...

    def set_options(self, options: Sequence[ViewOption]) -> None: ...

    def view_finished(self) -> None: ...


class View(ABC):
    def __init__(self) -> None:
        self.options: list[ViewOption] = []
        self.selected = 0
        self.top_bar_text = ""

    def is_alphabetized(self, options: Sequence[ViewOption]) -> bool:
        texts = [option.get_primary_text() for option in options]
        return all(starmap(le, pairwise(texts)))

    def view_finished(self) -> None:
        pass

    def first_letter_of(self, option: ViewOption) -> str:
        text = option.get_primary_text()
        return text[0].lower() if text else ""

    def calculate_amount_to_move_by(self, amount: int, skip_by_letter: bool) -> int:
        if not self.options or not (0 <= self.selected < len(self.options)):
            return amount

        if amount not in (1, -1) and skip_by_letter:
            current_letter = self.first_letter_of(self.options[self.selected])
            new_selected = self.selected

            if amount > 1:
                for index in range(self.selected + 1, len(self.options)):
                    if self.first_letter_of(self.options[index]) != current_letter:
                        new_selected = index
                        break
                else:
                    new_selected = 0
            elif amount < -1:
                for index in range(self.selected - 1, -1, -1):
                    if self.first_letter_of(self.options[index]) != current_letter:
                        new_selected = index
                        break
                else:
                    new_selected = len(self.options) - 1

            amount = new_selected - self.selected

        return amount