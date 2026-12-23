# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

vg_datas, vg_bins, vg_hidden = collect_all("vgamepad")
ps_datas, ps_bins, ps_hidden = collect_all("pystray")

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=vg_bins + ps_bins,
    datas=[
        ("assets", "assets"),
        ("config", "config"),
    ] + vg_datas + ps_datas,
    hiddenimports=[
        "hid",
        "psutil",
        "PIL",
        "PIL.Image",
        "PIL.ImageTk",
        "tkinter",
        "tkinter.ttk",
        "tkinter.colorchooser",
    ] + vg_hidden + ps_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PS4 Map",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # Zero janela CMD!
    icon="assets/icon.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="PS4 Map",
)
