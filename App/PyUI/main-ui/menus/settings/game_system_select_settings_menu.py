
from collections.abc import Callable

from controller.controller_inputs import ControllerInput
from menus.language.language import Language
from menus.settings import settings_menu
from menus.settings.list_of_options_selection_menu import ListOfOptionsSelectionMenu
from utils.py_ui_config import PyUiConfig
from views.grid_or_list_entry import GridOrListEntry

GAME_SYSTEM_SORT_MODE_OPTIONS = ["Alphabetical","SortOrderKey","Custom"]

class GameSystemSelectSettingsMenu(settings_menu.SettingsMenu):
    def __init__(self):
        super().__init__()
    
    def change_game_system_sort_mode(self, input):
        if (ControllerInput.DPAD_LEFT == input):
            PyUiConfig.set_game_system_sort_mode(self.get_next_entry(PyUiConfig.game_system_sort_mode(),GAME_SYSTEM_SORT_MODE_OPTIONS,-1))
        elif (ControllerInput.DPAD_RIGHT == input):
            PyUiConfig.set_game_system_sort_mode(self.get_next_entry(PyUiConfig.game_system_sort_mode(),GAME_SYSTEM_SORT_MODE_OPTIONS,+1))
        elif (ControllerInput.A):
            selected_index = ListOfOptionsSelectionMenu().get_selected_option_index(
                GAME_SYSTEM_SORT_MODE_OPTIONS,
                Language.label("gameSystemSortModeTitle", "Game System Sort Mode"),
                label_func=Language.game_system_sort_mode_label)
            if(selected_index is not None):
                PyUiConfig.set_game_system_sort_mode(GAME_SYSTEM_SORT_MODE_OPTIONS[selected_index])

        self.theme_changed = True
        self.theme_ever_changed = True


    def change_priority(self, field, input):
        getters: dict[str, Callable[[], int | None]] = {
            "Type": PyUiConfig.game_system_sort_type_priority,
            "Brand": PyUiConfig.game_system_sort_brand_priority,
            "Year": PyUiConfig.game_system_sort_year_priority,
            "Name": PyUiConfig.game_system_sort_name_priority,
        }
        setters: dict[str, Callable[[int], None]] = {
            "Type": PyUiConfig.set_game_system_sort_type_priority,
            "Brand": PyUiConfig.set_game_system_sort_brand_priority,
            "Year": PyUiConfig.set_game_system_sort_year_priority,
            "Name": PyUiConfig.set_game_system_sort_name_priority,
        }
        priorities = {key: getter() for key, getter in getters.items()}
        if any(priority is None for priority in priorities.values()):
            raise RuntimeError("Game system sort priorities are not configured")
        priorities = {key: priority for key, priority in priorities.items() if priority is not None}
        ordered_fields = sorted(priorities, key=priorities.__getitem__)
        current_index = ordered_fields.index(field)
        if input == ControllerInput.DPAD_LEFT:
            new_index = (current_index - 1) % len(ordered_fields)
        elif input == ControllerInput.DPAD_RIGHT:
            new_index = (current_index + 1) % len(ordered_fields)
        else:
            return
        ordered_fields[current_index], ordered_fields[new_index] = ordered_fields[new_index], ordered_fields[current_index]
        for priority, key in enumerate(ordered_fields, start=1):
            setters[key](priority)
        self.theme_changed = True
        self.theme_ever_changed = True


    def change_show_all_game_systems(self, input):
        if (ControllerInput.DPAD_LEFT == input or ControllerInput.DPAD_RIGHT == input or ControllerInput.A == input):
            PyUiConfig.set_show_all_game_systems(not PyUiConfig.show_all_game_systems())
            self.theme_changed = True
            self.theme_ever_changed = True

    def build_options_list(self) -> list[GridOrListEntry]:
        option_list = []
        show_all_systems = PyUiConfig.show_all_game_systems()
        sort_mode = PyUiConfig.game_system_sort_mode()
        if show_all_systems is None or sort_mode is None:
            raise RuntimeError("Game system selection settings are not configured")

        option_list.append(
            GridOrListEntry(
                primary_text=Language.show_all_systems(),
                value_text="<    " + Language.on_off_label(show_all_systems) + "    >",
                image_path=None,
                image_path_selected=None,
                description=None,
                icon=None,
                value=self.change_show_all_game_systems
            )
        )

        option_list.append(
            GridOrListEntry(
                primary_text=Language.game_system_sorting(),
                value_text="<    " + Language.game_system_sort_mode_label(sort_mode) + "    >",
                image_path=None,
                image_path_selected=None,
                description=None,
                icon=None,
                value=self.change_game_system_sort_mode
            )
        )

        if(PyUiConfig.game_system_sort_mode() == "Custom"):
            option_list.append(
                GridOrListEntry(
                    primary_text=Language.system_type_priority(),
                    value_text="<    " + str(PyUiConfig.game_system_sort_type_priority())+ "    >",
                    image_path=None,
                    image_path_selected=None,
                    description=None,
                    icon=None,
                    value = lambda input=input, field="Type": self.change_priority(field,input)
                )
            )
            option_list.append(
                GridOrListEntry(
                    primary_text=Language.system_brand_priority(),
                    value_text="<    " + str(PyUiConfig.game_system_sort_brand_priority())+ "    >",
                    image_path=None,
                    image_path_selected=None,
                    description=None,
                    icon=None,
                    value = lambda input=input, field="Brand": self.change_priority(field,input)
                )
            )
            option_list.append(
                GridOrListEntry(
                    primary_text=Language.system_year_priority(),
                    value_text="<    " + str(PyUiConfig.game_system_sort_year_priority())+ "    >",
                    image_path=None,
                    image_path_selected=None,
                    description=None,
                    icon=None,
                    value = lambda input=input, field="Year": self.change_priority(field,input)
                )
            )
            option_list.append(
                GridOrListEntry(
                    primary_text=Language.system_name_priority(),
                    value_text="<    " + str(PyUiConfig.game_system_sort_name_priority())+ "    >",
                    image_path=None,
                    image_path_selected=None,
                    description=None,
                    icon=None,
                    value = lambda input=input, field="Name": self.change_priority(field,input)
                )
            )

        return option_list
