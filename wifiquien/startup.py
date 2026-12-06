"""Abrir WifiQuién al iniciar Windows (solo para el usuario actual, sin permisos de administrador)."""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "WifiQuien"
SUPPORTED = sys.platform.startswith("win")


def command() -> str:
    """Orden que arranca WifiQuién minimizado en la bandeja."""
    if getattr(sys, "frozen", False):  # .exe de PyInstaller
        return f'"{sys.executable}" --minimized'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    launcher = Path(__file__).resolve().parent.parent / "packaging" / "wifiquien_gui.py"
    return f'"{pythonw}" "{launcher}" --minimized'


def is_enabled() -> bool:
    if not SUPPORTED:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE)
        return True
    except OSError:
        return False


def set_enabled(enabled: bool) -> None:
    if not SUPPORTED:
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, VALUE)
            except FileNotFoundError:
                pass
