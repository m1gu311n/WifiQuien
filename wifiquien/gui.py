"""Ventana de WifiQuién (PySide6).

La interfaz vive en el paquete `wifiquien.ui`: barra lateral con Inicio, Dispositivos,
Mapa, Historial, Presencia, Calidad del wifi, Velocidad y cortes, Seguridad, Router,
Aprender y Ajustes. Con los avisos activados se queda en la bandeja del sistema.
"""

from __future__ import annotations

import sys

try:
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover
    _HAS_QT = False
else:
    _HAS_QT = True

from wifiquien import APP_NAME

if _HAS_QT:
    from wifiquien.ui import theme
    from wifiquien.ui.dialogs import DeviceDialog, QuizDialog  # noqa: F401  (compatibilidad)
    from wifiquien.ui.window import ICON_FILE, MainWindow  # noqa: F401


def main(minimized: bool = False) -> int:
    if not _HAS_QT:
        print("La ventana necesita PySide6. Instálalo con:  py -m pip install PySide6", file=sys.stderr)
        return 1
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # para poder seguir en la bandeja
    theme.apply(app)
    if ICON_FILE.exists():
        app.setWindowIcon(QIcon(str(ICON_FILE)))
    win = MainWindow(minimized=minimized)
    win.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main(minimized="--minimized" in sys.argv))
