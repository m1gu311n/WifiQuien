"""Seguridad: detector de intrusos, alertas, auditoría con puntuación y control de acceso."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QHeaderView,
    QLineEdit, QMessageBox, QTableWidget, QTabWidget, QVBoxLayout, QWidget,
)

from wifiquien import APP_NAME, access, alerts as A, audit, db, intrusion, routers
from wifiquien.classify import icon as type_icon
from wifiquien.classify import label as type_label
from wifiquien.i18n import t
from wifiquien.ui import icons, theme
from wifiquien.ui.common import (
    SEVERITY_TEXT, Card, EmptyState, Notice, Page, Pill, ScoreRing, SeverityPill, SortItem, button, clear_layout,
    colored_item, divider, ip_key, label, severity_item,
)

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow


def _table(headers: list[str]) -> QTableWidget:
    tb = QTableWidget(0, len(headers))
    tb.setHorizontalHeaderLabels([t(h) for h in headers])
    tb.verticalHeader().hide()
    tb.setSelectionBehavior(QAbstractItemView.SelectRows)
    tb.setSelectionMode(QAbstractItemView.SingleSelection)
    tb.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tb.setAlternatingRowColors(True)
    tb.setShowGrid(False)
    tb.setWordWrap(False)
    tb.verticalHeader().setDefaultSectionSize(34)
    h = tb.horizontalHeader()
    h.setSectionResizeMode(QHeaderView.ResizeToContents)
    h.setStretchLastSection(True)
    h.setHighlightSections(False)
    return tb


def _when(iso: str | None) -> str:
    return iso.replace("T", " ")[:16] if iso else "—"


def _net(main) -> str | None:
    return str(main.local.network) if main.local else None


class _Stat(Card):
    def __init__(self, title: str, icon_name: str):
        super().__init__(margins=14, spacing=2)
        top = QHBoxLayout()
        ic = label()
        ic.setPixmap(icons.pixmap(icon_name, theme.MUTED, 16))
        top.addWidget(ic)
        top.addWidget(label(t(title).upper(), "eyebrow"), 1)
        self.add(top)
        self.value = label("—", "metric")
        self.add(self.value)
        self.detail = label("", "small", wrap=True)
        self.add(self.detail)

    def set(self, value, detail: str = "", color: str | None = None) -> None:
        self.value.setText(str(value))
        self.value.setStyleSheet(f"color:{color};" if color else "")
        self.detail.setText(detail)


# ======================================================================= detector de intrusos
class IntrusionPage(Page):
    SENS = [(intrusion.LOW, "Baja: solo aparatos nuevos y anomalías graves"),
            (intrusion.NORMAL, "Normal: también aparatos sin identificar (recomendada)"),
            (intrusion.HIGH, "Alta: todo, incluidos cambios de IP")]

    def __init__(self, main: "MainWindow"):
        super().__init__("Detector de intrusos",
                         "Vigila la entrada de aparatos nuevos o inesperados comparando cada escaneo con lo que ya "
                         "conoce. Avisa; nunca bloquea nada por su cuenta.")
        self.main = main
        self.header.add_action(button(t("Ver alertas"), None, lambda: main.go("alerts")))

        self.status = Card(margins=16)
        row = QHBoxLayout()
        self.status_icon = label()
        row.addWidget(self.status_icon)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.status_title = label("", "h2")
        texts.addWidget(self.status_title)
        self.status_text = label("", "muted", wrap=True)
        texts.addWidget(self.status_text)
        row.addLayout(texts, 1)
        self.b_toggle = button("", "primary", self.toggle_watch)
        row.addWidget(self.b_toggle, 0, Qt.AlignVCenter)
        self.status.add(row)
        self.status.add(divider())
        cfg = QHBoxLayout()
        cfg.addWidget(label(t("Frecuencia"), "muted"))
        self.interval = QComboBox()
        for m in (5, 15, 30, 60):
            self.interval.addItem(f"{m} min", m)
        self.interval.currentIndexChanged.connect(self._set_interval)
        cfg.addWidget(self.interval)
        cfg.addSpacing(18)
        cfg.addWidget(label(t("Sensibilidad"), "muted"))
        self.sens = QComboBox()
        for key, text in self.SENS:
            self.sens.addItem(t(text), key)
        self.sens.currentIndexChanged.connect(self._set_sensitivity)
        cfg.addWidget(self.sens, 1)
        self.status.add(cfg)
        self.lay.addWidget(self.status)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.s_online = _Stat("Conectados ahora", "devices")
        self.s_unknown = _Stat("Sin confianza", "alert")
        self.s_trusted = _Stat("De confianza", "check")
        self.s_new = _Stat("Nuevos en 7 días", "intrusion")
        for i, s in enumerate([self.s_online, self.s_unknown, self.s_trusted, self.s_new]):
            grid.addWidget(s, 0, i)
        self.lay.addLayout(grid)

        self.lay.addWidget(Notice(t(
            "Un aparato desconocido <b>no es un intruso por serlo</b>: suele ser una visita, un enchufe inteligente o "
            "un móvil que ha cambiado de MAC privada. Y la MAC se puede falsificar, así que no es una prueba de "
            "identidad. Marca como de confianza lo que reconozcas; si algo no te cuadra, cambia la contraseña del wifi."),
            "info", "ℹ️"))

        c1 = Card(t("Aparatos conectados sin confianza"),
                  t("Márcalos como tuyos o de confianza si los reconoces. Doble clic para abrir su ficha."))
        self.t_unknown = _table(["", "Aparato", "IP", "MAC", "Fabricante", "Primera vez"])
        self.t_unknown.setMinimumHeight(170)
        self.t_unknown.cellDoubleClicked.connect(lambda r, _c: self._open(self.t_unknown, r))
        c1.add(self.t_unknown)
        acts = QHBoxLayout()
        acts.addWidget(button(t("Es mío"), None, lambda: self._trust(db.TRUST_OWN)))
        acts.addWidget(button(t("Es de confianza"), None, lambda: self._trust(db.TRUST_TRUSTED)))
        acts.addWidget(button(t("Bloquear…"), None, self._block))
        acts.addStretch()
        c1.add(acts)
        self.lay.addWidget(c1)

        c2 = Card(t("Lista de confianza"), t("Los aparatos que has marcado como tuyos o de confianza. "
                                              "El router y este equipo cuentan siempre como de confianza."))
        self.t_trusted = _table(["", "Aparato", "Confianza", "IP", "MAC", "Visto"])
        self.t_trusted.setMinimumHeight(170)
        self.t_trusted.cellDoubleClicked.connect(lambda r, _c: self._open(self.t_trusted, r))
        c2.add(self.t_trusted)
        a2 = QHBoxLayout()
        a2.addWidget(button(t("Quitar de la lista"), None, self._untrust))
        a2.addStretch()
        c2.add(a2)
        self.lay.addWidget(c2)

        c3 = Card(t("Últimas detecciones"))
        self.recent = QVBoxLayout()
        self.recent.setSpacing(6)
        c3.add(self.recent)
        self.lay.addWidget(c3)
        self.lay.addStretch()

    # ---- ajustes
    def toggle_watch(self) -> None:
        on = not self.main.alerts_enabled()
        self.main.store.set_setting("alerts", "1" if on else "0")
        if self.main.local:
            self.main.store.add_event(_net(self.main), db.CONFIG,
                                      "Vigilancia en segundo plano " + ("activada" if on else "desactivada"))
        self.main.apply_alert_settings()
        self.main.refresh_all()

    def _set_interval(self) -> None:
        m = self.interval.currentData()
        if m and str(m) != self.main.store.get_setting("interval", "15"):
            self.main.store.set_setting("interval", str(m))
            self.main.apply_alert_settings()

    def _set_sensitivity(self) -> None:
        key = self.sens.currentData()
        if key and key != self.main.store.get_setting("sensitivity", intrusion.NORMAL):
            self.main.store.set_setting("sensitivity", key)
            if self.main.local:
                self.main.store.add_event(_net(self.main), db.CONFIG, f"Sensibilidad del detector: {key}")

    # ---- acciones
    def _selected_key(self, table: QTableWidget) -> str | None:
        r = table.currentRow()
        if r < 0 or not table.item(r, 1):
            return None
        return table.item(r, 1).data(Qt.UserRole)

    def _open(self, table, row) -> None:
        item = table.item(row, 1)
        if item:
            self.main.open_device(item.data(Qt.UserRole))

    def _trust(self, level: str) -> None:
        key = self._selected_key(self.t_unknown)
        if key and self.main.local:
            self.main.store.set_trust(_net(self.main), key, level)
            self.main.reload_devices()

    def _untrust(self) -> None:
        key = self._selected_key(self.t_trusted)
        if key and self.main.local:
            self.main.store.set_trust(_net(self.main), key, None)
            self.main.reload_devices()

    def _block(self) -> None:
        key = self._selected_key(self.t_unknown)
        if key:
            self.main.pages["access"].start_block(key)

    def _fill(self, table: QTableWidget, devs, trusted: bool) -> None:
        table.setSortingEnabled(False)
        table.setRowCount(len(devs))
        for r, d in enumerate(devs):
            table.setItem(r, 0, SortItem(type_icon(d.device_type)))
            name = SortItem(d.display_name if (d.alias or d.hostname) else type_label(d.device_type))
            name.setData(Qt.UserRole, d.key)
            table.setItem(r, 1, name)
            if trusted:
                trust = {"propio": t("Propio"), "confianza": t("De confianza")}.get(
                    d.trust, t("Router") if d.is_gateway else t("Este equipo") if d.is_self else "—")
                table.setItem(r, 2, SortItem(trust))
                table.setItem(r, 3, colored_item(d.ip or "", None, ip_key(d.ip)))
                table.setItem(r, 4, SortItem(d.mac or ""))
                table.setItem(r, 5, colored_item(t("Ahora") if d.online else d.seen_ago,
                                                 "ok" if d.online else None, d.last_seen))
            else:
                table.setItem(r, 2, colored_item(d.ip or "", None, ip_key(d.ip)))
                table.setItem(r, 3, SortItem(d.mac or ""))
                table.setItem(r, 4, SortItem(d.vendor or ""))
                table.setItem(r, 5, SortItem(_when(d.first_seen)))
        table.setSortingEnabled(True)

    def refresh(self) -> None:
        m = self.main
        on = m.alerts_enabled()
        minutes = m.store.get_setting("interval", "15")
        self.status_icon.setPixmap(icons.pixmap("intrusion", theme.ACCENT if on else theme.FAINT, 34))
        self.status_title.setText(t("Vigilancia activa") if on else t("Vigilancia en pausa"))
        self.status_text.setText(
            (t("Escaneo automático cada") + f" {minutes} min. " + t("Te aviso aunque cierres la ventana (sigo en la bandeja)."))
            if on else t("Solo se analiza cuando pulsas «Escanear ahora». Actívala para vigilar en segundo plano."))
        self.b_toggle.setText(t("Pausar vigilancia") if on else t("Activar vigilancia"))
        self.b_toggle.setProperty("kind", None if on else "primary")
        self.b_toggle.style().unpolish(self.b_toggle)
        self.b_toggle.style().polish(self.b_toggle)
        for combo, value in [(self.interval, int(minutes)), (self.sens, m.store.get_setting("sensitivity", "normal"))]:
            combo.blockSignals(True)
            idx = combo.findData(value)
            combo.setCurrentIndex(max(idx, 0))
            combo.blockSignals(False)
        if not m.local:
            return
        net = _net(m)
        online = [d for d in m.devices if d.online]
        untrusted = [d for d in online if not d.trusted]
        all_devs = m.store.devices(net)
        trusted = [d for d in all_devs if d.trusted]
        on_keys = {d.key for d in online}
        for d in trusted:
            d.online = d.key in on_keys
        new7 = [e for e in m.store.events_between(net, since=m.store_iso_days_ago(7), kinds=[db.NEW])]
        self.s_online.set(len(online), t("aparatos en el último escaneo"))
        self.s_unknown.set(len(untrusted), t("conectados sin marcar"), theme.WARN if untrusted else None)
        self.s_trusted.set(len(trusted), t("en tu lista de confianza"))
        self.s_new.set(len(new7), t("primeras apariciones"), theme.DANGER if new7 else None)
        self._fill(self.t_unknown, sorted(untrusted, key=lambda d: ip_key(d.ip)), False)
        self._fill(self.t_trusted, sorted(trusted, key=lambda d: (not d.online, ip_key(d.ip))), True)

        clear_layout(self.recent)
        cats = [A.CAT_NEW, A.CAT_UNKNOWN, A.CAT_GONE, A.CAT_CHANGED, A.CAT_ANOMALY]
        rows = [a for a in m.alerts.list(net, limit=200) if a.category in cats][:8]
        if not rows:
            self.recent.addWidget(label(t("Sin detecciones todavía. Cada escaneo compara la red con lo que ya conoce."),
                                        "muted", wrap=True))
        for a in rows:
            line = QHBoxLayout()
            line.addWidget(SeverityPill(a.severity))
            line.addWidget(label(f"<b>{t(a.title)}</b>  <span style='color:{theme.MUTED}'>· {_when(a.at)}</span>"), 1)
            if not a.reviewed:
                line.addWidget(Pill("ojo", t("Sin revisar")))
            self.recent.addLayout(line)


# ======================================================================= alertas
class AlertsPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Alertas", "Todo lo que WifiQuién ha detectado, ordenado por fecha. Revisa cada alerta y "
                         "márcala como revisada.")
        self.main = main
        self.items: list[A.Alert] = []
        self.header.add_action(button(t("Marcar todo como revisado"), None, self.mark_all))

        bar = QHBoxLayout()
        self.f_open = QCheckBox(t("Solo sin revisar"))
        self.f_open.setChecked(True)
        self.f_open.toggled.connect(self.refresh)
        bar.addWidget(self.f_open)
        bar.addSpacing(10)
        self.f_sev = QComboBox()
        self.f_sev.addItem(t("Todas las gravedades"), None)
        for sev in (A.LOW, A.MEDIUM, A.HIGH, A.CRITICAL):
            self.f_sev.addItem(f"{t('Desde')} {t(SEVERITY_TEXT[sev]).lower()}", sev)
        self.f_sev.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.f_sev)
        self.f_cat = QComboBox()
        self.f_cat.addItem(t("Todas las categorías"), None)
        for key, text in A.CATEGORIES.items():
            self.f_cat.addItem(t(text), key)
        self.f_cat.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.f_cat, 1)
        self.lay.addLayout(bar)

        self.table = _table(["Gravedad", "Fecha", "Categoría", "Aparato", "Alerta", "Estado"])
        self.table.setMinimumHeight(300)
        self.table.itemSelectionChanged.connect(self.show_detail)
        self.lay.addWidget(self.table)
        self.empty = EmptyState("✅", "Sin alertas", "Cuando WifiQuién detecte algo, aparecerá aquí.")
        self.lay.addWidget(self.empty)

        self.detail = Card(margins=16)
        self.d_head = QHBoxLayout()
        self.d_sev = SeverityPill("info")
        self.d_head.addWidget(self.d_sev)
        self.d_title = label("", "h2", wrap=True)
        self.d_head.addWidget(self.d_title, 1)
        self.detail.add(self.d_head)
        self.d_meta = label("", "small")
        self.detail.add(self.d_meta)
        self.d_text = label("", wrap=True, selectable=True)
        self.detail.add(self.d_text)
        self.d_reason = label("", wrap=True, selectable=True)
        self.detail.add(self.d_reason)
        self.d_advice = label("", wrap=True, selectable=True)
        self.detail.add(self.d_advice)
        acts = QHBoxLayout()
        self.b_review = button(t("Marcar como revisada"), "primary", self.toggle_review)
        acts.addWidget(self.b_review)
        self.b_device = button(t("Abrir aparato"), None, self.open_device)
        acts.addWidget(self.b_device)
        acts.addStretch()
        self.detail.add(acts)
        self.lay.addWidget(self.detail)
        self.lay.addStretch()

        notif = Card(t("Qué categorías te avisan"),
                     t("Activa o desactiva cada tipo de alerta, y elige cuáles salen también como notificación de "
                       "Windows. Las desactivadas no se registran."))
        self.cat_grid = QGridLayout()
        self.cat_grid.setHorizontalSpacing(20)
        self.cat_grid.addWidget(label(t("Categoría"), "eyebrow"), 0, 0)
        self.cat_grid.addWidget(label(t("Registrar"), "eyebrow"), 0, 1)
        self.cat_grid.addWidget(label(t("Notificar"), "eyebrow"), 0, 2)
        for i, (key, text) in enumerate(A.CATEGORIES.items(), start=1):
            self.cat_grid.addWidget(label(t(text)), i, 0)
            on = QCheckBox()
            on.setChecked(main.alerts.enabled(key))
            on.toggled.connect(lambda v, k=key: main.alerts.set_enabled(k, v))
            self.cat_grid.addWidget(on, i, 1)
            nt = QCheckBox()
            nt.setChecked(main.alerts.notifies(key))
            nt.toggled.connect(lambda v, k=key: main.alerts.set_notifies(k, v))
            self.cat_grid.addWidget(nt, i, 2)
        self.cat_grid.setColumnStretch(3, 1)
        notif.add(self.cat_grid)
        self.lay.addWidget(notif)

    def _current(self) -> A.Alert | None:
        r = self.table.currentRow()
        if r < 0 or not self.table.item(r, 0):
            return None
        aid = self.table.item(r, 0).data(Qt.UserRole)
        return next((a for a in self.items if a.id == aid), None)

    def refresh(self) -> None:
        net = _net(self.main)
        self.items = self.main.alerts.list(net, only_open=self.f_open.isChecked(), category=self.f_cat.currentData(),
                                           min_severity=self.f_sev.currentData()) if net else []
        names = {d.key: d.display_name for d in self.main.store.devices(net)} if net else {}
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.items))
        for r, a in enumerate(self.items):
            sev = severity_item(a.severity)
            sev.setData(Qt.UserRole, a.id)
            self.table.setItem(r, 0, sev)
            self.table.setItem(r, 1, colored_item(_when(a.at), None, a.at))
            self.table.setItem(r, 2, SortItem(t(A.CATEGORIES.get(a.category, a.category))))
            self.table.setItem(r, 3, SortItem(names.get(a.device_key, "—") if a.device_key else "—"))
            self.table.setItem(r, 4, SortItem(t(a.title)))
            self.table.setItem(r, 5, colored_item(t("Revisada") if a.reviewed else t("Sin revisar"),
                                                  None if a.reviewed else "ojo"))
        self.table.setSortingEnabled(True)
        has = bool(self.items)
        self.table.setVisible(has)
        self.empty.setVisible(not has)
        if has and self.table.currentRow() < 0:
            self.table.selectRow(0)
        self.show_detail()

    def show_detail(self) -> None:
        a = self._current()
        self.detail.setVisible(a is not None)
        if not a:
            return
        self.d_sev.set(a.severity)
        self.d_title.setText(t(a.title))
        self.d_meta.setText(f"{_when(a.at)} · {t(A.CATEGORIES.get(a.category, a.category))}")
        self.d_text.setText(a.detail or "")
        self.d_reason.setText(f"<b>{t('Motivo')}:</b> {t(a.reason)}" if a.reason else "")
        self.d_advice.setText(f"<b>{t('Qué hacer')}:</b> {t(a.advice)}" if a.advice else "")
        self.b_review.setText(t("Reabrir") if a.reviewed else t("Marcar como revisada"))
        self.b_device.setVisible(bool(a.device_key))

    def toggle_review(self) -> None:
        a = self._current()
        if a and self.main.local:
            self.main.alerts.mark_reviewed(_net(self.main), a.id, not a.reviewed)
            self.main.refresh_all()

    def mark_all(self) -> None:
        if self.main.local:
            self.main.alerts.mark_all_reviewed(_net(self.main))
            self.main.refresh_all()

    def open_device(self) -> None:
        a = self._current()
        if a and a.device_key:
            self.main.open_device(a.device_key)


# ======================================================================= auditoría
class AuditPage(Page):
    def __init__(self, main: "MainWindow", security_page: QWidget):
        super().__init__("Auditoría de seguridad",
                         "Revisa la configuración de tu wifi, tu router y tu red, y la resume en una nota. Solo se "
                         "marca un riesgo cuando se ha comprobado; no se explota nada ni se hacen pruebas dañinas.",
                         scroll=False)
        self.main = main
        self._wait = QTimer(self)
        self._wait.timeout.connect(self._poll)
        self._waited = 0
        self.b_full = self.header.add_action(button(t("Ejecutar auditoría completa"), "primary", self.run_full))

        self.tabs = QTabWidget()
        self.lay.addWidget(self.tabs, 1)
        summary = QWidget()
        summary.setObjectName("page")
        from wifiquien.ui.common import scroll_page

        sl = QVBoxLayout(summary)
        sl.setContentsMargins(0, 10, 0, 0)
        sl.setSpacing(14)
        self.tabs.addTab(scroll_page(summary), t("Resumen y riesgos"))
        security_page.header.hide()
        security_page.lay.setContentsMargins(0, 10, 0, 10)
        self.tabs.addTab(security_page, t("Comprobaciones de red"))
        from wifiquien.ui.pages_extra import HostTab

        self.host_tab = HostTab(main)
        self.tabs.addTab(self.host_tab, t("Este equipo"))

        top = Card(margins=18)
        row = QHBoxLayout()
        row.setSpacing(22)
        self.ring = ScoreRing()
        row.addWidget(self.ring)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label(t("PUNTUACIÓN DE SEGURIDAD"), "eyebrow"))
        self.grade = label("—", "h1")
        col.addWidget(self.grade)
        self.summary = label(t("Ejecuta la auditoría para obtener la nota."), "muted", wrap=True)
        col.addWidget(self.summary)
        self.counts = QHBoxLayout()
        self.counts.setSpacing(6)
        col.addLayout(self.counts)
        self.when = label("", "small")
        col.addWidget(self.when)
        row.addLayout(col, 1)
        top.add(row)
        sl.addWidget(top)

        sl.addWidget(label(t("Riesgos encontrados"), "h2"))
        self.risk_box = QVBoxLayout()
        self.risk_box.setSpacing(10)
        sl.addLayout(self.risk_box)
        sl.addWidget(label(t("No verificable automáticamente"), "h2"))
        sl.addWidget(label(t("Estas cosas no se pueden comprobar desde fuera del router. No restan puntos, pero "
                             "conviene revisarlas: márcalas como resueltas cuando lo hayas hecho."), "muted", wrap=True))
        self.manual_box = QVBoxLayout()
        self.manual_box.setSpacing(10)
        sl.addLayout(self.manual_box)
        sl.addWidget(label(t("Comprobado y correcto"), "h2"))
        self.ok_box = QVBoxLayout()
        self.ok_box.setSpacing(4)
        sl.addLayout(self.ok_box)
        sl.addStretch()

    def show_tab(self, index: int) -> None:
        self.tabs.setCurrentIndex(index)

    # ---- ejecutar
    def run_full(self) -> None:
        m = self.main
        if not m.local:
            QMessageBox.information(self, APP_NAME, t("Haz un escaneo primero."))
            return
        if not m.require_real():
            return
        self.b_full.setEnabled(False)
        self.b_full.setText(t("Auditando…"))
        m.dhcp_result = m.dns_items = m.upnp_mappings = m.upnp_error = None
        m.pages["security"].check_all()
        m.pages["router"].run()
        self._waited = 0
        self._wait.start(500)

    def _poll(self) -> None:
        m = self.main
        self._waited += 1
        router_busy = not m.pages["router"].b_run.isEnabled()
        done = (m.dhcp_result is not None and m.dns_items is not None
                and (m.upnp_mappings is not None or m.upnp_error is not None) and not router_busy)
        if done or self._waited > 120:
            self._wait.stop()
            self.b_full.setEnabled(True)
            self.b_full.setText(t("Ejecutar auditoría completa"))
            m.run_audit(save=True)
            m.refresh_all()

    def _set_status(self, risk_id: str, status: str | None) -> None:
        net = _net(self.main)
        if not net:
            return
        self.main.store.set_risk_status(net, risk_id, status)
        self.main.store.add_event(net, db.CONFIG, f"Riesgo «{risk_id}»: {status or 'pendiente'}")
        self.main.run_audit(save=False)
        self.refresh()
        self.main.refresh_home()

    # ---- pintar
    def _finding(self, f: audit.Finding) -> Card:
        card = Card(margins=14, spacing=6)
        color = theme.SEVERITY.get(f.severity, theme.SEVERITY["info"])
        bar = color[1] if f.severity == "critica" else color[0]
        card.setStyleSheet(f"QFrame#card {{ background:{theme.SURFACE}; border:1px solid {theme.BORDER};"
                           f"border-left:4px solid {bar if f.verified else theme.INFO}; border-radius:9px; }}")
        head = QHBoxLayout()
        if f.verified:
            head.addWidget(SeverityPill(f.severity))
        else:
            head.addWidget(Pill("manual", t("Por revisar")))
        head.addWidget(label(f"<b>{t(f.title)}</b>  <span style='color:{theme.MUTED}'>· {t(f.area)}</span>"), 1)
        status = QComboBox()
        options = [(audit.PENDING, t("Pendiente")), (audit.RESOLVED, t("Resuelto"))]
        if f.verified:
            options.append((audit.ACCEPTED, t("Riesgo aceptado")))
        for key, text in options:
            status.addItem(text, key)
        status.setCurrentIndex(max(0, status.findData(f.status)))
        status.currentIndexChanged.connect(
            lambda _i, rid=f.id, cb=status: self._set_status(rid, None if cb.currentData() == audit.PENDING
                                                             else cb.currentData()))
        head.addWidget(status)
        card.add(head)
        card.add(label(t(f.detail), wrap=True, selectable=True))
        if f.advice:
            card.add(label(f"<b>{t('Cómo solucionarlo')}:</b> {t(f.advice)}", "small", wrap=True, selectable=True))
        return card

    def refresh(self) -> None:
        m = self.main
        self.host_tab.refresh()
        res = m.audit_result
        if res is None and m.local:
            saved = m.store.audits(_net(m), 1)
            if saved and (m.router_checks or m.dhcp_result or m.dns_items):
                res = m.run_audit(save=False)
            elif m.router_checks:
                res = m.run_audit(save=False)
        clear_layout(self.risk_box)
        clear_layout(self.manual_box)
        clear_layout(self.ok_box)
        clear_layout(self.counts)
        if res is None:
            self.ring.set_score(None)
            self.grade.setText("—")
            self.summary.setText(t("Ejecuta la auditoría completa: revisa el router, el DHCP, el DNS y los puertos "
                                   "abiertos (tarda unos segundos)."))
            self.risk_box.addWidget(label(t("Aún no hay resultados."), "muted"))
            return
        self.ring.set_score(res.score)
        self.grade.setText(t(res.grade))
        self.grade.setStyleSheet(f"color:{self.ring.color()};")
        pending = [f for f in res.risks if f.status == audit.PENDING]
        self.summary.setText(
            f"{len(pending)} {t('riesgo(s) pendiente(s)')} · {len(res.unverified)} {t('por revisar a mano')} · "
            f"{len(res.passed)} {t('comprobaciones correctas')}")
        for sev, n in sorted(res.counts().items(), key=lambda kv: -A.SEVERITIES.index(kv[0])):
            if n:
                self.counts.addWidget(SeverityPill(sev, f"{n} {t(SEVERITY_TEXT[sev]).lower()}"))
        self.counts.addStretch()
        saved = m.store.audits(_net(m), 1) if m.local else []
        self.when.setText(f"{t('Última auditoría guardada')}: {_when(saved[0][0])}" if saved else
                          t("Resultado provisional con los datos disponibles (no guardado)."))
        if not res.risks:
            self.risk_box.addWidget(label(t("No se ha comprobado ningún riesgo. 👍"), "muted"))
        for f in res.risks:
            self.risk_box.addWidget(self._finding(f))
        for f in res.unverified:
            self.manual_box.addWidget(self._finding(f))
        if not res.unverified:
            self.manual_box.addWidget(label(t("Todo revisado."), "muted"))
        for f in res.passed:
            self.ok_box.addWidget(label(f"<span style='color:{theme.ACCENT}'>✓</span>  {t(f.title)} "
                                        f"<span style='color:{theme.MUTED}'>· {t(f.detail)[:140]}</span>", wrap=True))


# ======================================================================= control de acceso
class BlockDialog(QDialog):
    """Confirmación de bloqueo: datos del aparato, avisos, motivo y guía para el router."""

    def __init__(self, parent, pc: access.Precheck, adapter: routers.RouterAdapter):
        super().__init__(parent)
        d = pc.device
        self.setWindowTitle(t("Bloquear aparato"))
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(label(t("Bloquear aparato"), "h2"))
        info = Card(margins=12, spacing=4)
        for k, v in [(t("Nombre"), d.display_name), ("IP", d.ip or "—"), ("MAC", d.mac or "—"),
                     (t("Fabricante"), d.vendor or "—"), (t("Estado"), t("Conectado") if d.online else t("No conectado"))]:
            info.add(label(f"<span style='color:{theme.MUTED}'>{k}:</span>  <b>{v}</b>", selectable=True))
        lay.addWidget(info)
        for w in pc.warnings:
            lay.addWidget(Notice(t(w), "ojo", "⚠️"))
        lay.addWidget(label(t("Motivo (opcional, queda en el registro)"), "small"))
        self.reason = QLineEdit()
        self.reason.setMaxLength(200)
        self.reason.setPlaceholderText(t("Por ejemplo: no lo reconozco"))
        lay.addWidget(self.reason)
        if pc.automatic:
            lay.addWidget(Notice(t("Tu router admite el bloqueo desde WifiQuién. Se aplicará y se comprobará."), "ok", "✅"))
        else:
            g = adapter.guide("bloquear")
            steps = "".join(f"<li>{t(s)}</li>" for s in g.steps)
            notes = "".join(f"<p style='color:{theme.MUTED}'>{t(n)}</p>" for n in g.notes)
            lay.addWidget(Notice(f"<b>{t('Tu router no permite bloquear desde otro programa.')}</b> "
                                 f"{t('WifiQuién registrará el bloqueo, te guiará para aplicarlo en el router y comprobará después que el aparato deja de conectarse.')}"
                                 f"<ol>{steps}</ol>{notes}", "manual", "🧭"))
        box = QDialogButtonBox()
        ok = box.addButton(t("Registrar bloqueo") if not pc.automatic else t("Bloquear"), QDialogButtonBox.AcceptRole)
        ok.setProperty("kind", "danger")
        box.addButton(t("Cancelar"), QDialogButtonBox.RejectRole)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)


class _PickDevice(QDialog):
    def __init__(self, parent, devices):
        super().__init__(parent)
        self.setWindowTitle(t("Elige el aparato"))
        self.setMinimumSize(560, 420)
        lay = QVBoxLayout(self)
        self.table = _table(["", "Aparato", "IP", "MAC", "Fabricante"])
        self.table.setRowCount(len(devices))
        for r, d in enumerate(devices):
            self.table.setItem(r, 0, SortItem(type_icon(d.device_type)))
            it = SortItem(d.display_name)
            it.setData(Qt.UserRole, d.key)
            self.table.setItem(r, 1, it)
            self.table.setItem(r, 2, SortItem(d.ip or ""))
            self.table.setItem(r, 3, SortItem(d.mac or ""))
            self.table.setItem(r, 4, SortItem(d.vendor or ""))
        self.table.cellDoubleClicked.connect(lambda *_: self.accept())
        lay.addWidget(self.table)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)

    def key(self) -> str | None:
        r = self.table.currentRow()
        return self.table.item(r, 1).data(Qt.UserRole) if r >= 0 else None


class AccessPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Control de acceso",
                         "Bloquea aparatos usando solo los mecanismos de administración de tu router. WifiQuién "
                         "registra cada bloqueo y comprueba si de verdad ha funcionado.")
        self.main = main
        self.header.add_action(button(t("Bloquear un aparato…"), "primary", self.pick_and_block))

        self.cap = Card(margins=16)
        self.cap_head = QHBoxLayout()
        ic = label()
        ic.setPixmap(icons.pixmap("router", theme.ACCENT, 30))
        self.cap_head.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.cap_title = label("", "h2")
        col.addWidget(self.cap_title)
        self.cap_sub = label("", "muted", wrap=True)
        col.addWidget(self.cap_sub)
        self.cap_head.addLayout(col, 1)
        self.b_panel = button(t("Abrir panel del router"), None, self.open_panel)
        self.b_panel.setIcon(icons.icon("external", theme.TEXT, 15))
        self.cap_head.addWidget(self.b_panel, 0, Qt.AlignTop)
        self.cap.add(self.cap_head)
        self.cap.add(divider())
        self.cap_list = QGridLayout()
        self.cap_list.setHorizontalSpacing(14)
        self.cap.add(self.cap_list)
        self.lay.addWidget(self.cap)

        rules = Card(t("Bloqueos registrados"))
        self.t_rules = _table(["Aparato", "MAC", "Estado", "Motivo", "Actualizado"])
        self.t_rules.setMinimumHeight(160)
        self.t_rules.itemSelectionChanged.connect(self._update_buttons)
        rules.add(self.t_rules)
        self.rules_empty = label(t("No hay ningún bloqueo. Para bloquear, pulsa «Bloquear un aparato…» o hazlo desde "
                                   "la ficha del aparato."), "muted", wrap=True)
        rules.add(self.rules_empty)
        acts = QHBoxLayout()
        self.b_applied = button(t("Ya lo he aplicado en el router"), "primary", self.applied)
        self.b_unblock = button(t("Quitar bloqueo"), None, self.unblock)
        self.b_removed = button(t("Ya lo he quitado del router"), None, self.removed)
        self.b_guide = button(t("Ver guía"), None, self.show_guide)
        for b in (self.b_applied, self.b_unblock, self.b_removed, self.b_guide):
            acts.addWidget(b)
        acts.addStretch()
        rules.add(acts)
        self.lay.addWidget(rules)

        lists = Card(t("Listas para el router"),
                     t("Copia estas listas para pegarlas en el filtrado MAC del router. Sirven también como copia de "
                       "seguridad por si tienes que rehacer el filtro."))
        lrow = QHBoxLayout()
        b1 = button(t("Copiar lista negra (bloqueados)"), None, lambda: self._copy("negra"))
        b1.setIcon(icons.icon("copy", theme.TEXT, 15))
        b2 = button(t("Copiar lista blanca (de confianza)"), None, lambda: self._copy("blanca"))
        b2.setIcon(icons.icon("copy", theme.TEXT, 15))
        lrow.addWidget(b1)
        lrow.addWidget(b2)
        lrow.addStretch()
        lists.add(lrow)
        lists.add(Notice(t("Cuidado con la <b>lista blanca</b>: si la activas en el router, cualquier aparato que no "
                           "esté en ella se quedará sin wifi (incluidos los que compres mañana y las visitas)."),
                         "ojo", "⚠️"))
        self.lay.addWidget(lists)

        log = Card(t("Registro de operaciones"))
        self.t_log = _table(["Fecha", "Aparato", "MAC", "Operación", "Resultado", "Detalle"])
        self.t_log.setMinimumHeight(160)
        log.add(self.t_log)
        self.lay.addWidget(log)

        self.lay.addWidget(Notice(t(
            "<b>Si te quedas sin acceso</b> (por ejemplo, bloqueaste un aparato por error): conéctate por cable o "
            "desde otro aparato, abre el panel del router y vacía la lista de filtrado MAC. Como último recurso, el "
            "botón de reinicio de fábrica del router borra el filtro (y toda la configuración). WifiQuién nunca "
            "bloquea este equipo ni el router."), "info", "🛟"))
        self.lay.addStretch()

    # ---- helpers
    def _rule_mac(self) -> str | None:
        r = self.t_rules.currentRow()
        return self.t_rules.item(r, 1).text() if r >= 0 and self.t_rules.item(r, 1) else None

    def _rule(self):
        mac = self._rule_mac()
        return self.main.store.access_rule(_net(self.main), mac) if mac and self.main.local else None

    def _update_buttons(self) -> None:
        rule = self._rule()
        st = rule["status"] if rule else None
        self.b_applied.setEnabled(st in (access.PENDING, access.STILL_SEEN))
        self.b_unblock.setEnabled(st in (access.PENDING, access.APPLIED, access.VERIFIED, access.STILL_SEEN))
        self.b_removed.setEnabled(st == access.REMOVING)
        self.b_guide.setEnabled(rule is not None)

    def open_panel(self) -> None:
        url = self.main.router_adapter().panel_url
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _copy(self, which: str) -> None:
        if not self.main.local:
            return
        text = (access.blocklist_text(self.main.store, _net(self.main)) if which == "negra"
                else access.allowlist_text(self.main.store.devices(_net(self.main))))
        if not text:
            QMessageBox.information(self, APP_NAME, t("La lista está vacía."))
            return
        QGuiApplication.clipboard().setText(text)
        QMessageBox.information(self, APP_NAME, t("Lista copiada al portapapeles."))

    # ---- flujo de bloqueo
    def pick_and_block(self) -> None:
        devs = [d for d in self.main.devices if not d.is_self and not d.is_gateway]
        if not devs:
            QMessageBox.information(self, APP_NAME, t("No hay aparatos que se puedan bloquear. Haz un escaneo primero."))
            return
        dlg = _PickDevice(self, devs)
        if dlg.exec() and dlg.key():
            self.start_block(dlg.key())

    def start_block(self, key: str) -> None:
        m = self.main
        if not m.local:
            return
        net = _net(m)
        adapter = m.router_adapter()
        pc = access.precheck(m.store, net, key, adapter, m.own_macs())
        if pc.device is not None:
            pc.device.online = any(d.key == pc.device.key for d in m.devices if d.online)
        if not pc.ok:
            QMessageBox.warning(self, APP_NAME, t(pc.problems[0]))
            return
        dlg = BlockDialog(self, pc, adapter)
        if not dlg.exec():
            return
        if not m.authorize_admin(self, f"{t('Bloquear')} {pc.device.display_name}"):
            return
        status = access.request_block(m.store, net, pc, adapter, dlg.reason.text())
        m.alerts.raise_alert(net, A.CAT_ACCESS, A.INFO, f"{t('Bloqueo registrado')}: {pc.device.display_name}",
                             device_key=pc.device.key, detail=f"MAC {pc.device.mac}",
                             reason=dlg.reason.text() or None, advice=t(access.STATUS_LABEL[status]),
                             dedup=f"access:req:{pc.device.mac}:{m.now_iso()}")
        m.go("access")
        m.refresh_all()
        if status == access.PENDING:
            QMessageBox.information(self, APP_NAME, t(
                "Bloqueo registrado. Aplícalo ahora en el panel del router y vuelve para pulsar «Ya lo he aplicado en "
                "el router». Después de dos escaneos te diré si el aparato ha dejado de conectarse."))

    def applied(self) -> None:
        mac = self._rule_mac()
        if mac and self.main.local:
            access.confirm_applied(self.main.store, _net(self.main), mac)
            self.main.refresh_all()

    def unblock(self) -> None:
        rule = self._rule()
        if not rule:
            return
        if QMessageBox.question(self, APP_NAME, f"{t('¿Quitar el bloqueo de')} {rule['name']} ({rule['mac']})?") \
                != QMessageBox.Yes:
            return
        try:
            finished = access.request_unblock(self.main.store, _net(self.main), rule["mac"], self.main.router_adapter())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        if not finished:
            self.show_guide(action="desbloquear")
        self.main.refresh_all()

    def removed(self) -> None:
        mac = self._rule_mac()
        if mac and self.main.local:
            access.confirm_removed(self.main.store, _net(self.main), mac)
            self.main.refresh_all()

    def show_guide(self, action: str | None = None) -> None:
        rule = self._rule()
        action = action or ("desbloquear" if rule and rule["status"] == access.REMOVING else "bloquear")
        g = self.main.router_adapter().guide(action)
        steps = "".join(f"<li>{t(s)}</li>" for s in g.steps)
        notes = "".join(f"<p>{t(n)}</p>" for n in g.notes)
        mac = f"<p><b>MAC:</b> {rule['mac']}</p>" if rule else ""
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setTextFormat(Qt.RichText)
        box.setText(f"<h3>{t(g.title)}</h3>{mac}<ol>{steps}</ol>{notes}")
        box.exec()

    # ---- pintar
    def refresh(self) -> None:
        m = self.main
        adapter = m.router_adapter()
        env = adapter.env
        self.cap_title.setText(env.model or t("Router sin identificar"))
        self.cap_sub.setText(
            f"{t('Adaptador')}: {adapter.name}. " +
            (t("Este router permite bloquear desde WifiQuién.") if adapter.supports(routers.ACCESS) else
             t("Ningún fabricante soportado publica una forma documentada de bloquear aparatos desde otro programa, "
               "así que el bloqueo se aplica en el panel del router siguiendo la guía, y WifiQuién lo verifica.")))
        self.b_panel.setEnabled(bool(adapter.panel_url))
        clear_layout(self.cap_list)
        caps = adapter.capabilities()
        for i, cap in enumerate(routers.ALL_CAPABILITIES):
            ok = cap in caps
            mark = label()
            mark.setPixmap(icons.pixmap("check" if ok else "ban", theme.ACCENT if ok else theme.FAINT, 15))
            self.cap_list.addWidget(mark, i // 2, (i % 2) * 2)
            self.cap_list.addWidget(label(t(routers.CAPABILITY_LABEL[cap]), None if ok else "muted"), i // 2, (i % 2) * 2 + 1)
        self.cap_list.setColumnStretch(1, 1)
        self.cap_list.setColumnStretch(3, 1)
        if not m.local:
            return
        net = _net(m)
        rules = m.store.access_rules(net)
        self.t_rules.setRowCount(len(rules))
        lvl = {access.PENDING: "manual", access.APPLIED: "info", access.VERIFIED: "ok",
               access.STILL_SEEN: "riesgo", access.REMOVING: "ojo"}
        for r, rule in enumerate(rules):
            self.t_rules.setItem(r, 0, SortItem(rule["name"] or "—"))
            self.t_rules.setItem(r, 1, SortItem(rule["mac"]))
            self.t_rules.setItem(r, 2, colored_item(t(access.STATUS_LABEL.get(rule["status"], rule["status"])),
                                                    lvl.get(rule["status"])))
            self.t_rules.setItem(r, 3, SortItem(rule["reason"] or "—"))
            self.t_rules.setItem(r, 4, SortItem(_when(rule["updated_at"])))
        self.t_rules.setVisible(bool(rules))
        self.rules_empty.setVisible(not rules)
        self._update_buttons()
        log = m.store.access_log(net, 100)
        self.t_log.setRowCount(len(log))
        for r, row in enumerate(log):
            for c, val in enumerate([_when(row["at"]), row["name"] or "—", row["mac"], row["operation"],
                                     row["result"], row["detail"] or ""]):
                self.t_log.setItem(r, c, SortItem(t(val)))
