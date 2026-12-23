"""Deadzone radial, configuracao do touchpad e remapeamento de botoes."""

import math
from dataclasses import dataclass, field
from typing import Dict
from .state import ControllerState


@dataclass
class MappingConfig:
    left_deadzone: float = 0.08
    right_deadzone: float = 0.08
    trigger_deadzone: float = 0.02
    touchpad_mode: str = "passthrough"  # "passthrough" | "select_button" | "disabled"
    button_remap: Dict[str, str] = field(default_factory=dict)


def _apply_radial_deadzone(x: float, y: float, dz: float):
    mag = math.hypot(x, y)
    if mag <= dz or dz >= 1.0:
        return 0.0, 0.0
    scaled = (mag - dz) / (1.0 - dz)
    factor = min(1.0, scaled) / mag
    return max(-1.0, min(1.0, x * factor)), max(-1.0, min(1.0, y * factor))


def apply_mapping(state: ControllerState, cfg: MappingConfig) -> ControllerState:
    lx, ly = _apply_radial_deadzone(state.lx, state.ly, cfg.left_deadzone)
    rx, ry = _apply_radial_deadzone(state.rx, state.ry, cfg.right_deadzone)
    l2 = 0.0 if state.l2 < cfg.trigger_deadzone else state.l2
    r2 = 0.0 if state.r2 < cfg.trigger_deadzone else state.r2

    buttons = set(state.buttons)
    touch_active = state.touch_active
    touch_x = state.touch_x
    touch_y = state.touch_y

    if cfg.touchpad_mode == "disabled":
        buttons.discard("touchpad")
        touch_active = False
        touch_x = 0
        touch_y = 0
    elif cfg.touchpad_mode == "select_button":
        if "touchpad" in buttons:
            buttons.discard("touchpad")
            buttons.add("share")

    if cfg.button_remap:
        mapped_buttons = {cfg.button_remap.get(btn, btn) for btn in buttons}
    else:
        mapped_buttons = buttons

    return ControllerState(
        lx=lx,
        ly=ly,
        rx=rx,
        ry=ry,
        l2=l2,
        r2=r2,
        buttons=mapped_buttons,
        touch_active=touch_active,
        touch_x=touch_x,
        touch_y=touch_y,
        battery_pct=state.battery_pct,
        charging=state.charging,
        connection=state.connection,
        raw_report_id=state.raw_report_id,
    )
