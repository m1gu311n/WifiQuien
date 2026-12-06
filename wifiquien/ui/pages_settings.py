"""Página de ajustes."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QMessageBox

from wifiquien import APP_NAME, __version__, i18n, startup
from wifiquien.i18n import t
from wifiquien.paths import data_dir
from wifiquien.ui.common import Card, Notice, Page, button, label

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

INTERVALS = [(5, "5 minutos"), (15, "15 minutos"), (30, "30 minutos"), (60, "1 hora")]


class SettingsPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Ajustes", "Cómo trabaja WifiQuién en segundo plano, idioma y tus datos.")
        self.main = main
        store = main.store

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
        self.lang.addItem("Español", "es")
        self.lang.addItem("English", "en")
        self.lang.setCurrentIndex(0 if i18n.language() == "es" else 1)
        self.lang.currentIndexChanged.connect(self.change_language)
        lrow.addWidget(self.lang)
        lrow.addStretch()
        lang.add(lrow)
        lang.add(label(t("El menú cambia al momento; el resto de textos, al volver a abrir WifiQuién."), "small", wrap=True))
        self.lay.addWidget(lang)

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

        # privacidad
        priv = Card(t("Privacidad"))
        priv.add(Notice(t(
            "Todo se guarda solo en este ordenador. WifiQuién no tiene servidor, cuentas ni telemetría. "
            "Solo sale algo a Internet en estos casos, y siempre porque tú lo activas o lo pulsas:<br>"
            "• <b>Base de fabricantes</b>: se descarga del IEEE cuando la actualizas.<br>"
            "• <b>Vigilancia de la conexión</b>: un ping a 1.1.1.1 (Cloudflare) cada minuto.<br>"
            "• <b>Test de velocidad</b>: datos de relleno con speed.cloudflare.com.<br>"
            "• <b>Comprobar DNS</b>: las mismas consultas de nombres que hace tu navegador."), "ok", "🔒"))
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
        self.cb_monitor.blockSignals(True)
        self.cb_monitor.setChecked(self.main.store.get_setting("monitor", "0") == "1")
        self.cb_monitor.blockSignals(False)
        self.cb_presence.blockSignals(True)
        self.cb_presence.setChecked(self.main.store.get_setting("presence_alerts", "0") == "1")
        self.cb_presence.blockSignals(False)

    def refresh(self) -> None:
        self.sync()
