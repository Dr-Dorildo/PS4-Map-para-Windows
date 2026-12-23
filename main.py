"""Ponto de entrada do PS4 Map para Windows (High-DPI, sem CMD, bandeja do sistema)."""

import argparse
import ctypes
import importlib
import subprocess
import sys
import time
from pathlib import Path

import os
import shutil

BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
BUNDLED_CONFIG = BUNDLE_DIR / "config" / "profiles.json"


def _resolve_config_path() -> str:
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        appdata = Path(os.environ.get("APPDATA", Path.home())) / "PS4Map"
        appdata.mkdir(parents=True, exist_ok=True)
        target = appdata / "profiles.json"
        if not target.exists() and BUNDLED_CONFIG.exists():
            try:
                shutil.copy2(BUNDLED_CONFIG, target)
            except Exception:
                pass
        return str(target)
    return str(Path(__file__).resolve().parent / "config" / "profiles.json")


DEFAULT_CONFIG = _resolve_config_path()
REQUIREMENTS_FILE = Path(__file__).resolve().parent / "requirements.txt"

REQUIRED_MODULES = ("hid", "vgamepad", "psutil", "pystray", "PIL")


def _enable_windows_dpi_awareness() -> None:
    """Ativa High-DPI no Windows para evitar fontes e graficos pixelados/borrados."""
    if sys.platform != "win32":
        return
    try:
        # Per-Monitor DPI Aware v1 (Windows 8.1+)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _ensure_dependencies() -> None:
    """Instala automaticamente bibliotecas faltantes apenas quando rodando via codigo-fonte."""
    if getattr(sys, "frozen", False):
        return
    missing = []
    for mod in REQUIRED_MODULES:
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(mod)

    if not missing or not REQUIREMENTS_FILE.exists():
        return

    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS_FILE)]
        )
        importlib.invalidate_caches()
    except Exception as exc:
        print(f"[AVISO] Falha na instalacao automatica: {exc}")


def run_cli(config_path: str) -> None:
    from core.engine import MapperEngine

    engine = MapperEngine(config_path=config_path)
    engine.start()
    print("Rodando em modo CLI. Pressione Ctrl+C para sair.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        engine.stop()


def main() -> None:
    _ensure_dependencies()
    _enable_windows_dpi_awareness()

    parser = argparse.ArgumentParser(description="PS4 Map para Windows")
    parser.add_argument("--cli", action="store_true", help="Executa sem interface grafica")
    parser.add_argument("--minimized", action="store_true", help="Inicia direto na bandeja do sistema")
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="Caminho do JSON de perfis")
    args = parser.parse_args()

    if args.cli:
        run_cli(args.config)
    else:
        from ui.app import MapperApp

        MapperApp(config_path=args.config, start_minimized=args.minimized).run()


if __name__ == "__main__":
    main()
