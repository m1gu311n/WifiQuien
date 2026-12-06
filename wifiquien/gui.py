"""Ventana de WifiQuién (PySide6).

Pestañas: Dispositivos · Alertas · Revisión del router · Aprender · Ajustes.
Con los avisos activados se queda en la bandeja del sistema, escanea cada cierto
tiempo y lanza una notificación cuando entra un aparato nuevo.
"""

from __future__ import annotations

import ipaddress
import json
import sys
from pathlib import Path

try:
    from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal, Slot
    from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QIcon
    from PySide6.QtWidgets import (
        QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame,
        QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox,
        QProgressBar, QPushButton, QScrollArea, QSystemTrayIcon, QTableWidget,
        QTableWidgetItem, QTabWidget, QTextBrowser, QTextEdit, QVBoxLayout, QWidget,
    )
except ImportError:  # pragma: no cover
    _HAS_QT = False
else:
    _HAS_QT = True

from wifiquien import (
    APP_NAME, __version__, classify, i18n, learn, monitor, oui, report,
    router_check, security, startup, upnp, wifi_quality, wol,
)
from wifiquien.i18n import t
from wifiquien.cli import NOTICE
from wifiquien.db import JOINED, LEFT, NEW, Store, StoredDevice
from wifiquien.net import LocalNetwork, detect
from wifiquien.ports import explain
from wifiquien.scanner import scan, scan_ports

ACCENT = "#14a39a"   # verde azulado: todo bien
DANGER = "#d64545"   # rojo: solo riesgos reales
WARN = "#d08c00"
MUTED = "gray"
ICON_FILE = Path(__file__).parent / "data" / "wifiquien.png"
STATUS_COLORS = {"ok": ACCENT, "ojo": WARN, "riesgo": DANGER, "manual": "#5b6b7a"}
STATUS_TEXT = {"ok": "Bien", "ojo": "Revisar", "riesgo": "Riesgo", "manual": "Compruébalo tú"}
INTERVALS = [(5, "5 minutos"), (15, "15 minutos"), (30, "30 minutos"), (60, "1 hora")]


def _ip_key(ip: str | None) -> int:
    try:
        return int(ipaddress.IPv4Address(ip or "0.0.0.0"))
    except ValueError:
        return 0


if _HAS_QT:

    # ------------------------------------------------------------------ hilos
    class _Worker(QObject):
        finished = Signal(object)
        failed = Signal(str)
        progress = Signal(int, int)

        def __init__(self, fn, *args, with_progress: bool = False):
            super().__init__()
            self.fn, self.args, self.with_progress = fn, args, with_progress

        def run(self) -> None:
            try:
                if self.with_progress:
                    result = self.fn(*self.args, progress=lambda d, t: self.progress.emit(d, t))
                else:
                    result = self.fn(*self.args)
                self.finished.emit(result)
            except Exception as exc:  # noqa: BLE001
                self.failed.emit(str(exc))

    class _Relay(QObject):
        """Vive en el hilo de la ventana: así los resultados siempre se procesan ahí
        (SQLite y Qt no se pueden usar desde el hilo del escaneo)."""

        def __init__(self, owner, on_done, on_fail, on_progress):
            super().__init__(owner)
            self.on_done, self.on_fail, self.on_progress = on_done, on_fail, on_progress

        @Slot(object)
        def done(self, result) -> None:
            self.on_done(result)
            self.deleteLater()

        @Slot(str)
        def fail(self, msg: str) -> None:
            if self.on_fail:
                self.on_fail(msg)
            self.deleteLater()

        @Slot(int, int)
        def progress(self, d: int, t: int) -> None:
            if self.on_progress:
                self.on_progress(d, t)

    def run_in_thread(owner: QObject, fn, *args, on_done, on_fail=None, on_progress=None) -> QThread:
        thread = QThread(owner)
        worker = _Worker(fn, *args, with_progress=on_progress is not None)
        relay = _Relay(owner, on_done, on_fail, on_progress)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(relay.done)
        worker.failed.connect(relay.fail)
        worker.progress.connect(relay.progress)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread._worker = worker  # que no lo recoja el recolector de basura
        thread.start()
        return thread

    def _scan_job(progress=None):
        local = detect()
        return local, scan(local, progress=progress)

    class SortItem(QTableWidgetItem):
        """Ordena por la clave guardada en UserRole+1 (IP numérica, nuevos primero)."""

        def __lt__(self, other: QTableWidgetItem) -> bool:
            a, b = self.data(Qt.UserRole + 1), other.data(Qt.UserRole + 1)
            if a is not None and b is not None:
                return a < b
            return super().__lt__(other)

    def _title(text: str, size: int = 16) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(QFont(lbl.font().family(), size, QFont.Bold))
        return lbl

    def _muted(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {MUTED}")
        return lbl

    # --------------------------------------------------------- detalle aparato
    class DeviceDialog(QDialog):
        def __init__(self, main: "MainWindow", device: StoredDevice):
            super().__init__(main)
            self.main, self.device = main, device
            self.network = device.network
            self.setWindowTitle(device.display_name)
            self.setMinimumWidth(500)

            lay = QVBoxLayout(self)
            lay.addWidget(_title(f"{classify.icon(device.device_type)}  {device.display_name}"))
            form = QFormLayout()
            for k, v in [("IP", device.ip or "—"), ("MAC", device.mac or "—"),
                         ("Fabricante", device.vendor or "—"), ("Nombre en la red", device.hostname or "—"),
                         ("Visto por primera vez", device.first_seen.replace("T", " ")),
                         ("Visto por última vez", device.seen_ago),
                         ("Estado", "Conocido" if device.known else "Desconocido")]:
                form.addRow(f"<b>{k}:</b>", QLabel(v))
            self.type_box = QComboBox()
            self.type_box.addItem(f"Automático ({classify.label(device.auto_type)})", None)
            for type_id, (icon, name) in classify.TYPES.items():
                self.type_box.addItem(f"{icon}  {name}", type_id)
            if device.user_type:
                self.type_box.setCurrentIndex(max(0, self.type_box.findData(device.user_type)))
            self.type_box.currentIndexChanged.connect(self.change_type)
            form.addRow("<b>Tipo:</b>", self.type_box)
            lay.addLayout(form)

            if device.private_mac:
                lay.addWidget(_muted("Este aparato usa una MAC privada (aleatoria). Es normal en móviles y "
                                     "portátiles modernos; por eso no se sabe el fabricante."))
            if device.is_camera:
                cam = _muted("📷 Parece una cámara. Recuerda: solo debes mirar las cámaras que sean tuyas "
                             "o de una red en la que tengas permiso. Si no la reconoces, cambia la "
                             "contraseña del wifi y revisa quién la ha puesto.")
                cam.setStyleSheet(f"color: {WARN}; font-weight: bold")
                lay.addWidget(cam)

            self.ports_box = QTextEdit(readOnly=True)
            self.ports_box.setPlaceholderText("Pulsa «Revisar puertos» para ver qué servicios tiene abiertos.")
            self.ports_box.setMinimumHeight(150)
            lay.addWidget(self.ports_box)
            if device.open_ports is not None:
                self.show_ports(device.open_ports, save=False)

            row = QHBoxLayout()
            b_rename = QPushButton("Renombrar")
            b_rename.clicked.connect(self.rename)
            self.b_known = QPushButton()
            self.b_known.clicked.connect(self.toggle_known)
            self._known_text()
            self.b_ports = QPushButton("Revisar puertos")
            self.b_ports.clicked.connect(self.check_ports)
            buttons = [b_rename, self.b_known, self.b_ports]
            if device.mac:
                self.b_wake = QPushButton("Despertar (WoL)")
                self.b_wake.setToolTip("Enviar un paquete mágico de Wake-on-LAN para encender este equipo. "
                                       "Solo funciona si el equipo lo tiene activado y suele ir por cable.")
                self.b_wake.clicked.connect(self.wake_device)
                buttons.append(self.b_wake)
            for b in buttons:
                row.addWidget(b)
            lay.addLayout(row)

        def wake_device(self) -> None:
            try:
                wol.wake(self.device.mac)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, APP_NAME, f"No se pudo enviar: {exc}")
                return
            QMessageBox.information(
                self, APP_NAME,
                "Paquete de encendido enviado. Si el equipo tiene Wake-on-LAN activado (en la BIOS y en "
                "la tarjeta de red) y está conectado por cable, debería encenderse en unos segundos.")

        def _known_text(self) -> None:
            self.b_known.setText("Marcar como desconocido" if self.device.known else "Marcar como conocido")

        def change_type(self) -> None:
            self.main.store.set_type(self.network, self.device.key, self.type_box.currentData())
            self.main.reload_devices()

        def rename(self) -> None:
            name, ok = QInputDialog.getText(self, "Renombrar", "Nombre:", text=self.device.alias or "")
            if ok:
                self.main.store.rename(self.network, self.device.key, name.strip())
                self.main.reload_devices()
                self.setWindowTitle(name.strip() or self.device.display_name)

        def toggle_known(self) -> None:
            self.device.known = not self.device.known
            self.main.store.set_known(self.network, self.device.key, self.device.known)
            self._known_text()
            self.main.reload_devices()

        def check_ports(self) -> None:
            self.b_ports.setEnabled(False)
            self.ports_box.setPlainText("Revisando...")
            self._thread = run_in_thread(self, scan_ports, self.device.ip, on_done=self.show_ports)

        def show_ports(self, ports: list[int], save: bool = True) -> None:
            self.b_ports.setEnabled(True)
            if save:
                self.main.store.set_ports(self.network, self.device.key, ports)
                self.main.reload_devices()
            if not ports:
                self.ports_box.setHtml(f"<p style='color:{ACCENT}'>No hay puertos comunes abiertos. Bien.</p>")
                return
            colors = {"ok": ACCENT, "ojo": WARN, "riesgo": DANGER}
            html = []
            for p in ports:
                name, text, risk = explain(p)
                html.append(f"<p><b style='color:{colors[risk]}'>{p} · {name}</b>: {text}</p>")
            self.ports_box.setHtml("".join(html))

    # ---------------------------------------------------------- pestañas
    class DevicesTab(QWidget):
        COLS = ["Tipo", "Nombre", "Fabricante", "IP", "MAC", "Estado"]

        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            lay = QVBoxLayout(self)
            self.headline = _title("Preparando el escaneo...", 22)
            self.subline = _muted("")
            lay.addWidget(self.headline)
            lay.addWidget(self.subline)
            self.progress = QProgressBar()
            self.progress.setTextVisible(False)
            self.progress.setMaximumHeight(6)
            lay.addWidget(self.progress)

            self.table = QTableWidget(0, len(self.COLS))
            self.table.setHorizontalHeaderLabels(self.COLS)
            header = self.table.horizontalHeader()
            header.setSectionResizeMode(QHeaderView.Stretch)
            header.setSectionResizeMode(0, QHeaderView.Fixed)
            self.table.setColumnWidth(0, 190)
            self.table.verticalHeader().setVisible(False)
            self.table.setEditTriggers(QTableWidget.NoEditTriggers)
            self.table.setSelectionBehavior(QTableWidget.SelectRows)
            self.table.setSortingEnabled(True)
            self.table.sortByColumn(3, Qt.AscendingOrder)
            self.table.cellDoubleClicked.connect(self.open_device)
            lay.addWidget(self.table)

            row = QHBoxLayout()
            self.b_scan = QPushButton("Escanear ahora")
            self.b_scan.setStyleSheet(f"background:{ACCENT}; color:white; padding:8px 18px; font-weight:bold")
            self.b_scan.clicked.connect(main.start_scan)
            b_report = QPushButton("Guardar informe HTML")
            b_report.setToolTip("Genera una página con el estado de tu red para entregar una práctica o guardarla.")
            b_report.clicked.connect(main.save_report)
            b_export = QPushButton("Exportar CSV")
            b_export.clicked.connect(main.export)
            row.addWidget(self.b_scan)
            row.addStretch()
            row.addWidget(b_report)
            row.addWidget(b_export)
            lay.addLayout(row)
            lay.addWidget(_muted("Doble clic en un dispositivo para ver el detalle, cambiar su tipo, "
                                 "renombrarlo o revisar sus puertos."))

        def set_scanning(self, scanning: bool) -> None:
            self.b_scan.setEnabled(not scanning)
            if scanning:
                self.headline.setText("Escaneando tu red...")
                self.headline.setStyleSheet("")
                self.progress.setValue(0)

        def on_progress(self, done: int, total: int) -> None:
            self.progress.setMaximum(total)
            self.progress.setValue(done)

        def show_error(self, msg: str) -> None:
            self.headline.setText("No se pudo escanear")
            self.subline.setText(msg)

        def render_devices(self, local: LocalNetwork, devices: list[StoredDevice], last_scan: str | None) -> None:
            new = sum(d.is_new for d in devices)
            unknown = sum(not d.known for d in devices)
            text = f"Hay {len(devices)} dispositivos en tu wifi"
            text += f", {new} nuevo{'s' if new != 1 else ''}" if new else ""
            self.headline.setText(text)
            self.headline.setStyleSheet(f"color: {DANGER if new else (WARN if unknown else ACCENT)}")
            when = f" · último escaneo {last_scan[11:16]}" if last_scan else ""
            self.subline.setText(f"Red {local.network} · este equipo {local.ip}{when}")
            self.progress.setValue(self.progress.maximum())

            self.table.setSortingEnabled(False)
            self.table.setRowCount(len(devices))
            for r, d in enumerate(devices):
                estado = "Nuevo" if d.is_new else ("Conocido" if d.known else "Desconocido")
                values = [f"{classify.icon(d.device_type)}  {classify.label(d.device_type)}",
                          d.display_name, d.vendor or "", d.ip or "", d.mac or "", estado]
                for c, v in enumerate(values):
                    item = SortItem(v)
                    item.setData(Qt.UserRole, d.key)
                    if c == 3:
                        item.setData(Qt.UserRole + 1, _ip_key(d.ip))
                    if c == 5:
                        item.setData(Qt.UserRole + 1, 0 if d.is_new else (2 if d.known else 1))
                        if d.is_new:
                            item.setForeground(QColor(DANGER))
                        elif not d.known:
                            item.setForeground(QColor(WARN))
                    if d.is_camera and c == 0:
                        item.setForeground(QColor(WARN))
                        item.setToolTip("Parece una cámara. Míralas solo en redes tuyas o con permiso.")
                    self.table.setItem(r, c, item)
            self.table.setSortingEnabled(True)

        def open_device(self, row: int, _col: int) -> None:
            key = self.table.item(row, 0).data(Qt.UserRole)
            dev = next((d for d in self.main.devices if d.key == key), None)
            if dev:
                DeviceDialog(self.main, dev).exec()

    class AlertsTab(QWidget):
        KIND_TEXT = {NEW: ("Nuevo aparato", DANGER), JOINED: ("Se ha conectado", None), LEFT: ("Se ha ido", MUTED)}

        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            lay = QVBoxLayout(self)
            lay.addWidget(_title("Historial de tu red"))
            lay.addWidget(_muted("Aquí queda apuntado cada aparato que entra o sale de tu wifi entre un escaneo y otro. "
                                 "Activa los avisos en Ajustes para que WifiQuién lo vigile solo."))
            self.empty = _muted("Todavía no hay nada. Aparecerán cambios a partir del segundo escaneo.")
            lay.addWidget(self.empty)
            self.table = QTableWidget(0, 4)
            self.table.setHorizontalHeaderLabels(["Cuándo", "Qué pasó", "Aparato", "IP"])
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self.table.verticalHeader().setVisible(False)
            self.table.setEditTriggers(QTableWidget.NoEditTriggers)
            lay.addWidget(self.table)

        def refresh(self, network: str) -> None:
            events = self.main.store.events(network)
            self.empty.setVisible(not events)
            self.table.setRowCount(len(events))
            for r, e in enumerate(events):
                text, color = self.KIND_TEXT.get(e.kind, (e.kind, None))
                cells = [e.at.replace("T", " ")[:16], text,
                         f"{classify.icon(e.device_type)}  {e.name}", e.ip or ""]
                for c, v in enumerate(cells):
                    item = QTableWidgetItem(v)
                    if color and c == 1:
                        item.setForeground(QColor(color))
                    self.table.setItem(r, c, item)

    class RouterTab(QWidget):
        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            self.checks: list[router_check.Check] = []
            lay = QVBoxLayout(self)
            lay.addWidget(_title("Revisión del router"))
            lay.addWidget(_muted("WifiQuién mira tu router desde fuera, sin tocar nada ni probar contraseñas. "
                                 "Lo que no se puede comprobar así te lo explica para que lo hagas tú."))
            row = QHBoxLayout()
            self.b_run = QPushButton("Revisar mi router")
            self.b_run.setStyleSheet(f"background:{ACCENT}; color:white; padding:8px 18px; font-weight:bold")
            self.b_run.clicked.connect(self.run)
            self.summary = QLabel("")
            row.addWidget(self.b_run)
            row.addWidget(self.summary, 1)
            lay.addLayout(row)
            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setFrameShape(QFrame.NoFrame)
            lay.addWidget(self.scroll, 1)

        def done_ids(self) -> set[str]:
            return set(json.loads(self.main.store.get_setting("router_done", "[]")))

        def run(self) -> None:
            self.b_run.setEnabled(False)
            self.summary.setText("Revisando...")
            local_ip = self.main.local.ip if self.main.local else None
            self._thread = run_in_thread(self, router_check.gather, local_ip,
                                         on_done=self.show_results, on_fail=self.fail)

        def fail(self, msg: str) -> None:
            self.b_run.setEnabled(True)
            self.summary.setText(f"No se pudo revisar: {msg}")

        def show_results(self, facts: router_check.RouterFacts) -> None:
            self.b_run.setEnabled(True)
            self.main.router_facts = facts
            if facts.gateway and self.main.local:
                self.main.store.set_ports(str(self.main.local.network), facts.gateway, facts.open_ports)
                self.main.reload_devices()
            self.checks = router_check.run_checks(facts)
            self.render_checks()
            self.main.learn_tab.refresh()

        def render_checks(self) -> None:
            done = self.done_ids()
            box = QWidget()
            lay = QVBoxLayout(box)
            for c in self.checks:
                lay.addWidget(self._card(c, c.id in done))
            lay.addStretch()
            self.scroll.setWidget(box)
            s = router_check.summary(self.checks, done)
            self.summary.setText(
                f"<span style='color:{ACCENT}'><b>{s['ok']}</b> bien</span> · "
                f"<span style='color:{WARN}'><b>{s['ojo']}</b> a revisar</span> · "
                f"<span style='color:{DANGER}'><b>{s['riesgo']}</b> riesgo</span> · "
                f"<b>{s['manual']}</b> por comprobar tú")

        def _card(self, c: router_check.Check, done: bool) -> QFrame:
            frame = QFrame()
            frame.setFrameShape(QFrame.StyledPanel)
            color = ACCENT if done else STATUS_COLORS[c.status]
            frame.setStyleSheet(f"QFrame {{ border-left: 5px solid {color}; }} QLabel {{ border: none; }}")
            lay = QVBoxLayout(frame)
            status = "Hecho" if done else STATUS_TEXT[c.status]
            lay.addWidget(QLabel(f"<b>{c.title}</b> &nbsp; <span style='color:{color}'>{status}</span>"))
            detail = QLabel(c.detail)
            detail.setWordWrap(True)
            lay.addWidget(detail)
            if c.fix:
                prefix = "Consejo" if c.status == router_check.OK else "Cómo arreglarlo"
                fix = QLabel(f"<i>{prefix}:</i> {c.fix}")
                fix.setWordWrap(True)
                lay.addWidget(fix)
            if c.status == router_check.MANUAL:
                cb = QCheckBox("Ya lo he comprobado")
                cb.setChecked(done)
                cb.toggled.connect(lambda checked, cid=c.id: self.toggle(cid, checked))
                lay.addWidget(cb)
            return frame

        def toggle(self, check_id: str, checked: bool) -> None:
            done = self.done_ids()
            done.add(check_id) if checked else done.discard(check_id)
            self.main.store.set_setting("router_done", json.dumps(sorted(done)))
            QTimer.singleShot(0, self.render_checks)

    class QuizDialog(QDialog):
        """Test de repaso: una pregunta cada vez, con corrección y explicación."""

        def __init__(self, parent):
            super().__init__(parent)
            self.setWindowTitle("Test · Aprender")
            self.setMinimumWidth(560)
            self.questions = learn.quiz()
            self.index = 0
            self.score = 0
            self.answered = False

            lay = QVBoxLayout(self)
            self.counter = _muted("")
            lay.addWidget(self.counter)
            self.question = _title("", 15)
            self.question.setWordWrap(True)
            lay.addWidget(self.question)

            self.option_box = QWidget()
            self.option_layout = QVBoxLayout(self.option_box)
            lay.addWidget(self.option_box)

            self.feedback = QLabel("")
            self.feedback.setWordWrap(True)
            lay.addWidget(self.feedback)
            lay.addStretch()

            nav = QHBoxLayout()
            nav.addStretch()
            self.b_next = QPushButton("Comprobar")
            self.b_next.setStyleSheet(f"background:{ACCENT}; color:white; padding:6px 16px; font-weight:bold")
            self.b_next.clicked.connect(self.on_next)
            nav.addWidget(self.b_next)
            lay.addLayout(nav)
            self.buttons: list[QPushButton] = []
            self.show_question()

        def show_question(self) -> None:
            self.answered = False
            self.feedback.setText("")
            while self.option_layout.count():
                item = self.option_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            self.buttons = []
            q = self.questions[self.index]
            self.counter.setText(f"Pregunta {self.index + 1} de {len(self.questions)} · aciertos: {self.score}")
            self.question.setText(q.text)
            for i, opt in enumerate(q.options):
                b = QPushButton(opt)
                b.setStyleSheet("text-align:left; padding:8px")
                b.clicked.connect(lambda _=False, idx=i: self.choose(idx))
                self.option_layout.addWidget(b)
                self.buttons.append(b)
            self.b_next.setEnabled(False)
            self.b_next.setText("Comprobar")
            self.selected = None

        def choose(self, idx: int) -> None:
            if self.answered:
                return
            self.selected = idx
            for i, b in enumerate(self.buttons):
                b.setStyleSheet("text-align:left; padding:8px" +
                                (f"; border:2px solid {ACCENT}" if i == idx else ""))
            self.b_next.setEnabled(True)

        def on_next(self) -> None:
            if not self.answered:
                self.reveal()
            else:
                self.index += 1
                if self.index >= len(self.questions):
                    self.finish()
                else:
                    self.show_question()

        def reveal(self) -> None:
            self.answered = True
            q = self.questions[self.index]
            if self.selected == q.correct:
                self.score += 1
            for i, b in enumerate(self.buttons):
                b.setEnabled(False)
                if i == q.correct:
                    b.setStyleSheet(f"text-align:left; padding:8px; background:{ACCENT}; color:white")
                elif i == self.selected:
                    b.setStyleSheet(f"text-align:left; padding:8px; background:{DANGER}; color:white")
            ok = self.selected == q.correct
            head = "✅ Correcto. " if ok else "❌ No era esa. "
            color = ACCENT if ok else DANGER
            self.feedback.setText(f"<span style='color:{color}'><b>{head}</b></span>{q.why}")
            self.b_next.setText("Terminar" if self.index == len(self.questions) - 1 else "Siguiente →")

        def finish(self) -> None:
            total = len(self.questions)
            self.question.setText(f"Has acertado {self.score} de {total}.")
            self.counter.setText("")
            while self.option_layout.count():
                item = self.option_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            if self.score == total:
                msg = "¡Perfecto! Te sabes la red al dedillo."
            elif self.score >= total * 0.6:
                msg = "Muy bien. Repasa las fichas de lo que has fallado y lo clavas."
            else:
                msg = "Repasa las fichas de la pestaña Aprender y vuelve a intentarlo."
            self.feedback.setText(msg)
            self.b_next.setText("Cerrar")
            self.b_next.clicked.disconnect()
            self.b_next.clicked.connect(self.accept)
            self.b_next.setEnabled(True)

    class LearnTab(QWidget):
        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            self.index = 0
            self.cards: list[learn.Card] = []
            lay = QVBoxLayout(self)
            top = QHBoxLayout()
            top.addWidget(_title("Aprender"))
            top.addStretch()
            self.counter = QLabel("")
            top.addWidget(self.counter)
            lay.addLayout(top)
            self.browser = QTextBrowser()
            self.browser.setOpenExternalLinks(False)
            lay.addWidget(self.browser, 1)

            cmd = QFrame()
            cmd.setFrameShape(QFrame.StyledPanel)
            cl = QVBoxLayout(cmd)
            cl.addWidget(QLabel("<b>Pruébalo tú</b> — abre PowerShell o una terminal y escribe:"))
            crow = QHBoxLayout()
            self.cmd_label = QLabel("")
            self.cmd_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.cmd_label.setStyleSheet("font-family: Consolas, monospace; font-size: 13px;")
            b_copy = QPushButton("Copiar")
            b_copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.cmd_label.text()))
            crow.addWidget(self.cmd_label, 1)
            crow.addWidget(b_copy)
            cl.addLayout(crow)
            self.cmd_hint = _muted("")
            cl.addWidget(self.cmd_hint)
            lay.addWidget(cmd)

            nav = QHBoxLayout()
            self.b_prev = QPushButton("← Anterior")
            self.b_next = QPushButton("Siguiente →")
            self.b_prev.clicked.connect(lambda: self.go(-1))
            self.b_next.clicked.connect(lambda: self.go(1))
            b_quiz = QPushButton("Hacer el test")
            b_quiz.setStyleSheet(f"background:{ACCENT}; color:white; padding:6px 16px; font-weight:bold")
            b_quiz.clicked.connect(lambda: QuizDialog(self).exec())
            nav.addWidget(self.b_prev)
            nav.addStretch()
            nav.addWidget(b_quiz)
            nav.addStretch()
            nav.addWidget(self.b_next)
            lay.addLayout(nav)
            self.refresh()

        def refresh(self) -> None:
            self.cards = learn.cards(self.main.learn_context())
            self.index = min(self.index, len(self.cards) - 1)
            self.show_card()

        def go(self, step: int) -> None:
            self.index = max(0, min(len(self.cards) - 1, self.index + step))
            self.show_card()

        def show_card(self) -> None:
            card = self.cards[self.index]
            self.browser.setHtml(f"<h2>{card.title}</h2>{card.body}")
            self.cmd_label.setText(card.command)
            self.cmd_hint.setText(card.command_hint)
            self.counter.setText(f"Ficha {self.index + 1} de {len(self.cards)}")
            self.b_prev.setEnabled(self.index > 0)
            self.b_next.setEnabled(self.index < len(self.cards) - 1)

    class WifiQualityTab(QWidget):
        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            lay = QVBoxLayout(self)
            lay.addWidget(_title("Calidad del wifi"))
            lay.addWidget(_muted("Mira la señal, la banda y el canal de tu wifi, y qué redes vecinas compiten "
                                 "por el mismo canal. Todo se lee de tu propia conexión, sin tocar nada."))
            self.headline = _title("", 18)
            self.headline.setWordWrap(True)
            lay.addWidget(self.headline)
            self.browser = QTextBrowser()
            lay.addWidget(self.browser, 1)
            row = QHBoxLayout()
            self.b_check = QPushButton("Comprobar wifi")
            self.b_check.setStyleSheet(f"background:{ACCENT}; color:white; padding:8px 18px; font-weight:bold")
            self.b_check.clicked.connect(self.run)
            row.addWidget(self.b_check)
            row.addStretch()
            lay.addLayout(row)

        def run(self) -> None:
            self.b_check.setEnabled(False)
            self.headline.setText("Mirando tu wifi...")
            self._thread = run_in_thread(self, wifi_quality.status, on_done=self.show_status,
                                         on_fail=self.fail)

        def fail(self, msg: str) -> None:
            self.b_check.setEnabled(True)
            self.headline.setText("No se pudo medir el wifi")
            self.browser.setPlainText(msg)

        def show_status(self, st: wifi_quality.WifiStatus) -> None:
            self.b_check.setEnabled(True)
            self.main.wifi_status = st
            if not st.connected:
                self.headline.setStyleSheet(f"color: {MUTED}")
                self.headline.setText("No estás conectado por wifi")
                self.browser.setHtml("<p>" + "</p><p>".join(wifi_quality.advice(st)) + "</p>")
                return
            words = wifi_quality.signal_words(st.signal)
            color = ACCENT if (st.signal or 0) >= 50 else (WARN if (st.signal or 0) >= 30 else DANGER)
            self.headline.setStyleSheet(f"color: {color}")
            self.headline.setText(f"{st.ssid} · señal {words} ({st.signal}%)")
            parts = [f"<p><b>Banda:</b> {st.band or '—'} &nbsp; <b>Canal:</b> {st.channel or '—'}"]
            if st.rx_mbps:
                parts.append(f" &nbsp; <b>Velocidad de enlace:</b> {st.rx_mbps} Mbps")
            parts.append("</p>")
            parts.append(f"<p><b>{len(st.neighbors)}</b> redes vecinas detectadas, "
                         f"<b>{len(st.same_channel)}</b> en tu mismo canal.</p>")
            tips = wifi_quality.advice(st)
            if tips:
                parts.append("<h3>Consejos</h3><ul>" + "".join(f"<li>{x}</li>" for x in tips) + "</ul>")
            self.browser.setHtml("".join(parts))

    class OutagesTab(QWidget):
        SCOPE_TEXT = {"internet": ("Se cortó Internet", WARN), "red": ("Se cortó la red", DANGER)}

        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            lay = QVBoxLayout(self)
            lay.addWidget(_title("Cortes"))
            lay.addWidget(_muted("¿Va el wifi? ¿Va Internet? Comprueba la conexión y deja apuntados los cortes, "
                                 "distinguiendo un fallo de tu red de uno de la operadora."))
            notice = _muted("Aviso: para saber si hay Internet se envía un ping a un servidor de fuera "
                            "(1.1.1.1 de Cloudflare). Es lo único que sale a Internet, y solo cuando tú lo pides "
                            "o activas la vigilancia en Ajustes.")
            notice.setStyleSheet(f"color: {WARN}")
            lay.addWidget(notice)
            self.status = _title("", 16)
            self.status.setWordWrap(True)
            lay.addWidget(self.status)
            self.table = QTableWidget(0, 3)
            self.table.setHorizontalHeaderLabels(["Qué pasó", "Empezó", "Duró / sigue"])
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self.table.verticalHeader().setVisible(False)
            self.table.setEditTriggers(QTableWidget.NoEditTriggers)
            lay.addWidget(self.table, 1)
            row = QHBoxLayout()
            self.b_check = QPushButton("Comprobar conexión")
            self.b_check.setStyleSheet(f"background:{ACCENT}; color:white; padding:8px 18px; font-weight:bold")
            self.b_check.clicked.connect(self.run)
            row.addWidget(self.b_check)
            row.addStretch()
            lay.addLayout(row)

        def run(self) -> None:
            self.b_check.setEnabled(False)
            self.status.setText("Comprobando...")
            gw = self.main.gateway_ip()
            self._thread = run_in_thread(self, monitor.check, gw, on_done=self.show_state, on_fail=self.fail)

        def fail(self, msg: str) -> None:
            self.b_check.setEnabled(True)
            self.status.setText(f"No se pudo comprobar: {msg}")

        def show_state(self, state: monitor.ConnState) -> None:
            self.b_check.setEnabled(True)
            color = {monitor.OK: ACCENT, monitor.NO_INTERNET: WARN, monitor.NO_RED: DANGER}[state.status]
            self.status.setStyleSheet(f"color: {color}")
            self.status.setText(state.text)
            if self.main.local:
                self.main.store.record_connectivity(str(self.main.local.network), state.status)
                self.refresh()

        def refresh(self) -> None:
            if not self.main.local:
                return
            outs = self.main.store.outages(str(self.main.local.network))
            self.table.setRowCount(len(outs))
            for r, o in enumerate(outs):
                text, color = self.SCOPE_TEXT.get(o.scope, (o.scope, None))
                from wifiquien.db import _minutes_between
                from wifiquien.util import ago
                dur = f"sigue (desde {ago(o.started_at)})" if o.ongoing \
                    else _minutes_between(o.started_at, o.ended_at)
                cells = [text, o.started_at.replace("T", " ")[:16], dur]
                for c, v in enumerate(cells):
                    item = QTableWidgetItem(v)
                    if color and c == 0:
                        item.setForeground(QColor(color))
                    self.table.setItem(r, c, item)

    class SecurityTab(QWidget):
        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            lay = QVBoxLayout(self)
            lay.addWidget(_title("Seguridad"))
            lay.addWidget(_muted("WifiQuién vigila señales de que alguien suplante a tu router (la MAC del router "
                                 "cambia, o dos aparatos comparten MAC). Solo observa el escaneo; no ataca ni "
                                 "prueba nada. Las alertas aparecen aquí tras cada escaneo."))
            self.empty = _muted("Sin alertas por ahora. Buena señal.")
            lay.addWidget(self.empty)
            self.browser = QTextBrowser()
            lay.addWidget(self.browser, 1)
            row = QHBoxLayout()
            self.b_trust = QPushButton("He cambiado de router (confiar en el actual)")
            self.b_trust.setToolTip("Si has cambiado de router a propósito, guarda su MAC como de confianza "
                                    "para dejar de avisarte del cambio.")
            self.b_trust.clicked.connect(self.trust)
            row.addWidget(self.b_trust)
            row.addStretch()
            lay.addLayout(row)

        def refresh(self) -> None:
            if not self.main.local:
                return
            alerts = self.main.store.sec_alerts(str(self.main.local.network))
            self.empty.setVisible(not alerts)
            self.browser.setVisible(bool(alerts))
            if not alerts:
                return
            from wifiquien.util import ago
            html = []
            for a in alerts:
                color = DANGER if "suplant" in a.detail.lower() or "cambiado" in a.kind else WARN
                html.append(f"<p style='border-left:4px solid {color}; padding-left:8px'>"
                            f"<b>{ago(a.at)}</b><br>{a.detail}</p>")
            self.browser.setHtml("".join(html))

        def trust(self) -> None:
            gw = next((d for d in self.main.devices if d.is_gateway), None)
            if not self.main.local or not gw or not gw.mac:
                QMessageBox.information(self, APP_NAME, "Aún no sé cuál es tu router. Haz un escaneo primero.")
                return
            security.trust_current_gateway(self.main.store, str(self.main.local.network), gw.mac)
            QMessageBox.information(self, APP_NAME, "Hecho. Guardada la MAC del router actual como de confianza.")

    class SettingsTab(QWidget):
        def __init__(self, main: "MainWindow"):
            super().__init__()
            self.main = main
            store = main.store
            lay = QVBoxLayout(self)
            lay.addWidget(_title("Ajustes"))

            lay.addWidget(QLabel("<b>Avisos</b>"))
            self.cb_alerts = QCheckBox("Avisarme cuando entre un aparato nuevo en mi wifi")
            self.cb_alerts.setChecked(store.get_setting("alerts", "0") == "1")
            self.cb_alerts.toggled.connect(self.save)
            lay.addWidget(self.cb_alerts)
            lay.addWidget(_muted("Al cerrar la ventana, WifiQuién se queda en la bandeja del sistema "
                                 "(junto al reloj) y escanea solo."))
            row = QHBoxLayout()
            row.addWidget(QLabel("Escanear cada:"))
            self.interval = QComboBox()
            for minutes, text in INTERVALS:
                self.interval.addItem(text, minutes)
            current = int(store.get_setting("interval", "15"))
            self.interval.setCurrentIndex(max(0, self.interval.findData(current)))
            self.interval.currentIndexChanged.connect(self.save)
            row.addWidget(self.interval)
            row.addStretch()
            lay.addLayout(row)
            self.cb_startup = QCheckBox("Abrir WifiQuién al iniciar Windows (en la bandeja)")
            self.cb_startup.setVisible(startup.SUPPORTED)
            self.cb_startup.setChecked(startup.is_enabled())
            self.cb_startup.toggled.connect(self.toggle_startup)
            lay.addWidget(self.cb_startup)
            self.cb_monitor = QCheckBox("Vigilar los cortes de Internet y de la red")
            self.cb_monitor.setChecked(store.get_setting("monitor", "0") == "1")
            self.cb_monitor.toggled.connect(self.save)
            lay.addWidget(self.cb_monitor)
            lay.addWidget(_muted("Al vigilar los cortes, en cada escaneo se hace un ping a 1.1.1.1 (Cloudflare) "
                                 "para saber si Internet funciona. Es lo único que WifiQuién envía fuera."))

            lay.addSpacing(16)
            lay.addWidget(QLabel("<b>Idioma</b>"))
            lrow = QHBoxLayout()
            lrow.addWidget(QLabel("Idioma:"))
            self.lang = QComboBox()
            self.lang.addItem("Español", "es")
            self.lang.addItem("English", "en")
            self.lang.setCurrentIndex(0 if i18n.language() == "es" else 1)
            self.lang.currentIndexChanged.connect(self.change_language)
            lrow.addWidget(self.lang)
            lrow.addStretch()
            lay.addLayout(lrow)

            lay.addSpacing(16)
            lay.addWidget(QLabel("<b>Datos</b>"))
            row2 = QHBoxLayout()
            b_oui = QPushButton("Actualizar base de fabricantes")
            b_oui.setToolTip("Descarga la base OUI del IEEE para reconocer la marca de cada aparato.")
            b_oui.clicked.connect(main.update_oui)
            b_export = QPushButton("Exportar CSV")
            b_export.clicked.connect(main.export)
            row2.addWidget(b_oui)
            row2.addWidget(b_export)
            row2.addStretch()
            lay.addLayout(row2)
            lay.addWidget(_muted("Todo se guarda solo en este ordenador. WifiQuién no tiene servidor, "
                                 "no tiene cuentas y no envía nada a Internet (salvo la descarga de "
                                 "la base de fabricantes cuando tú la pides)."))

            lay.addStretch()
            lay.addWidget(_muted(f"{APP_NAME} {__version__} (beta) · Código abierto, licencia MIT. "
                                 "Úsalo solo en redes tuyas o con permiso de su dueño."))

        def save(self) -> None:
            self.main.store.set_setting("alerts", "1" if self.cb_alerts.isChecked() else "0")
            self.main.store.set_setting("interval", str(self.interval.currentData()))
            self.main.store.set_setting("monitor", "1" if self.cb_monitor.isChecked() else "0")
            self.main.apply_alert_settings()

        def change_language(self) -> None:
            lang = self.lang.currentData()
            i18n.set_language(lang)
            self.main.store.set_setting("language", lang)
            self.main.retranslate()

        def toggle_startup(self, enabled: bool) -> None:
            try:
                startup.set_enabled(enabled)
            except OSError as exc:
                QMessageBox.warning(self, APP_NAME, f"No se pudo cambiar: {exc}")
            if enabled and not self.cb_alerts.isChecked():
                self.cb_alerts.setChecked(True)

    # ------------------------------------------------------------ ventana
    class MainWindow(QMainWindow):
        def __init__(self, minimized: bool = False) -> None:
            super().__init__()
            self.store = Store()
            i18n.set_language(self.store.get_setting("language", "es"))
            self.local: LocalNetwork | None = None
            self.devices: list[StoredDevice] = []
            self.router_facts: router_check.RouterFacts | None = None
            self.wifi_status: wifi_quality.WifiStatus | None = None
            self.scanning = False
            self._quitting = False
            self._start_minimized = minimized
            self.setWindowTitle(f"{APP_NAME} {__version__} (beta)")
            self.resize(960, 640)

            self.tabs = QTabWidget()
            self.devices_tab = DevicesTab(self)
            self.alerts_tab = AlertsTab(self)
            self.wifi_tab = WifiQualityTab(self)
            self.outages_tab = OutagesTab(self)
            self.security_tab = SecurityTab(self)
            self.router_tab = RouterTab(self)
            self.learn_tab = LearnTab(self)
            self.settings_tab = SettingsTab(self)
            self._tabs = [
                (self.devices_tab, "Dispositivos"), (self.alerts_tab, "Alertas"),
                (self.wifi_tab, "Calidad del wifi"), (self.outages_tab, "Cortes"),
                (self.security_tab, "Seguridad"), (self.router_tab, "Revisión del router"),
                (self.learn_tab, "Aprender"), (self.settings_tab, "Ajustes"),
            ]
            for widget, name in self._tabs:
                self.tabs.addTab(widget, t(name))
            self.setCentralWidget(self.tabs)

            self.timer = QTimer(self)
            self.timer.timeout.connect(lambda: self.start_scan(background=True))
            self._setup_tray()
            self.apply_alert_settings()

        # bandeja del sistema
        def _setup_tray(self) -> None:
            self.tray = None
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return
            self.tray = QSystemTrayIcon(self.windowIcon() if not ICON_FILE.exists() else QIcon(str(ICON_FILE)), self)
            self.tray.setToolTip(APP_NAME)
            menu = QMenu()
            for text, fn in [("Abrir WifiQuién", self.show_window), ("Escanear ahora", self.start_scan),
                             (None, None), ("Salir", self.quit_app)]:
                if text is None:
                    menu.addSeparator()
                    continue
                act = QAction(text, menu)
                act.triggered.connect(fn)
                menu.addAction(act)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(
                lambda reason: self.show_window() if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
            self.tray.messageClicked.connect(self.show_alerts)
            self._tray_menu = menu

        def alerts_enabled(self) -> bool:
            return self.store.get_setting("alerts", "0") == "1"

        def apply_alert_settings(self) -> None:
            minutes = int(self.store.get_setting("interval", "15"))
            if self.alerts_enabled():
                self.timer.start(minutes * 60 * 1000)
                if self.tray:
                    self.tray.show()
            else:
                self.timer.stop()
                if self.tray and self.isVisible():
                    self.tray.hide()

        def show_window(self) -> None:
            self.showNormal()
            self.raise_()
            self.activateWindow()

        def show_alerts(self) -> None:
            self.show_window()
            self.tabs.setCurrentWidget(self.alerts_tab)

        def quit_app(self) -> None:
            self._quitting = True
            self.close()
            QApplication.quit()

        def start(self) -> None:
            if self._start_minimized and self.tray:
                self.tray.show()
            else:
                self.show()
                if not self.store.get_setting("notice_shown"):
                    QMessageBox.information(self, APP_NAME, NOTICE)
                    self.store.set_setting("notice_shown", "1")
            self.start_scan(background=self._start_minimized)

        def closeEvent(self, event) -> None:  # noqa: N802
            if not self._quitting and self.alerts_enabled() and self.tray:
                event.ignore()
                self.hide()
                self.tray.show()
                if self.store.get_setting("tray_hint_shown") != "1":
                    self.tray.showMessage(APP_NAME, "Sigo vigilando tu wifi desde aquí. "
                                          "Clic derecho en el icono para salir.", QSystemTrayIcon.Information, 5000)
                    self.store.set_setting("tray_hint_shown", "1")
                return
            self.store.close()
            if self.tray:
                self.tray.hide()
            super().closeEvent(event)
            QApplication.quit()

        # escaneo
        def start_scan(self, background: bool = False) -> None:
            if self.scanning:
                return
            self.scanning = True
            self.devices_tab.set_scanning(True)
            self._scan_thread = run_in_thread(
                self, _scan_job, on_done=lambda res: self.on_scanned(res, background),
                on_fail=self.on_scan_failed, on_progress=self.devices_tab.on_progress)

        def on_scan_failed(self, msg: str) -> None:
            self.scanning = False
            self.devices_tab.set_scanning(False)
            self.devices_tab.show_error(msg)

        def on_scanned(self, result, background: bool) -> None:
            local, found = result
            self.scanning = False
            self.devices_tab.set_scanning(False)
            self.local = local
            self.devices = self.store.record_scan(str(local.network), found)
            self._run_security()
            self._render()
            if self.store.get_setting("monitor", "0") == "1":
                self._run_monitor()
            new = [d for d in self.devices if d.is_new]
            if new and self.tray and (background or not self.isVisible() or self.alerts_enabled()):
                names = ", ".join(f"{classify.label(d.device_type)} {d.vendor or ''}".strip() for d in new[:3])
                self.tray.showMessage(
                    "Nuevo aparato en tu wifi" if len(new) == 1 else f"{len(new)} aparatos nuevos en tu wifi",
                    f"{names}. Si no lo reconoces, cambia la contraseña del wifi.",
                    QSystemTrayIcon.Warning, 10000)

        def reload_devices(self) -> None:
            """Relee alias, tipo y estado sin perder la marca de 'nuevo' del último escaneo."""
            if not self.local:
                return
            fresh = {d.key: d for d in self.store.devices(str(self.local.network))}
            for i, d in enumerate(self.devices):
                if d.key in fresh:
                    f = fresh[d.key]
                    f.is_new, f.online = d.is_new, d.online
                    self.devices[i] = f
            self._render()

        def _render(self) -> None:
            self.devices.sort(key=lambda d: (not d.is_new, _ip_key(d.ip)))
            last = self.store.last_scan(str(self.local.network))
            self.devices_tab.render_devices(self.local, self.devices, last["at"] if last else None)
            self.alerts_tab.refresh(str(self.local.network))
            self.security_tab.refresh()
            self.outages_tab.refresh()
            self.learn_tab.refresh()
            if self.tray:
                self.tray.setToolTip(f"{APP_NAME}: {len(self.devices)} dispositivos")

        def _run_security(self) -> None:
            if not self.local:
                return
            issues = security.check_and_record(self.store, str(self.local.network), self.devices)
            risky = [i for i in issues if i.level == "riesgo"]
            if risky and self.tray:
                self.tray.showMessage("Aviso de seguridad en tu red", risky[0].detail[:180],
                                      QSystemTrayIcon.Warning, 12000)

        def _run_monitor(self) -> None:
            gw = self.gateway_ip()
            self._mon_thread = run_in_thread(self, monitor.check, gw, on_done=self._on_monitor)

        def _on_monitor(self, state) -> None:
            if not self.local:
                return
            notice = self.store.record_connectivity(str(self.local.network), state.status)
            self.outages_tab.refresh()
            if notice and self.tray:
                self.tray.showMessage(APP_NAME, notice, QSystemTrayIcon.Information, 8000)

        def gateway_ip(self) -> str | None:
            gw = next((d for d in self.devices if d.is_gateway), None)
            return gw.ip if gw else None

        def retranslate(self) -> None:
            for i, (_widget, name) in enumerate(self._tabs):
                self.tabs.setTabText(i, t(name))

        def learn_context(self) -> learn.LearnContext:
            if not self.local:
                return learn.LearnContext()
            gw = next((d for d in self.devices if d.is_gateway), None)
            return learn.LearnContext(
                network=str(self.local.network), local_ip=self.local.ip, local_mac=self.local.mac,
                gateway_ip=gw.ip if gw else None, gateway_mac=gw.mac if gw else None,
                gateway_vendor=gw.vendor if gw and gw.vendor != oui.UNKNOWN_LABEL else None,
                devices=[(d.ip, d.mac, d.vendor, d.hostname) for d in self.devices],
                router_ports=(self.router_facts.open_ports if self.router_facts
                              else (gw.open_ports if gw else None)),
            )

        # acciones
        def export(self) -> None:
            if not self.local:
                return
            path, _ = QFileDialog.getSaveFileName(self, "Exportar", "wifiquien.csv", "CSV (*.csv)")
            if path:
                n = self.store.export_csv(str(self.local.network), path)
                QMessageBox.information(self, APP_NAME, f"Exportados {n} dispositivos.")

        def save_report(self) -> None:
            if not self.local:
                QMessageBox.information(self, APP_NAME, "Haz un escaneo primero.")
                return
            path, _ = QFileDialog.getSaveFileName(self, "Guardar informe", "informe-red.html",
                                                  "Página web (*.html)")
            if not path:
                return
            checks = router_check.run_checks(self.router_facts) if self.router_facts else None
            tips = wifi_quality.advice(self.wifi_status) if self.wifi_status else None
            html = report.build(str(self.local.network), self.devices, checks=checks,
                                wifi=self.wifi_status, wifi_tips=tips)
            Path(path).write_text(html, encoding="utf-8")
            QMessageBox.information(self, APP_NAME, "Informe guardado. Se abre en cualquier navegador.")

        def update_oui(self) -> None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                n = oui.update_database()
            except Exception as exc:  # noqa: BLE001
                QApplication.restoreOverrideCursor()
                QMessageBox.warning(self, APP_NAME, f"No se pudo descargar: {exc}")
                return
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, APP_NAME, f"Base de fabricantes lista ({n}). Vuelvo a escanear.")
            self.start_scan()


def main(minimized: bool = False) -> int:
    if not _HAS_QT:
        print("La ventana necesita PySide6. Instálalo con:  py -m pip install PySide6", file=sys.stderr)
        return 1
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # para poder seguir en la bandeja
    if ICON_FILE.exists():
        app.setWindowIcon(QIcon(str(ICON_FILE)))
    win = MainWindow(minimized=minimized)
    win.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main(minimized="--minimized" in sys.argv))
