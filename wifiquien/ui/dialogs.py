"""Ventanas emergentes: ficha de un aparato y test de repaso."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from PySide6.QtWidgets import QLineEdit

from wifiquien import APP_NAME, classify, learn, wol
from wifiquien import db as dbm
from wifiquien.db import StoredDevice
from wifiquien.i18n import t
from wifiquien.ports import explain
from wifiquien.scanner import scan_ports
from wifiquien.ui import theme
from wifiquien.ui.common import Notice, Pill, button, clear_layout, label, run_in_thread, scroll_page

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow


class DeviceDialog(QDialog):
    def __init__(self, main: "MainWindow", device: StoredDevice, tab: str | None = None):
        super().__init__(main)
        self.main, self.device = main, device
        self.network = device.network
        self.setWindowTitle(device.display_name)
        self.setMinimumSize(720, 700)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)

        # cabecera
        head = QHBoxLayout()
        ic = label(classify.icon(device.device_type))
        ic.setStyleSheet("font-size:28pt;")
        head.addWidget(ic)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.title = label(device.display_name, "h2")
        names.addWidget(self.title)
        sub = f"{classify.label(device.device_type)} · {device.vendor or t('Fabricante desconocido')}"
        names.addWidget(label(sub, "muted"))
        head.addLayout(names, 1)
        if device.is_new:
            head.addWidget(Pill("riesgo", "Nuevo"))
        elif device.trusted:
            head.addWidget(Pill("ok", "De confianza"))
        elif device.known:
            head.addWidget(Pill("ok", "Conocido"))
        else:
            head.addWidget(Pill("ojo", "Desconocido"))
        lay.addLayout(head)

        if device.is_camera:
            lay.addWidget(Notice(
                "Parece una <b>cámara</b>. Mira solo las cámaras que sean tuyas o de una red en la que "
                "tengas permiso. Si no la reconoces, cambia la contraseña del wifi y averigua quién la puso.",
                "ojo", "📷"))

        tabs = QTabWidget()
        tabs.addTab(self._summary_tab(), t("Resumen"))
        tabs.addTab(self._ports_tab(), t("Puertos"))
        tabs.addTab(self._history_tab(), t("Historial"))
        tabs.addTab(self._actions_tab(), t("Acciones"))
        from wifiquien.ui.device_tools import ControlTab, DiagnosticsTab, MessagesTab

        self.diag, self.msgs, self.control = DiagnosticsTab(main, device), MessagesTab(main, device), \
            ControlTab(main, device)
        tabs.addTab(self.diag, "🩺  " + t("Diagnóstico"))
        tabs.addTab(self.msgs, "💬  " + t("Mensajes"))
        tabs.addTab(self.control, "🛡  " + t("Control"))
        self.tabs = tabs
        start = {"diag": self.diag, "msg": self.msgs, "control": self.control}.get(tab or "")
        if start is not None:
            tabs.setCurrentWidget(start)
        lay.addWidget(tabs, 1)

        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(button(t("Cerrar"), "primary", self.accept))
        lay.addLayout(bottom)

    # ---- pestaña resumen
    def _summary_tab(self) -> QWidget:
        d = self.device
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 12, 4, 4)
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(8)
        form.setLabelAlignment(Qt.AlignRight)
        ipv6 = "<br>".join(d.ipv6) if d.ipv6 else "—"
        rows = [
            ("IP", d.ip or "—"), ("MAC", d.mac or "—"), ("IPv6", ipv6),
            (t("Nombre en la red"), d.hostname or "—"),
            (t("Fabricante"), d.vendor or "—"),
            *([(t("Número de serie"), self._router_serial())] if d.is_gateway else []),
            (t("Conexión"), t(self.main.own_link()) if d.is_self else ("—" if d.is_gateway else
                            t("No determinado (desde fuera no se sabe si usa wifi o cable)"))),
            (t("Estado"), t("Activo") if d.online else t("Inactivo")),
            (t("Visto por primera vez"), d.first_seen.replace("T", " ")[:16]),
            (t("Última actividad"), t("ahora mismo") if d.online else d.seen_ago),
        ]
        for k, v in rows:
            val = label(v, selectable=True)
            if k in ("IP", "MAC", "IPv6"):
                val.setObjectName("mono")
            form.addRow(label(f"{k}:", "muted"), val)

        self.name_edit = QComboBox()
        self.name_edit.setEditable(True)
        self.name_edit.addItem(d.alias or "")
        self.name_edit.lineEdit().setPlaceholderText(t("Ponle un nombre (p. ej. Móvil de Ana)"))
        self.name_edit.lineEdit().editingFinished.connect(self.save_name)
        form.addRow(label(t("Nombre:"), "muted"), self.name_edit)

        self.type_box = QComboBox()
        self.type_box.addItem(f"{t('Automático')} ({classify.label(d.auto_type)})", None)
        for type_id, (icon, name) in classify.TYPES.items():
            self.type_box.addItem(f"{icon}  {name}", type_id)
        if d.user_type:
            self.type_box.setCurrentIndex(max(0, self.type_box.findData(d.user_type)))
        self.type_box.currentIndexChanged.connect(self.change_type)
        form.addRow(label(t("Tipo:"), "muted"), self.type_box)

        self.room_box = QComboBox()
        self.room_box.setEditable(True)
        self.room_box.addItem("")
        for r in self.main.store.rooms(self.network):
            self.room_box.addItem(r)
        for r in ("Salón", "Cocina", "Dormitorio", "Despacho", "Habitación de los niños"):
            if self.room_box.findText(r) < 0:
                self.room_box.addItem(r)
        self.room_box.setCurrentText(d.room or "")
        self.room_box.lineEdit().setPlaceholderText(t("¿Dónde está? (opcional)"))
        self.room_box.currentTextChanged.connect(self.save_room)
        form.addRow(label(t("Habitación:"), "muted"), self.room_box)

        self.trust_box = QComboBox()
        self.trust_box.addItem(t("Sin confianza asignada"), None)
        self.trust_box.addItem(t("Propio (es mío)"), dbm.TRUST_OWN)
        self.trust_box.addItem(t("De confianza (familia, visitas habituales)"), dbm.TRUST_TRUSTED)
        self.trust_box.setCurrentIndex(max(0, self.trust_box.findData(d.trust)))
        self.trust_box.setEnabled(not (d.is_self or d.is_gateway))
        self.trust_box.currentIndexChanged.connect(self.change_trust)
        form.addRow(label(t("Confianza:"), "muted"), self.trust_box)

        self.tags_edit = QLineEdit(", ".join(d.tags))
        self.tags_edit.setPlaceholderText(t("Etiquetas separadas por comas (p. ej. niños, trabajo)"))
        self.tags_edit.editingFinished.connect(self.save_tags)
        form.addRow(label(t("Etiquetas:"), "muted"), self.tags_edit)

        self.owner_box = QComboBox()
        self.owner_box.setEditable(True)
        self.owner_box.addItem("")
        for o in self.main.store.owners(self.network):
            self.owner_box.addItem(o)
        self.owner_box.setCurrentText(d.owner or "")
        self.owner_box.lineEdit().setPlaceholderText(t("¿De quién es? (opcional, para agrupar por persona)"))
        self.owner_box.lineEdit().editingFinished.connect(self.save_owner)
        self.owner_box.activated.connect(lambda _i: self.save_owner())
        form.addRow(label(t("Persona:"), "muted"), self.owner_box)
        lay.addLayout(form)

        row = QHBoxLayout()
        self.known_cb = QCheckBox(t("Es mío / lo conozco"))
        self.known_cb.setChecked(d.known)
        self.known_cb.toggled.connect(self.toggle_known)
        row.addWidget(self.known_cb)
        self.watch_cb = QCheckBox(t("Vigilar presencia (saber cuándo llega o se va)"))
        self.watch_cb.setChecked(d.watch)
        self.watch_cb.toggled.connect(self.toggle_watch)
        row.addWidget(self.watch_cb)
        row.addStretch()
        lay.addLayout(row)
        self.critical_cb = QCheckBox(t("Imprescindible: avisarme si deja de responder (cámara, alarma, NAS…)"))
        self.critical_cb.setChecked(d.critical)
        self.critical_cb.setEnabled(not d.is_self)
        self.critical_cb.toggled.connect(self.toggle_critical)
        lay.addWidget(self.critical_cb)

        lay.addWidget(label(t("Notas"), "h3"))
        self.notes = QPlainTextEdit(d.notes or "")
        self.notes.setPlaceholderText(t("Apuntes libres: quién lo usa, contraseña cambiada el…, etc."))
        self.notes.setMaximumHeight(90)
        lay.addWidget(self.notes)
        if d.private_mac:
            lay.addWidget(label(t("Este aparato usa una MAC privada (aleatoria). Es normal en móviles y "
                                  "portátiles modernos; por eso no se sabe el fabricante."), "small", wrap=True))
        lay.addStretch()
        return scroll_page(w)

    # ---- pestaña puertos
    def _ports_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 12, 4, 4)
        lay.addWidget(label(t("Los puertos son las «puertas» de un aparato: cada servicio escucha en uno. "
                              "Cuantos menos haya abiertos, mejor."), "muted", wrap=True))
        self.ports_box = QTextBrowser()
        self.ports_box.setPlaceholderText(t("Pulsa «Revisar puertos» para ver qué servicios tiene abiertos."))
        lay.addWidget(self.ports_box, 1)
        row = QHBoxLayout()
        self.b_ports = button(t("Revisar puertos"), "primary", self.check_ports)
        row.addWidget(self.b_ports)
        self.ports_when = label("", "small")
        row.addWidget(self.ports_when)
        row.addStretch()
        lay.addLayout(row)
        if self.device.open_ports is not None:
            self.show_ports(self.device.open_ports, save=False)
        return w

    # ---- pestaña historial
    def _history_tab(self) -> QWidget:
        from wifiquien.ui.pages_guard import _table

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 12, 4, 4)
        evs = self.main.store.device_events(self.network, self.device.key)
        seen, total = self.main.store.scan_history(self.network, self.device.key, 30)
        lay.addWidget(label(f"{t('Presente en')} {seen} {t('de los últimos')} {total} {t('escaneos')}.", "muted"))
        names = {dbm.NEW: "Nuevo aparato", dbm.JOINED: "Se conecta", dbm.LEFT: "Se desconecta",
                 dbm.PORTS: "Cambio de puertos", dbm.IP_CHANGE: "Cambio de IP", dbm.MAC_CHANGE: "Cambio de MAC",
                 dbm.BLOCK: "Bloqueo", dbm.UNBLOCK: "Desbloqueo"}
        tb = _table(["Fecha", "Evento", "Detalle"])
        tb.setRowCount(len(evs))
        for r, e in enumerate(evs):
            from wifiquien.ui.common import SortItem

            tb.setItem(r, 0, SortItem(e.at.replace("T", " ")[:16]))
            tb.setItem(r, 1, SortItem(t(names.get(e.kind, e.kind))))
            tb.setItem(r, 2, SortItem(e.detail or ""))
        lay.addWidget(tb, 1)
        if not evs:
            lay.addWidget(label(t("Sin eventos registrados para este aparato."), "muted"))
        return w

    # ---- pestaña acciones
    def _router_serial(self) -> str:
        m = self.main
        info = getattr(m, "router_info", None)
        if info and info.serial_number:
            return info.serial_number
        manual = m.store.get_setting(f"router_serial:{m.local.network}", "") if m.local else ""
        return manual or t("No lo publica (míralo en la pegatina o escríbelo en Router)")

    def _actions_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 12, 4, 4)
        lay.addWidget(label(t("Encender a distancia (Wake-on-LAN)"), "h3"))
        lay.addWidget(label(t("Envía un «paquete mágico» para encender este equipo. Solo funciona si lo tiene "
                              "activado en la BIOS y en la tarjeta de red, y casi siempre solo por cable."),
                            "muted", wrap=True))
        b = button(t("Despertar este equipo"), None, self.wake_device)
        b.setEnabled(bool(self.device.mac))
        lay.addWidget(b, 0, Qt.AlignLeft)
        lay.addSpacing(16)
        lay.addWidget(label(t("Si no reconoces este aparato"), "h3"))
        lay.addWidget(label(t("1. Cambia la contraseña del wifi en el panel del router (y usa WPA2 o WPA3).<br>"
                              "2. Vuelve a conectar tus aparatos con la contraseña nueva.<br>"
                              "3. Si tu router lo permite, bloquea su MAC con el filtro del router: WifiQuién te "
                              "guía y comprueba después si ha funcionado.<br>"
                              "WifiQuién no expulsa aparatos con trucos de red: eso se hace desde tu router."),
                            wrap=True))
        blk = button(t("Bloquear este aparato…"), "danger", self.block)
        blk.setEnabled(bool(self.device.mac) and not (self.device.is_self or self.device.is_gateway))
        if self.device.is_self or self.device.is_gateway:
            blk.setToolTip(t("Este equipo y el router están protegidos contra bloqueos."))
        lay.addWidget(blk, 0, Qt.AlignLeft)
        lay.addStretch()
        return w

    # ---- acciones
    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_notes()
        super().closeEvent(event)

    def accept(self) -> None:
        self._save_notes()
        self.save_name()
        self.save_tags()
        self.save_owner()
        super().accept()

    def _save_notes(self) -> None:
        text = self.notes.toPlainText()
        if text != (self.device.notes or ""):
            self.main.store.set_notes(self.network, self.device.key, text)
            self.device.notes = text
            self.main.reload_devices()

    def save_name(self) -> None:
        name = self.name_edit.currentText().strip()
        if name != (self.device.alias or ""):
            self.main.store.rename(self.network, self.device.key, name)
            self.device.alias = name or None
            self.title.setText(self.device.display_name)
            self.setWindowTitle(self.device.display_name)
            self.main.reload_devices()

    def save_room(self, room: str) -> None:
        self.main.store.set_room(self.network, self.device.key, room)
        self.device.room = room or None
        self.main.reload_devices()

    def change_type(self) -> None:
        self.main.store.set_type(self.network, self.device.key, self.type_box.currentData())
        self.main.reload_devices()

    def toggle_known(self, known: bool) -> None:
        self.device.known = known
        self.main.store.set_known(self.network, self.device.key, known)
        self.main.reload_devices()

    def change_trust(self) -> None:
        level = self.trust_box.currentData()
        self.main.store.set_trust(self.network, self.device.key, level)
        self.device.trust = level
        if level:
            self.device.known = True
            self.known_cb.blockSignals(True)
            self.known_cb.setChecked(True)
            self.known_cb.blockSignals(False)
        self.main.reload_devices()

    def save_owner(self) -> None:
        owner = self.owner_box.currentText().strip()
        if owner != (self.device.owner or ""):
            self.main.store.set_owner(self.network, self.device.key, owner)
            self.device.owner = owner or None
            self.main.store.add_event(self.network, "config", f"Persona de {self.device.display_name}: "
                                                              f"{owner or 'ninguna'}", self.device.key)

    def toggle_critical(self, on: bool) -> None:
        self.main.store.set_critical(self.network, self.device.key, on)
        self.device.critical = on

    def save_tags(self) -> None:
        tags = [x for x in self.tags_edit.text().split(",") if x.strip()]
        self.main.store.set_tags(self.network, self.device.key, tags)
        self.device.tags = sorted({x.strip() for x in tags})
        self.main.reload_devices()

    def block(self) -> None:
        self.accept()
        self.main.pages["access"].start_block(self.device.key)

    def toggle_watch(self, watch: bool) -> None:
        self.device.watch = watch
        self.main.store.set_watch(self.network, self.device.key, watch)
        self.main.reload_devices()

    def wake_device(self) -> None:
        if not self.main.require_real():
            return
        try:
            wol.wake(self.device.mac)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo enviar')}: {exc}")
            return
        QMessageBox.information(self, APP_NAME, t(
            "Paquete de encendido enviado. Si el equipo tiene Wake-on-LAN activado y va por cable, "
            "debería encenderse en unos segundos."))

    def check_ports(self) -> None:
        if not self.main.require_real():
            return
        self.b_ports.setEnabled(False)
        self.ports_box.setHtml(f"<p style='color:{theme.MUTED}'>{t('Revisando los puertos más comunes...')}</p>")
        self._thread = run_in_thread(self, scan_ports, self.device.ip, on_done=self.show_ports,
                                     on_fail=lambda m: self.ports_box.setPlainText(m))

    def show_ports(self, ports: list[int], save: bool = True) -> None:
        self.b_ports.setEnabled(True)
        if save:
            self.main.store.set_ports(self.network, self.device.key, ports)
            self.device.open_ports = ports
            self.main.reload_devices()
        if self.device.ports_checked_at and not save:
            self.ports_when.setText(f"{t('Revisado')}: {self.device.ports_checked_at.replace('T', ' ')[:16]}")
        if not ports:
            self.ports_box.setHtml(f"<p style='color:{theme.ACCENT}'><b>{t('No hay puertos comunes abiertos.')}</b> "
                                   f"{t('Bien: cuantas menos puertas abiertas, mejor.')}</p>")
            return
        colors = {"ok": theme.ACCENT, "ojo": theme.WARN, "riesgo": theme.DANGER}
        out = []
        for p in ports:
            name, text, risk = explain(p)
            out.append(f"<p style='margin-bottom:8px'><span style='color:{colors[risk]}; font-weight:600'>"
                       f"{p} · {name}</span><br>{text}</p>")
        self.ports_box.setHtml("".join(out))


class QuizWidget(QWidget):
    """Test de repaso: una pregunta cada vez, con corrección y explicación."""

    def __init__(self, on_finish=None, source=None):
        super().__init__()
        self.on_finish = on_finish
        self.source = source            # función que devuelve las preguntas (por defecto, el test básico)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(10)
        self.counter = label("", "muted")
        self.lay.addWidget(self.counter)
        self.progress_lbl = QLabel()
        self.question = label("", "h2", wrap=True)
        self.lay.addWidget(self.question)
        self.option_box = QWidget()
        self.option_layout = QVBoxLayout(self.option_box)
        self.option_layout.setContentsMargins(0, 0, 0, 0)
        self.option_layout.setSpacing(8)
        self.lay.addWidget(self.option_box)
        self.feedback = label("", wrap=True)
        self.feedback.setTextFormat(Qt.RichText)
        self.lay.addWidget(self.feedback)
        self.lay.addStretch()
        nav = QHBoxLayout()
        nav.addStretch()
        self.b_next = button(t("Comprobar"), "primary", self.on_next)
        nav.addWidget(self.b_next)
        self.lay.addLayout(nav)
        self.restart()

    def restart(self) -> None:
        self.questions = (self.source or learn.quiz)()
        self.index = 0
        self.score = 0
        self.finished = False
        self.show_question()

    def show_question(self) -> None:
        self.answered = False
        self.selected = None
        self.feedback.setText("")
        clear_layout(self.option_layout)
        self.buttons = []
        q = self.questions[self.index]
        self.counter.setText(f"{t('Pregunta')} {self.index + 1} {t('de')} {len(self.questions)} · "
                             f"{t('aciertos')}: {self.score}")
        self.question.setText(q.text)
        for i, opt in enumerate(q.options):
            b = button(opt, None, lambda _=False, idx=i: self.choose(idx))
            b.setStyleSheet("text-align:left; padding:10px 14px;")
            self.option_layout.addWidget(b)
            self.buttons.append(b)
        self.b_next.setEnabled(False)
        self.b_next.setText(t("Comprobar"))

    def choose(self, idx: int) -> None:
        if self.answered:
            return
        self.selected = idx
        for i, b in enumerate(self.buttons):
            b.setStyleSheet("text-align:left; padding:10px 14px;"
                            + (f"border:2px solid {theme.ACCENT}; background:{theme.ACCENT_SOFT};" if i == idx else ""))
        self.b_next.setEnabled(True)

    def on_next(self) -> None:
        if self.finished:
            self.restart()
            return
        if not self.answered:
            self.reveal()
            return
        self.index += 1
        if self.index >= len(self.questions):
            self.finish()
        else:
            self.show_question()

    def reveal(self) -> None:
        self.answered = True
        q = self.questions[self.index]
        ok = self.selected == q.correct
        if ok:
            self.score += 1
        for i, b in enumerate(self.buttons):
            b.setEnabled(False)
            if i == q.correct:
                b.setStyleSheet(f"text-align:left; padding:10px 14px; background:{theme.ACCENT}; color:white;"
                                f"border:1px solid {theme.ACCENT};")
            elif i == self.selected:
                b.setStyleSheet(f"text-align:left; padding:10px 14px; background:{theme.DANGER}; color:white;"
                                f"border:1px solid {theme.DANGER};")
        head = t("✅ Correcto.") if ok else t("❌ No era esa.")
        color = theme.ACCENT if ok else theme.DANGER
        self.feedback.setText(f"<span style='color:{color}; font-weight:600'>{head}</span> {q.why}")
        self.b_next.setText(t("Ver resultado") if self.index == len(self.questions) - 1 else t("Siguiente →"))

    def finish(self) -> None:
        total = len(self.questions)
        self.finished = True
        clear_layout(self.option_layout)
        self.counter.setText("")
        self.question.setText(f"{t('Has acertado')} {self.score} {t('de')} {total}")
        if self.score == total:
            msg = t("¡Perfecto! Te sabes la red al dedillo.")
        elif self.score >= total * 0.6:
            msg = t("Muy bien. Repasa las fichas de lo que has fallado y lo clavas.")
        else:
            msg = t("Repasa las fichas de Aprender y vuelve a intentarlo.")
        self.feedback.setText(msg)
        self.b_next.setText(t("Repetir el test"))
        self.b_next.setEnabled(True)
        if self.on_finish:
            self.on_finish(self.score, total)


class QuizDialog(QDialog):
    """El test en una ventana aparte (se mantiene por compatibilidad)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Test de repaso"))
        self.setMinimumSize(600, 460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        self.quiz = QuizWidget()
        lay.addWidget(self.quiz)

    # atajos usados por las pruebas
    @property
    def questions(self):
        return self.quiz.questions

    @property
    def score(self):
        return self.quiz.score

    def choose(self, idx: int) -> None:
        self.quiz.choose(idx)

    def reveal(self) -> None:
        self.quiz.reveal()
