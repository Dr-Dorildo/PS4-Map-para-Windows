"""Descoberta multi-controle (ate 4 fisicos) e leitura/escrita HID via hidapi."""

import threading
import time
from typing import Callable, List, Optional, Tuple

from .devices import SupportedDevice, identify_device
from .parsers import build_led_output_report, hex_to_rgb, parse_report
from .state import ControllerState
from .virtual_output import is_ignored_virtual_path

try:
    import hid  # type: ignore
except ImportError:
    hid = None


def _norm_path(p) -> str:
    return p.decode("utf-8", errors="ignore").lower() if isinstance(p, (bytes, bytearray)) else str(p).lower()


def _is_bluetooth_info(info: dict) -> bool:
    p_low = _norm_path(info.get("path", ""))
    return (
        info.get("interface_number", 0) == -1
        or "00001124" in p_low
        or "bth" in p_low
    )


def list_connected_controllers(max_count: int = 4) -> List[Tuple[SupportedDevice, dict]]:
    """Lista ate max_count controles PlayStation FISICOS conectados."""
    if hid is None:
        return []
    found: List[Tuple[SupportedDevice, dict]] = []
    seen_paths = set()
    seen_serials = set()

    for info in hid.enumerate():
        path = info.get("path")
        if not path:
            continue
        p_norm = _norm_path(path)
        if p_norm in seen_paths:
            continue
        # Bloqueia DS4 virtuais criados pelo proprio ViGEmBus
        if is_ignored_virtual_path(path) or "vigem" in p_norm or "vds4" in p_norm:
            continue

        vid = info.get("vendor_id", 0)
        pid = info.get("product_id", 0)
        dev = identify_device(vid, pid)
        if dev is None:
            continue

        # Ignora sub-interfaces que nao sejam Gamepad (ex: audio/touch) quando disponivel
        usage_page = info.get("usage_page", 0)
        usage = info.get("usage", 0)
        if usage_page and not (usage_page == 0x01 and usage in (0x04, 0x05)):
            continue

        # Deduplica pelo serial_number (quando o controle fornece um serial real)
        serial = (info.get("serial_number") or "").strip().lower()
        if serial and serial != "0" and serial in seen_serials:
            continue

        seen_paths.add(p_norm)
        if serial and serial != "0":
            seen_serials.add(serial)
        found.append((dev, info))
        if len(found) >= max_count:
            break

    return found


class ControllerWorker:
    """Thread dedicada para um controle fisico especifico (leitura + LED)."""

    def __init__(
        self,
        slot_id: int,
        dev: SupportedDevice,
        info: dict,
        initial_led_hex: str,
        on_state: Callable[[int, ControllerState], None],
        on_status: Callable[[int, str], None],
        on_disconnect: Callable[[int], None],
    ) -> None:
        self.slot_id = slot_id
        self.dev = dev
        self.info = info
        self.path = info["path"]
        self.serial = (info.get("serial_number") or "").strip().lower()
        self._led_hex = initial_led_hex
        self._pending_led: Optional[str] = initial_led_hex
        self._connection: str = "bt" if _is_bluetooth_info(info) else "unknown"
        self._led_lock = threading.Lock()
        self._on_state = on_state
        self._on_status = on_status
        self._on_disconnect = on_disconnect
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._full_report_requested = False

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.5)

    def set_led(self, hex_color: str) -> None:
        with self._led_lock:
            self._led_hex = hex_color
            self._pending_led = hex_color

    def _try_write_led(self, device, conn: str, hex_color: str) -> bool:
        rgb = hex_to_rgb(hex_color)
        try:
            packet = build_led_output_report(self.dev.family, conn, rgb)
            written = device.write(packet)
            if written and written > 0:
                return True
        except Exception:
            pass
        return False

    def _run(self) -> None:
        device = hid.device()
        try:
            device.open_path(self.path)
            device.set_nonblocking(False)
            self._on_status(self.slot_id, f"Conectado: {self.dev.name}")

            # Se parece Bluetooth no Windows, solicita logo relatorio completo 0x11 + LED
            if self.dev.family == "ds4" and self._connection == "bt":
                try:
                    # Alguns firmwares DS4 so liberam bateria/telemetria completa apos leitura do feature report 0x02
                    device.get_feature_report(0x02, 37)
                except Exception:
                    pass
                self._full_report_requested = True
                self._try_write_led(device, "bt", self._led_hex)

            led_confirmed_after_full = False

            while not self._stop.is_set():
                data = device.read(128, timeout_ms=200)

                if data:
                    state = parse_report(self.dev.family, data)
                    if state is not None:
                        # Preserva "bt" se ja sabemos pelo path do Windows
                        if self._connection != "bt":
                            self._connection = state.connection
                        elif state.raw_report_id in (0x01, 0x11, 0x31):
                            state.connection = "bt"

                        # Se DS4 no Bluetooth mandar pacote curto 0x01, dispara 0x11 para ativar bateria + touchpad!
                        if (
                            self.dev.family == "ds4"
                            and self._connection == "bt"
                            and state.raw_report_id == 0x01
                            and not self._full_report_requested
                        ):
                            self._full_report_requested = True
                            self._try_write_led(device, "bt", self._led_hex)
                        elif not led_confirmed_after_full and state.raw_report_id in (0x11, 0x31, 0x01):
                            led_confirmed_after_full = True
                            with self._led_lock:
                                pending = self._pending_led
                                self._pending_led = None
                            if pending:
                                self._try_write_led(device, self._connection, pending)

                        self._on_state(self.slot_id, state)

                # Aplica nova cor de LED escolhida pelo usuario em tempo real
                with self._led_lock:
                    pending = self._pending_led
                    self._pending_led = None
                if pending:
                    conn = self._connection if self._connection != "unknown" else "bt"
                    ok = self._try_write_led(device, conn, pending)
                    if ok:
                        self._on_status(self.slot_id, f"LED aplicado: {pending}")
                    else:
                        # Fallback tentando o outro formato se necessario
                        alt = "usb" if conn == "bt" else "bt"
                        self._try_write_led(device, alt, pending)

        except Exception as exc:
            self._on_status(self.slot_id, f"Desconectado ({exc})")
        finally:
            try:
                device.close()
            except Exception:
                pass
            self._on_disconnect(self.slot_id)
