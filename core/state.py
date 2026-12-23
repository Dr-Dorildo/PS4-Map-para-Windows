"""Estado universal normalizado do controle (DS4 / DualSense)."""

from dataclasses import dataclass, field
from typing import Set


DPAD_HAT_TO_DIRS = {
    0: {"up"},
    1: {"up", "right"},
    2: {"right"},
    3: {"down", "right"},
    4: {"down"},
    5: {"down", "left"},
    6: {"left"},
    7: {"up", "left"},
    8: set(),
}


@dataclass
class ControllerState:
    lx: float = 0.0
    ly: float = 0.0
    rx: float = 0.0
    ry: float = 0.0
    l2: float = 0.0
    r2: float = 0.0
    buttons: Set[str] = field(default_factory=set)

    # Touchpad (primeiro dedo)
    touch_active: bool = False
    touch_x: int = 0
    touch_y: int = 0

    # Telemetria
    battery_pct: int = -1
    charging: bool = False
    connection: str = "unknown"  # "usb" | "bt" | "unknown"
    raw_report_id: int = 0
    raw_diag: str = ""
