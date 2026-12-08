# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller configuration for the Windows launcher."""
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve()
ASSETS_DIR = ROOT / "assets"
ICON_PATH = ASSETS_DIR / "icons" / "app.ico"

datas = []
if ASSETS_DIR.is_dir():
    datas.append((str(ASSETS_DIR), "assets"))

# Основной логотип может быть добавлен отдельно в корень проекта.
GAME_LOGO = ROOT / "game_logo.png"
if GAME_LOGO.is_file():
    datas.append((str(GAME_LOGO), "."))

blur_datas, blur_binaries, blur_hiddenimports = collect_all("BlurWindow")

hiddenimports = [
    "BlurWindow.blurWindow",
    "win32com.client",
    "PyQt6.QtMultimedia",
    "PyQt6.QtMultimediaWidgets",
]
hiddenimports += blur_hiddenimports

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT / "src"), str(ROOT)],
    binaries=blur_binaries,
    datas=datas + blur_datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Launcher",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Launcher",
)
