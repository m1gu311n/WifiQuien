"""Carpeta de datos del usuario (base de datos y base de fabricantes descargada)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "WifiQuien"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "wifiquien"
    base.mkdir(parents=True, exist_ok=True)
    return base
