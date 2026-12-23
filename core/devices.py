"""Catalogo de VID:PID de controles PlayStation extraido do DS4Windows-Nexus."""

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class SupportedDevice:
    vid: int
    pid: int
    name: str
    family: str  # "ds4" | "dualsense"


# Identidades principais (Sony oficiais + adaptador wireless)
SONY_VENDOR_ID = 0x054C

SUPPORTED_DEVICES: Dict[Tuple[int, int], SupportedDevice] = {
    (0x054C, 0x05C4): SupportedDevice(0x054C, 0x05C4, "DualShock 4 v1", "ds4"),
    (0x054C, 0x09CC): SupportedDevice(0x054C, 0x09CC, "DualShock 4 v2", "ds4"),
    (0x054C, 0x0BA0): SupportedDevice(0x054C, 0x0BA0, "Sony DS4 Wireless Adapter", "ds4"),
    (0x054C, 0x0CE6): SupportedDevice(0x054C, 0x0CE6, "DualSense", "dualsense"),
    (0x054C, 0x0DF2): SupportedDevice(0x054C, 0x0DF2, "DualSense Edge", "dualsense"),
    # Compatibilidade DS3 em modo emulacao DS4 (DsHidMini)
    (0x7331, 0x0001): SupportedDevice(0x7331, 0x0001, "DualShock 3 (DS4 Mode)", "ds4"),
}


def identify_device(vid: int, pid: int) -> Optional[SupportedDevice]:
    return SUPPORTED_DEVICES.get((vid, pid))
