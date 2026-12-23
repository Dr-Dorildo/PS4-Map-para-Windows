"""Parsers HID de entrada e construtores de pacotes de saida (LED/rumble) com CRC32."""

import struct
import zlib
from typing import Optional, Sequence, Tuple
from .state import ControllerState, DPAD_HAT_TO_DIRS


def _norm_axis(val: int) -> float:
    return max(-1.0, min(1.0, (val - 127.5) / 127.5))


def _norm_trigger(val: int) -> float:
    return max(0.0, min(1.0, val / 255.0))


def _apply_face_and_dpad(state: ControllerState, b: int) -> None:
    dpad = b & 0x0F
    if dpad in DPAD_HAT_TO_DIRS:
        state.buttons.update(DPAD_HAT_TO_DIRS[dpad])
    if b & 0x10:
        state.buttons.add("square")
    if b & 0x20:
        state.buttons.add("cross")
    if b & 0x40:
        state.buttons.add("circle")
    if b & 0x80:
        state.buttons.add("triangle")


def _apply_shoulders_and_misc(state: ControllerState, b1: int, b2: int, is_dualsense: bool = False) -> None:
    if b1 & 0x01:
        state.buttons.add("l1")
    if b1 & 0x02:
        state.buttons.add("r1")
    if b1 & 0x04:
        state.buttons.add("l2")
    if b1 & 0x08:
        state.buttons.add("r2")
    if b1 & 0x10:
        state.buttons.add("share")
    if b1 & 0x20:
        state.buttons.add("options")
    if b1 & 0x40:
        state.buttons.add("l3")
    if b1 & 0x80:
        state.buttons.add("r3")
    if b2 & 0x01:
        state.buttons.add("ps")
    if b2 & 0x02:
        state.buttons.add("touchpad")
    if is_dualsense and (b2 & 0x04):
        state.buttons.add("mute")


def _parse_touch_point(data: Sequence[int], idx: int) -> Tuple[bool, int, int]:
    if len(data) <= idx + 3:
        return False, 0, 0
    raw_b = data[idx]
    active = not bool(raw_b & 0x80)
    x = data[idx + 1] | ((data[idx + 2] & 0x0F) << 8)
    y = ((data[idx + 2] & 0xF0) >> 4) | (data[idx + 3] << 4)
    if raw_b == 0 and x == 0 and y == 0:
        active = False
    return active, x, y


def _decode_ds4_battery(batt_byte: int) -> Tuple[int, bool]:
    charging = bool(batt_byte & 0x10)
    raw = batt_byte & 0x0F
    if charging:
        pct = min(100, (raw * 100) // 11) if raw <= 11 else 100
    else:
        pct = min(100, (raw * 100) // 10) if raw <= 10 else 100
    return pct, charging


def _decode_dualsense_battery(batt_byte: int) -> Tuple[int, bool]:
    raw = batt_byte & 0x0F
    status = (batt_byte >> 4) & 0x0F
    charging = status in (1, 2)
    if status == 2:
        return 100, True
    pct = min(100, raw * 10 + 5) if raw < 10 else 100
    return pct, charging


def parse_ds4_report(data: Sequence[int]) -> Optional[ControllerState]:
    if not data or len(data) < 10:
        return None

    report_id = data[0]
    state = ControllerState(raw_report_id=report_id)

    if report_id == 0x11 and len(data) >= 33:
        off = 2
        state.connection = "bt"
        state.battery_pct, state.charging = _decode_ds4_battery(data[32])
        if len(data) >= 41:
            state.touch_active, state.touch_x, state.touch_y = _parse_touch_point(data, 37)
    elif report_id == 0x01:
        off = 0
        state.connection = "usb" if len(data) >= 31 else "bt"
        if len(data) >= 31:
            state.battery_pct, state.charging = _decode_ds4_battery(data[30])
        if len(data) >= 39:
            state.touch_active, state.touch_x, state.touch_y = _parse_touch_point(data, 35)
    else:
        return None

    state.lx = _norm_axis(data[1 + off])
    state.ly = _norm_axis(data[2 + off])
    state.rx = _norm_axis(data[3 + off])
    state.ry = _norm_axis(data[4 + off])
    _apply_face_and_dpad(state, data[5 + off])
    _apply_shoulders_and_misc(state, data[6 + off], data[7 + off])
    state.l2 = _norm_trigger(data[8 + off])
    state.r2 = _norm_trigger(data[9 + off])
    s = " ".join(f"{b:02X}" for b in data[29:36]) if len(data) >= 36 else ""
    state.raw_diag = f"id=0x{report_id:02X} len={len(data)} b29-35=[{s}]"
    return state


def parse_dualsense_report(data: Sequence[int]) -> Optional[ControllerState]:
    if not data or len(data) < 10:
        return None

    report_id = data[0]
    state = ControllerState(raw_report_id=report_id)

    if report_id == 0x01 and len(data) >= 12:
        off = 0
        state.connection = "usb"
        if len(data) >= 54:
            state.battery_pct, state.charging = _decode_dualsense_battery(data[53])
        if len(data) >= 37:
            state.touch_active, state.touch_x, state.touch_y = _parse_touch_point(data, 33)
    elif report_id == 0x31 and len(data) >= 13:
        off = 1
        state.connection = "bt"
        if len(data) >= 55:
            state.battery_pct, state.charging = _decode_dualsense_battery(data[54])
        if len(data) >= 38:
            state.touch_active, state.touch_x, state.touch_y = _parse_touch_point(data, 34)
    elif report_id == 0x01 and len(data) == 10:
        return parse_ds4_report(data)
    else:
        return None

    state.lx = _norm_axis(data[1 + off])
    state.ly = _norm_axis(data[2 + off])
    state.rx = _norm_axis(data[3 + off])
    state.ry = _norm_axis(data[4 + off])
    state.l2 = _norm_trigger(data[5 + off])
    state.r2 = _norm_trigger(data[6 + off])
    _apply_face_and_dpad(state, data[8 + off])
    _apply_shoulders_and_misc(state, data[9 + off], data[10 + off], is_dualsense=True)
    return state


def parse_report(family: str, data: Sequence[int]) -> Optional[ControllerState]:
    if family == "dualsense":
        return parse_dualsense_report(data)
    return parse_ds4_report(data)


def _append_sony_bt_crc(buf: bytearray) -> bytes:
    """Adiciona CRC32 Sony (seed byte 0xA2) nos ultimos 4 bytes (little-endian)."""
    crc = zlib.crc32(b"\xA2" + bytes(buf[:-4])) & 0xFFFFFFFF
    buf[-4:] = struct.pack("<I", crc)
    return bytes(buf)


def build_led_output_report(
    family: str,
    connection: str,
    rgb: Tuple[int, int, int],
    rumble_small: int = 0,
    rumble_large: int = 0,
) -> bytes:
    """Constroi pacote HID de saida para alterar cor da barra de LED e ativar relatorios BT completos."""
    r = max(0, min(255, int(rgb[0])))
    g = max(0, min(255, int(rgb[1])))
    b = max(0, min(255, int(rgb[2])))
    rs = max(0, min(255, int(rumble_small)))
    rl = max(0, min(255, int(rumble_large)))

    if family == "dualsense":
        if connection == "bt":
            buf = bytearray(78)
            buf[0] = 0x31
            buf[1] = 0x02
            buf[2] = 0x03  # rumble flags
            buf[3] = 0x04  # lightbar flag
            buf[4] = rs
            buf[5] = rl
            buf[46] = r
            buf[47] = g
            buf[48] = b
            return _append_sony_bt_crc(buf)
        else:
            buf = bytearray(48)
            buf[0] = 0x02
            buf[1] = 0x03
            buf[2] = 0x04
            buf[3] = rs
            buf[4] = rl
            buf[45] = r
            buf[46] = g
            buf[47] = b
            return bytes(buf)

    # DualShock 4
    if connection == "bt":
        buf = bytearray(78)
        buf[0] = 0x11
        buf[1] = 0xC0  # solicita modo de relatorio estendido 0x11 (ativa bateria + touchpad!)
        buf[2] = 0x00
        buf[3] = 0xFF  # habilita rumble + lightbar + flash (padrao DS4Windows/SDL2)
        buf[6] = rs
        buf[7] = rl
        buf[8] = r
        buf[9] = g
        buf[10] = b
        return _append_sony_bt_crc(buf)
    else:
        buf = bytearray(32)
        buf[0] = 0x05
        buf[1] = 0x07
        buf[4] = rs
        buf[5] = rl
        buf[6] = r
        buf[7] = g
        buf[8] = b
        return bytes(buf)


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (0, 136, 255)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return (0, 136, 255)
