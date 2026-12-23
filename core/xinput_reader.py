"""Leitor XInput (Steam Link / Xbox) em Python puro via ctypes para Bridge -> DS4."""

import ctypes
import sys
import threading
import time
from typing import Callable, Optional

from .state import ControllerState

# Constantes oficiais de botoes XInput
XINPUT_GAMEPAD_DPAD_UP = 0x0001
XINPUT_GAMEPAD_DPAD_DOWN = 0x0002
XINPUT_GAMEPAD_DPAD_LEFT = 0x0004
XINPUT_GAMEPAD_DPAD_RIGHT = 0x0008
XINPUT_GAMEPAD_START = 0x0010
XINPUT_GAMEPAD_BACK = 0x0020
XINPUT_GAMEPAD_LEFT_THUMB = 0x0040
XINPUT_GAMEPAD_RIGHT_THUMB = 0x0080
XINPUT_GAMEPAD_LEFT_SHOULDER = 0x0100
XINPUT_GAMEPAD_RIGHT_SHOULDER = 0x0200
XINPUT_GAMEPAD_GUIDE = 0x0400
XINPUT_GAMEPAD_A = 0x1000
XINPUT_GAMEPAD_B = 0x2000
XINPUT_GAMEPAD_X = 0x4000
XINPUT_GAMEPAD_Y = 0x8000

ERROR_SUCCESS = 0


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_ushort),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", ctypes.c_ulong),
        ("Gamepad", XINPUT_GAMEPAD),
    ]


def _norm_stick_short(val: int) -> float:
    """Converte int16 [-32768..32767] para [-1.0..1.0]."""
    if val < 0:
        return max(-1.0, val / 32768.0)
    return min(1.0, val / 32767.0)


def convert_xinput_gamepad(
    buttons_mask: int,
    lt: int,
    rt: int,
    lx: int,
    ly: int,
    rx: int,
    ry: int,
) -> ControllerState:
    """Converte um snapshot XInput para o ControllerState padrao (eixo Y invertido para convencao Sony)."""
    st = ControllerState(
        lx=_norm_stick_short(lx),
        ly=-_norm_stick_short(ly),  # XInput +Y = cima; Sony/DS4 -Y = cima
        rx=_norm_stick_short(rx),
        ry=-_norm_stick_short(ry),
        l2=max(0.0, min(1.0, lt / 255.0)),
        r2=max(0.0, min(1.0, rt / 255.0)),
        connection="xinput",
        raw_diag="bridge=XInput->DS4",
    )

    mapping = (
        (XINPUT_GAMEPAD_A, "cross"),
        (XINPUT_GAMEPAD_B, "circle"),
        (XINPUT_GAMEPAD_X, "square"),
        (XINPUT_GAMEPAD_Y, "triangle"),
        (XINPUT_GAMEPAD_LEFT_SHOULDER, "l1"),
        (XINPUT_GAMEPAD_RIGHT_SHOULDER, "r1"),
        (XINPUT_GAMEPAD_BACK, "share"),
        (XINPUT_GAMEPAD_START, "options"),
        (XINPUT_GAMEPAD_LEFT_THUMB, "l3"),
        (XINPUT_GAMEPAD_RIGHT_THUMB, "r3"),
        (XINPUT_GAMEPAD_GUIDE, "ps"),
        (XINPUT_GAMEPAD_DPAD_UP, "up"),
        (XINPUT_GAMEPAD_DPAD_DOWN, "down"),
        (XINPUT_GAMEPAD_DPAD_LEFT, "left"),
        (XINPUT_GAMEPAD_DPAD_RIGHT, "right"),
    )
    for mask, name in mapping:
        if buttons_mask & mask:
            st.buttons.add(name)
    if st.l2 > 0.15:
        st.buttons.add("l2")
    if st.r2 > 0.15:
        st.buttons.add("r2")
    return st


def load_xinput_dll():
    """Carrega a DLL nativa XInput no Windows."""
    if sys.platform != "win32":
        return None
    for name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
        try:
            return ctypes.windll.LoadLibrary(name)
        except OSError:
            continue
    return None


class XInputBridgeManager:
    """Le ate 4 controles XInput (Steam Link) e envia callbacks para conversao em DS4 virtual."""

    MAX_SLOTS = 4

    def __init__(
        self,
        on_connect: Callable[[int, str], None],
        on_state: Callable[[int, ControllerState], None],
        on_disconnect: Callable[[int], None],
        on_log: Optional[Callable[[str], None]] = None,
        poll_hz: int = 120,
    ) -> None:
        self._on_connect = on_connect
        self._on_state = on_state
        self._on_disconnect = on_disconnect
        self._on_log = on_log or (lambda _m: None)
        self._sleep = 1.0 / max(30, poll_hz)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._connected = [False] * self.MAX_SLOTS
        self._dll = load_xinput_dll()

    @property
    def available(self) -> bool:
        return self._dll is not None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        if self._dll is None:
            self._on_log("XInput DLL indisponivel neste sistema (requer Windows).")
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._on_log("Bridge Steam Link ativo (XInput -> DualShock 4 virtual, ate 4 controles).")

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        for i in range(self.MAX_SLOTS):
            if self._connected[i]:
                self._connected[i] = False
                self._on_disconnect(i)

    def _run(self) -> None:
        state = XINPUT_STATE()
        get_state = self._dll.XInputGetState

        while not self._stop.is_set():
            for idx in range(self.MAX_SLOTS):
                res = get_state(idx, ctypes.byref(state))
                if res == ERROR_SUCCESS:
                    if not self._connected[idx]:
                        self._connected[idx] = True
                        self._on_connect(idx, f"Steam Link / XInput #{idx + 1}")
                    g = state.Gamepad
                    cs = convert_xinput_gamepad(
                        g.wButtons,
                        g.bLeftTrigger,
                        g.bRightTrigger,
                        g.sThumbLX,
                        g.sThumbLY,
                        g.sThumbRX,
                        g.sThumbRY,
                    )
                    self._on_state(idx, cs)
                elif self._connected[idx]:
                    self._connected[idx] = False
                    self._on_disconnect(idx)
            time.sleep(self._sleep)
