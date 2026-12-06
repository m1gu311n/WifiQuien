"""Ventana de WifiQuién (PySide6).

Abre directamente en un escaneo y enseña la respuesta en grande:
"Hay 14 dispositivos en tu wifi, 1 nuevo". Los detalles, un clic más abajo.
"""

from __future__ import annotations

import ipaddress
import sys

try:
    from PySide6.QtCore import QObject, Qt, QThread, Signal
    from PySide6.QtGui import QColor, QFont
    from PySide6.QtWidgets import (
        QApplication, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog,
        QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton, QTableWidget,
        QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
    )
except ImportError:  # pragma: no cover
    QObject = object  # type: ignore[assignment,misc]
    _HAS_QT = False
else:
    _HAS_QT = True

from wifiquien import APP_NAME, __version__, oui
from wifiquien.cli import NOTICE
from wifiquien.db import Store, StoredDevice
from wifiquien.net import LocalNetwork, detect
from wifiquien.ports import explain
from wifiquien.scanner import scan, scan_ports

ACCENT = "#14a39a"   # verde azulado: todo bien
DANGER = "#d64545"   # rojo: solo riesgos reales
WARN = "#e0a400"

if _HAS_QT:

    class SortItem(QTableWidgetItem):
        """Ordena por la clave guardada en UserRole+1 (IP numérica, nuevos primero)."""

        def __lt__(self, other: QTableWidgetItem) -> bool:
            a, b = self.data(Qt.UserRole + 1), other.data(Qt.UserRole + 1)
            if a is not None and b is not None:
                return a < b
            return super().__lt__(other)

    class ScanWorker(QObject):
        progress = Signal(int, int)
        finished = Signal(object, object)  # LocalNetwork, list[Device]
        failed = Signal(str)

        def run(self) -> None:
            try:
                local = detect()
                devices = scan(local, progress=lambda d, t: self.progress.emit(d, t))
                self.finished.emit(local, devices)
            except Exception as exc:  # noqa: BLE001
                self.failed.emit(str(exc))

    class PortsWorker(QObject):
        finished = Signal(list)

        def __init__(self, ip: str):
            super().__init__()
            self.ip = ip

        def run(self) -> None:
            self.finished.emit(scan_ports(self.ip))

    class DeviceDialog(QDialog):
        def __init__(self, parent: "MainWindow", device: StoredDevice, network: str):
            super().__init__(parent)
            self.main = parent
            self.device = device
            self.network = network
            self.setWindowTitle(device.display_name)
            self.setMinimumWidth(460)

            lay = QVBoxLayout(self)
            title = QLabel(device.display_name)
            title.setFont(QFont(title.font().family(), 16, QFont.Bold))
            lay.addWidget(title)
            info = [
                ("IP", device.ip or "—"),
                ("MAC", device.mac or "—"),
                ("Fabricante", device.vendor or "—"),
                ("Nombre en la red", device.hostname or "—"),
                ("Visto por primera vez", device.first_seen.replace("T", " ")),
                ("Estado", "Conocido" if device.known else "Desconocido"),
            ]
            for k, v in info:
                lay.addWidget(QLabel(f"<b>{k}:</b> {v}"))
            if oui.is_private_mac(device.mac):
                note = QLabel("Este aparato usa una MAC privada (aleatoria). Es normal en móviles y portátiles "
                              "modernos; por eso no se sabe el fabricante.")
                note.setWordWrap(True)
                lay.addWidget(note)

            self.ports_box = QTextEdit(readOnly=True)
            self.ports_box.setPlaceholderText("Pulsa «Revisar puertos» para ver qué servicios tiene abiertos.")
            self.ports_box.setMinimumHeight(140)
            lay.addWidget(self.ports_box)

            row = QHBoxLayout()
            b_rename = QPushButton("Renombrar")
            b_rename.clicked.connect(self.rename)
            self.b_known = QPushButton("Marcar como desconocido" if device.known else "Marcar como conocido")
            self.b_known.clicked.connect(self.toggle_known)
            self.b_ports = QPushButton("Revisar puertos")
            self.b_ports.clicked.connect(self.check_ports)
            for b in (b_rename, self.b_known, self.b_ports):
                row.addWidget(b)
            lay.addLayout(row)

        def rename(self) -> None:
            name, ok = QInputDialog.getText(self, "Renombrar", "Nombre:", text=self.device.alias or "")
            if ok:
                self.main.store.rename(self.network, self.device.key, name.strip())
                self.main.refresh_table()
                self.setWindowTitle(name.strip() or self.device.display_name)

        def toggle_known(self) -> None:
            self.device.known = not self.device.known
            self.main.store.set_known(self.network, self.device.key, self.device.known)
            self.b_known.setText("Marcar como desconocido" if self.device.known else "Marcar como conocido")
            self.main.refresh_table()

        def check_ports(self) -> None:
            self.b_ports.setEnabled(False)
            self.ports_box.setPlainText("Revisando...")
            self._thread = QThread(self)
            self._worker = PortsWorker(self.device.ip)
            self._worker.moveToThread(self._thread)
            self._thread.started.connect(self._worker.run)
            self._worker.finished.connect(self.show_ports)
            self._worker.finished.connect(self._thread.quit)
            self._thread.start()

        def show_ports(self, ports: list[int]) -> None:
            self.b_ports.setEnabled(True)
            if not ports:
                self.ports_box.setHtml(f"<p style='color:{ACCENT}'>No hay puertos comunes abiertos. Bien.</p>")
                return
            colors = {"ok": ACCENT, "ojo": WARN, "riesgo": DANGER}
            html = []
            for p in ports:
                name, text, risk = explain(p)
                html.append(f"<p><b style='color:{colors[risk]}'>{p} · {name}</b>: {text}</p>")
            self.ports_box.setHtml("".join(html))

    class MainWindow(QMainWindow):
        COLS = ["Nombre", "Fabricante", "IP", "MAC", "Estado"]

        def __init__(self) -> None:
            super().__init__()
            self.store = Store()
            self.local: LocalNetwork | None = None
            self.devices: list[StoredDevice] = []
            self.setWindowTitle(f"{APP_NAME} {__version__} (beta)")
            self.resize(900, 600)

            central = QWidget()
            lay = QVBoxLayout(central)
            self.headline = QLabel("Preparando el escaneo...")
            self.headline.setFont(QFont(self.headline.font().family(), 22, QFont.Bold))
            self.subline = QLabel("")
            self.subline.setStyleSheet("color: gray")
            lay.addWidget(self.headline)
            lay.addWidget(self.subline)

            self.progress = QProgressBar()
            self.progress.setTextVisible(False)
            self.progress.setMaximumHeight(6)
            lay.addWidget(self.progress)

            self.table = QTableWidget(0, len(self.COLS))
            self.table.setHorizontalHeaderLabels(self.COLS)
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self.table.verticalHeader().setVisible(False)
            self.table.setEditTriggers(QTableWidget.NoEditTriggers)
            self.table.setSelectionBehavior(QTableWidget.SelectRows)
            self.table.setSortingEnabled(True)
            self.table.sortByColumn(2, Qt.AscendingOrder)  # por IP
            self.table.cellDoubleClicked.connect(self.open_device)
            lay.addWidget(self.table)

            row = QHBoxLayout()
            self.b_scan = QPushButton("Escanear ahora")
            self.b_scan.setStyleSheet(f"background:{ACCENT}; color:white; padding:8px 18px; font-weight:bold")
            self.b_scan.clicked.connect(self.start_scan)
            b_export = QPushButton("Exportar CSV")
            b_export.clicked.connect(self.export)
            row.addWidget(self.b_scan)
            row.addStretch()
            if not oui.has_database():
                b_oui = QPushButton("Descargar fabricantes")
                b_oui.setToolTip("Descarga la base OUI del IEEE para ver la marca de cada aparato.")
                b_oui.clicked.connect(self.update_oui)
                row.addWidget(b_oui)
                self.b_oui = b_oui
            row.addWidget(b_export)
            lay.addLayout(row)
            hint = QLabel("Doble clic en un dispositivo para ver el detalle, renombrarlo o revisar sus puertos.")
            hint.setStyleSheet("color: gray")
            lay.addWidget(hint)
            self.setCentralWidget(central)

        def showEvent(self, event) -> None:  # noqa: N802
            super().showEvent(event)
            if not getattr(self, "_started", False):
                self._started = True
                if not self.store.get_setting("notice_shown"):
                    QMessageBox.information(self, APP_NAME, NOTICE)
                    self.store.set_setting("notice_shown", "1")
                self.start_scan()

        def start_scan(self) -> None:
            self.b_scan.setEnabled(False)
            self.headline.setText("Escaneando tu red...")
            self.progress.setValue(0)
            self._thread = QThread(self)
            self._worker = ScanWorker()
            self._worker.moveToThread(self._thread)
            self._thread.started.connect(self._worker.run)
            self._worker.progress.connect(self.on_progress)
            self._worker.finished.connect(self.on_finished)
            self._worker.failed.connect(self.on_failed)
            self._worker.finished.connect(self._thread.quit)
            self._worker.failed.connect(self._thread.quit)
            self._thread.start()

        def on_progress(self, done: int, total: int) -> None:
            self.progress.setMaximum(total)
            self.progress.setValue(done)

        def on_failed(self, msg: str) -> None:
            self.b_scan.setEnabled(True)
            self.headline.setText("No se pudo escanear")
            self.subline.setText(msg)

        def on_finished(self, local: LocalNetwork, devices: list) -> None:
            self.local = local
            self.devices = sorted(
                self.store.record_scan(str(local.network), devices),
                key=lambda d: (not d.is_new, int(ipaddress.IPv4Address(d.ip or "0.0.0.0"))),
            )
            self.b_scan.setEnabled(True)
            self.progress.setValue(self.progress.maximum())
            self.refresh_table()

        def refresh_table(self) -> None:
            if not self.local:
                return
            network = str(self.local.network)
            # recargar alias / conocido desde la base sin perder la marca de "nuevo"
            fresh = {d.key: d for d in self.store.devices(network)}
            for d in self.devices:
                f = fresh.get(d.key)
                if f:
                    d.alias, d.known = f.alias, f.known
            new = sum(d.is_new for d in self.devices)
            text = f"Hay {len(self.devices)} dispositivos en tu wifi"
            text += f", {new} nuevo{'s' if new != 1 else ''}" if new else ""
            self.headline.setText(text)
            self.headline.setStyleSheet(f"color: {DANGER if new else ACCENT}")
            self.subline.setText(f"Red {network} · este equipo {self.local.ip}")

            self.table.setSortingEnabled(False)
            self.table.setRowCount(len(self.devices))
            for r, d in enumerate(self.devices):
                estado = "Nuevo" if d.is_new else ("Conocido" if d.known else "Desconocido")
                values = [d.display_name, d.vendor or "", d.ip or "", d.mac or "", estado]
                for c, v in enumerate(values):
                    item = SortItem(v)
                    item.setData(Qt.UserRole, d.key)
                    if c == 2 and d.ip:
                        item.setData(Qt.UserRole + 1, int(ipaddress.IPv4Address(d.ip)))
                    if c == 4:
                        item.setData(Qt.UserRole + 1, 0 if d.is_new else (2 if d.known else 1))
                    if c == 4 and d.is_new:
                        item.setForeground(QColor(DANGER))
                    elif c == 4 and not d.known:
                        item.setForeground(QColor(WARN))
                    self.table.setItem(r, c, item)
            self.table.setSortingEnabled(True)

        def open_device(self, row: int, _col: int) -> None:
            key = self.table.item(row, 0).data(Qt.UserRole)
            dev = next((d for d in self.devices if d.key == key), None)
            if dev and self.local:
                DeviceDialog(self, dev, str(self.local.network)).exec()

        def export(self) -> None:
            if not self.local:
                return
            path, _ = QFileDialog.getSaveFileName(self, "Exportar", "wifiquien.csv", "CSV (*.csv)")
            if path:
                n = self.store.export_csv(str(self.local.network), path)
                QMessageBox.information(self, APP_NAME, f"Exportados {n} dispositivos.")

        def update_oui(self) -> None:
            self.b_oui.setEnabled(False)
            self.b_oui.setText("Descargando...")
            QApplication.processEvents()
            try:
                n = oui.update_database()
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, f"No se pudo descargar: {exc}")
                self.b_oui.setEnabled(True)
                self.b_oui.setText("Descargar fabricantes")
                return
            self.b_oui.hide()
            QMessageBox.information(self, APP_NAME, f"Base de fabricantes lista ({n}). Vuelvo a escanear.")
            self.start_scan()

        def closeEvent(self, event) -> None:  # noqa: N802
            self.store.close()
            super().closeEvent(event)


def main() -> int:
    if not _HAS_QT:
        print("La ventana necesita PySide6. Instálalo con:  py -m pip install PySide6", file=sys.stderr)
        return 1
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    from pathlib import Path

    from PySide6.QtGui import QIcon

    icon = Path(__file__).parent / "data" / "wifiquien.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
