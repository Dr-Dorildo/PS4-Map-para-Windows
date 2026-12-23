"""Saida virtual via vgamepad (ViGEmBus): DS4 (botoes PlayStation) ou Xbox 360 (XInput)."""

import time
from typing import Optional, Set
from .state import ControllerState

try:
    import hid  # type: ignore
except ImportError:
    hid = None

# Caminhos HID criados pelos proprios controles virtuais do ViGEmBus (evita loop infinito!)
IGNORED_VIRTUAL_PATHS: Set[bytes] = set()
IGNORED_VIRTUAL_STRINGS: Set[str] = set()


def _norm_path(p) -> str:
    return p.decode("utf-8", errors="ignore").lower() if isinstance(p, (bytes, bytearray)) else str(p).lower()


def _snapshot_sony_paths() -> Set[str]:
    if hid is None:
        return set()
    snap = set()
    try:
        for info in hid.enumerate():
            if info.get("vendor_id") == 0x054C:
                snap.add(_norm_path(info.get("path", "")))
    except Exception:
        pass
    return snap


def is_ignored_virtual_path(p) -> bool:
    return _norm_path(p) in IGNORED_VIRTUAL_STRINGS


try:
    import vgamepad as vg  # type: ignore
except ImportError:
    vg = None


class VirtualControllerOutput:
    """Gerencia um controle virtual unico, alternando entre 'ds4' e 'xbox360'."""

    def __init__(self, initial_mode: str = "ds4") -> None:
        self.mode: Optional[str] = None
        self._pad = None
        self.available = vg is not None
        self.last_error: Optional[str] = None
        if self.available:
            self.set_mode(initial_mode)

    def set_mode(self, mode: str) -> bool:
        mode = mode.lower()
        if mode not in ("ds4", "xbox360"):
            raise ValueError(f"Modo invalido: {mode}")
        if self.mode == mode and self._pad is not None:
            return True
        if not self.available:
            self.mode = mode
            self.last_error = "vgamepad nao instalado (pip install vgamepad + driver ViGEmBus)."
            return False

        self.close()
        try:
            before = _snapshot_sony_paths() if mode == "ds4" else set()
            if mode == "ds4":
                self._pad = vg.VDS4Gamepad()
                # Registra o DS4 virtual recem-criado para o scanner nunca abri-lo como fisico
                time.sleep(0.2)
                after = _snapshot_sony_paths()
                for new_p in (after - before):
                    IGNORED_VIRTUAL_STRINGS.add(new_p)
            else:
                self._pad = vg.VX360Gamepad()
            self.mode = mode
            self.last_error = None
            return True
        except Exception as exc:
            self._pad = None
            self.mode = mode
            self.last_error = f"Falha ao criar controle virtual {mode}: {exc}"
            return False

    def send(self, state: ControllerState) -> None:
        if self._pad is None:
            return
        if self.mode == "ds4":
            self._send_ds4(state)
        elif self.mode == "xbox360":
            self._send_xbox360(state)

    def _send_ds4(self, state: ControllerState) -> None:
        pad = self._pad
        pad.reset()

        # Analogicos: vgamepad DS4 espera floats em [-1.0, 1.0]
        pad.left_joystick_float(x_value_float=state.lx, y_value_float=state.ly)
        pad.right_joystick_float(x_value_float=state.rx, y_value_float=state.ry)
        pad.left_trigger_float(value_float=state.l2)
        pad.right_trigger_float(value_float=state.r2)

        btn_map = {
            "cross": vg.DS4_BUTTONS.DS4_BUTTON_CROSS,
            "circle": vg.DS4_BUTTONS.DS4_BUTTON_CIRCLE,
            "square": vg.DS4_BUTTONS.DS4_BUTTON_SQUARE,
            "triangle": vg.DS4_BUTTONS.DS4_BUTTON_TRIANGLE,
            "l1": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_LEFT,
            "r1": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_RIGHT,
            "l2": vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_LEFT,
            "r2": vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_RIGHT,
            "share": vg.DS4_BUTTONS.DS4_BUTTON_SHARE,
            "options": vg.DS4_BUTTONS.DS4_BUTTON_OPTIONS,
            "l3": vg.DS4_BUTTONS.DS4_BUTTON_THUMB_LEFT,
            "r3": vg.DS4_BUTTONS.DS4_BUTTON_THUMB_RIGHT,
        }
        for name, code in btn_map.items():
            if name in state.buttons:
                pad.press_button(button=code)

        if "ps" in state.buttons:
            pad.press_special_button(special_button=vg.DS4_SPECIAL_BUTTONS.DS4_SPECIAL_BUTTON_PS)
        if "touchpad" in state.buttons:
            pad.press_special_button(special_button=vg.DS4_SPECIAL_BUTTONS.DS4_SPECIAL_BUTTON_TOUCHPAD)

        up = "up" in state.buttons
        down = "down" in state.buttons
        left = "left" in state.buttons
        right = "right" in state.buttons
        dpad_dir = _resolve_ds4_dpad(up, down, left, right)
        pad.directional_pad(direction=dpad_dir)
        pad.update()

    def _send_xbox360(self, state: ControllerState) -> None:
        pad = self._pad
        pad.reset()

        # Analogicos: no Xbox 360 o eixo Y e invertido em relacao ao HID Sony
        pad.left_joystick_float(x_value_float=state.lx, y_value_float=-state.ly)
        pad.right_joystick_float(x_value_float=state.rx, y_value_float=-state.ry)
        pad.left_trigger_float(value_float=state.l2)
        pad.right_trigger_float(value_float=state.r2)

        btn_map = {
            "cross": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
            "circle": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
            "square": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
            "triangle": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
            "l1": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
            "r1": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
            "share": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
            "options": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
            "l3": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
            "r3": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
            "ps": vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
            "up": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
            "down": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
            "left": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
            "right": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
        }
        for name, code in btn_map.items():
            if name in state.buttons:
                pad.press_button(button=code)

        pad.update()

    def close(self) -> None:
        self._pad = None


def _resolve_ds4_dpad(up: bool, down: bool, left: bool, right: bool):
    d = vg.DS4_DPAD_DIRECTIONS
    if up and right:
        return d.DS4_BUTTON_DPAD_NORTHEAST
    if up and left:
        return d.DS4_BUTTON_DPAD_NORTHWEST
    if down and right:
        return d.DS4_BUTTON_DPAD_SOUTHEAST
    if down and left:
        return d.DS4_BUTTON_DPAD_SOUTHWEST
    if up:
        return d.DS4_BUTTON_DPAD_NORTH
    if down:
        return d.DS4_BUTTON_DPAD_SOUTH
    if left:
        return d.DS4_BUTTON_DPAD_WEST
    if right:
        return d.DS4_BUTTON_DPAD_EAST
    return d.DS4_BUTTON_DPAD_NONE
