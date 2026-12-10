"""Ventana principal: barra lateral, barra superior con el estado y las páginas."""

from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QProgressBar, QPushButton, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from wifiquien import (
    APP_NAME, __version__, access, alerts, audit, host_security, i18n, intrusion, ipv6, lab, learn, monitor, mqtt,
    oui, privacy, public_ip, report, router_check, routers, secret, security, upnp, wifi_quality,
)
from wifiquien import analytics as AN, anomaly, device_intel, netreport, schedules
from wifiquien.adminauth import AdminSession
from wifiquien.db import Store, StoredDevice
from wifiquien.i18n import t
from wifiquien.net import LocalNetwork, detect
from wifiquien.router_info import RouterInfo
from wifiquien.scanner import scan
from wifiquien.ui import icons, theme
from wifiquien.ui.common import button, ip_key, label, run_in_thread, wait_all_threads
from wifiquien.ui.dialogs import DeviceDialog
from wifiquien.ui.pages_conn import ConnectionPage, WifiPage
from wifiquien.ui.pages_guard import AccessPage, AlertsPage, AuditPage, IntrusionPage
from wifiquien.ui.pages_home import HomePage
from wifiquien.ui.pages_traffic import TrafficPage
from wifiquien.ui.traffic_monitor import TrafficMonitor
from wifiquien.ui.pages_learn import LearnPage
from wifiquien.ui.pages_extra import CommandPalette, PeoplePage, ReservationsDialog, Wizard
from wifiquien.ui.pages_net import DevicesPage, HistoryPage, MapPage, PresencePage
from wifiquien.ui.pages_sec import RouterPage, SecurityPage
from wifiquien.ui.pages_settings import SettingsPage
from wifiquien.ui.pages_pro import (
    AnomalyPage, DeviceIntelPage, GatewayPage, InstallDiagPage, NetworksPage, OverviewPage, PerformancePage,
    PreferencesPage, PrivacyPage, ReportsPage, RulesPage, SchedulesPage,
)
from wifiquien.ui.pages_v07 import AssistantPage, WifiOptimizerPage
from wifiquien.ui.hub import HubPage

ICON_FILE = Path(__file__).resolve().parent.parent / "data" / "wifiquien.png"

NAV = [
    ("section", "APRENDIZAJE"),
    ("learn", "learn", "Aprender"),
    ("section", "MI RED"),
    ("hub_home", "home", "Inicio"),
    ("hub_devices", "devices", "Dispositivos"),
    ("section", "RENDIMIENTO"),
    ("hub_connection", "speed", "Conexión"),
    ("hub_wifi", "wifi", "Wifi"),
    ("section", "SEGURIDAD"),
    ("alerts", "bell", "Alertas"),
    ("audit", "audit", "Auditoría"),
    ("hub_threats", "intrusion", "Intrusos y anomalías"),
    ("section", "CONTROL"),
    ("hub_control", "lock", "Control de acceso"),
    ("hub_router", "router", "Router y gateway"),
    ("section", "SISTEMA"),
    ("hub_settings", "settings", "Configuración"),
    ("assistant", "learn", "Asistente IA"),
]
# Centros: una entrada del menú con varias páginas en pestañas (clave de página, nombre de la pestaña).
HUBS: dict[str, list[tuple[str, str]]] = {
    "hub_home": [("home", "Panel"), ("overview", "Resumen del periodo")],
    "hub_devices": [("devices", "Lista"), ("map", "Mapa"), ("device_intel", "Identificación"),
                    ("people", "Personas"), ("presence", "Presencia"), ("history", "Historial")],
    "hub_connection": [("connection", "Velocidad y cortes"), ("performance", "Rendimiento"), ("traffic", "Tráfico"),
                       ("reports", "Informes")],
    "hub_wifi": [("wifi", "Calidad del wifi"), ("optimizer", "Optimizador y cobertura")],
    "hub_threats": [("intrusion", "Detector de intrusos"), ("anomalies", "Anomalías")],
    "hub_control": [("access", "Control de acceso"), ("rules", "Reglas"), ("schedules", "Bloqueos programados")],
    "hub_router": [("router", "Router"), ("gateway", "Gateway")],
    "hub_settings": [("settings", "General"), ("preferences", "Preferencias"), ("privacy", "Privacidad"),
                     ("networks", "Redes guardadas"), ("diagnostics", "Diagnóstico")],
}
HUB_OF = {page: hub for hub, items in HUBS.items() for page, _text in items}
# páginas que viven dentro de otra (clave -> (página que la contiene, pestaña))
EMBEDDED = {"security": ("audit", 1)}

MONITOR_EVERY_MS = 60_000
ADMIN_EVERY_MS = 60_000


def _scan_job(progress=None):
    local = detect()
    found = scan(local, progress=progress)
    try:
        v6 = ipv6.gather(wake=True)
    except Exception:  # noqa: BLE001
        v6 = None
    return local, found, v6


class _StoreProxy:
    """La base de datos activa (cambia en el modo laboratorio)."""

    def __init__(self, main):
        self.main = main

    def get_setting(self, k, d=None):
        return self.main.store.get_setting(k, d)

    def set_setting(self, k, v):
        self.main.store.set_setting(k, v)


class _AgentBridge(QObject):
    """Pasa los avisos que recibe el agente (hilo del servidor) al hilo de la interfaz."""
    received = Signal(dict)


class MainWindow(QMainWindow):
    def __init__(self, minimized: bool = False) -> None:
        super().__init__()
        self.store = Store()
        self.admin = AdminSession(_StoreProxy(self))
        self.agent = None
        self.agent_tokens: dict[str, str] = {}
        self._agent_bridge = _AgentBridge()
        self._agent_bridge.received.connect(self._on_agent_message)
        i18n.set_language(self.store.get_setting("language", "es"))
        self.local: LocalNetwork | None = None
        self.devices: list[StoredDevice] = []
        self.scanning = False
        self.wifi_status: wifi_quality.WifiStatus | None = None
        self.conn_state: monitor.ConnState | None = None
        self.last_speed = None
        self.router_facts: router_check.RouterFacts | None = None
        self.router_checks: list[router_check.Check] | None = None
        self.router_info: RouterInfo | None = None
        self.ipv6_info: ipv6.Ipv6Info | None = None
        self.dhcp_result: tuple[str, str] | None = None
        self.dhcp_offers = []
        self.dns_items: list[tuple[str, str]] | None = None
        self.dns_servers: list[str] = []
        self.upnp_mappings = None
        self.upnp_error: str | None = None
        self._quitting = False
        self._start_minimized = minimized
        self._mon_busy = False
        self.alerts = alerts.AlertCenter(self.store)
        self.audit_result: audit.AuditResult | None = None
        self.wan_counters_ok = False
        self.host_report: host_security.HostReport | None = None
        self.lab_mode = False
        self.mqtt_session_password: str | None = None
        self._public_ip_busy = False
        self.gateway_status: dict | None = None
        self.gateway_error: str | None = None
        self._gateway_busy = False
        self._last_retention = None
        self.gateway_usage_live: dict[str, tuple[float, float]] = {}   # MAC -> (bajada, subida) en bit/s
        self._gw_usage_prev: tuple[float, dict] | None = None
        self._usage_busy = False
        self._load_router_cache()
        theme.apply(QApplication.instance(), self.store.get_setting("theme", "oscuro"))

        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1280, 820)
        self.setMinimumSize(1040, 680)
        if ICON_FILE.exists():
            self.setWindowIcon(QIcon(str(ICON_FILE)))

        self.traffic = TrafficMonitor(self)
        self._build_ui()

        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(lambda: self.start_scan(background=True))
        self.monitor_timer = QTimer(self)
        self.monitor_timer.timeout.connect(self._monitor_tick)
        self._setup_tray()
        self.apply_alert_settings()
        self.set_monitoring(self.store.get_setting("monitor", "0") == "1", initial=True)
        QShortcut(QKeySequence("Ctrl+K"), self, self.open_palette)
        self.admin_timer = QTimer(self)
        self.admin_timer.timeout.connect(self.run_admin_tick)
        self.admin_timer.start(ADMIN_EVERY_MS)
        self.refresh_all()

    def _build_ui(self, current: str = "home") -> None:
        root = QWidget()
        root_l = QHBoxLayout(root)
        root_l.setContentsMargins(0, 0, 0, 0)
        root_l.setSpacing(0)
        root_l.addWidget(self._build_sidebar())

        content = QWidget()
        content.setObjectName("content")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        cl.addWidget(self.stack, 1)
        root_l.addWidget(content, 1)
        self.setCentralWidget(root)

        security_page = SecurityPage(self)
        self.pages = {
            "home": HomePage(self), "devices": DevicesPage(self), "map": MapPage(self),
            "history": HistoryPage(self), "presence": PresencePage(self), "people": PeoplePage(self),
            "wifi": WifiPage(self),
            "connection": ConnectionPage(self), "traffic": TrafficPage(self),
            "intrusion": IntrusionPage(self), "security": security_page, "audit": AuditPage(self, security_page),
            "alerts": AlertsPage(self), "access": AccessPage(self), "router": RouterPage(self),
            "learn": LearnPage(self), "settings": SettingsPage(self),
            "overview": OverviewPage(self), "networks": NetworksPage(self), "performance": PerformancePage(self),
            "device_intel": DeviceIntelPage(self), "anomalies": AnomalyPage(self), "reports": ReportsPage(self),
            "gateway": GatewayPage(self), "rules": RulesPage(self), "schedules": SchedulesPage(self),
            "privacy": PrivacyPage(self), "preferences": PreferencesPage(self), "diagnostics": InstallDiagPage(self),
            "optimizer": WifiOptimizerPage(self), "assistant": AssistantPage(self),
        }
        self.hubs = {key: HubPage(self, key, items) for key, items in HUBS.items()}
        for key, page in self.pages.items():
            if key not in EMBEDDED and key not in HUB_OF:
                self.stack.addWidget(page)
        for hub in self.hubs.values():
            self.stack.addWidget(hub)
        self._select(current if (current in self.pages or current in self.hubs) else "home")

    def rebuild_ui(self, mode: str | None = None) -> None:
        """Vuelve a construir toda la interfaz (cambio de tema claro/oscuro)."""
        if mode:
            self.store.set_setting("theme", mode)
            theme.apply(QApplication.instance(), mode)
        current = self.current_page_key()
        old = self.centralWidget()
        self._build_ui(current)
        if old is not None:
            old.deleteLater()
        self.refresh_all()

    def current_page_key(self) -> str:
        w = self.stack.currentWidget() if hasattr(self, "stack") else None
        if isinstance(w, HubPage):
            return w.current_key()
        return next((k for k, p in getattr(self, "pages", {}).items() if p is w), "home")

    def is_showing(self, key: str) -> bool:
        """¿Está la página `key` a la vista (sola o como pestaña activa de su centro)?"""
        w = self.stack.currentWidget() if hasattr(self, "stack") else None
        if w is not None and w is self.pages.get(key):
            return True
        return isinstance(w, HubPage) and w.current_key() == key

    def toggle_theme(self) -> None:
        self.rebuild_ui("claro" if theme.is_dark() else "oscuro")

    # ------------------------------------------------------------ construcción
    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 18, 0, 14)
        lay.setSpacing(0)
        brand = QHBoxLayout()
        brand.setContentsMargins(18, 0, 16, 12)
        brand.setSpacing(10)
        logo = label()
        logo.setPixmap(icons.pixmap("logo", theme.ACCENT, 30))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label(APP_NAME, "brand"))
        names.addWidget(label(f"{t('Seguridad de tu red')} · v{__version__}", "brandSub"))
        brand.addLayout(names, 1)
        lay.addLayout(brand)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFocusPolicy(Qt.NoFocus)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.nav.setIconSize(QSize(18, 18))
        self._nav_rows: dict[str, int] = {}
        self._nav_items: dict[str, QListWidgetItem] = {}
        for entry in NAV:
            if entry[0] == "section":
                it = QListWidgetItem(t(entry[1]).upper() if entry[1] else "")
                it.setFlags(Qt.NoItemFlags)
                it.setData(Qt.UserRole, None)
                it.setData(Qt.UserRole + 1, entry[1])
            else:
                key, icon, text = entry
                it = QListWidgetItem(f"  {t(text)}")
                it.setIcon(icons.nav_icon(icon, theme.SIDEBAR_TEXT, "#ffffff"))
                it.setData(Qt.UserRole, key)
                self._nav_rows[key] = self.nav.count()
                self._nav_items[key] = it
            self.nav.addItem(it)
        for page_key, hub_key in HUB_OF.items():
            self._nav_items[page_key] = self._nav_items[hub_key]
        self.nav.currentItemChanged.connect(self._on_nav)
        lay.addWidget(self.nav, 1)
        self.b_theme = QPushButton()
        self.b_theme.setObjectName("themeToggle")
        self.b_theme.setCursor(Qt.PointingHandCursor)
        self.b_theme.clicked.connect(self.toggle_theme)
        self._set_theme_button()
        wrap = QHBoxLayout()
        wrap.setContentsMargins(16, 8, 16, 6)
        wrap.addWidget(self.b_theme)
        lay.addLayout(wrap)
        foot = label(t("Herramienta para mirar,\nno para entrar."), "brandSub")
        foot.setContentsMargins(20, 4, 12, 0)
        lay.addWidget(foot)
        return side

    def _set_theme_button(self) -> None:
        dark = theme.is_dark()
        self.b_theme.setIcon(icons.icon("sun" if dark else "moon", theme.SIDEBAR_TEXT, 16))
        self.b_theme.setText("  " + (t("Modo claro") if dark else t("Modo oscuro")))

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("topbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(28, 10, 20, 10)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        self.top_title = label(t("Buscando tu red…"), "topTitle")
        texts.addWidget(self.top_title)
        self.top_sub = label("", "small")
        texts.addWidget(self.top_sub)
        lay.addLayout(texts, 1)
        self.lab_banner = label("🧪 " + t("MODO LABORATORIO: red simulada"), "pill")
        self.lab_banner.setStyleSheet(f"background:{theme.WARN_SOFT}; color:{theme.WARN}; padding:4px 10px; "
                                      "border-radius:10px; font-weight:600;")
        self.lab_banner.setVisible(self.lab_mode)
        lay.addWidget(self.lab_banner)
        b_search = button("", None, self.open_palette, t("Buscar (Ctrl+K)"))
        b_search.setIcon(icons.icon("search", theme.MUTED, 16))
        lay.addWidget(b_search)
        self.top_progress = QProgressBar()
        self.top_progress.setTextVisible(False)
        self.top_progress.setFixedWidth(180)
        self.top_progress.hide()
        lay.addWidget(self.top_progress)
        self.b_scan = button(t("Escanear ahora"), "primary", lambda: self.start_scan())
        self.b_scan.setIcon(icons.icon("scan", theme.ON_ACCENT, 16))
        lay.addWidget(self.b_scan)
        return bar

    def _on_nav(self, current: QListWidgetItem, previous: QListWidgetItem) -> None:
        if current is None:
            return
        key = current.data(Qt.UserRole)
        if key is None:  # cabecera de sección: volvemos a la anterior
            if previous is not None:
                self.nav.setCurrentItem(previous)
            return
        hub = self.hubs.get(key)
        if hub is not None:
            self.stack.setCurrentWidget(hub)
            hub.refresh_visible()
            return
        page = self.pages.get(key)
        if page is not None:
            self.stack.setCurrentWidget(page)
            if key in ("map", "traffic"):
                page.refresh()

    def _select(self, key: str) -> None:
        if key in EMBEDDED:
            parent, tab = EMBEDDED[key]
            self._select(parent)
            getattr(self.pages[parent], "show_tab", lambda _i: None)(tab)
        elif key in HUB_OF:
            hub_key = HUB_OF[key]
            self.hubs[hub_key].show_key(key)
            self.nav.setCurrentRow(self._nav_rows[hub_key])
        elif key in self._nav_rows:
            self.nav.setCurrentRow(self._nav_rows[key])

    def go(self, key: str) -> None:
        self._select(key)
        if self.isHidden():
            self.show_window()

    # ------------------------------------------------------------ bandeja
    def _setup_tray(self) -> None:
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = QIcon(str(ICON_FILE)) if ICON_FILE.exists() else self.windowIcon()
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        for text, fn in [(t("Abrir WifiQuién"), self.show_window), (t("Escanear ahora"), lambda: self.start_scan()),
                         (None, None), (t("Salir"), self.quit_app)]:
            if text is None:
                menu.addSeparator()
                continue
            act = QAction(text, menu)
            act.triggered.connect(fn)
            menu.addAction(act)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.show_window() if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick)
            else None)
        self.tray.messageClicked.connect(lambda: self.go("home"))
        self._tray_menu = menu

    def notify(self, title: str, text: str, warning: bool = False, ms: int = 9000) -> None:
        if self.tray and (self.tray.isVisible() or not self.isVisible()):
            self.tray.showMessage(title, text, QSystemTrayIcon.Warning if warning else QSystemTrayIcon.Information, ms)
        elif self.tray:
            self.tray.show()
            self.tray.showMessage(title, text, QSystemTrayIcon.Warning if warning else QSystemTrayIcon.Information, ms)

    def alerts_enabled(self) -> bool:
        return self.store.get_setting("alerts", "0") == "1"

    def apply_alert_settings(self) -> None:
        minutes = int(self.store.get_setting("interval", "15"))
        if self.alerts_enabled():
            self.scan_timer.start(minutes * 60 * 1000)
            if self.tray:
                self.tray.show()
        else:
            self.scan_timer.stop()
            if self.tray and self.isVisible():
                self.tray.hide()

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self) -> None:
        self._quitting = True
        self.close()
        QApplication.quit()

    def start(self) -> None:
        if self._start_minimized and self.tray:
            self.tray.show()
        else:
            self.show()
            if not self.store.get_setting("notice_shown") and not self.store.get_setting("wizard_done"):
                self.run_wizard()
        self.start_scan(background=self._start_minimized)
        run_in_thread(self, wifi_quality.status, on_done=self.on_wifi_status, on_fail=lambda _m: None)
        if self.store.get_setting("agent_enabled", "0") == "1":
            err = self.start_agent()
            if err:
                self.notify(APP_NAME, err, warning=True)

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._quitting and self.alerts_enabled() and self.tray:
            event.ignore()
            self.hide()
            self.tray.show()
            if self.store.get_setting("tray_hint_shown") != "1":
                self.tray.showMessage(APP_NAME, t("Sigo vigilando tu wifi desde aquí. Clic derecho en el icono "
                                                  "para salir."), QSystemTrayIcon.Information, 5000)
                self.store.set_setting("tray_hint_shown", "1")
            return
        self.scan_timer.stop()
        self.monitor_timer.stop()
        self.traffic.stop()
        self.stop_agent()
        wait_all_threads(2000)
        self.store.close()
        if self.tray:
            self.tray.hide()
        super().closeEvent(event)
        QApplication.quit()

    # ------------------------------------------------------------ escaneo
    def start_scan(self, background: bool = False) -> None:
        if self.scanning:
            return
        self.scanning = True
        self.b_scan.setEnabled(False)
        self.top_progress.setValue(0)
        self.top_progress.show()
        self.top_title.setText(t("Escaneando tu red…"))
        self.refresh_home()
        job = _scan_job
        if self.lab_mode:
            step = int(self.store.get_setting("lab_step", "0"))
            self.store.set_setting("lab_step", str(step + 1))

            def job(progress=None, step=step):
                return lab.scan_step(step, progress)
        run_in_thread(self, job, on_done=lambda res: self.on_scanned(res, background),
                      on_fail=self.on_scan_failed, on_progress=self._on_progress)

    def _on_progress(self, done: int, total: int) -> None:
        self.top_progress.setMaximum(total)
        self.top_progress.setValue(done)

    def on_scan_failed(self, msg: str) -> None:
        self.scanning = False
        self.b_scan.setEnabled(True)
        self.top_progress.hide()
        self.top_title.setText(t("No se pudo escanear"))
        self.top_sub.setText(msg)

    def on_scanned(self, result, background: bool) -> None:
        local, found, v6 = result
        self.scanning = False
        self.b_scan.setEnabled(True)
        self.top_progress.hide()
        network = str(local.network)
        before = {p.device.key: p.at_home for p in self.store.presence(network)} if self.local else {}
        if self.local and str(self.local.network) != network:
            self.traffic.reset_network()
        self.local = local
        self.ipv6_info = v6
        started = self.now_iso()
        self.devices = self.store.record_scan(network, found)
        self.store.ensure_network(network)
        self._attach_ipv6()
        if self.last_speed is None:
            speeds = self.store.speeds(network, 1)
            self.last_speed = speeds[0] if speeds else None
        issues = security.check_and_record(self.store, network, self.devices)
        raised = intrusion.record_security_issues(self.alerts, network, issues)
        raised += intrusion.analyze(self.store, self.alerts, network, self.devices, started,
                                    self.store.get_setting("sensitivity", intrusion.NORMAL))
        for mac, name, status in access.verify(self.store, network, self._verify_adapter()):
            a = self.alerts.raise_alert(
                network, alerts.CAT_ACCESS, alerts.MEDIUM if status == access.STILL_SEEN else alerts.INFO,
                f"{name}: {t(access.STATUS_LABEL[status])}",
                detail=f"MAC {mac}", reason=t("Comprobado con los escaneos posteriores al bloqueo."),
                advice=(t("El bloqueo no está funcionando: revisa el filtro del router o cambia la contraseña del wifi.")
                        if status in (access.STILL_SEEN, access.FAILED) else t("No hace falta hacer nada.")),
                dedup=f"access:{mac}:{status}")
            if a:
                raised.append(a)
        raised += self._analytics_after_scan(network)
        raised += intrusion.critical_missing(self.store, self.alerts, network, self.devices)
        raised += intrusion.record_ip_conflicts(self.store, self.alerts, network, found)
        if not self.lab_mode:
            self.traffic.start()
            self.check_public_ip()
        self.publish_mqtt([d for d in self.devices if d.is_new])
        self.refresh_all()
        self._notify_alerts(raised, background)
        if before and self.store.get_setting("presence_alerts", "0") == "1":
            for p in self.store.presence(network):
                was = before.get(p.device.key)
                if was is not None and was != p.at_home:
                    verb = t("ha llegado a casa") if p.at_home else t("se ha ido")
                    self.notify(APP_NAME, f"{p.device.display_name} {verb}.")
        if self.store.get_setting("monitor", "0") == "1" and self.conn_state is None:
            self._monitor_tick()

    def _notify_alerts(self, raised: list, background: bool = False) -> None:
        """Notificación de Windows solo para las categorías elegidas y sin repetir (el motor ya deduplica)."""
        wanted = [a for a in raised if self.alerts.notifies(a.category)]
        if not wanted:
            return
        wanted.sort(key=lambda a: a.rank, reverse=True)
        top = wanted[0]
        title = t(top.title) if len(wanted) == 1 else f"{len(wanted)} {t('alertas nuevas en tu red')}"
        text = (top.detail or top.reason or "")[:200]
        self.notify(title, text, warning=top.rank >= 2, ms=10000)

    def _attach_ipv6(self) -> None:
        v6 = self.ipv6_info
        if not v6:
            return
        for d in self.devices:
            if d.is_self:
                d.ipv6 = list(v6.own)
            elif d.mac:
                d.ipv6 = v6.neighbors.get(d.mac.upper(), [])

    def reload_devices(self) -> None:
        """Relee nombres, tipos, notas… sin perder la marca de «nuevo» del último escaneo."""
        if not self.local:
            return
        fresh = {d.key: d for d in self.store.devices(str(self.local.network))}
        for i, d in enumerate(self.devices):
            if d.key in fresh:
                f = fresh[d.key]
                f.is_new, f.online, f.ipv6 = d.is_new, d.online, d.ipv6
                self.devices[i] = f
        self.refresh_all()

    def open_device(self, key: str | None, tab: str | None = None) -> None:
        if not key:
            return
        dev = next((d for d in self.devices if d.key == key), None)
        if dev is None and self.local:
            dev = self.store.device(str(self.local.network), key)
        if dev:
            DeviceDialog(self, dev, tab).exec()

    # ------------------------------------------------------------ administración
    def authorize_admin(self, parent, what: str) -> bool:
        """Pide el PIN de administración si hay uno y la sesión está bloqueada."""
        if self.admin.unlocked:
            return True
        pin, ok = QInputDialog.getText(parent, APP_NAME, f"{t('PIN de administración para')}: {what}",
                                       QLineEdit.Password)
        if not ok:
            return False
        try:
            good = self.admin.unlock(pin)
        except PermissionError as exc:
            QMessageBox.warning(parent, APP_NAME, t(str(exc)))
            return False
        if not good:
            QMessageBox.warning(parent, APP_NAME, t("PIN incorrecto."))
        return good

    def confirm_admin(self, parent, title: str, text: str) -> bool:
        """Confirmación explícita + PIN (si lo hay) para acciones que afectan a otros aparatos."""
        if QMessageBox.question(parent, title, text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return False
        return self.authorize_admin(parent, title)

    # ------------------------------------------------------------ agente receptor de avisos
    def start_agent(self) -> str | None:
        """Enciende el agente dentro de la app. Devuelve un error legible o None."""
        from wifiquien import messenger, paths

        if self.agent:
            return None
        state = messenger.AgentState(paths.data_dir() / "agente.json",
                                     secret.protect if secret.available() else None,
                                     secret.unprotect if secret.available() else None)
        name = self.store.get_setting("agent_name", "") or self.store.get_setting("messenger_sender_name", "") \
            or APP_NAME
        agent = messenger.Agent(state, name, on_message=self._agent_bridge.received.emit)
        try:
            agent.start("0.0.0.0", messenger.PORT)
        except OSError as exc:
            return f"{t('No se pudo abrir el puerto')} {messenger.PORT}: {exc}"
        self.agent = agent
        return None

    def stop_agent(self) -> None:
        if self.agent:
            self.agent.stop()
            self.agent = None

    def _on_agent_message(self, rec: dict) -> None:
        from wifiquien import messenger

        kind = t(messenger.KINDS.get(rec.get("kind"), ""))
        who = rec.get("sender_name") or APP_NAME
        when = f" ({rec['when'].replace('T', ' ')})" if rec.get("when") else ""
        title = f"{kind} · {who}"
        body = (rec.get("title") or "") + (": " if rec.get("title") and rec.get("text") else "") + \
            (rec.get("text") or "") + when
        self.notify(title, body[:250], warning=rec.get("kind") == messenger.KIND_DISCONNECT)
        if rec.get("kind") == messenger.KIND_AUTH and self.agent:
            r = QMessageBox.question(self, title, f"{body}\n\n{t('¿Lo autorizas?')}",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            self.agent.state.answer(rec["id"], r == QMessageBox.Yes)
        for page in ("settings",):
            pg = self.pages.get(page)
            if hasattr(pg, "refresh_agent"):
                pg.refresh_agent()

    # ------------------------------------------------------------ pintar
    def refresh_all(self) -> None:
        self.devices.sort(key=lambda d: (not d.is_new, not d.is_gateway, ip_key(d.ip)))
        self._refresh_topbar()
        for key, page in self.pages.items():
            if key == "map" and not self.is_showing("map"):
                continue  # el mapa se dibuja al abrirlo
            page.refresh()
        new = sum(d.is_new for d in self.devices)
        self._nav_items["devices"].setText(f"  {t('Dispositivos')}" + (f"   ● {new}" if new else ""))
        open_alerts = self.alerts.open_count(str(self.local.network)) if self.local else 0
        self._nav_items["alerts"].setText(f"  {t('Alertas')}" + (f"   ● {open_alerts}" if open_alerts else ""))
        self._update_tray()

    def refresh_home(self) -> None:
        self._refresh_topbar()
        self.pages["home"].refresh()

    def _refresh_topbar(self) -> None:
        if self.scanning:
            return
        if not self.local:
            self.top_title.setText(t("Buscando tu red…"))
            return
        n = len(self.devices)
        new = sum(d.is_new for d in self.devices)
        title = f"{n} {t('dispositivos en tu red')}"
        if new:
            title += f" · {new} {t('nuevo(s)')}"
        self.top_title.setText(title)
        self.top_title.setStyleSheet(f"color:{theme.DANGER};" if new else "")
        last = self.store.last_scan(str(self.local.network))
        parts = [f"{t('Red')} {self.local.network}", f"{t('este equipo')} {self.local.ip}"]
        if self.wifi_status and self.wifi_status.connected:
            parts.insert(0, f"📶 {self.wifi_status.ssid}")
        if last:
            parts.append(f"{t('último escaneo')} {last['at'][11:16]}")
        cur = self.traffic.current.get("internet") or self.traffic.current.get("equipo")
        if cur is not None:
            from wifiquien.traffic import human_rate
            parts.append(f"↓ {human_rate(cur.down_bps)}  ↑ {human_rate(cur.up_bps)}")
        if self.alerts_enabled():
            parts.append(t("vigilando en segundo plano"))
        self.top_sub.setText("  ·  ".join(parts))

    def retranslate(self) -> None:
        self.rebuild_ui()

    # ------------------------------------------------------------ wifi / conexión
    def on_wifi_status(self, st) -> None:
        self.wifi_status = st
        self._refresh_topbar()
        self.pages["wifi"].refresh()
        self.pages["home"].refresh()
        self.pages["learn"].refresh()

    def set_monitoring(self, enabled: bool, initial: bool = False) -> None:
        self.store.set_setting("monitor", "1" if enabled else "0")
        if enabled:
            self.monitor_timer.start(MONITOR_EVERY_MS)
            if not initial:
                self._monitor_tick()
        else:
            self.monitor_timer.stop()
        for key in ("connection", "settings"):
            page = self.pages.get(key) if hasattr(self, "pages") else None
            if page is None:
                continue
            cb = getattr(page, "monitor_cb", None) or getattr(page, "cb_monitor", None)
            if cb is not None and cb.isChecked() != enabled:
                cb.blockSignals(True)
                cb.setChecked(enabled)
                cb.blockSignals(False)
        if not initial and hasattr(self, "pages"):
            self.refresh_home()

    def _monitor_tick(self, done=None) -> None:
        if self._mon_busy or self.lab_mode:
            if done:
                done()
            return
        self._mon_busy = True

        def finished(state):
            self._mon_busy = False
            self.on_conn_state(state)
            if done:
                done()

        def failed(_msg):
            self._mon_busy = False
            if done:
                done()

        run_in_thread(self, monitor.check, self.gateway_ip(), on_done=finished, on_fail=failed)

    def check_connection(self, done=None) -> None:
        self._monitor_tick(done)

    def on_conn_state(self, state: monitor.ConnState) -> None:
        self.conn_state = state
        if self.local:
            net = str(self.local.network)
            self.store.record_latency(net, state.router_ms, state.internet_ms,
                                      loss_pct=state.loss_pct, jitter_ms=state.jitter_ms)
            eng = AN.Engine(self.store, net)
            eng.collect([AN.LatencyProvider(state)])
            self._raise_anomalies(net, anomaly.check_latency(eng))
            notice = self.store.record_connectivity(net, state.status)
            if notice:
                self.notify(APP_NAME, notice, warning=state.status != monitor.OK)
        self.pages["connection"].refresh()
        self.refresh_home()

    def record_speed(self, res) -> None:
        if self.local:
            self.store.record_speed(str(self.local.network), res.down_mbps, res.up_mbps, res.ping_ms)
            speeds = self.store.speeds(str(self.local.network), 1)
            self.last_speed = speeds[0] if speeds else None
        self.pages["connection"].refresh()
        self.refresh_home()

    # ------------------------------------------------------------ router
    def set_router_results(self, facts: router_check.RouterFacts, info: RouterInfo) -> None:
        self.router_facts = facts
        self.router_info = info
        self.router_checks = router_check.run_checks(facts)
        self.store.set_setting("router_cache", json.dumps({
            "facts": dataclasses.asdict(facts), "info": dataclasses.asdict(info), "at": self.now_iso()}))
        if facts.gateway and self.local:
            self.store.set_ports(str(self.local.network), facts.gateway, facts.open_ports)
            self.reload_devices()
        else:
            self.refresh_all()

    def _load_router_cache(self) -> None:
        raw = self.store.get_setting("router_cache")
        if not raw:
            return
        try:
            data = json.loads(raw)
            f = data["facts"]
            facts = router_check.RouterFacts(f["gateway"], f["open_ports"], f["upnp_server"],
                                             router_check.WifiInfo(**f["wifi"]))
            self.router_facts = facts
            self.router_checks = router_check.run_checks(facts)
            self.router_info = RouterInfo(**data["info"])
        except (KeyError, TypeError, ValueError):
            pass

    def router_done_ids(self) -> set[str]:
        try:
            return set(json.loads(self.store.get_setting("router_done", "[]")))
        except ValueError:
            return set()

    # ------------------------------------------------------------ router, auditoría y acceso
    def router_env(self) -> routers.Environment:
        info = self.router_info
        return routers.Environment(
            gateway=self.gateway_ip(), manufacturer=info.manufacturer if info else None,
            model=info.summary if info else None,
            upnp_info=bool(info and (info.manufacturer or info.model_name)),
            wan_counters=self.traffic.last.get("internet") is not None,
            reachable=bool(self.conn_state and self.conn_state.router_ok) or bool(self.gateway_ip()),
        )

    def router_adapter(self) -> routers.RouterAdapter:
        """Adaptador según el método de control elegido para esta red (Gateway y control)."""
        env = self.router_env()
        prof = self.store.network_profile(str(self.local.network)) if self.local else None
        backend = prof["control_backend"] if prof else None
        net = str(self.local.network) if self.local else ""
        if backend == "gateway" and prof["gateway_url"]:
            client = self._gateway_client(prof["gateway_url"], net)
            if client is not None:
                return routers.GatewayAdapter(env, client, self.gateway_status)
        if backend in ("openwrt", "fritzbox", "mikrotik", "unifi"):
            user, pwd, opts = self.router_credentials(backend)
            if backend == "openwrt":
                return routers.OpenWrtAdapter(env, user, pwd)
            from wifiquien import router_apis

            if backend == "fritzbox":
                ad = router_apis.FritzBoxAdapter(env, user, pwd)
                ad.candidates = ({r["mac"] for r in self.store.access_rules(net)} |
                                 {r["mac"] for r in self.store.schedules(net)})
                return ad
            if backend == "mikrotik":
                return router_apis.MikroTikAdapter(env, user, pwd, https=opts.get("https", True),
                                                   insecure_tls=opts.get("insecure_tls", False))
            return router_apis.UniFiAdapter(env, opts.get("url", ""), user, pwd, opts.get("site", "default"),
                                            unifi_os=opts.get("unifi_os", True),
                                            insecure_tls=opts.get("insecure_tls", False))
        return routers.adapter_for(env)

    def router_credentials(self, backend: str) -> tuple[str, str, dict]:
        """Usuario, contraseña (descifrada con DPAPI) y opciones del router con API de esta red."""
        net = str(self.local.network) if self.local else ""
        user = self.store.get_setting(f"{backend}_user:{net}", "")
        enc = self.store.get_setting(f"{backend}_pass:{net}", "")
        try:
            pwd = secret.unprotect(enc) if enc else ""
        except Exception:  # noqa: BLE001
            pwd = ""
        try:
            opts = json.loads(self.store.get_setting(f"{backend}_opts:{net}", "{}") or "{}")
        except ValueError:
            opts = {}
        return user, pwd, opts

    def _gateway_client(self, url: str, net: str):
        from wifiquien import gateway_client

        enc = self.store.get_setting(f"gateway_token:{net}", "")
        try:
            token = secret.unprotect(enc) if enc else ""
            return gateway_client.GatewayClient(url, token) if token else None
        except Exception:  # noqa: BLE001
            return None

    def refresh_gateway_status(self, done=None) -> None:
        """Pregunta al gateway su estado (en segundo plano). Sin respuesta = sin control automático."""
        prof = self.store.network_profile(str(self.local.network)) if self.local else None
        client = self._gateway_client(prof["gateway_url"], str(self.local.network)) \
            if prof and prof["gateway_url"] else None
        if client is None or self._gateway_busy:
            self.gateway_error = None if client else t("Falta la dirección o el token del gateway.")
            if done:
                done()
            return
        self._gateway_busy = True

        def ok(st):
            self._gateway_busy = False
            self.gateway_status, self.gateway_error = st, None
            if done:
                done()

        def fail(msg):
            self._gateway_busy = False
            self.gateway_status, self.gateway_error = None, msg
            if done:
                done()

        run_in_thread(self, client.status, on_done=ok, on_fail=fail)

    def poll_gateway_usage(self, done=None) -> None:
        """Lee los contadores por aparato del gateway y guarda el intervalo como métricas."""
        st = self.gateway_status
        adapter = self.router_adapter() if self.local else None
        if not isinstance(adapter, routers.GatewayAdapter) or not st or not st.get("accounting") or self._usage_busy:
            if done:
                done()
            return
        self._usage_busy = True
        net = str(self.local.network)

        def ok(res):
            import time as _time

            self._usage_busy = False
            now_t = _time.monotonic()
            devices = res.get("devices", [])
            if self._gw_usage_prev is not None:
                t0, prev = self._gw_usage_prev
                prov = AN.GatewayUsageProvider(prev, devices, now_t - t0)
                items = prov.collect(self.store, net)
                AN.Engine(self.store, net).record(items)
                live = {}
                for m in items:
                    if m.metric in ("bajada_aparato", "subida_aparato"):
                        cur = live.get(m.device_key, [0.0, 0.0])
                        cur[0 if m.metric == "bajada_aparato" else 1] = m.value
                        live[m.device_key] = cur
                self.gateway_usage_live = {k: (v[0], v[1]) for k, v in live.items()}
            self._gw_usage_prev = (now_t, {d["ip"]: d for d in devices if d.get("ip")})
            if self.is_showing("traffic"):
                self.pages["traffic"].refresh()
            if done:
                done()

        def fail(_msg):
            self._usage_busy = False
            if done:
                done()

        run_in_thread(self, adapter.client.usage, on_done=ok, on_fail=fail)

    def _verify_adapter(self):
        if self.lab_mode or not self.local:
            return None
        adapter = self.router_adapter()
        return adapter if adapter.supports(routers.ACCESS) else None

    def verify_access(self) -> None:
        if not self.local:
            return
        net = str(self.local.network)
        for mac, name, status in access.verify(self.store, net, self._verify_adapter()):
            self.alerts.raise_alert(net, alerts.CAT_ACCESS, alerts.MEDIUM if status in (
                access.FAILED, access.STILL_SEEN) else alerts.INFO, f"{name}: {t(access.STATUS_LABEL[status])}",
                detail=f"MAC {mac}", dedup=f"access:{mac}:{status}")

    def _analytics_after_scan(self, network: str) -> list:
        """Métricas del escaneo + anomalías (aparatos de más, nuevos de madrugada, horas inusuales)."""
        if self.lab_mode:
            return []
        eng = AN.Engine(self.store, network)
        online = [d for d in self.devices if d.online]
        found = anomaly.run_all(eng, current_devices=online, new_devices=[d for d in self.devices if d.is_new])
        eng.collect([AN.ScanProvider(online)])
        tl = device_intel.scan_timeline(self.store, network, 30)
        for d in online:
            if d.is_self or d.is_gateway:
                continue
            dev = device_intel.unusual_now(device_intel.profile(d.key, tl))
            if dev:
                found.append(anomaly.from_deviation(dev))
        found += anomaly.check_traffic(eng)
        return self._raise_anomalies(network, found)

    def _raise_anomalies(self, network: str, found: list) -> list:
        raised = []
        for a in found:
            if self.store.add_anomaly(network, a):
                al = self.alerts.raise_alert(
                    network, alerts.CAT_ANOMALY, alerts.LOW if a.confidence < 0.6 else alerts.MEDIUM, a.title,
                    detail="; ".join(f"{k}: {v}" for k, v in a.evidence.items()), reason=a.reason, advice=a.advice,
                    device_key=a.device_key or None, dedup=f"anomaly:{a.dedup}")
                if al:
                    raised.append(al)
        return raised

    def _maybe_check_updates(self) -> None:
        """Aviso de versiones: solo si el usuario lo activó, y como mucho una vez al día."""
        from wifiquien import updates

        if self.store.get_setting("update_check", "0") != "1" or getattr(self, "_upd_busy", False):
            return
        if not updates.due(self.store.get_setting("update_last", "") or None):
            return
        self._upd_busy = True
        self.store.set_setting("update_last", datetime.now().isoformat(timespec="seconds"))

        def done(info):
            self._upd_busy = False
            if info.newer and self.store.get_setting("update_notified", "") != info.latest:
                self.store.set_setting("update_notified", info.latest)
                self.notify(APP_NAME, f"{t('Hay una versión nueva')}: {info.latest}. {t('Mira Preferencias.')}")

        def fail(_m):
            self._upd_busy = False

        run_in_thread(self, updates.check, on_done=done, on_fail=fail)

    def run_admin_tick(self) -> None:
        """Cada minuto: horarios y bloqueos temporales; cada hora, informes programados; cada día, limpieza."""
        if not self.local or self.lab_mode:
            return
        net = str(self.local.network)
        try:
            notes = schedules.tick(self.store, net, self.router_adapter())
        except Exception as exc:  # noqa: BLE001
            notes = [schedules.Notice("error", f"{t('Error en los horarios')}: {exc}")]
        for n in notes:
            self.notify(APP_NAME, n.text, warning=n.level != "info")
            self.store.add_event(net, "bloqueo", n.text, "")
        now = datetime.now()
        if self._last_retention is None or now - self._last_retention > timedelta(hours=24):
            self._last_retention = now
            try:
                self.store.apply_retention(int(self.store.get_setting("retention_raw_days", "14")),
                                           int(self.store.get_setting("retention_days", "400")))
            except Exception:  # noqa: BLE001
                pass
        if now.minute == 0 or not getattr(self, "_reports_checked", False):
            self._reports_checked = True
            for period in [p for p in self.store.get_setting("auto_reports", "").split(",") if p]:
                if netreport.due(self.store, net, period):
                    try:
                        paths = netreport.generate(self.store, self.alerts, net, period)
                        self.notify(APP_NAME, f"{t('Informe generado')}: {paths[0].name}")
                    except Exception as exc:  # noqa: BLE001
                        self.notify(APP_NAME, f"{t('No se pudo generar el informe')}: {exc}", warning=True)
        self._maybe_check_updates()
        prof = self.store.network_profile(net)
        if prof and prof["control_backend"] == "gateway":
            if now.minute % 5 == 0:
                self.refresh_gateway_status()
            self.poll_gateway_usage()
        for key in ("rules", "schedules"):
            if self.is_showing(key):
                self.pages[key].refresh()

    def own_macs(self) -> set[str]:
        macs = {self.local.mac} if self.local and self.local.mac else set()
        macs |= {d.mac for d in self.devices if d.is_self and d.mac}
        return macs

    def own_link(self) -> str:
        """Cómo está conectado ESTE equipo (lo único que se sabe con certeza)."""
        if self.wifi_status and self.wifi_status.connected:
            return "Wifi"
        if self.local and self.local.interface and "wi" not in self.local.interface.lower():
            return "Cable"
        return "No determinado"

    def run_audit(self, save: bool = True) -> audit.AuditResult | None:
        if not self.local:
            return None
        net = str(self.local.network)
        unknown = [d for d in self.devices if d.online and not d.known and not d.trusted]
        res = audit.run(
            router_checks=self.router_checks,
            wifi_auth=self.router_facts.wifi.auth if self.router_facts else None,
            router_model=self.router_info.summary if self.router_info else None,
            upnp_risky=self.risky_upnp(), upnp_error=self.upnp_error, dhcp=self.dhcp_result, dns=self.dns_items,
            security_alerts=self.recent_security_alerts(), unknown_devices=unknown,
            manual_done=self.router_done_ids(), statuses=self.store.risk_statuses(net),
            extra=host_security.findings(self.host_report) if self.host_report else None)
        self.audit_result = res
        if save:
            self.store.record_audit(net, res.score, res.as_dicts())
            self.store.add_event(net, "auditoria", f"Auditoría: {res.score}/100 ({res.grade}), "
                                                   f"{len(res.risks)} riesgo(s) comprobado(s)")
            for f in res.risks:
                if f.status == audit.PENDING and f.severity in (alerts.HIGH, alerts.CRITICAL):
                    a = self.alerts.raise_alert(net, alerts.CAT_SECURITY, f.severity, f.title, detail=f.detail,
                                                reason=t("Detectado en la auditoría de seguridad."),
                                                advice=f.advice, dedup=f"audit:{f.id}", quiet_hours=24 * 7)
                    if a:
                        self._notify_alerts([a])
        return res

    # ------------------------------------------------------------ ayudas para las páginas
    def gateway_ip(self) -> str | None:
        gw = next((d for d in self.devices if d.is_gateway), None)
        return gw.ip if gw else None

    def recent_security_alerts(self, days: int = 7):
        if not self.local:
            return []
        net = str(self.local.network)
        cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        cleared = self.store.get_setting(f"alerts_cleared:{net}", "")
        return [a for a in self.store.sec_alerts(net) if a.at >= cutoff and a.at > cleared]

    def risky_upnp(self):
        return upnp.risky(self.upnp_mappings) if self.upnp_mappings else []

    def store_iso_days_ago(self, days: float) -> str:
        return (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")

    def today(self) -> str:
        return datetime.now().strftime("%Y-%m-%d")

    def now_iso(self) -> str:
        return datetime.now().isoformat(timespec="seconds")

    def learn_context(self) -> learn.LearnContext:
        w = self.wifi_status
        base = dict(
            dns_servers=self.dns_servers,
            ipv6_own=self.ipv6_info.own if self.ipv6_info else [],
            ipv6_global=bool(self.ipv6_info and self.ipv6_info.has_global),
            wifi_band=w.band if w and w.connected else None,
            wifi_channel=w.channel if w and w.connected else None,
        )
        if not base["dns_servers"]:
            try:
                from wifiquien.dns_check import system_servers

                self.dns_servers = system_servers()
                base["dns_servers"] = self.dns_servers
            except Exception:  # noqa: BLE001
                pass
        if not self.local:
            return learn.LearnContext(**base)
        gw = next((d for d in self.devices if d.is_gateway), None)
        return learn.LearnContext(
            network=str(self.local.network), local_ip=self.local.ip, local_mac=self.local.mac,
            gateway_ip=gw.ip if gw else None, gateway_mac=gw.mac if gw else None,
            gateway_vendor=gw.vendor if gw and gw.vendor != oui.UNKNOWN_LABEL else None,
            devices=[(d.ip, d.mac, d.vendor, d.hostname) for d in self.devices],
            router_ports=(self.router_facts.open_ports if self.router_facts else (gw.open_ports if gw else None)),
            **base,
        )

    # ------------------------------------------------------------ acciones
    def export_csv(self) -> None:
        if not self.local:
            return
        path, _ = QFileDialog.getSaveFileName(self, t("Exportar"), "wifiquien.csv", "CSV (*.csv)")
        if path:
            n = self.store.export_csv(str(self.local.network), path)
            QMessageBox.information(self, APP_NAME, f"{t('Exportados')} {n} {t('dispositivos')}.")

    def build_report_html(self) -> str:
        net = str(self.local.network)
        lat = self.store.latency(net, 24)
        good_r = [s.router_ms for s in lat if s.router_ms is not None]
        good_i = [s.internet_ms for s in lat if s.internet_ms is not None]
        latency = (round(sum(good_r) / len(good_r), 1) if good_r else None,
                   round(sum(good_i) / len(good_i), 1) if good_i else None, len(lat))
        private = self.store.get_setting("report_private", "0") == "1"
        devices = privacy.anonymize_devices(self.devices) if private else self.devices
        wifi = privacy.anonymize_wifi(self.wifi_status) if private else self.wifi_status
        return report.build(
            net, devices, checks=self.router_checks, private=private,
            wifi=wifi, wifi_tips=wifi_quality.advice(self.wifi_status) if self.wifi_status else None,
            security=self.recent_security_alerts(30), outages=self.store.outages(net), speed=self.last_speed,
            router=self.router_info, dns=self.dns_items, dhcp=self.dhcp_result, latency=latency,
            ipv6=self.ipv6_info, upnp=self.upnp_mappings,
        )

    def save_report(self, fmt: str = "pdf") -> None:
        if not self.local:
            QMessageBox.information(self, APP_NAME, t("Haz un escaneo primero."))
            return
        ext, filt = ("pdf", "PDF (*.pdf)") if fmt == "pdf" else ("html", t("Página web") + " (*.html)")
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar informe"), f"informe-red.{ext}", filt)
        if not path:
            return
        html = self.build_report_html()
        try:
            if fmt == "pdf":
                report.save_pdf(html, path)
            else:
                Path(path).write_text(html, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo guardar')}: {exc}")
            return
        QMessageBox.information(self, APP_NAME, t("Informe guardado."))

    def update_oui(self) -> None:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = oui.update_database()
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo descargar')}: {exc}")
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, APP_NAME, f"{t('Base de fabricantes lista')} ({n}). {t('Vuelvo a escanear.')}")
        self.start_scan()

    # ------------------------------------------------------------ 0.5.0
    def run_wizard(self) -> None:
        wiz = Wizard(self)
        if wiz.exec():
            i18n.set_language(self.store.get_setting("language", "es"))
            if wiz.result_monitor:
                self.set_monitoring(True)
            self.apply_alert_settings()
            self.rebuild_ui(self.store.get_setting("theme", "oscuro"))
        else:
            self.store.set_setting("notice_shown", "1")

    def open_palette(self) -> None:
        CommandPalette(self).exec()

    def open_reservations(self) -> None:
        if not self.local:
            QMessageBox.information(self, APP_NAME, t("Haz un escaneo primero."))
            return
        ReservationsDialog(self).exec()

    def _update_tray(self) -> None:
        """Mini panel de la bandeja: resumen al pasar el ratón y estado en el menú."""
        if not self.tray:
            return
        net = str(self.local.network) if self.local else None
        unknown = sum(1 for d in self.devices if not d.known and not d.trusted)
        open_alerts = self.alerts.open_count(net) if net else 0
        c = self.conn_state
        inet = "—" if c is None else (f"{c.internet_ms:.0f} ms" if c.internet_ok and c.internet_ms else
                                      t("sin Internet"))
        lines = [f"{APP_NAME}" + (" (lab)" if self.lab_mode else ""),
                 f"{len(self.devices)} {t('aparatos')} · {unknown} {t('sin identificar')}",
                 f"Internet: {inet} · {open_alerts} {t('alertas')}"]
        self.tray.setToolTip("\n".join(lines)[:120])
        menu = self._tray_menu
        for act in getattr(self, "_tray_status", []):
            menu.removeAction(act)
        self._tray_status = []
        first = menu.actions()[0] if menu.actions() else None
        for text in lines[1:] + [None]:
            act = QAction(text, menu) if text else QAction(menu)
            if text is None:
                act.setSeparator(True)
            else:
                act.setEnabled(False)
            menu.insertAction(first, act)
            self._tray_status.append(act)

    # --- modo laboratorio
    def require_real(self) -> bool:
        if self.lab_mode:
            QMessageBox.information(self, APP_NAME, t("No disponible en modo laboratorio: esta función mide la red "
                                                      "real. Vuelve a tu red real en Aprender → Modo laboratorio."))
            return False
        return True

    def _reset_state(self) -> None:
        self.local = None
        self.devices = []
        self.audit_result = None
        self.host_report = None
        self.conn_state = None
        self.last_speed = None
        self.router_facts = self.router_checks = self.router_info = None
        self.dhcp_result = None
        self.dns_items = None
        self.upnp_mappings = None
        self.ipv6_info = None
        self.alerts = alerts.AlertCenter(self.store)

    def enter_lab(self) -> None:
        if self.lab_mode or self.scanning:
            return
        prefs = {k: self.store.get_setting(k) for k in ("theme", "language")}
        self.scan_timer.stop()
        self.monitor_timer.stop()
        self.traffic.stop()
        self.store.close()
        self.store = Store(lab.lab_db_path())
        for k, v in prefs.items():
            if v:
                self.store.set_setting(k, v)
        self.store.set_setting("notice_shown", "1")
        self.lab_mode = True
        self._real_wifi = self.wifi_status
        self.wifi_status = None
        self._reset_state()
        self.rebuild_ui()
        self.go("devices")
        self.start_scan()

    def exit_lab(self) -> None:
        if not self.lab_mode or self.scanning:
            return
        self.store.close()
        self.store = Store()
        self.lab_mode = False
        self._reset_state()
        self.wifi_status = getattr(self, "_real_wifi", None)
        self._load_router_cache()
        self.apply_alert_settings()
        self.set_monitoring(self.store.get_setting("monitor", "0") == "1", initial=True)
        self.rebuild_ui()
        self.start_scan()

    def reset_lab(self) -> None:
        if not self.lab_mode or self.scanning:
            return
        prefs = {k: self.store.get_setting(k) for k in ("theme", "language")}
        self.store.close()
        try:
            Path(lab.lab_db_path()).unlink()
        except OSError:
            pass
        self.store = Store(lab.lab_db_path())
        for k, v in prefs.items():
            if v:
                self.store.set_setting(k, v)
        self._reset_state()
        self.rebuild_ui()
        self.start_scan()

    # --- IP pública (opcional)
    def check_public_ip(self, force: bool = False) -> None:
        if self.lab_mode or self._public_ip_busy:
            return
        if not force and self.store.get_setting("public_ip_check", "0") != "1":
            return
        last = self.store.get_setting("public_ip_checked")
        if not force and last and last > self.store_iso_days_ago(public_ip.MIN_MINUTES / 1440):
            return
        self._public_ip_busy = True
        run_in_thread(self, public_ip.fetch, on_done=self._public_ip_done,
                      on_fail=lambda _m: setattr(self, "_public_ip_busy", False))

    def _public_ip_done(self, ip: str | None) -> None:
        self._public_ip_busy = False
        s = self.store
        s.set_setting("public_ip_checked", self.now_iso())
        prev = s.get_setting("public_ip")
        if ip and ip != prev:
            s.set_setting("public_ip", ip)
            s.set_setting("public_ip_since", self.now_iso())
            if public_ip.changed(prev, ip) and self.local:
                net = str(self.local.network)
                s.add_event(net, "config", f"IP pública: {prev} → {ip}")
                a = self.alerts.raise_alert(
                    net, alerts.CAT_CONNECTION, alerts.LOW, t("Tu IP pública ha cambiado"),
                    detail=f"{prev} → {ip}", reason=t("La operadora asigna IP dinámicas y a veces las cambia."),
                    advice=t("Si entras a casa desde fuera (DNS dinámico, VPN, puertos abiertos), actualiza la "
                             "dirección. Si no, no hace falta hacer nada."), dedup=f"publicip:{ip}")
                if a:
                    self._notify_alerts([a])
        page = self.pages.get("connection")
        if page is not None:
            page.public_ip.refresh()

    # --- Home Assistant / MQTT
    def mqtt_settings(self, typed_password: str = "") -> mqtt.Settings:
        s = self.store
        password = typed_password or self.mqtt_session_password or ""
        token = s.get_setting("mqtt_password")
        if not password and token and secret.available():
            try:
                password = secret.unprotect(token)
            except OSError:
                password = ""
        return mqtt.Settings(host=s.get_setting("mqtt_host", "") or "", port=int(s.get_setting("mqtt_port", "1883")),
                             username=s.get_setting("mqtt_user", "") or "", password=password,
                             tls=s.get_setting("mqtt_tls", "0") == "1",
                             discovery=s.get_setting("mqtt_discovery", "1") == "1")

    def publish_mqtt(self, new_devices) -> None:
        if self.lab_mode or self.store.get_setting("mqtt_enabled", "0") != "1" or not self.local:
            return
        settings = self.mqtt_settings()
        if not settings.host:
            return
        net = str(self.local.network)
        people_on = self.store.get_setting("people_presence", "0") == "1"
        msgs = mqtt.messages(net, len(self.devices), new_devices, self.store.people(net) if people_on else [],
                             discovery=settings.discovery, people_enabled=people_on)
        run_in_thread(self, mqtt.publish_all, settings, msgs, on_done=lambda _n: None,
                      on_fail=lambda m: self.store.add_event(net, "config", f"MQTT: no se pudo publicar ({m})"))
