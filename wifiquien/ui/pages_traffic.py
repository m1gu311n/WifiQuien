"""Monitor de tráfico: velocidad en tiempo real, consumo histórico y picos de actividad."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QButtonGroup, QGridLayout, QHBoxLayout, QPushButton

from wifiquien import traffic
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.charts import BarChart, LineChart
from wifiquien.ui.common import Card, Notice, Page, Pill, clear_layout, label

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

SCOPE_LABEL = {traffic.INTERNET: "Toda la casa (Internet, según el router)",
               traffic.LOCAL: "Este equipo (su tarjeta de red)"}
RANGES = {"dia": (24, "hour", "Últimas 24 horas"), "semana": (24 * 7, "day", "Últimos 7 días"),
          "mes": (24 * 30, "day", "Últimos 30 días")}


def _mbps(v: float) -> str:
    return f"{v:.1f} Mb/s".replace(".", ",") if v < 100 else f"{v:.0f} Mb/s"


def segmented(options: list[tuple[str, str]], on_change, current: str) -> tuple[QHBoxLayout, QButtonGroup]:
    lay = QHBoxLayout()
    lay.setSpacing(0)
    group = QButtonGroup(lay)
    group.setExclusive(True)
    for key, text in options:
        b = QPushButton(t(text))
        b.setProperty("kind", "seg")
        b.setCheckable(True)
        b.setChecked(key == current)
        b.clicked.connect(lambda _c=False, k=key: on_change(k))
        group.addButton(b)
        lay.addWidget(b)
    lay.addStretch()
    return lay, group


class _Metric(Card):
    def __init__(self, title: str):
        super().__init__(margins=14, spacing=2)
        top = QHBoxLayout()
        top.addWidget(label(t(title).upper(), "eyebrow"))
        top.addStretch()
        self.pill = Pill("info", "—")
        top.addWidget(self.pill)
        self.add(top)
        self.value = label("—", "metric")
        self.add(self.value)
        self.detail = label("", "small", wrap=True)
        self.add(self.detail)

    def set(self, value: str, detail: str, level: str = "info", pill: str = "—") -> None:
        self.value.setText(value)
        self.detail.setText(detail)
        self.pill.set(level, pill)


class TrafficPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Monitor de tráfico",
                         "Cuánto se descarga y se sube en tu red, medido de verdad por el router y por este equipo.")
        self.main = main
        self.scope = traffic.INTERNET
        self.range = "dia"

        self.lay.addWidget(Notice(t(
            "<b>Qué se mide:</b> «Toda la casa» es el tráfico total de Internet que cuenta tu router (lo lee por "
            "UPnP, solo lectura). «Este equipo» es lo que pasa por la tarjeta de red de este ordenador, incluido lo "
            "que hable con otros aparatos de casa. <b>No se mide el consumo de cada aparato</b>: tu router no lo "
            "ofrece por una vía estándar y WifiQuién no captura el tráfico de nadie."), "info", "ℹ️"))

        grid = QGridLayout()
        grid.setSpacing(12)
        self.m_home = _Metric("Toda la casa ahora")
        self.m_pc = _Metric("Este equipo ahora")
        self.m_today = _Metric("Internet hoy")
        self.m_month = _Metric("Internet 30 días")
        for i, m in enumerate([self.m_home, self.m_pc, self.m_today, self.m_month]):
            grid.addWidget(m, 0, i)
        self.lay.addLayout(grid)

        live = Card(t("Velocidad en tiempo real"), t("Una muestra cada 5 segundos durante los últimos 10 minutos."))
        seg, self.g_scope = segmented([(traffic.INTERNET, "Toda la casa"), (traffic.LOCAL, "Este equipo")],
                                      self.set_scope, self.scope)
        live.add(seg)
        self.live_chart = LineChart("Mb/s", t("Midiendo… la primera muestra tarda unos segundos."),
                                    fmt=_mbps, min_y=1.0, fill=True, axis_width=64)
        self.live_chart.setMinimumHeight(220)
        live.add(self.live_chart)
        self.live_note = label("", "small", wrap=True)
        live.add(self.live_note)
        self.lay.addWidget(live)

        hist = Card(t("Consumo histórico"), t("Solo cuenta el tiempo en que WifiQuién estaba abierto midiendo."))
        seg2, self.g_range = segmented([("dia", "Día"), ("semana", "Semana"), ("mes", "Mes")],
                                       self.set_range, self.range)
        hist.add(seg2)
        self.hist_title = label("", "small")
        hist.add(self.hist_title)
        self.hist_chart = BarChart(t("Todavía no hay consumo guardado. Deja WifiQuién abierto un rato."))
        self.hist_chart.setMinimumHeight(200)
        hist.add(self.hist_chart)
        self.lay.addWidget(hist)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.peaks_card = Card(t("Picos de actividad"))
        self.peaks_box = self.peaks_card.body
        row.addWidget(self.peaks_card, 1)
        self.cmp_card = Card(t("Comparativas"))
        row.addWidget(self.cmp_card, 1)
        self.lay.addLayout(row)

        per = Card(t("Consumo por aparato"))
        self.per_note = label(t(
            "Tu router no ofrece el consumo de cada aparato por una interfaz estándar, así que WifiQuién no puede "
            "medirlo sin capturar el tráfico de los demás (cosa que no hace). Con WifiQuién Gateway sí se mide "
            "(Administración → Gateway): el tráfico pasa por él y cuenta los bytes de cada aparato."), wrap=True)
        self._per_default = self.per_note.text()
        per.add(self.per_note)
        from wifiquien.ui.pages_net import _table

        self.per_table = _table(["Aparato", "Bajada ahora", "Subida ahora", "Bajado 24 h", "Subido 24 h"])
        from PySide6.QtWidgets import QHeaderView

        self.per_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.per_table.setMinimumHeight(220)
        per.add(self.per_table)
        self.lay.addWidget(per)
        self.lay.addStretch()
        main.traffic.updated.connect(self._live_tick)

    def set_scope(self, scope: str) -> None:
        self.scope = scope
        self.refresh()

    def set_range(self, key: str) -> None:
        self.range = key
        self.refresh()

    def _live_tick(self) -> None:
        if self.isVisible():
            self._refresh_live()

    def _refresh_live(self) -> None:
        mon = self.main.traffic
        for scope, card in [(traffic.INTERNET, self.m_home), (traffic.LOCAL, self.m_pc)]:
            d = mon.current.get(scope)
            if d is None:
                err = mon.router_error if scope == traffic.INTERNET else None
                card.set("—", t(err) if err else t("Esperando la segunda muestra…"),
                         "ojo" if err else "info", t("Sin datos") if err else t("Midiendo"))
            else:
                card.set(f"↓ {traffic.human_rate(d.down_bps)}", f"↑ {traffic.human_rate(d.up_bps)}",
                         "ok", t("Medido"))
        pts = list(mon.live[self.scope])
        now = datetime.now()
        n = len(pts)
        down = [(now - timedelta(seconds=5 * (n - 1 - i)), v[0] / 1e6) for i, v in enumerate(pts)]
        up = [(now - timedelta(seconds=5 * (n - 1 - i)), v[1] / 1e6) for i, v in enumerate(pts)]
        self.live_chart.set_series([(t("Descarga"), theme.ACCENT, down), (t("Subida"), theme.INFO, up)]
                                   if pts else [])
        if self.scope == traffic.INTERNET and mon.router_error:
            self.live_note.setText(t(mon.router_error))
        else:
            self.live_note.setText(t(SCOPE_LABEL[self.scope]))

    def _refresh_devices(self, net: str) -> None:
        from wifiquien import analytics as AN
        from wifiquien.ui.common import colored_item

        totals = AN.device_totals(self.main.store, net, 24)
        live = getattr(self.main, "gateway_usage_live", {})
        keys = sorted(set(totals) | set(live), key=lambda k: -sum(totals.get(k, (0, 0))))
        has = bool(keys)
        self.per_table.setVisible(has)
        self.per_note.setText(t("Medido por WifiQuién Gateway: solo el tráfico que pasa por él. La velocidad «ahora» "
                                "es la media del último minuto.") if has else self._per_default)
        names = {d.key: d.display_name for d in self.main.store.devices(net)}
        self.per_table.setRowCount(len(keys))
        for r, k in enumerate(keys):
            down, up = live.get(k, (None, None))
            bd, bu = totals.get(k, (0, 0))
            vals = [f"{names.get(k, k)} · {k}", _mbps(down / 1e6) if down is not None else "—",
                    _mbps(up / 1e6) if up is not None else "—", traffic.human_bytes(bd), traffic.human_bytes(bu)]
            for c, v in enumerate(vals):
                self.per_table.setItem(r, c, colored_item(v))

    def refresh(self) -> None:
        self._refresh_live()
        if not self.main.local:
            return
        net = str(self.main.local.network)
        self._refresh_devices(net)
        st = self.main.store
        rx, tx, secs = st.traffic_total(net, traffic.INTERNET, 24)
        self.m_today.set(traffic.human_bytes(rx + tx),
                         f"↓ {traffic.human_bytes(rx)} · ↑ {traffic.human_bytes(tx)} · "
                         f"{t('medido')} {secs / 3600:.1f} h".replace(".", ","), "info", t("24 h"))
        rx30, tx30, secs30 = st.traffic_total(net, traffic.INTERNET, 24 * 30)
        self.m_month.set(traffic.human_bytes(rx30 + tx30),
                         f"↓ {traffic.human_bytes(rx30)} · ↑ {traffic.human_bytes(tx30)} · "
                         f"{t('medido')} {secs30 / 3600:.0f} h", "info", t("30 días"))

        hours, bucket, title = RANGES[self.range]
        series = st.traffic_series(net, self.scope, hours, bucket)
        total = [(b, r + x) for b, r, x in series]
        vmax = max((v for _, v in total), default=0)
        div, unit = (1e9, "GB") if vmax >= 1e9 else (1e6, "MB")
        bars = [((b[11:13] + "h") if bucket == "hour" else f"{b[8:10]}/{b[5:7]}", round(v / div, 1), False)
                for b, v in total[-30:]]
        if bars:
            top = max(range(len(bars)), key=lambda i: bars[i][1])
            bars[top] = (bars[top][0], bars[top][1], True)
        self.hist_chart.set_bars(bars)
        self.hist_title.setText(f"{t(title)} · {t(SCOPE_LABEL[self.scope])} · {unit}")

        clear_layout(self.peaks_box)
        self.peaks_box.addWidget(label(t("Picos de actividad"), "h3"))
        peak_rows = traffic.peaks([(b, v) for b, v in st_series_minutes(st, net, self.scope)], 5)
        if not peak_rows:
            self.peaks_box.addWidget(label(t("Aún no hay suficientes datos."), "muted"))
        for when, v in peak_rows:
            self.peaks_box.addWidget(label(
                f"{when[8:10]}/{when[5:7]} {when[11:16]}  ·  {traffic.human_bytes(v)} {t('en un minuto')}"))

        clear_layout(self.cmp_card.body)
        self.cmp_card.body.addWidget(label(t("Comparativas"), "h3"))
        today = sum(st.traffic_total(net, self.scope, 24)[:2])
        yesterday = sum(st.traffic_total(net, self.scope, 48)[:2]) - today
        week = sum(st.traffic_total(net, self.scope, 24 * 7)[:2])
        prev_week = sum(st.traffic_total(net, self.scope, 24 * 14)[:2]) - week
        for name, a, b in [(t("Últimas 24 h frente a las 24 h anteriores"), today, yesterday),
                           (t("Últimos 7 días frente a los 7 anteriores"), week, prev_week)]:
            if b > 0:
                pct = (a - b) / b * 100
                txt = f"{traffic.human_bytes(a)} vs {traffic.human_bytes(b)} ({pct:+.0f} %)"
            else:
                txt = f"{traffic.human_bytes(a)} · {t('sin datos del periodo anterior')}"
            self.cmp_card.body.addWidget(label(name, "small"))
            self.cmp_card.body.addWidget(label(txt))


def st_series_minutes(store, network: str, scope: str):
    """Serie por minuto de las últimas 24 h (para buscar picos)."""
    return [(b, r + x) for b, r, x in store.traffic_series(network, scope, 24, "minute")]
