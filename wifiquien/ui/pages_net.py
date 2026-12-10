"""Páginas de «Mi red»: dispositivos, mapa, historial y presencia."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QTableWidget, QTabWidget, QVBoxLayout, QWidget,
)

from PySide6.QtCore import QDate
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDateEdit, QFileDialog, QMessageBox

from wifiquien import APP_NAME, classify
from wifiquien import db as dbm
from wifiquien.db import JOINED, LEFT, NEW, PORTS
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import (
    Card, EmptyState, Notice, Page, Pill, button, clear_layout, colored_item, ip_key, label,
)
from wifiquien.ui.netmap import NetworkMap
from wifiquien.util import ago

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

FILTERS = [("all", "Todos"), ("active", "Activos"), ("inactive", "Inactivos"), ("new", "Nuevos"),
           ("unknown", "Sin identificar"), ("known", "Conocidos"), ("trusted", "De confianza"),
           ("untrusted", "Sin confianza"), ("camera", "Cámaras"), ("watch", "Vigilados (presencia)")]
TRUST_TEXT = {"propio": "Propio", "confianza": "De confianza"}


def _table(headers: list[str]) -> QTableWidget:
    tb = QTableWidget(0, len(headers))
    tb.setHorizontalHeaderLabels([t(h) for h in headers])
    tb.verticalHeader().setVisible(False)
    tb.verticalHeader().setDefaultSectionSize(38)
    tb.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tb.setSelectionBehavior(QAbstractItemView.SelectRows)
    tb.setAlternatingRowColors(True)
    tb.setShowGrid(False)
    tb.setWordWrap(False)
    tb.horizontalHeader().setHighlightSections(False)
    tb.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return tb


class DevicesPage(Page):
    COLS = ["Tipo", "Nombre", "Etiquetas", "Fabricante", "IP", "MAC", "Conexión", "Confianza", "Primera vez",
            "Última actividad", "Estado"]

    def __init__(self, main: "MainWindow"):
        super().__init__("Dispositivos", "Todo lo que está conectado a tu red ahora mismo. "
                         "Doble clic en uno para ver su ficha, ponerle nombre o revisar sus puertos.", scroll=False)
        self.main = main
        b_report = button(t("Guardar informe"), None, None, t("Informe de la red en HTML o PDF"))
        menu = QMenu(b_report)
        menu.addAction(t("Informe en PDF…"), lambda: main.save_report("pdf"))
        menu.addAction(t("Informe en HTML…"), lambda: main.save_report("html"))
        menu.addAction(t("Exportar CSV (Excel)…"), main.export_csv)
        b_report.setMenu(menu)
        self.header.add_action(b_report)
        self.header.add_action(button(t("Reservar IP"), None, main.open_reservations,
                                      t("Lista de aparatos a los que conviene fijar la IP en el router")))

        # barra de filtros
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎  " + t("Buscar por nombre, IP, MAC, fabricante o notas…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        bar.addWidget(self.search, 3)
        self.filter = QComboBox()
        for fid, text in FILTERS:
            self.filter.addItem(t(text), fid)
        self.filter.currentIndexChanged.connect(self.apply_filter)
        bar.addWidget(self.filter, 1)
        self.room = QComboBox()
        self.room.currentIndexChanged.connect(self.apply_filter)
        bar.addWidget(self.room, 1)
        self.offline = QCheckBox(t("Incluir desconectados"))
        self.offline.toggled.connect(self.refresh)
        bar.addWidget(self.offline)
        self.count = label("", "muted")
        bar.addWidget(self.count)
        self.lay.addLayout(bar)

        self.table = _table(self.COLS)
        h = self.table.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Stretch)     # nombre
        h.setSectionResizeMode(3, QHeaderView.Stretch)     # fabricante
        h.setMinimumSectionSize(70)
        self.table.setSortingEnabled(True)
        self.table.cellDoubleClicked.connect(self.open_row)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        from wifiquien.ui.device_tools import DeviceSidePanel

        self.side = DeviceSidePanel(main)
        body = QHBoxLayout()
        body.addWidget(self.table, 1)
        body.addWidget(self.side)
        self.lay.addLayout(body, 1)
        self.table.itemSelectionChanged.connect(self._selected)
        self.empty = EmptyState("📡", "Escaneando tu red…", "En unos segundos aparecerán aquí todos tus aparatos.")
        self.lay.addWidget(self.empty, 1)
        self.table.hide()
        self._rooms_cache: list[str] = []

    def rows(self):
        devs = list(self.main.devices)
        if self.offline.isChecked() and self.main.local:
            on = {d.key for d in devs}
            devs += [d for d in self.main.store.devices(str(self.main.local.network)) if d.key not in on]
        return devs

    def refresh(self) -> None:
        devs = self.rows()
        self._shown = {d.key: d for d in devs}
        self.empty.setVisible(not devs)
        self.table.setVisible(bool(devs))
        rooms = sorted({d.room for d in devs if d.room})
        if rooms != self._rooms_cache:
            current = self.room.currentData()
            self.room.blockSignals(True)
            self.room.clear()
            self.room.addItem(t("Todas las habitaciones"), None)
            for r in rooms:
                self.room.addItem(r, r)
            self.room.setCurrentIndex(max(0, self.room.findData(current)))
            self.room.blockSignals(False)
            self._rooms_cache = rooms
        self.room.setVisible(bool(rooms))

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(devs))
        link = self.main.own_link()
        for r, d in enumerate(devs):
            if d.is_new:
                state, lvl, key = t("Nuevo"), "riesgo", 0
            elif not d.online:
                state, lvl, key = t("Inactivo"), "info", 3
            elif not d.identified:
                state, lvl, key = t("No identificado"), "ojo", 1
            else:
                state, lvl, key = t("Activo"), "ok", 2
            if d.trust in TRUST_TEXT:
                trust, tl = t(TRUST_TEXT[d.trust]), "ok"
            elif d.is_self or d.is_gateway:
                trust, tl = t("Propio"), "ok"
            elif d.known:
                trust, tl = t("Conocido"), None
            else:
                trust, tl = t("Desconocido"), "ojo"
            conn = t(link) if d.is_self else ("—" if d.is_gateway else t("No determinado"))
            seen = t("ahora") if d.online else d.seen_ago
            values = [
                (f"{classify.icon(d.device_type)}  {classify.label(d.device_type)}", None, d.device_type),
                (d.display_name + ("  👁" if d.watch else ""), None, d.display_name.lower()),
                (", ".join(d.tags) + (f" · {d.room}" if d.room else ""), None, None),
                (d.vendor or "", None, None),
                (d.ip or "", None, ip_key(d.ip)),
                (d.mac or "", None, None),
                (conn, None, None),
                (trust, tl, trust),
                (d.first_seen.replace("T", " ")[:16], None, d.first_seen),
                (seen, None, d.last_seen and -int(d.last_seen.replace("-", "").replace(":", "").replace("T", ""))),
                ("●  " + state, lvl, key),
            ]
            for c, (text, level, sort) in enumerate(values):
                item = colored_item(text, level, sort)
                item.setData(Qt.UserRole, d.key)
                if c == 6 and not d.is_self and not d.is_gateway:
                    item.setToolTip(t("Desde fuera no se puede saber si un aparato usa wifi o cable: "
                                      "WifiQuién no lo adivina."))
                if c == 0 and d.is_camera:
                    item.setForeground(QColor(theme.WARN))
                    item.setToolTip(t("Parece una cámara. Míralas solo en redes tuyas o con permiso."))
                if not d.online:
                    item.setForeground(QColor(theme.FAINT))
                if c in (4, 5):
                    f = item.font()
                    f.setFamily("Consolas")
                    item.setFont(f)
                if d.notes and c == 1:
                    item.setToolTip(d.notes)
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self.apply_filter()

    def apply_filter(self) -> None:
        q = self.search.text().strip().lower()
        fid = self.filter.currentData()
        room = self.room.currentData() if self.room.isVisible() else None
        by_key = getattr(self, "_shown", {d.key: d for d in self.main.devices})
        shown = 0
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            d = by_key.get(item.data(Qt.UserRole)) if item else None
            ok = d is not None
            if ok and q:
                hay = " ".join(str(x or "") for x in (d.display_name, d.ip, d.mac, d.vendor, d.notes, d.room,
                                                       d.hostname, classify.label(d.device_type),
                                                       " ".join(d.tags))).lower()
                ok = q in hay
            if ok and fid == "new":
                ok = d.is_new
            elif ok and fid == "active":
                ok = d.online
            elif ok and fid == "inactive":
                ok = not d.online
            elif ok and fid == "trusted":
                ok = d.trusted
            elif ok and fid == "untrusted":
                ok = not d.trusted
            elif ok and fid == "unknown":
                ok = not d.known
            elif ok and fid == "known":
                ok = d.known
            elif ok and fid == "camera":
                ok = d.is_camera
            elif ok and fid == "watch":
                ok = d.watch
            if ok and room:
                ok = d.room == room
            self.table.setRowHidden(r, not ok)
            shown += ok
        total = len(by_key)
        self.count.setText(f"{shown} {t('de')} {total}" if shown != total else f"{total} {t('aparatos')}")

    def open_row(self, row: int, _col: int) -> None:
        self.main.open_device(self.table.item(row, 0).data(Qt.UserRole))

    def context_menu(self, pos) -> None:
        item = self.table.itemAt(pos)
        if not item or not self.main.local:
            return
        key = item.data(Qt.UserRole)
        d = getattr(self, "_shown", {}).get(key)
        if not d:
            return
        net = str(self.main.local.network)
        st = self.main.store
        menu = QMenu(self)
        menu.addAction(t("Abrir ficha"), lambda: self.main.open_device(key))
        menu.addSeparator()
        if not (d.is_self or d.is_gateway):
            menu.addAction(t("Marcar como propio"), lambda: (st.set_trust(net, key, dbm.TRUST_OWN),
                                                             self.main.reload_devices()))
            menu.addAction(t("Marcar como de confianza"), lambda: (st.set_trust(net, key, dbm.TRUST_TRUSTED),
                                                                   self.main.reload_devices()))
            if d.trust:
                menu.addAction(t("Quitar confianza"), lambda: (st.set_trust(net, key, None), self.main.reload_devices()))
        menu.addSeparator()
        if d.ip:
            menu.addAction(t("Copiar IP"), lambda: QGuiApplication.clipboard().setText(d.ip))
        if d.mac:
            menu.addAction(t("Copiar MAC"), lambda: QGuiApplication.clipboard().setText(d.mac))
        menu.addSeparator()
        menu.addAction(t("Diagnóstico (ping, traceroute…)"), lambda: self.main.open_device(key, "diag"))
        menu.addAction(t("Enviar aviso…"), lambda: self.main.open_device(key, "msg"))
        menu.addAction(t("Control (bloqueos y desconexión)…"), lambda: self.main.open_device(key, "control"))
        if not (d.is_self or d.is_gateway):
            menu.addSeparator()
            menu.addAction(t("Bloquear…"), lambda: self.main.pages["access"].start_block(key))
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _selected(self) -> None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        item = self.table.item(rows[0].row(), 0) if rows else None
        key = item.data(Qt.UserRole) if item else None
        self.side.show_device(getattr(self, "_shown", {}).get(key))


class MapPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Mapa de la red", "Internet arriba, tu router en el centro y cada aparato conectado a él. "
                         "Pasa el ratón por encima para ver los datos y haz clic para abrir su ficha.", scroll=False)
        self.main = main
        self.group = QCheckBox(t("Agrupar por habitación"))
        self.group.toggled.connect(self.refresh)
        self.header.add_action(self.group)
        self.offline = QCheckBox(t("Mostrar desconectados"))
        self.offline.toggled.connect(self.refresh)
        self.header.add_action(self.offline)
        legend = QHBoxLayout()
        for color, text in [(theme.ACCENT, "Conocido"), (theme.WARN, "Sin identificar o cámara"),
                            (theme.DANGER, "Nuevo"), (theme.FAINT, "Desconectado")]:
            dot = label("●")
            dot.setStyleSheet(f"color:{color}; font-size:12pt;")
            legend.addWidget(dot)
            legend.addWidget(label(t(text), "muted"))
            legend.addSpacing(12)
        legend.addStretch()
        legend.addWidget(label(t("Solo se dibuja la relación que se conoce de verdad (cada aparato con el router). "
                                 "Rueda: zoom · arrastrar: mover"), "small"))
        self.lay.addLayout(legend)
        self.map = NetworkMap(on_click=main.open_device)
        self.lay.addWidget(self.map, 1)

    def refresh(self) -> None:
        net = str(self.main.local.network) if self.main.local else ""
        devs = list(self.main.devices)
        if self.offline.isChecked() and self.main.local:
            on = {d.key for d in devs}
            devs += [d for d in self.main.store.devices(net) if d.key not in on and not d.is_gateway]
        self.map.draw(devs, self.group.isChecked(), net, own_link=self.main.own_link())


class HistoryPage(Page):
    KIND = {NEW: ("Nuevo aparato", "riesgo"), JOINED: ("Se ha conectado", None),
            LEFT: ("Se ha ido", "info"), PORTS: ("Cambio de puertos", "ojo"),
            dbm.IP_CHANGE: ("Cambio de IP", "info"), dbm.MAC_CHANGE: ("Cambio de MAC", "ojo"),
            dbm.CONFIG: ("Cambio de configuración", None), dbm.AUDIT: ("Auditoría", None),
            dbm.BLOCK: ("Bloqueo", "riesgo"), dbm.UNBLOCK: ("Desbloqueo", "ok")}

    def __init__(self, main: "MainWindow"):
        super().__init__("Historial", "Qué ha pasado en tu red: aparatos que llegan y se van, y qué ha cambiado "
                         "entre dos momentos.", scroll=False)
        self.main = main
        tabs = QTabWidget()
        self.lay.addWidget(tabs, 1)

        # actividad
        act = QWidget()
        al = QVBoxLayout(act)
        al.setContentsMargins(0, 10, 0, 0)
        self.empty = Notice(t("Todavía no hay cambios. Aparecerán a partir del segundo escaneo. "
                              "Activa los avisos en Ajustes para que WifiQuién vigile solo."), "info", "🕒")
        al.addWidget(self.empty)
        fb = QHBoxLayout()
        self.h_search = QLineEdit()
        self.h_search.setPlaceholderText(t("Buscar aparato, IP o detalle…"))
        self.h_search.setClearButtonEnabled(True)
        self.h_search.textChanged.connect(self.refresh)
        fb.addWidget(self.h_search, 2)
        self.h_kind = QComboBox()
        self.h_kind.addItem(t("Todos los eventos"), None)
        for k, (text, _l) in self.KIND.items():
            self.h_kind.addItem(t(text), k)
        self.h_kind.currentIndexChanged.connect(self.refresh)
        fb.addWidget(self.h_kind, 1)
        fb.addWidget(label(t("Desde"), "muted"))
        self.h_from = QDateEdit(QDate.currentDate().addDays(-30))
        self.h_from.setCalendarPopup(True)
        self.h_from.dateChanged.connect(self.refresh)
        fb.addWidget(self.h_from)
        fb.addWidget(label(t("Hasta"), "muted"))
        self.h_to = QDateEdit(QDate.currentDate())
        self.h_to.setCalendarPopup(True)
        self.h_to.dateChanged.connect(self.refresh)
        fb.addWidget(self.h_to)
        fb.addWidget(button(t("Exportar CSV…"), None, self.export))
        al.addLayout(fb)
        self.events = _table(["Cuándo", "Qué pasó", "Aparato", "IP", "Detalle"])
        self.events.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.events.cellDoubleClicked.connect(
            lambda r, c: self.main.open_device(self.events.item(r, 0).data(Qt.UserRole)))
        al.addWidget(self.events, 1)
        tabs.addTab(act, t("Actividad"))

        # comparar
        cmp_w = QWidget()
        cl = QVBoxLayout(cmp_w)
        cl.setContentsMargins(0, 10, 0, 0)
        cl.addWidget(label(t("Elige dos escaneos y WifiQuién te dice quién ha llegado y quién se ha ido entre medias."),
                           "muted", wrap=True))
        row = QHBoxLayout()
        row.addWidget(label(t("Desde:")))
        self.from_box = QComboBox()
        row.addWidget(self.from_box, 1)
        row.addWidget(label(t("Hasta:")))
        self.to_box = QComboBox()
        row.addWidget(self.to_box, 1)
        row.addWidget(button(t("Comparar"), "primary", self.compare))
        cl.addLayout(row)
        quick = QHBoxLayout()
        quick.addWidget(label(t("Atajos:"), "small"))
        quick.addWidget(button(t("Desde hace 1 hora"), "link", lambda: self.quick(1)))
        quick.addWidget(button(t("Desde ayer"), "link", lambda: self.quick(24)))
        quick.addWidget(button(t("Desde hace una semana"), "link", lambda: self.quick(24 * 7)))
        quick.addStretch()
        cl.addLayout(quick)
        self.cmp_result = QVBoxLayout()
        cl.addLayout(self.cmp_result)
        cl.addStretch()
        tabs.addTab(cmp_w, t("Comparar escaneos"))

    def refresh(self) -> None:
        if not self.main.local:
            return
        net = str(self.main.local.network)
        self.h_to.setMaximumDate(QDate.currentDate().addDays(1))
        evs = self.main.store.events_between(
            net, since=self.h_from.date().toString("yyyy-MM-dd"),
            until=self.h_to.date().toString("yyyy-MM-dd") + "T23:59:59",
            kinds=[self.h_kind.currentData()] if self.h_kind.currentData() else None,
            text=self.h_search.text())
        self._evs = evs
        self.empty.setVisible(not evs and not self.h_search.text() and not self.h_kind.currentData())
        self.events.setRowCount(len(evs))
        for r, e in enumerate(evs):
            text, lvl = self.KIND.get(e.kind, (e.kind, None))
            cells = [(e.at.replace("T", " ")[:16], None), (t(text), lvl),
                     (f"{classify.icon(e.device_type)}  {e.name}" if e.key else "—", None), (e.ip or "", None),
                     (e.detail or "", None)]
            for c, (v, level) in enumerate(cells):
                item = colored_item(v, level)
                item.setData(Qt.UserRole, e.key)
                self.events.setItem(r, c, item)
        scans = self.main.store.scans(net)
        for box in (self.from_box, self.to_box):
            current = box.currentData()
            box.blockSignals(True)
            box.clear()
            for s in scans:
                box.addItem(f"{s.at.replace('T', ' ')[:16]}  ·  {s.device_count} {t('aparatos')}", s.id)
            idx = box.findData(current)
            box.setCurrentIndex(idx if idx >= 0 else 0)
            box.blockSignals(False)
        if self.from_box.count() > 1 and self.from_box.currentIndex() == 0 and self.from_box.currentData() == \
                self.to_box.currentData():
            self.from_box.setCurrentIndex(min(1, self.from_box.count() - 1))

    def export(self) -> None:
        evs = getattr(self, "_evs", [])
        if not evs:
            QMessageBox.information(self, APP_NAME, t("No hay eventos con esos filtros."))
            return
        path, _ = QFileDialog.getSaveFileName(self, t("Exportar historial"), "historial-red.csv", "CSV (*.csv)")
        if path:
            n = self.main.store.export_events_csv(evs, path)
            QMessageBox.information(self, APP_NAME, f"{t('Exportados')} {n} {t('eventos')}.")

    def quick(self, hours: float) -> None:
        if not self.main.local:
            return
        s = self.main.store.scan_near(str(self.main.local.network), hours)
        if s:
            self.from_box.setCurrentIndex(max(0, self.from_box.findData(s.id)))
            self.to_box.setCurrentIndex(0)
            self.compare()

    def compare(self) -> None:
        clear_layout(self.cmp_result)
        if not self.main.local or self.from_box.count() < 2:
            self.cmp_result.addWidget(Notice(t("Hacen falta al menos dos escaneos para comparar."), "info"))
            return
        a, b = self.from_box.currentData(), self.to_box.currentData()
        if a == b:
            self.cmp_result.addWidget(Notice(t("Has elegido el mismo escaneo dos veces."), "info"))
            return
        if a > b:
            a, b = b, a
        diff = self.main.store.diff(str(self.main.local.network), a, b)
        row = QHBoxLayout()
        for title, items, lvl, icon in [(t("Han llegado"), diff.added, "ojo", "➕"),
                                         (t("Se han ido"), diff.removed, "info", "➖")]:
            card = Card(f"{icon}  {title} ({len(items)})")
            if not items:
                card.add(label(t("Nadie."), "muted"))
            for d in sorted(items, key=lambda x: ip_key(x.ip)):
                line = label(f"{classify.icon(d.device_type)}  <b>{d.display_name}</b> · {d.ip} · "
                             f"<span style='color:{theme.MUTED}'>{d.vendor or ''}</span>")
                line.setTextFormat(Qt.RichText)
                card.add(line)
            row.addWidget(card, 1)
        self.cmp_result.addLayout(row)
        self.cmp_result.addWidget(label(f"{diff.stayed} {t('aparatos siguen igual en los dos escaneos.')}", "muted"))


class _PickDevice(QDialog):
    def __init__(self, parent, devices):
        super().__init__(parent)
        self.setWindowTitle(t("Elegir aparatos"))
        self.setMinimumSize(460, 420)
        lay = QVBoxLayout(self)
        lay.addWidget(label(t("Marca los aparatos que quieras vigilar (normalmente los móviles de casa):"), wrap=True))
        self.list = QListWidget()
        self.list.setObjectName("plain")
        for d in sorted(devices, key=lambda x: (x.device_type != "movil", x.display_name.lower())):
            it = QListWidgetItem(f"{classify.icon(d.device_type)}  {d.display_name}  ·  {d.ip}  ·  {d.vendor or ''}")
            it.setData(Qt.UserRole, d.key)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if d.watch else Qt.Unchecked)
            self.list.addItem(it)
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(t("Cancelar"), None, self.reject))
        row.addWidget(button(t("Guardar"), "primary", self.accept))
        lay.addLayout(row)

    def chosen(self) -> dict[str, bool]:
        return {self.list.item(i).data(Qt.UserRole): self.list.item(i).checkState() == Qt.Checked
                for i in range(self.list.count())}


class PresencePage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Presencia", "Quién está en casa, según los móviles conectados al wifi.")
        self.main = main
        self.header.add_action(button(t("Elegir aparatos…"), "primary", self.pick))
        self.lay.addWidget(Notice(
            t("Úsalo solo con aparatos de tu casa y con el conocimiento de quienes los usan. WifiQuién no "
              "localiza a nadie: solo mira si su móvil está conectado a tu wifi. Un móvil dormido puede "
              "desconectarse un rato aunque su dueño siga en casa."), "ojo", "🤝"))
        self.alerts_cb = QCheckBox(t("Avisarme cuando alguien llegue o se vaya (necesita los avisos en segundo plano)"))
        self.alerts_cb.setChecked(main.store.get_setting("presence_alerts", "0") == "1")
        self.alerts_cb.toggled.connect(lambda v: main.store.set_setting("presence_alerts", "1" if v else "0"))
        self.lay.addWidget(self.alerts_cb)
        self.list = QVBoxLayout()
        self.list.setSpacing(10)
        self.lay.addLayout(self.list)
        self.lay.addStretch()

    def pick(self) -> None:
        if not self.main.local:
            return
        dlg = _PickDevice(self, self.main.store.devices(str(self.main.local.network)))
        if dlg.exec():
            for key, watch in dlg.chosen().items():
                self.main.store.set_watch(str(self.main.local.network), key, watch)
            self.main.reload_devices()

    def refresh(self) -> None:
        clear_layout(self.list)
        if not self.main.local:
            return
        people = self.main.store.presence(str(self.main.local.network))
        if not people:
            self.list.addWidget(EmptyState("👥", "Todavía no vigilas ningún aparato",
                                           "Pulsa «Elegir aparatos…» y marca los móviles de casa."))
            return
        for p in people:
            card = Card(margins=14)
            row = QHBoxLayout()
            ic = label(classify.icon(p.device.device_type))
            ic.setStyleSheet("font-size:20pt;")
            row.addWidget(ic)
            texts = QVBoxLayout()
            texts.setSpacing(2)
            texts.addWidget(label(p.device.display_name, "h3"))
            if p.at_home:
                when = f"{t('En casa desde')} {p.since[11:16]}" if p.since else t("En casa")
                if p.since and p.since[:10] != self.main.today():
                    when = f"{t('En casa desde el')} {p.since[8:10]}/{p.since[5:7]} {p.since[11:16]}"
            else:
                when = f"{t('Fuera')} · {t('se fue')} {ago(p.since)}" if p.since else t("Fuera")
            texts.addWidget(label(when, "muted"))
            row.addLayout(texts, 1)
            row.addWidget(Pill("ok" if p.at_home else "info", t("En casa") if p.at_home else t("Fuera")))
            row.addWidget(button(t("Dejar de vigilar"), "link",
                                 lambda _=False, k=p.device.key: self._unwatch(k)))
            card.add(row)
            self.list.addWidget(card)

    def _unwatch(self, key: str) -> None:
        self.main.store.set_watch(str(self.main.local.network), key, False)
        self.main.reload_devices()
