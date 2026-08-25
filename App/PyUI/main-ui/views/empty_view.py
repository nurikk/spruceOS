from collections.abc import Sequence

from controller.controller import Controller
from controller.controller_inputs import ControllerInput
from devices.device import Device
from display.display import Display
from display.font_purpose import FontPurpose
from menus.language.language import Language
from themes.theme import Theme
from views.selection import Selection
from views.view import View, ViewOption


class EmptyView(View):
    def __init__(self):
        super().__init__()

    def set_options(self, options: Sequence[ViewOption]) -> None:
        pass

    def _render(self):
        screen_width = Device.get_device().screen_width()
        screen_height = Device.get_device().screen_height()
        if screen_width is None or screen_height is None:
            raise RuntimeError("Display dimensions are unavailable")
        Display.clear(Language.no_entries_found())
        Display.render_text_centered(Language.no_entries_found(), screen_width // 2, screen_height // 2, Theme.text_color(FontPurpose.LIST), purpose=FontPurpose.LIST)
        Display.present()

    def get_selection(self, select_controller_inputs=(ControllerInput.A,)):
        self._render()
        if(Controller.get_input()):
            return Selection(None,Controller.last_input(), None)
        else:
            return Selection(None,None, None)
