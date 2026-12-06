"""Punto de entrada de la ventana (para el .exe, el acceso directo y el inicio con Windows)."""

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    # Permite lanzarlo con "pythonw packaging\wifiquien_gui.py" desde cualquier carpeta
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wifiquien.gui import main  # noqa: E402

raise SystemExit(main(minimized="--minimized" in sys.argv))
