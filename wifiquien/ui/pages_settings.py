"""Página de ajustes."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
)

from wifiquien import APP_NAME, __version__, i18n, intrusion, startup
from wifiquien.i18n import t
from wifiquien.paths import data_dir
from wifiquien.ui.common import Card, Notice, Page, button, label

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

INTERVALS = [(5, "5 minutos"), (15, "15 minutos"), (30, "30 minutos"), (60, "1 hora")]


class SettingsPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Ajustes", "Aspecto, vigilancia en segundo plano, detector de intrusos, idioma y tus datos.")
        self.main = main
        store = main.store

        # apariencia
        look = Card(t("Apariencia"))
        arow = QHBoxLayout()
        arow.addWidget(label(t("Tema:")))
        self.theme = QComboBox()
        self.theme.addItem(t("Claro"), "claro")
        self.theme.addItem(t("Oscuro"), "oscuro")
        self.theme.setCurrentIndex(max(0, self.theme.findData(store.get_setting("theme", "oscuro"))))
        self.theme.currentIndexChanged.connect(lambda: self.main.rebuild_ui(self.theme.currentData()))
        arow.addWidget(self.theme)
        arow.addStretch()
        look.add(arow)
        look.add(label(t("Se guarda y se aplica al momento. También puedes cambiarlo desde el botón de la barra lateral."),
                       "small", wrap=True))
        self.lay.addWidget(look)

        # avisos
        alerts = Card(t("Avisos en segundo plano"),
                      t("Al cerrar la ventana, WifiQuién se queda junto al reloj (bandeja del sistema) y vigila solo."))
        self.cb_alerts = QCheckBox(t("Avisarme cuando entre un aparato nuevo en mi wifi"))
        self.cb_alerts.setChecked(store.get_setting("alerts", "0") == "1")
        self.cb_alerts.toggled.connect(self.save)
        alerts.add(self.cb_alerts)
        row = QHBoxLayout()
        row.addWidget(label(t("Escanear cada:")))
        self.interval = QComboBox()
        for minutes, text in INTERVALS:
            self.interval.addItem(t(text), minutes)
        current = int(store.get_setting("interval", "15"))
        self.interval.setCurrentIndex(max(0, self.interval.findData(current)))
        self.interval.currentIndexChanged.connect(self.save)
        row.addWidget(self.interval)
        row.addStretch()
        alerts.add(row)
        self.cb_presence = QCheckBox(t("Avisarme cuando un aparato vigilado llegue o se vaya (Presencia)"))
        self.cb_presence.setChecked(store.get_setting("presence_alerts", "0") == "1")
        self.cb_presence.toggled.connect(self.save)
        alerts.add(self.cb_presence)
        self.cb_startup = QCheckBox(t("Abrir WifiQuién al iniciar Windows (en la bandeja)"))
        self.cb_startup.setVisible(startup.SUPPORTED)
        self.cb_startup.setChecked(startup.is_enabled())
        self.cb_startup.toggled.connect(self.toggle_startup)
        alerts.add(self.cb_startup)
        self.lay.addWidget(alerts)

        # detector de intrusos
        det = Card(t("Detector de intrusos"))
        drow0 = QHBoxLayout()
        drow0.addWidget(label(t("Sensibilidad:")))
        self.sens = QComboBox()
        for key, text in [(intrusion.LOW, "Baja"), (intrusion.NORMAL, "Normal (recomendada)"), (intrusion.HIGH, "Alta")]:
            self.sens.addItem(t(text), key)
        self.sens.setCurrentIndex(max(0, self.sens.findData(store.get_setting("sensitivity", intrusion.NORMAL))))
        self.sens.currentIndexChanged.connect(lambda: store.set_setting("sensitivity", self.sens.currentData()))
        drow0.addWidget(self.sens)
        drow0.addStretch()
        drow0.addWidget(button(t("Categorías de alertas…"), "link", lambda: main.go("alerts")))
        det.add(drow0)
        det.add(label(t("Baja: solo aparatos nuevos y anomalías. Normal: también aparatos sin identificar. "
                        "Alta: además cambios de IP y aviso antes de que falte un aparato habitual (6 h)."),
                      "small", wrap=True))
        self.lay.addWidget(det)

        # conexión
        conn = Card(t("Vigilancia de la conexión"))
        self.cb_monitor = QCheckBox(t("Comprobar la conexión cada minuto y apuntar los cortes y la latencia"))
        self.cb_monitor.setChecked(store.get_setting("monitor", "0") == "1")
        self.cb_monitor.toggled.connect(main.set_monitoring)
        conn.add(self.cb_monitor)
        conn.add(label(t("Hace un ping a 1.1.1.1 (Cloudflare) para saber si hay Internet."), "small", wrap=True))
        self.lay.addWidget(conn)

        # idioma
        lang = Card(t("Idioma"))
        lrow = QHBoxLayout()
        lrow.addWidget(label(t("Idioma:")))
        self.lang = QComboBox()
        for code, name, coverage in i18n.LANGUAGES:
            self.lang.addItem(name if coverage == "completa" else f"{name} ({t('parcial')})", code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(i18n.language())))
        self.lang.currentIndexChanged.connect(self.change_language)
        lrow.addWidget(self.lang)
        lrow.addStretch()
        lang.add(lrow)
        lang.add(label(t("La interfaz cambia al momento."), "small", wrap=True))
        self.lay.addWidget(lang)

        from wifiquien.ui.pages_extra import ExtraSettingsCards

        self.extra = ExtraSettingsCards(main)
        self.lay.addWidget(self.extra)

        # datos
        data = Card(t("Datos"))
        drow = QHBoxLayout()
        drow.addWidget(button(t("Actualizar base de fabricantes"), None, main.update_oui,
                              t("Descarga la base OUI del IEEE para reconocer la marca de cada aparato.")))
        drow.addWidget(button(t("Exportar CSV"), None, main.export_csv))
        drow.addWidget(button(t("Abrir carpeta de datos"), None, self.open_data))
        drow.addStretch()
        data.add(drow)
        self.lay.addWidget(data)

        # recibir avisos (agente del Network Messenger)
        ag = Card(t("Recibir avisos de esta red"),
                  t("Enciende el agente para que otros equipos con WifiQuién te puedan mandar avisos (mantenimiento, "
                    "desconexiones programadas, solicitudes de autorización). Solo los que empareje con el código que "
                    "se muestra aquí. Escucha en el puerto 8791 solo para la red local; Windows puede preguntar por "
                    "el cortafuegos la primera vez."))
        self.agent_on = QCheckBox(t("Recibir avisos (agente WifiQuién encendido)"))
        self.agent_on.setChecked(main.store.get_setting("agent_enabled", "0") == "1")
        self.agent_on.toggled.connect(self.toggle_agent)
        ag.add(self.agent_on)
        self.agent_mute = QCheckBox(t("No molestar (rechazar avisos sin apagar el agente)"))
        self.agent_mute.toggled.connect(self.toggle_mute)
        ag.add(self.agent_mute)
        arow = QHBoxLayout()
        self.agent_name = QLineEdit(main.store.get_setting("agent_name", ""))
        self.agent_name.setPlaceholderText(t("Nombre con el que te ven (p. ej. Portátil de Ana)"))
        self.agent_name.editingFinished.connect(
            lambda: main.store.set_setting("agent_name", self.agent_name.text().strip()[:60]))
        arow.addWidget(self.agent_name, 1)
        arow.addWidget(button(t("Mostrar código de emparejamiento"), None, self.show_pair_code))
        ag.add(arow)
        self.agent_code = label("", "h3")
        ag.add(self.agent_code)
        ag.add(label(t("Remitentes emparejados"), "muted"))
        self.agent_senders = QListWidget()
        self.agent_senders.setMaximumHeight(90)
        ag.add(self.agent_senders)
        srow = QHBoxLayout()
        srow.addWidget(button(t("Revocar el seleccionado"), "danger", self.revoke_sender))
        srow.addStretch()
        ag.add(srow)
        ag.add(label(t("Avisos recibidos"), "muted"))
        self.agent_inbox = QListWidget()
        self.agent_inbox.setMaximumHeight(140)
        ag.add(self.agent_inbox)
        self.lay.addWidget(ag)
        self._code_timer = QTimer(self)
        self._code_timer.timeout.connect(self._tick_code)

        # PIN de administración
        pin = Card(t("PIN de administración"),
                   t("Opcional. Si lo pones, bloquear, pausar o desconectar aparatos y enviar avisos de "
                     "administración piden el PIN (además de la confirmación). Se guarda solo un hash PBKDF2, nunca "
                     "el PIN. Tras escribirlo queda desbloqueado 5 minutos."))
        prow = QHBoxLayout()
        self.pin_state = label("", wrap=True)
        prow.addWidget(self.pin_state, 1)
        prow.addWidget(button(t("Poner o cambiar PIN"), None, self.set_pin))
        prow.addWidget(button(t("Quitar PIN"), None, self.remove_pin))
        pin.add(prow)
        self.lay.addWidget(pin)
        self.refresh_agent()
        self._pin_text()

        # privacidad
        priv = Card(t("Privacidad"))
        priv.add(Notice(t(
            "Todo se guarda solo en este ordenador. WifiQuién no tiene servidor, cuentas ni telemetría. "
            "Solo sale algo a Internet en estos casos, y siempre porque tú lo activas o lo pulsas:<br>"
            "• <b>Base de fabricantes</b>: se descarga del IEEE cuando la actualizas.<br>"
            "• <b>Vigilancia de la conexión</b>: un ping a 1.1.1.1 (Cloudflare) cada minuto.<br>"
            "• <b>Test de velocidad</b>: datos de relleno con speed.cloudflare.com.<br>"
            "• <b>Comprobar DNS</b>: las mismas consultas de nombres que hace tu navegador.<br>"
            "• <b>Prueba de saturación</b>: datos de relleno de speed.cloudflare.com mientras hace ping a 1.1.1.1.<br>"
            "• <b>Comparar DNS</b>: preguntas por 5 webs conocidas a Cloudflare, Google y Quad9.<br>"
            "• <b>IP pública</b>: una consulta a 1.1.1.1/cdn-cgi/trace como mucho cada 30 minutos.<br>"
            "• <b>MQTT</b>: solo a tu bróker (normalmente en tu red), si lo configuras.<br>"
            "• <b>Aviso de nuevas versiones</b> (desactivado): api.github.com, como mucho una vez al día.<br>"
            "• <b>Asistente IA</b> (desactivado): el resumen anónimo que tú revisas, a api.anthropic.com, solo al "
            "pulsar «Enviar».<br>"
            "El monitor de tráfico y el control de acceso no salen de tu red: leen los contadores del router por UPnP "
            "y los de este equipo. Las contraseñas que escribes (router con API, WifiQuién Gateway, bróker MQTT y la "
            "clave del asistente) se guardan cifradas con DPAPI, que solo tu usuario de Windows puede leer; en otros "
            "sistemas no se guardan."), "ok", "🔒"))
        self.lay.addWidget(priv)

        self.lay.addWidget(label(f"{APP_NAME} {__version__} (beta) · {t('Código abierto, licencia MIT.')} "
                                 f"{t('Úsalo solo en redes tuyas o con permiso de su dueño.')}", "small", wrap=True))
        self.lay.addStretch()

    def save(self) -> None:
        s = self.main.store
        s.set_setting("alerts", "1" if self.cb_alerts.isChecked() else "0")
        s.set_setting("interval", str(self.interval.currentData()))
        s.set_setting("presence_alerts", "1" if self.cb_presence.isChecked() else "0")
        self.main.apply_alert_settings()

    def toggle_startup(self, enabled: bool) -> None:
        try:
            startup.set_enabled(enabled)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo cambiar')}: {exc}")
        if enabled and not self.cb_alerts.isChecked():
            self.cb_alerts.setChecked(True)

    def change_language(self) -> None:
        lang = self.lang.currentData()
        i18n.set_language(lang)
        self.main.store.set_setting("language", lang)
        self.main.retranslate()

    def open_data(self) -> None:
        path = str(data_dir())
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", path])  # noqa: S603,S607

    def sync(self) -> None:
        """Refleja cambios hechos desde otras páginas (p. ej. la vigilancia)."""
        for cb, key in [(self.cb_alerts, "alerts")]:
            cb.blockSignals(True)
            cb.setChecked(self.main.store.get_setting(key, "0") == "1")
            cb.blockSignals(False)
        for combo, value in [(self.interval, int(self.main.store.get_setting("interval", "15"))),
                             (self.sens, self.main.store.get_setting("sensitivity", intrusion.NORMAL))]:
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(value)))
            combo.blockSignals(False)
        self.cb_monitor.blockSignals(True)
        self.cb_monitor.setChecked(self.main.store.get_setting("monitor", "0") == "1")
        self.cb_monitor.blockSignals(False)
        self.cb_presence.blockSignals(True)
        self.cb_presence.setChecked(self.main.store.get_setting("presence_alerts", "0") == "1")
        self.cb_presence.blockSignals(False)

    def refresh(self) -> None:
        self.sync()

    # ---- agente receptor
    def toggle_agent(self, on: bool) -> None:
        self.main.store.set_setting("agent_enabled", "1" if on else "0")
        if on:
            err = self.main.start_agent()
            if err:
                QMessageBox.warning(self, APP_NAME, err)
                self.agent_on.blockSignals(True)
                self.agent_on.setChecked(False)
                self.agent_on.blockSignals(False)
                self.main.store.set_setting("agent_enabled", "0")
        else:
            self.main.stop_agent()
        self.refresh_agent()

    def toggle_mute(self, on: bool) -> None:
        if self.main.agent:
            self.main.agent.state.set_muted(on)

    def show_pair_code(self) -> None:
        if not self.main.agent:
            QMessageBox.information(self, APP_NAME, t("Primero enciende el agente."))
            return
        code = self.main.agent.start_pairing()
        self.agent_code.setText(f"{t('Código')}: {code[:3]} {code[3:]}")
        self._code_timer.start(1000)

    def _tick_code(self) -> None:
        a = self.main.agent
        left = a.pairing_left if a else 0
        if not left:
            self._code_timer.stop()
            self.agent_code.setText("")
            self.refresh_agent()
            return
        code = a._pair_code or ""
        self.agent_code.setText(f"{t('Código')}: {code[:3]} {code[3:]} · {t('caduca en')} {left} s")

    def revoke_sender(self) -> None:
        it = self.agent_senders.currentItem()
        if it and self.main.agent:
            self.main.agent.state.revoke(it.data(256))
            self.refresh_agent()

    def refresh_agent(self) -> None:
        from wifiquien import messenger

        a = self.main.agent
        self.agent_mute.setEnabled(a is not None)
        self.agent_mute.blockSignals(True)
        self.agent_mute.setChecked(bool(a and a.state.muted))
        self.agent_mute.blockSignals(False)
        self.agent_senders.clear()
        self.agent_inbox.clear()
        if not a:
            return
        for sid, sdata in a.state.senders.items():
            it = QListWidgetItem(sdata.get("name") or sid[:8])
            it.setData(256, sid)
            self.agent_senders.addItem(it)
        for m in reversed(a.state.inbox[-100:]):
            reply = f" · {t(m['reply'])}" if m.get("reply") else ""
            self.agent_inbox.addItem(f"{m['at'][:16].replace('T', ' ')} · {m.get('sender_name', '')} · "
                                     f"{t(messenger.KINDS.get(m['kind'], m['kind']))} · "
                                     f"{m.get('title') or m.get('text', '')[:50]}{reply}")

    # ---- PIN
    def _pin_text(self) -> None:
        self.pin_state.setText(t("PIN puesto: las acciones administrativas lo piden.") if self.main.admin.has_pin
                               else t("Sin PIN: las acciones administrativas solo piden confirmación."))

    def set_pin(self) -> None:
        cur = None
        if self.main.admin.has_pin:
            cur, ok = QInputDialog.getText(self, APP_NAME, t("PIN actual:"), QLineEdit.Password)
            if not ok:
                return
        new, ok = QInputDialog.getText(self, APP_NAME, t("PIN nuevo (de 4 a 32 caracteres):"), QLineEdit.Password)
        if not ok:
            return
        again, ok = QInputDialog.getText(self, APP_NAME, t("Repite el PIN nuevo:"), QLineEdit.Password)
        if not ok:
            return
        if new != again:
            QMessageBox.warning(self, APP_NAME, t("Los dos PIN no coinciden."))
            return
        try:
            self.main.admin.set_pin(new, cur)
        except (ValueError, PermissionError) as exc:
            QMessageBox.warning(self, APP_NAME, t(str(exc)))
            return
        self._pin_text()
        QMessageBox.information(self, APP_NAME, t("PIN guardado."))

    def remove_pin(self) -> None:
        if not self.main.admin.has_pin:
            return
        cur, ok = QInputDialog.getText(self, APP_NAME, t("PIN actual:"), QLineEdit.Password)
        if not ok:
            return
        try:
            self.main.admin.remove_pin(cur)
        except PermissionError as exc:
            QMessageBox.warning(self, APP_NAME, t(str(exc)))
            return
        self._pin_text()

