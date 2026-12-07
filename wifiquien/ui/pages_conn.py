"""Páginas de «Conexión»: calidad del wifi y velocidad, latencia y cortes."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QHeaderView, QProgressBar, QVBoxLayout, QWidget,
)

from wifiquien import monitor, speedtest, wifi_quality
from wifiquien.db import _minutes_between
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.charts import BarChart, LineChart
from wifiquien.ui.common import Card, Notice, Page, Pill, button, clear_layout, colored_item, label, run_in_thread
from wifiquien.ui.pages_net import _table
from wifiquien.util import ago

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow


def _mini(title: str) -> tuple[Card, object]:
    card = Card(margins=14, spacing=2)
    card.add(label(t(title), "muted"))
    value = label("—", "h2")
    card.add(value)
    return card, value


class WifiPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Calidad del wifi", "La señal, la banda y el canal de tu wifi, y cuántas redes vecinas "
                         "compiten contigo. Se lee de tu propia conexión, sin tocar nada.")
        self.main = main
        self.b_check = self.header.add_action(button(t("Volver a medir"), "primary", self.run))

        top = QHBoxLayout()
        top.setSpacing(14)
        sig = Card(t("Señal"), margins=16)
        self.sig_value = label("—", "big")
        sig.add(self.sig_value)
        self.gauge = QProgressBar()
        self.gauge.setObjectName("gauge")
        self.gauge.setRange(0, 100)
        self.gauge.setTextVisible(False)
        sig.add(self.gauge)
        self.sig_words = label("", "muted", wrap=True)
        sig.add(self.sig_words)
        top.addWidget(sig, 2)
        grid = QGridLayout()
        grid.setSpacing(14)
        c1, self.v_ssid = _mini("Red (SSID)")
        c2, self.v_band = _mini("Banda")
        c3, self.v_chan = _mini("Canal")
        c4, self.v_link = _mini("Velocidad del enlace")
        for i, c in enumerate((c1, c2, c3, c4)):
            grid.addWidget(c, i // 2, i % 2)
        top.addLayout(grid, 3)
        self.lay.addLayout(top)

        self.tips = Card(t("Consejos"))
        self.tips_list = QVBoxLayout()
        self.tips.add(self.tips_list)
        self.lay.addWidget(self.tips)

        chart_card = Card(t("¿Cómo de ocupados están los canales?"),
                          t("Cuántas redes wifi hay en cada canal de tu banda. La barra verde es la tuya: "
                            "cuanto más sola esté, mejor."))
        self.chart = BarChart(t("Mide el wifi para ver los canales"))
        chart_card.add(self.chart)
        self.lay.addWidget(chart_card)

        nb = Card(t("Redes vecinas"))
        self.neighbors = _table(["Red", "Banda", "Canal", "Señal", ""])
        self.neighbors.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.neighbors.setMinimumHeight(240)
        nb.add(self.neighbors)
        self.lay.addWidget(nb)

        from wifiquien.ui.pages_extra import GuestQrCard, PasswordCard, WifiSafetyCard

        self.safety = WifiSafetyCard(main)
        self.lay.addWidget(self.safety)
        self.lay.addWidget(PasswordCard())
        self.lay.addWidget(GuestQrCard(main))
        self.lay.addStretch()

    def run(self) -> None:
        if not self.main.require_real():
            return
        self.b_check.setEnabled(False)
        self.sig_words.setText(t("Midiendo…"))
        self._thread = run_in_thread(self, wifi_quality.status, on_done=self.main.on_wifi_status,
                                     on_fail=self.fail)

    def fail(self, msg: str) -> None:
        self.b_check.setEnabled(True)
        self.sig_words.setText(f"{t('No se pudo medir el wifi')}: {msg}")

    def refresh(self) -> None:
        self.b_check.setEnabled(True)
        st = self.main.wifi_status
        self.safety.refresh()
        clear_layout(self.tips_list)
        if not st:
            return
        if not st.connected:
            self.sig_value.setText(t("Sin wifi"))
            self.gauge.setValue(0)
            self.sig_words.setText(wifi_quality.advice(st)[0])
            for v in (self.v_ssid, self.v_band, self.v_chan, self.v_link):
                v.setText("—")
            self.chart.set_bars([])
            self.neighbors.setRowCount(0)
            return
        sigv = st.signal or 0
        lvl = "ok" if sigv >= 50 else ("ojo" if sigv >= 30 else "riesgo")
        color = theme.LEVELS[lvl][0]
        self.sig_value.setText(f"{sigv}%")
        self.sig_value.setStyleSheet(f"color:{color};")
        self.gauge.setValue(sigv)
        self.gauge.setStyleSheet(f"QProgressBar::chunk {{ background:{color}; border-radius:7px; }}")
        self.sig_words.setText(f"{t('Señal')} <b>{t(wifi_quality.signal_words(st.signal))}</b>. "
                               + t("Por encima del 50 % va bien para vídeo; por debajo del 30 % habrá cortes."))
        self.v_ssid.setText(st.ssid or "—")
        self.v_band.setText(st.band or "—")
        self.v_chan.setText(str(st.channel or "—"))
        self.v_link.setText(f"{st.rx_mbps} Mbps" if st.rx_mbps else "—")
        for tip in wifi_quality.advice(st):
            row = QHBoxLayout()
            dot = label("•")
            dot.setStyleSheet(f"color:{theme.ACCENT}; font-size:14pt;")
            dot.setAlignment(Qt.AlignTop)
            row.addWidget(dot)
            row.addWidget(label(tip, wrap=True), 1)
            self.tips_list.addLayout(row)

        # canales de mi banda
        mine_24 = st.band and st.band.startswith("2")
        counts = Counter(n.channel for n in st.neighbors if n.channel and
                         ((n.channel <= 14) if mine_24 else (n.channel > 14)))
        counts[st.channel] += 1  # la mía
        channels = list(range(1, 14)) if mine_24 else sorted(c for c in counts if c)
        self.chart.set_bars([(str(c), counts.get(c, 0), c == st.channel) for c in channels])

        nbs = sorted(st.neighbors, key=lambda n: -(n.signal or 0))
        self.neighbors.setRowCount(len(nbs))
        for r, n in enumerate(nbs):
            same = n.channel == st.channel
            cells = [(n.ssid or t("(oculta)"), None), (n.band or "", None), (str(n.channel or ""), None),
                     (f"{n.signal}%" if n.signal is not None else "", None),
                     (t("en tu canal") if same else "", "ojo" if same else None)]
            for c, (v, level) in enumerate(cells):
                self.neighbors.setItem(r, c, colored_item(v, level))


class ConnectionPage(Page):
    RANGES = [(1, "Última hora"), (24, "Últimas 24 horas"), (24 * 7, "Última semana")]

    def __init__(self, main: "MainWindow"):
        super().__init__("Velocidad y cortes", "¿Va Internet? ¿Cuánto tarda en responder? ¿Se corta? ¿Te llega la "
                         "velocidad que pagas?")
        self.main = main
        self.b_check = self.header.add_action(button(t("Comprobar ahora"), "primary", self.check_now))

        # estado actual
        status = Card(margins=16)
        row = QHBoxLayout()
        self.st_icon = label("⏳")
        self.st_icon.setStyleSheet("font-size:24pt;")
        row.addWidget(self.st_icon)
        texts = QVBoxLayout()
        self.st_title = label(t("Comprobando la conexión…"), "h2", wrap=True)
        texts.addWidget(self.st_title)
        self.st_detail = label("", "muted", wrap=True)
        texts.addWidget(self.st_detail)
        row.addLayout(texts, 1)
        self.st_pill = Pill("info", "—")
        row.addWidget(self.st_pill)
        status.add(row)
        self.lay.addWidget(status)

        # vigilancia
        mon = Card(t("Vigilancia en segundo plano"))
        self.monitor_cb = QCheckBox(t("Comprobar la conexión cada minuto y apuntar los cortes"))
        self.monitor_cb.setChecked(main.store.get_setting("monitor", "0") == "1")
        self.monitor_cb.toggled.connect(main.set_monitoring)
        mon.add(self.monitor_cb)
        mon.add(Notice(t("Privacidad: para saber si hay Internet se hace un <b>ping</b> a <b>1.1.1.1</b> "
                         "(Cloudflare). No se envía ningún dato tuyo; es lo único que sale de tu red, y solo con "
                         "esta opción activada o al pulsar «Comprobar ahora»."), "info", "🔒"))
        self.lay.addWidget(mon)

        # gráfica
        chart = Card(t("Tiempo de respuesta (latencia)"),
                     t("Lo que tardan en contestar tu router y un servidor de Internet. Más bajo es mejor: por "
                       "debajo de 30 ms va muy bien; picos altos o rayas rojas son tirones o cortes."))
        top = QHBoxLayout()
        top.addStretch()
        self.range_box = QComboBox()
        for hours, text in self.RANGES:
            self.range_box.addItem(t(text), hours)
        self.range_box.setCurrentIndex(1)
        self.range_box.currentIndexChanged.connect(self.refresh_chart)
        top.addWidget(self.range_box)
        chart.add(top)
        self.chart = LineChart("ms", t("Aún no hay medidas. Activa la vigilancia o pulsa «Comprobar ahora»."))
        chart.add(self.chart)
        self.lat_summary = label("", "muted")
        chart.add(self.lat_summary)
        self.lay.addWidget(chart)

        # test de velocidad
        sp = Card(t("Test de velocidad"))
        sp.add(Notice(t("Opcional. Descarga y sube datos de relleno a <b>speed.cloudflare.com</b> durante unos 20 "
                        "segundos. Cloudflare verá tu IP pública, como cualquier web que visitas. Para un resultado "
                        "fiable, para las descargas y vídeos mientras tanto."), "info", "🔒"))
        nums = QHBoxLayout()
        self.v_down = self._speed_box(nums, "Bajada", "Mbps")
        self.v_up = self._speed_box(nums, "Subida", "Mbps")
        self.v_ping = self._speed_box(nums, "Latencia", "ms")
        sp.add(nums)
        self.speed_words = label("", "muted", wrap=True)
        sp.add(self.speed_words)
        self.speed_bar = QProgressBar()
        self.speed_bar.setTextVisible(False)
        self.speed_bar.hide()
        sp.add(self.speed_bar)
        brow = QHBoxLayout()
        self.b_speed = button(t("Hacer test de velocidad"), "primary", self.run_speed)
        brow.addWidget(self.b_speed)
        brow.addStretch()
        sp.add(brow)
        self.speed_hist = _table(["Cuándo", "Bajada", "Subida", "Latencia"])
        self.speed_hist.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.speed_hist.setMaximumHeight(180)
        sp.add(self.speed_hist)
        self.lay.addWidget(sp)

        # cortes
        cuts = Card(t("Cortes registrados"))
        self.cuts_empty = label(t("Sin cortes registrados. 👍"), "muted")
        cuts.add(self.cuts_empty)
        self.cuts = _table(["Qué pasó", "Empezó", "Duró"])
        self.cuts.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.cuts.setMinimumHeight(160)
        cuts.add(self.cuts)
        self.lay.addWidget(cuts)

        from wifiquien.ui.pages_extra import IspReportCard, LineQualityCard, PublicIpCard

        self.quality = LineQualityCard(main)
        self.public_ip = PublicIpCard(main)
        self.isp = IspReportCard(main)
        self.lay.insertWidget(self.lay.indexOf(chart) + 1, self.quality)
        self.lay.addWidget(self.isp)
        self.lay.addWidget(self.public_ip)
        self.lay.addStretch()

    def _speed_box(self, row: QHBoxLayout, title: str, unit: str):
        card = Card(margins=14, spacing=0)
        card.add(label(t(title), "muted"))
        value = label("—", "big")
        card.add(value)
        card.add(label(unit, "small"))
        row.addWidget(card, 1)
        return value

    # acciones
    def check_now(self) -> None:
        if not self.main.require_real():
            return
        self.b_check.setEnabled(False)
        self.st_title.setText(t("Comprobando la conexión…"))
        self.main.check_connection(done=lambda: self.b_check.setEnabled(True))

    def run_speed(self) -> None:
        if not self.main.require_real():
            return
        self.b_speed.setEnabled(False)
        self.speed_bar.show()
        self.speed_bar.setRange(0, 100)
        self.speed_bar.setValue(0)
        self.speed_words.setText(t("Midiendo… no cierres la ventana (unos 20 segundos)."))
        self._sp = run_in_thread(self, speedtest.run_test, on_done=self._speed_done, on_fail=self._speed_fail,
                                 on_progress=lambda d, n: self.speed_bar.setValue(d))

    def _speed_done(self, res: speedtest.SpeedTest) -> None:
        self.b_speed.setEnabled(True)
        self.speed_bar.hide()
        self.main.record_speed(res)

    def _speed_fail(self, msg: str) -> None:
        self.b_speed.setEnabled(True)
        self.speed_bar.hide()
        self.speed_words.setText(f"{t('No se pudo medir')}: {msg}")

    # pintar
    def refresh(self) -> None:
        c = self.main.conn_state
        if c:
            lvl = {monitor.OK: "ok", monitor.NO_INTERNET: "riesgo", monitor.NO_RED: "riesgo"}[c.status]
            self.st_icon.setText({"ok": "✅", "riesgo": "⛔"}[lvl])
            self.st_title.setText(t(c.text))
            parts = []
            if c.router_ms is not None:
                parts.append(f"{t('Router')}: {c.router_ms:.0f} ms")
            if c.internet_ms is not None:
                parts.append(f"Internet: {c.internet_ms:.0f} ms ({t(monitor.latency_words(c.internet_ms))})")
            if c.loss_pct:
                parts.append(f"{t('pérdida')} {c.loss_pct:.0f} %")
            self.st_detail.setText(" · ".join(parts) + f"  ·  {t('comprobado')} {datetime.now().strftime('%H:%M')}")
            self.st_pill.set(lvl, t("Funciona") if lvl == "ok" else t("Caído"))
        self.refresh_chart()
        self.refresh_speed()
        self.refresh_cuts()
        self.quality.refresh()
        self.public_ip.refresh()
        self.isp.refresh()

    def refresh_chart(self) -> None:
        if not self.main.local:
            return
        hours = self.range_box.currentData()
        samples = self.main.store.latency(str(self.main.local.network), hours)
        router = [(datetime.fromisoformat(s.at), s.router_ms) for s in samples]
        inet = [(datetime.fromisoformat(s.at), s.internet_ms) for s in samples]
        self.chart.set_series([(t("Router"), theme.INFO, router), ("Internet (1.1.1.1)", theme.ACCENT, inet)]
                              if samples else [])
        good = [s.internet_ms for s in samples if s.internet_ms is not None]
        lost = sum(1 for s in samples if s.internet_ms is None)
        if samples:
            avg = sum(good) / len(good) if good else 0
            self.lat_summary.setText(f"{len(samples)} {t('medidas')} · {t('media a Internet')} {avg:.0f} ms · "
                                     f"{t('máximo')} {max(good) if good else 0:.0f} ms · "
                                     f"{lost} {t('sin respuesta')}")
        else:
            self.lat_summary.setText("")

    def refresh_speed(self) -> None:
        if not self.main.local:
            return
        hist = self.main.store.speeds(str(self.main.local.network))
        if hist:
            s = hist[0]
            self.v_down.setText(f"{s.down_mbps:.0f}" if s.down_mbps else "—")
            self.v_up.setText(f"{s.up_mbps:.0f}" if s.up_mbps else "—")
            self.v_ping.setText(f"{s.ping_ms:.0f}" if s.ping_ms else "—")
            self.speed_words.setText(f"{t('Tu conexión es')} {t(speedtest.speed_words(s.down_mbps))}. "
                                     f"({t('Medido')} {ago(s.at)})")
        self.speed_hist.setVisible(bool(hist))
        self.speed_hist.setRowCount(len(hist))
        for r, s in enumerate(hist):
            cells = [s.at.replace("T", " ")[:16], f"{s.down_mbps or 0:.0f} Mbps", f"{s.up_mbps or 0:.0f} Mbps",
                     f"{s.ping_ms or 0:.0f} ms"]
            for c, v in enumerate(cells):
                self.speed_hist.setItem(r, c, colored_item(v))

    def refresh_cuts(self) -> None:
        if not self.main.local:
            return
        outs = self.main.store.outages(str(self.main.local.network))
        self.cuts_empty.setVisible(not outs)
        self.cuts.setVisible(bool(outs))
        self.cuts.setRowCount(len(outs))
        for r, o in enumerate(outs):
            what = t("Se cortó Internet (operadora)") if o.scope == "internet" else t("Se cortó la red (wifi/router)")
            dur = f"{t('sigue')} ({ago(o.started_at)})" if o.ongoing else _minutes_between(o.started_at, o.ended_at)
            cells = [(what, "ojo" if o.scope == "internet" else "riesgo"),
                     (o.started_at.replace("T", " ")[:16], None), (dur, None)]
            for c, (v, lvl) in enumerate(cells):
                self.cuts.setItem(r, c, colored_item(v, lvl))
