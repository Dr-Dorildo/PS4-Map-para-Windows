"""Motor multi-controle (ate 4 slots) integrando HID, LED, Touchpad, Virtual Output e Auto Profiles."""

import json
from collections import deque
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Optional

from .auto_profile import AutoProfileWatcher
from .hid_reader import ControllerWorker, list_connected_controllers
from .mapping import MappingConfig, apply_mapping
from .state import ControllerState
from .virtual_output import VirtualControllerOutput
from .xinput_reader import XInputBridgeManager

try:
    import hid  # type: ignore
except ImportError:
    hid = None


@dataclass
class SlotInfo:
    slot_id: int
    connected: bool = False
    device_name: str = "Vazio"
    connection: str = "-"
    battery_pct: int = -1
    charging: bool = False
    mode: str = "ds4"
    led_hex: str = "#0088FF"
    touchpad_mode: str = "passthrough"
    status_text: str = "Aguardando..."
    buttons_text: str = "-"
    touch_text: str = "-"
    diag_text: str = ""
    rate_hz: float = 0.0
    interval_ms: float = 0.0
    last_state: Optional[ControllerState] = None


class MapperEngine:
    MAX_SLOTS = 4

    def __init__(
        self,
        config_path: str = "config/profiles.json",
        on_log: Optional[Callable[[str], None]] = None,
        on_slots_update: Optional[Callable[[Dict[int, SlotInfo]], None]] = None,
    ) -> None:
        self.config_path = Path(config_path)
        self._on_log = on_log or (lambda msg: print(f"[PyDS4] {msg}"))
        self._on_slots_update = on_slots_update
        self._lock = threading.Lock()
        self._running = False
        self._stop_scan = threading.Event()
        self._scan_thread: Optional[threading.Thread] = None

        self.raw_cfg = self._load_config()
        dz = self.raw_cfg.get("deadzone", {})
        self.input_source = self.raw_cfg.get("input_source", "hid")  # "hid" | "xinput_bridge"
        self.default_mode = self.raw_cfg.get("default_mode", "ds4")
        self.default_led = self.raw_cfg.get("default_led", "#0088FF")
        self.default_touchpad = self.raw_cfg.get("touchpad_mode", "passthrough")
        self.left_dz = float(dz.get("left_stick", 0.08))
        self.right_dz = float(dz.get("right_stick", 0.08))
        self.trigger_dz = float(dz.get("trigger", 0.02))
        self.button_remap = self.raw_cfg.get("button_remap", {})

        self.slots: Dict[int, SlotInfo] = {}
        self._pkt_times: Dict[int, deque] = {i: deque(maxlen=60) for i in range(self.MAX_SLOTS)}
        self.workers: Dict[int, ControllerWorker] = {}
        self.outputs: Dict[int, VirtualControllerOutput] = {}
        self._bridge: Optional[XInputBridgeManager] = None

        slot_cfg = self.raw_cfg.get("slot_settings", {})
        default_colors = ["#0088FF", "#E53935", "#43A047", "#AB47BC"]
        for i in range(self.MAX_SLOTS):
            saved = slot_cfg.get(str(i), {})
            self.slots[i] = SlotInfo(
                slot_id=i,
                mode=saved.get("mode", self.default_mode),
                led_hex=saved.get("led_hex", default_colors[i]),
                touchpad_mode=saved.get("touchpad_mode", self.default_touchpad),
            )

        ap = self.raw_cfg.get("auto_profiles", {})
        self.auto_rules: Dict[str, str] = ap.get("rules", {})
        self.watcher: Optional[AutoProfileWatcher] = None
        if ap.get("enabled", True):
            self.watcher = AutoProfileWatcher(
                rules=self.auto_rules,
                default_mode=self.default_mode,
                on_mode_change=self._handle_auto_mode,
            )

    def _load_config(self) -> dict:
        if self.config_path.exists():
            try:
                with self.config_path.open("r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_config(self) -> None:
        slot_settings = {}
        for i, info in self.slots.items():
            slot_settings[str(i)] = {
                "mode": info.mode,
                "led_hex": info.led_hex,
                "touchpad_mode": info.touchpad_mode,
            }
        self.raw_cfg["input_source"] = self.input_source
        self.raw_cfg["default_mode"] = self.default_mode
        self.raw_cfg["default_led"] = self.default_led
        self.raw_cfg["touchpad_mode"] = self.default_touchpad
        self.raw_cfg["deadzone"] = {
            "left_stick": round(self.left_dz, 3),
            "right_stick": round(self.right_dz, 3),
            "trigger": round(self.trigger_dz, 3),
        }
        self.raw_cfg["slot_settings"] = slot_settings
        self.raw_cfg.setdefault("auto_profiles", {"enabled": True, "rules": {}})
        self.raw_cfg["auto_profiles"]["rules"] = self.auto_rules
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with self.config_path.open("w", encoding="utf-8") as f:
                json.dump(self.raw_cfg, f, indent=2, ensure_ascii=False)
        except Exception as exc:
            self._on_log(f"Erro ao salvar config: {exc}")

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        if self.input_source == "xinput_bridge":
            self._bridge = XInputBridgeManager(
                on_connect=self._handle_bridge_connect,
                on_state=self._handle_state,
                on_disconnect=self._handle_disconnect,
                on_log=self._on_log,
            )
            self._bridge.start()
            return

        if hid is None:
            self._on_log("hidapi nao instalado.")
            self._running = False
            return
        self._stop_scan.clear()
        self._scan_thread = threading.Thread(target=self._scan_loop, daemon=True)
        self._scan_thread.start()
        if self.watcher:
            self.watcher.start()
        self._on_log("Servico iniciado (HID direto PS4/PS5, ate 4 controles).")

    def stop(self) -> None:
        self._running = False
        self._stop_scan.set()
        if self._bridge:
            self._bridge.stop()
            self._bridge = None
        if self.watcher:
            self.watcher.stop()
        if self._scan_thread:
            self._scan_thread.join(timeout=2.0)

        with self._lock:
            workers = list(self.workers.values())
            self.workers.clear()
            outputs = list(self.outputs.values())
            self.outputs.clear()

        for w in workers:
            w.stop()
        for out in outputs:
            out.close()

        for i in range(self.MAX_SLOTS):
            self.slots[i].connected = False
            self.slots[i].device_name = "Vazio"
            self.slots[i].connection = "-"
            self.slots[i].battery_pct = -1
            self.slots[i].status_text = "Parado"
            self.slots[i].buttons_text = "-"
            self.slots[i].touch_text = "-"
        self._emit_update()
        self._on_log("Servico parado.")

    def _scan_loop(self) -> None:
        while not self._stop_scan.is_set():
            found = list_connected_controllers(max_count=self.MAX_SLOTS)
            with self._lock:
                active_paths = {
                    (w.path.decode("utf-8", errors="ignore").lower() if isinstance(w.path, (bytes, bytearray)) else str(w.path).lower())
                    for w in self.workers.values()
                }
                active_serials = {w.serial for w in self.workers.values() if w.serial and w.serial != "0"}
                for dev, info in found:
                    path = info["path"]
                    p_norm = path.decode("utf-8", errors="ignore").lower() if isinstance(path, (bytes, bytearray)) else str(path).lower()
                    serial = (info.get("serial_number") or "").strip().lower()
                    if p_norm in active_paths or (serial and serial != "0" and serial in active_serials):
                        continue
                    free_slot = next((i for i in range(self.MAX_SLOTS) if i not in self.workers), None)
                    if free_slot is None:
                        break
                    slot = self.slots[free_slot]
                    slot.connected = True
                    slot.device_name = dev.name
                    slot.status_text = "Conectando..."

                    out = VirtualControllerOutput(initial_mode=slot.mode)
                    self.outputs[free_slot] = out
                    if out.last_error:
                        self._on_log(f"Slot {free_slot + 1}: {out.last_error}")

                    worker = ControllerWorker(
                        slot_id=free_slot,
                        dev=dev,
                        info=info,
                        initial_led_hex=slot.led_hex,
                        on_state=self._handle_state,
                        on_status=self._handle_slot_status,
                        on_disconnect=self._handle_disconnect,
                    )
                    self.workers[free_slot] = worker
                    worker.start()
                    active_paths.add(p_norm)
                    self._on_log(f"Slot {free_slot + 1} conectado: {dev.name} ({slot.mode.upper()})")
                    self._emit_update()

            time.sleep(1.5)

    def set_input_source(self, source: str) -> None:
        if source not in ("hid", "xinput_bridge"):
            return
        if source == self.input_source:
            return
        was_running = self._running
        if was_running:
            self.stop()
        self.input_source = source
        self.save_config()
        self._on_log(
            "Fonte alterada para: Bridge Steam Link (XInput -> DS4)"
            if source == "xinput_bridge"
            else "Fonte alterada para: Controles PS4/PS5 Direto (HID)"
        )
        if was_running:
            self.start()

    def _handle_bridge_connect(self, slot_id: int, label: str) -> None:
        with self._lock:
            slot = self.slots[slot_id]
            slot.connected = True
            slot.device_name = label
            slot.connection = "XINPUT"
            slot.mode = "ds4"  # Bridge sempre sai como DS4 virtual para evitar loop XInput!
            slot.status_text = "Bridge ativo (XInput -> DS4)"
            out = VirtualControllerOutput(initial_mode="ds4")
            self.outputs[slot_id] = out
            if out.last_error:
                self._on_log(f"Slot {slot_id + 1}: {out.last_error}")
        self._on_log(f"Slot {slot_id + 1} (Bridge): {label} -> DS4 virtual")
        self._emit_update()

    def set_slot_mode(self, slot_id: int, mode: str) -> None:
        mode = mode.lower()
        if slot_id not in self.slots or mode not in ("ds4", "xbox360"):
            return
        if self.input_source == "xinput_bridge" and mode == "xbox360":
            self._on_log("No modo Bridge Steam Link, a saida permanece em DS4 para evitar loop XInput.")
            return
        self.slots[slot_id].mode = mode
        with self._lock:
            out = self.outputs.get(slot_id)
        if out is not None:
            ok = out.set_mode(mode)
            if not ok and out.last_error:
                self._on_log(f"Slot {slot_id + 1}: {out.last_error}")
            else:
                self._on_log(f"Slot {slot_id + 1} -> modo {mode.upper()}")
        self.save_config()
        self._emit_update()

    def set_slot_led(self, slot_id: int, hex_color: str) -> None:
        if slot_id not in self.slots:
            return
        self.slots[slot_id].led_hex = hex_color
        with self._lock:
            worker = self.workers.get(slot_id)
        if worker is not None:
            worker.set_led(hex_color)
        self.save_config()
        self._on_log(f"Slot {slot_id + 1} -> LED {hex_color}")
        self._emit_update()

    def set_slot_touchpad(self, slot_id: int, tp_mode: str) -> None:
        if slot_id not in self.slots:
            return
        self.slots[slot_id].touchpad_mode = tp_mode
        self.save_config()
        self._on_log(f"Slot {slot_id + 1} -> Touchpad {tp_mode}")
        self._emit_update()

    def set_deadzones(self, left: float, right: float, trigger: float) -> None:
        self.left_dz = max(0.0, min(0.4, left))
        self.right_dz = max(0.0, min(0.4, right))
        self.trigger_dz = max(0.0, min(0.3, trigger))
        self.save_config()

    def _handle_auto_mode(self, mode: str, exe: str) -> None:
        for slot_id, slot in self.slots.items():
            if slot.connected:
                self.set_slot_mode(slot_id, mode)
        self._on_log(f"Auto Profile ({exe}) -> {mode.upper()}")

    def _handle_slot_status(self, slot_id: int, msg: str) -> None:
        if slot_id in self.slots:
            self.slots[slot_id].status_text = msg
            self._emit_update()

    def _handle_disconnect(self, slot_id: int) -> None:
        with self._lock:
            self.workers.pop(slot_id, None)
            out = self.outputs.pop(slot_id, None)
        if out:
            out.close()
        if slot_id in self.slots:
            slot = self.slots[slot_id]
            slot.connected = False
            slot.device_name = "Vazio"
            slot.connection = "-"
            slot.battery_pct = -1
            slot.charging = False
            slot.status_text = "Aguardando..."
            slot.buttons_text = "-"
            slot.touch_text = "-"
            slot.rate_hz = 0.0
            slot.interval_ms = 0.0
            slot.last_state = None
            self._pkt_times[slot_id].clear()
            self._emit_update()

    def _handle_state(self, slot_id: int, raw_state: ControllerState) -> None:
        slot = self.slots.get(slot_id)
        if slot is None:
            return
        cfg = MappingConfig(
            left_deadzone=self.left_dz,
            right_deadzone=self.right_dz,
            trigger_deadzone=self.trigger_dz,
            touchpad_mode=slot.touchpad_mode,
            button_remap=self.button_remap,
        )
        mapped = apply_mapping(raw_state, cfg)
        with self._lock:
            out = self.outputs.get(slot_id)
        if out:
            out.send(mapped)

        now = time.perf_counter()
        dq = self._pkt_times[slot_id]
        dq.append(now)
        if len(dq) >= 2:
            span = dq[-1] - dq[0]
            if span > 0:
                slot.rate_hz = (len(dq) - 1) / span
                slot.interval_ms = (span / (len(dq) - 1)) * 1000.0
        slot.last_state = mapped
        slot.connection = raw_state.connection.upper()
        if raw_state.battery_pct >= 0:
            slot.battery_pct = raw_state.battery_pct
            slot.charging = raw_state.charging
        slot.buttons_text = ", ".join(sorted(mapped.buttons)) if mapped.buttons else "-"
        if mapped.touch_active:
            slot.touch_text = f"X:{mapped.touch_x} Y:{mapped.touch_y}"
        else:
            slot.touch_text = "Solto"
        if raw_state.raw_diag:
            slot.diag_text = raw_state.raw_diag
        self._emit_update()

    def _emit_update(self) -> None:
        if self._on_slots_update:
            self._on_slots_update(self.slots)
