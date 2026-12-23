"""Detector de janela em primeiro plano no Windows para Auto Profile (DS4 vs Xbox)."""

import sys
import threading
import time
from typing import Callable, Dict, Optional

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None


def get_foreground_process_name() -> Optional[str]:
    """Retorna o nome do .exe da janela ativa no Windows (ex: GoW.exe)."""
    if sys.platform != "win32" or psutil is None:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None
        return psutil.Process(pid.value).name()
    except Exception:
        return None


class AutoProfileWatcher:
    """Monitora o jogo ativo e alterna automaticamente entre 'ds4' e 'xbox360'."""

    def __init__(
        self,
        rules: Dict[str, str],
        default_mode: str,
        on_mode_change: Callable[[str, str], None],
        interval_sec: float = 1.5,
    ) -> None:
        self._rules = {k.lower(): v.lower() for k, v in rules.items()}
        self.default_mode = default_mode.lower()
        self._on_mode_change = on_mode_change
        self._interval = interval_sec
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_mode: Optional[str] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            exe = get_foreground_process_name()
            if exe:
                target = self._rules.get(exe.lower())
                if target and target != self._last_mode:
                    self._last_mode = target
                    self._on_mode_change(target, exe)
            time.sleep(self._interval)
