"""Verificacao e download do driver oficial ViGEmBus (Nefarius) no Windows."""

import os
import sys
import tempfile
import urllib.request
import webbrowser
from pathlib import Path
from typing import Tuple

VIGEMBUS_VERSION = "1.22.0"
VIGEMBUS_URL = (
    "https://github.com/nefarius/ViGEmBus/releases/download/"
    f"v{VIGEMBUS_VERSION}/ViGEmBus_{VIGEMBUS_VERSION}_x64_x86_arm64.exe"
)
VIGEMBUS_RELEASES_URL = "https://github.com/nefarius/ViGEmBus/releases"


def is_vigembus_installed() -> bool:
    """Verifica no registro do Windows se o servico ViGEmBus esta instalado."""
    if sys.platform != "win32":
        return True
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\ViGEmBus",
        ):
            return True
    except OSError:
        return False
    except Exception:
        return False


def download_and_launch_vigembus() -> Tuple[bool, str]:
    """Baixa o instalador oficial do ViGEmBus em %TEMP% e executa; se falhar, abre a pagina no navegador."""
    target = Path(tempfile.gettempdir()) / f"ViGEmBus_{VIGEMBUS_VERSION}_x64_x86_arm64.exe"
    try:
        req = urllib.request.Request(
            VIGEMBUS_URL,
            headers={"User-Agent": "PS4Map/1.0.1"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp, target.open("wb") as out:
            out.write(resp.read())

        if sys.platform == "win32":
            os.startfile(str(target))  # type: ignore[attr-defined]
        return True, f"Instalador baixado e aberto: {target.name}"
    except Exception as exc:
        try:
            webbrowser.open(VIGEMBUS_RELEASES_URL)
        except Exception:
            pass
        return False, f"Nao foi possivel baixar automaticamente ({exc}). Pagina oficial aberta no navegador."
