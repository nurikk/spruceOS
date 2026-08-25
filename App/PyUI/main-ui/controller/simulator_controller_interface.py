from collections import deque
from ctypes import byref
import time

import sdl2  # type: ignore[import-not-found]

from controller.controller_inputs import ControllerInput
from controller.controller_interface import ControllerInterface
from utils.logger import PyUiLogger


class SimulatorControllerInterface(ControllerInterface):
    KEYBOARD_INPUTS = {
        sdl2.SDLK_UP: ControllerInput.DPAD_UP,
        sdl2.SDLK_DOWN: ControllerInput.DPAD_DOWN,
        sdl2.SDLK_LEFT: ControllerInput.DPAD_LEFT,
        sdl2.SDLK_RIGHT: ControllerInput.DPAD_RIGHT,
        sdl2.SDLK_z: ControllerInput.A,
        sdl2.SDLK_RETURN: ControllerInput.A,
        sdl2.SDLK_x: ControllerInput.B,
        sdl2.SDLK_ESCAPE: ControllerInput.B,
        sdl2.SDLK_a: ControllerInput.X,
        sdl2.SDLK_s: ControllerInput.Y,
        sdl2.SDLK_q: ControllerInput.L1,
        sdl2.SDLK_w: ControllerInput.R1,
        sdl2.SDLK_e: ControllerInput.L2,
        sdl2.SDLK_r: ControllerInput.R2,
        sdl2.SDLK_BACKSPACE: ControllerInput.START,
        sdl2.SDLK_TAB: ControllerInput.SELECT,
        sdl2.SDLK_SPACE: ControllerInput.MENU,
        sdl2.SDLK_h: ControllerInput.HOME,
    }

    CONTROLLER_INPUTS = {
        sdl2.SDL_CONTROLLER_BUTTON_A: ControllerInput.A,
        sdl2.SDL_CONTROLLER_BUTTON_B: ControllerInput.B,
        sdl2.SDL_CONTROLLER_BUTTON_X: ControllerInput.X,
        sdl2.SDL_CONTROLLER_BUTTON_Y: ControllerInput.Y,
        sdl2.SDL_CONTROLLER_BUTTON_BACK: ControllerInput.SELECT,
        sdl2.SDL_CONTROLLER_BUTTON_START: ControllerInput.START,
        sdl2.SDL_CONTROLLER_BUTTON_GUIDE: ControllerInput.MENU,
        sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP: ControllerInput.DPAD_UP,
        sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN: ControllerInput.DPAD_DOWN,
        sdl2.SDL_CONTROLLER_BUTTON_DPAD_LEFT: ControllerInput.DPAD_LEFT,
        sdl2.SDL_CONTROLLER_BUTTON_DPAD_RIGHT: ControllerInput.DPAD_RIGHT,
        sdl2.SDL_CONTROLLER_BUTTON_LEFTSHOULDER: ControllerInput.L1,
        sdl2.SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: ControllerInput.R1,
        sdl2.SDL_CONTROLLER_BUTTON_LEFTSTICK: ControllerInput.L3,
        sdl2.SDL_CONTROLLER_BUTTON_RIGHTSTICK: ControllerInput.R3,
    }

    TRIGGER_INPUTS = {
        sdl2.SDL_CONTROLLER_AXIS_TRIGGERLEFT: ControllerInput.L2,
        sdl2.SDL_CONTROLLER_AXIS_TRIGGERRIGHT: ControllerInput.R2,
    }

    def __init__(self):
        self.event = sdl2.SDL_Event()
        self.controller = None
        self.held_inputs = set()
        self.held_scancodes = {}
        self.queued_inputs = deque()
        self.cached_input = None
        self.last_input = None
        self.init_controller()

    def init_controller(self):
        sdl2.SDL_GameControllerEventState(sdl2.SDL_ENABLE)
        sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_GAMECONTROLLER)
        for index in range(sdl2.SDL_NumJoysticks()):
            if sdl2.SDL_IsGameController(index):
                self.controller = sdl2.SDL_GameControllerOpen(index)
                if self.controller:
                    return

    def re_init_controller(self):
        self.close()
        self.init_controller()

    def close(self):
        if self.controller:
            sdl2.SDL_GameControllerClose(self.controller)
            self.controller = None

    def still_held_down(self):  # type: ignore[override]
        keyboard_state = sdl2.SDL_GetKeyboardState(None)
        for controller_input, scancode in tuple(self.held_scancodes.items()):
            if keyboard_state[scancode]:
                return True
            self.held_scancodes.pop(controller_input, None)
            self.held_inputs.discard(controller_input)
        if self.controller:
            for button, controller_input in self.CONTROLLER_INPUTS.items():
                if sdl2.SDL_GameControllerGetButton(self.controller, button):
                    return True
            for axis in self.TRIGGER_INPUTS:
                if sdl2.SDL_GameControllerGetAxis(self.controller, axis) > 16000:
                    return True
        return False

    def force_refresh(self):
        sdl2.SDL_PumpEvents()

    def get_input(self, timeout):  # type: ignore[override]
        if self.queued_inputs:
            self.last_input = self.queued_inputs.popleft()
            return self.last_input

        deadline = time.monotonic() + max(timeout, 0) / 1000
        while True:
            remaining = max(0, round((deadline - time.monotonic()) * 1000))
            if not sdl2.SDL_WaitEventTimeout(byref(self.event), remaining):
                return None
            self._handle_event(self.event)
            if self.queued_inputs:
                self.last_input = self.queued_inputs.popleft()
                return self.last_input
            if time.monotonic() >= deadline:
                return None

    def clear_input(self, timeout=None):
        self.last_input = None

    def cache_last_event(self):
        self.cached_input = self.last_input
        self.clear_input()

    def restore_cached_event(self):
        self.last_input = self.cached_input

    def clear_input_queue(self):
        self.queued_inputs.clear()
        self.held_inputs.clear()
        self.held_scancodes.clear()
        sdl2.SDL_FlushEvents(sdl2.SDL_FIRSTEVENT, sdl2.SDL_LASTEVENT)
        self.last_input = None

    def _handle_event(self, event, queue_press=True):
        if event.type == sdl2.SDL_QUIT:
            logger = PyUiLogger.get_logger()
            if logger:
                logger.info("Simulator window closed")
            self.close()
            raise SystemExit

        if event.type in (sdl2.SDL_KEYDOWN, sdl2.SDL_KEYUP):
            controller_input = self.KEYBOARD_INPUTS.get(event.key.keysym.sym)
            if controller_input is None:
                return None
            if event.type == sdl2.SDL_KEYUP:
                self.held_inputs.discard(controller_input)
                self.held_scancodes.pop(controller_input, None)
                return None
            if event.key.repeat or controller_input in self.held_inputs:
                return None
            self.held_inputs.add(controller_input)
            self.held_scancodes[controller_input] = event.key.keysym.scancode
            if queue_press:
                self.queued_inputs.append(controller_input)
            return None

        if event.type in (sdl2.SDL_CONTROLLERBUTTONDOWN, sdl2.SDL_CONTROLLERBUTTONUP):
            controller_input = self.CONTROLLER_INPUTS.get(event.cbutton.button)
            if controller_input is None:
                return None
            if event.type == sdl2.SDL_CONTROLLERBUTTONUP:
                self.held_inputs.discard(controller_input)
                return None
            if controller_input in self.held_inputs:
                return None
            self.held_inputs.add(controller_input)
            if queue_press:
                self.queued_inputs.append(controller_input)
            return None

        if event.type == sdl2.SDL_CONTROLLERAXISMOTION:
            controller_input = self.TRIGGER_INPUTS.get(event.caxis.axis)
            if controller_input is None:
                return None
            if event.caxis.value > 16000:
                was_held = controller_input in self.held_inputs
                self.held_inputs.add(controller_input)
                if queue_press and not was_held:
                    self.queued_inputs.append(controller_input)
                return None
            self.held_inputs.discard(controller_input)
        return None
