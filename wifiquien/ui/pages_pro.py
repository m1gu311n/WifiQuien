"""Páginas de la 0.6.0: Resumen de red, Network Performance, Device Intelligence, Anomaly Detection,
Network Reports, Gateway, Reglas, Bloqueos programados, Multi-red, Privacidad, Preferencias y Diagnóstico.

Regla de estas páginas: solo se muestran datos reales guardados. Si una cifra no tiene fuente, se dice
«sin datos» o «no disponible»; nunca se rellena.
"""

from __future__ import annotations

import json
import platform
import sys
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from PySide6.QtCore import QDate, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
    QHeaderView, QLineEdit, QMessageBox, QPlainTextEdit, QSpinBox, QTextBrowser,
)

from wifiquien import (
    APP_NAME, __version__, access, analytics as AN, device_intel, diagnostics, editions, netreport, performance,
    routers, schedules, secret,
)
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.charts import LineChart
from wifiquien.ui.common import Card, Notice, Page, StatCard, button, colored_item, label, run_in_thread
from wifiquien.ui.pages_net import _table

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

RANGES = [("24 h", 24), ("7 días", 168), ("30 días", 720)]


def _net(main) -> str | None:
    return str(main.local.network) if main.local else None


def _stretch(table) -> None:
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)


def _range_combo(on_change) -> QComboBox:
    cb = QComboBox()
    for text, hours in RANGES:
        cb.addItem(t(text), hours)
    cb.currentIndexChanged.connect(lambda _i: on_change())
    return cb


def _when(iso: str | None) -> str:
    return iso.replace("T", " ")[:16] if iso else "—"


def _fmt(v, unit: str = "") -> str:
    return t("sin datos") if v is None else f"{v}{(' ' + unit) if unit else ''}"


# =========================================================================== resumen de red (widgets)
WIDGETS = {"aparatos": "Aparatos", "disponibilidad": "Disponibilidad", "latencia": "Latencia",
           "anomalias": "Anomalías abiertas", "bloqueos": "Bloqueos activos", "grafica_latencia": "Gráfica de latencia",
           "grafica_aparatos": "Gráfica de aparatos conectados"}


def _protect_or_warn(parent, text: str) -> str | None:
    """Cifra un secreto con DPAPI. Si este sistema no puede cifrar (Linux/macOS), avisa y devuelve None: nunca se
    guarda en claro."""
    try:
        return secret.protect(text)
    except OSError as exc:
        QMessageBox.warning(parent, APP_NAME, f"{t('No se pudo guardar la contraseña cifrada')}: {exc}")
        return None


class OverviewPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Resumen de red", "Las cifras clave del periodo elegido. Elige qué ver en Preferencias.")
        self.main = main
        self.range = _range_combo(self.refresh)
        self.header.add_action(self.range)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        self.cards = {"aparatos": StatCard("devices", t("Aparatos")),
                      "disponibilidad": StatCard("speed", t("Disponibilidad de Internet")),
                      "latencia": StatCard("speed", t("Latencia media")),
                      "anomalias": StatCard("bell", t("Anomalías abiertas")),
                      "bloqueos": StatCard("lock", t("Bloqueos activos"))}
        for i, c in enumerate(self.cards.values()):
            self.grid.addWidget(c, i // 3, i % 3)
        self.lay.addLayout(self.grid)
        self.c_lat = Card(t("Latencia a Internet (media por hora)"))
        self.chart_lat = LineChart("ms", t("Sin medidas: activa la vigilancia de la conexión"))
        self.c_lat.add(self.chart_lat)
        self.lay.addWidget(self.c_lat)
        self.c_dev = Card(t("Aparatos conectados en cada escaneo"))
        self.chart_dev = LineChart("", t("Sin escaneos en este periodo"), fmt=lambda v: f"{v:.0f}", min_y=4)
        self.c_dev.add(self.chart_dev)
        self.lay.addWidget(self.c_dev)
        self.lay.addStretch()

    def enabled(self) -> set[str]:
        raw = self.main.store.get_setting("dashboard_widgets", "")
        return set(raw.split(",")) if raw else set(WIDGETS)

    def refresh(self) -> None:
        net = _net(self.main)
        on = self.enabled()
        for k, c in self.cards.items():
            c.setVisible(k in on)
        self.c_lat.setVisible("grafica_latencia" in on)
        self.c_dev.setVisible("grafica_aparatos" in on)
        if not net:
            return
        hours = self.range.currentData()
        st = self.main.store
        eng = AN.Engine(st, net)
        devs = self.main.devices
        unknown = sum(1 for d in devs if d.online and not d.known and not d.trusted)
        self.cards["aparatos"].update_card(str(sum(d.online for d in devs)), f"{unknown} {t('sin reconocer')}",
                                           "ojo" if unknown else "ok")
        perf = performance.analyze(st.latency(net, hours))
        self.cards["disponibilidad"].update_card(_fmt(perf.availability_internet, "%"),
                                                 f"{perf.samples} {t('comprobaciones')}",
                                                 "info" if perf.availability_internet is None else
                                                 ("ok" if perf.availability_internet >= 99 else "ojo"))
        self.cards["latencia"].update_card(_fmt(perf.latency_avg, "ms"), f"p95 {_fmt(perf.latency_p95, 'ms')}",
                                           "info" if perf.latency_avg is None else
                                           ("ok" if perf.latency_avg < 60 else "ojo"))
        open_an = st.anomalies(net, days=hours / 24, only_open=True)
        self.cards["anomalias"].update_card(str(len(open_an)), t("pendientes de revisar"), "ojo" if open_an else "ok")
        rules = st.access_rules(net)
        self.cards["bloqueos"].update_card(str(len(rules)),
                                           f"{sum(r['status'] == access.VERIFIED for r in rules)} {t('verificados')}",
                                           "info")
        pts = [(datetime.fromisoformat(k), v) for k, v in eng.bucketed("latencia_internet", hours, 60)]
        if not pts:   # aún sin métricas nuevas: usa las comprobaciones guardadas
            pts = [(datetime.fromisoformat(s.at), s.internet_ms) for s in st.latency(net, hours)]
        self.chart_lat.set_series([(t("Internet"), theme.ACCENT, pts)] if pts else [])
        tl = device_intel.scan_timeline(st, net, hours / 24)
        self.chart_dev.set_series([(t("Aparatos"), theme.ACCENT, [(datetime.fromisoformat(a), len(k)) for a, k in tl])]
                                  if tl else [])


# =========================================================================== network performance
class PerformancePage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Network Performance", "Disponibilidad, latencia, jitter, pérdida y DNS con las medidas "
                         "guardadas, y dónde está el problema: tu red o el proveedor.")
        self.main = main
        self.range = _range_combo(self.refresh)
        self.header.add_action(self.range)
        self.b_probe = self.header.add_action(button(t("Prueba activa ahora"), "primary", self.run_probe))
        self.verdict = Notice("", "info")
        self.lay.addWidget(self.verdict)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.k = {n: StatCard("speed", t(n)) for n in ("Disponibilidad", "Latencia", "Jitter", "Pérdida",
                                                       "Router", "Estabilidad")}
        for i, c in enumerate(self.k.values()):
            grid.addWidget(c, i // 3, i % 3)
        self.lay.addLayout(grid)
        c = Card(t("Latencia en el periodo"))
        self.chart = LineChart("ms")
        c.add(self.chart)
        self.lay.addWidget(c)
        c = Card(t("Incidencias detectadas"), t("Microcortes (1 comprobación sin respuesta), caídas, latencia "
                                                "elevada sostenida, pérdida recurrente y DNS."))
        self.events = _table(["Inicio", "Fin", "Tipo", "Dónde", "Detalle"])
        _stretch(self.events)
        self.events.setMinimumHeight(200)
        c.add(self.events)
        self.lay.addWidget(c)
        c = Card(t("Destinos de la prueba activa"), t("IPs o nombres separados por comas. Por defecto 1.1.1.1."))
        row = QHBoxLayout()
        self.targets = QLineEdit(main.store.get_setting("perf_targets", ", ".join(performance.DEFAULT_TARGETS)))
        row.addWidget(self.targets, 1)
        row.addWidget(button(t("Guardar"), None, self.save_targets))
        c.add(row)
        self.probe_out = label("", "muted", wrap=True, selectable=True)
        c.add(self.probe_out)
        self.lay.addWidget(c)
        self.diag = Card(t("Diagnóstico inteligente"), t("Hechos medidos por un lado; hipótesis (posibles causas) "
                                                         "por otro. Una hipótesis no es una certeza."))
        self.diag_text = QTextBrowser()
        self.diag_text.setMinimumHeight(260)
        self.diag.add(self.diag_text)
        self.lay.addWidget(self.diag)
        self.lay.addStretch()

    def save_targets(self) -> None:
        try:
            tg = performance.parse_targets(self.targets.text())
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        self.main.store.set_setting("perf_targets", ", ".join(tg))
        self.targets.setText(", ".join(tg))

    def run_probe(self) -> None:
        if not self.main.local or self.main.lab_mode:
            QMessageBox.information(self, APP_NAME, t("Haz primero un escaneo de tu red real."))
            return
        try:
            tg = performance.parse_targets(self.targets.text()) or performance.DEFAULT_TARGETS
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        self.b_probe.setEnabled(False)
        self.probe_out.setText(t("Midiendo…"))
        net = _net(self.main)
        run_in_thread(self, performance.probe, self.main.gateway_ip(), list(self.main.dns_servers[:3]), tg,
                      on_done=lambda r: self._probe_done(net, r), on_fail=self._probe_fail)

    def _probe_done(self, net, res) -> None:
        self.b_probe.setEnabled(True)
        AN.Engine(self.main.store, net).record(res.measurements)
        self.probe_out.setText("\n".join(res.lines))
        self.refresh()

    def _probe_fail(self, msg: str) -> None:
        self.b_probe.setEnabled(True)
        self.probe_out.setText(f"{t('Error')}: {msg}")

    def refresh(self) -> None:
        net = _net(self.main)
        if not net:
            return
        hours = self.range.currentData()
        st = self.main.store
        samples = st.latency(net, hours)
        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        rep = performance.analyze(samples, st.metric_rows(net, "dns_ms", since))
        level, text = rep.verdict
        self.verdict.setParent(None)
        self.verdict = Notice(t(text), level)
        self.lay.insertWidget(1, self.verdict)
        lv = (lambda ok: "info" if ok is None else ("ok" if ok else "ojo"))
        a = rep.availability_internet
        self.k["Disponibilidad"].update_card(_fmt(a, "%"), f"{t('red local')} {_fmt(rep.availability_local, '%')}",
                                             lv(None if a is None else a >= 99))
        self.k["Latencia"].update_card(_fmt(rep.latency_avg, "ms"), f"p95 {_fmt(rep.latency_p95, 'ms')}",
                                       lv(None if rep.latency_avg is None else rep.latency_avg < 60))
        self.k["Jitter"].update_card(_fmt(rep.jitter_avg, "ms"), t("variación entre pings"),
                                     lv(None if rep.jitter_avg is None else rep.jitter_avg < 15))
        self.k["Pérdida"].update_card(_fmt(rep.loss_avg, "%"), t("pings perdidos"),
                                      lv(None if rep.loss_avg is None else rep.loss_avg < 1))
        self.k["Router"].update_card(_fmt(rep.router_avg, "ms"), t("latencia al router"),
                                     lv(None if rep.router_avg is None else rep.router_avg < 10))
        self.k["Estabilidad"].update_card(t("sin datos") if rep.stability is None else f"{rep.stability}/100", t("puntuación calculada"),
                                          lv(None if rep.stability is None else rep.stability >= 90))
        self.chart.set_series([
            (t("Internet"), theme.ACCENT, [(datetime.fromisoformat(s.at), s.internet_ms) for s in samples]),
            (t("Router"), theme.WARN, [(datetime.fromisoformat(s.at), s.router_ms) for s in samples]),
        ] if samples else [])
        self.events.setRowCount(len(rep.events))
        for r, e in enumerate(reversed(rep.events)):
            for c, v in enumerate([_when(e.start), _when(e.end) if e.end else t("sigue"),
                                   t(performance.EVENT_LABEL.get(e.kind, e.kind)),
                                   t(performance.SCOPE_LABEL.get(e.scope, e.scope)), e.detail]):
                self.events.setItem(r, c, colored_item(v))
        d = diagnostics.diagnose(rep, self.main.wifi_status, self.main.last_speed,
                                 _float(st.get_setting("contracted_down", "")),
                                 sum(x.online for x in self.main.devices))
        self.diag_text.setHtml(_diag_html(d))


def _float(text):
    try:
        return float(str(text).replace(",", "."))
    except ValueError:
        return None


def _diag_html(d: diagnostics.Diagnosis) -> str:
    from html import escape as e

    facts = "".join(f"<li>{e(f.text)} <span style='color:#888'>({e(f.source)})</span></li>" for f in d.facts) or \
        f"<li>{e(t('Sin medidas todavía.'))}</li>"
    hyps = "".join(
        f"<li><b>{e(h.title)}</b> — {e(t('confianza'))} {int(h.confidence * 100)} %<br>"
        f"{e(t('Lo apoya'))}: {e('; '.join(h.evidence))}<br>"
        + (f"{e(t('En contra'))}: {e('; '.join(h.against))}<br>" if h.against else "")
        + f"<i>{e(t('Cómo comprobarlo'))}: {e(h.how_to_check)}</i></li>" for h in d.hypotheses) or \
        f"<li>{e(t('Ninguna: las medidas no apuntan a un problema.'))}</li>"
    bn = (f"<p><b>{e(t('Cuello de botella probable (Bottleneck Finder)'))}:</b> "
          f"{e(t(diagnostics.SEGMENT_LABEL[d.bottleneck]))} — {e(d.bottleneck_reason)}</p>") if d.bottleneck else ""
    return (f"<p>{e(d.summary)}</p>{bn}<h3>{e(t('Hechos (medidos)'))}</h3><ul>{facts}</ul>"
            f"<h3>{e(t('Hipótesis (posibles causas)'))}</h3><ul>{hyps}</ul>")


# =========================================================================== device intelligence
class DeviceIntelPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Device Intelligence", "Actividad de cada aparato según los escaneos: horario habitual, "
                         "tiempo conectado (estimado) y sistema operativo solo cuando hay pruebas.")
        self.main = main
        self.range = QComboBox()
        for text, days in (("7 días", 7), ("14 días", 14), ("30 días", 30)):
            self.range.addItem(t(text), days)
        self.range.currentIndexChanged.connect(lambda _i: self.refresh())
        self.header.add_action(self.range)
        self.lay.addWidget(Notice(t("El tiempo conectado es una estimación: entre dos escaneos no se sabe qué pasó. "
                                    "No hay datos de qué aplicaciones usa cada aparato ni de qué páginas visita, y "
                                    "WifiQuién no lo intenta averiguar."), "info"))
        self.table = _table(["Aparato", "Sistema (estimado)", "Presencia", "Tiempo conectado", "Sesiones",
                             "Confianza", "Horario habitual"])
        _stretch(self.table)
        self.table.setMinimumHeight(320)
        self.table.cellClicked.connect(self._show)
        self.lay.addWidget(self.table)
        self.detail = QTextBrowser()
        self.detail.setMinimumHeight(220)
        self.lay.addWidget(self.detail)
        self._rows = []

    def refresh(self) -> None:
        net = _net(self.main)
        if not net:
            return
        tl = device_intel.scan_timeline(self.main.store, net, self.range.currentData())
        devs = self.main.store.devices(net)
        rows = []
        for d in devs:
            p = device_intel.profile(d.key, tl, d)
            if p.scans_seen:
                rows.append((d, p))
        rows.sort(key=lambda x: -x[1].connected_minutes)
        self._rows = rows
        self.table.setRowCount(len(rows))
        for r, (d, p) in enumerate(rows):
            os_txt = p.os.name if p.os.name == "Desconocido" else f"{p.os.name} ({int(p.os.confidence * 100)} %)"
            vals = [d.display_name, t(os_txt), f"{p.presence_pct} %", device_intel.connected_text(p.connected_minutes),
                    str(len(p.sessions)), t(d.trust or ("conocido" if d.known else "sin reconocer")),
                    ", ".join(f"{h}h" for h in p.usual_hours[:6]) or "—"]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, colored_item(v))
        if not rows:
            self.detail.setPlainText(t("Aún no hay escaneos en este periodo."))

    def _show(self, row: int, _col: int) -> None:
        if not 0 <= row < len(self._rows):
            return
        from html import escape as e

        d, p = self._rows[row]
        ev = "".join(f"<li>{e(x)}</li>" for x in p.os.evidence)
        sess = "".join(f"<li>{_when(s.start)} → {_when(s.end)} ({int(max(s.minutes, 1))} min)</li>"
                       for s in p.sessions[-8:])
        self.detail.setHtml(
            f"<h3>{e(d.display_name)}</h3><p>{e(t(p.pattern_text))}</p>"
            f"<p><b>{e(t('Sistema operativo estimado'))}:</b> {e(t(p.os.name))}"
            f" — {e(t('confianza'))} {int(p.os.confidence * 100)} %</p><ul>{ev}</ul>"
            f"<p><b>{e(t('Visto en'))}</b> {p.scans_seen} {e(t('de'))} {p.scans_total} {e(t('escaneos'))}. "
            f"{e(t('Primera vez en el periodo'))}: {_when(p.first_seen)} · {e(t('última'))}: {_when(p.last_seen)}</p>"
            f"<p><b>{e(t('Últimas sesiones (estimadas)'))}</b></p><ul>{sess}</ul>")


# =========================================================================== anomaly detection
class AnomalyPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Anomaly Detection", "Lo que se sale de lo habitual en tu red. Una anomalía no es un ataque: "
                         "cada una trae la evidencia, la confianza y varias explicaciones posibles.")
        self.main = main
        self.only_open = QCheckBox(t("Solo sin revisar"))
        self.only_open.toggled.connect(lambda _x: self.refresh())
        self.header.add_action(self.only_open)
        self.header.add_action(button(t("Marcar como revisada"), None, self.review))
        self.table = _table(["Fecha", "Qué", "Confianza", "Puntuación", "Estado"])
        _stretch(self.table)
        self.table.setMinimumHeight(260)
        self.table.cellClicked.connect(self._show)
        self.lay.addWidget(self.table)
        self.detail = QTextBrowser()
        self.detail.setMinimumHeight(240)
        self.lay.addWidget(self.detail)
        self.lay.addWidget(label(t("Se necesitan al menos 30 medidas de referencia antes de comparar. Con poco "
                                   "historial no se marca nada."), "muted", wrap=True))
        self._rows = []

    def refresh(self) -> None:
        net = _net(self.main)
        if not net:
            return
        self._rows = self.main.store.anomalies(net, days=90, only_open=self.only_open.isChecked())
        self.table.setRowCount(len(self._rows))
        for r, a in enumerate(self._rows):
            vals = [_when(a["at"]), a["title"], f"{int(a['confidence'] * 100)} %", str(a["score"]),
                    t("revisada") if a["reviewed"] else t("sin revisar")]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, colored_item(v, None if a["reviewed"] else "ojo" if c == 4 else None))
        if not self._rows:
            self.detail.setPlainText(t("No hay anomalías en este periodo."))

    def _show(self, row: int, _col: int) -> None:
        if not 0 <= row < len(self._rows):
            return
        from html import escape as e

        a = self._rows[row]
        ev = json.loads(a["evidence"] or "{}")
        ex = json.loads(a["explanations"] or "[]")
        evh = "".join(f"<tr><td>{e(k.replace('_', ' '))}</td><td><b>{e(str(v))}</b></td></tr>" for k, v in ev.items())
        exh = "".join(f"<li>{e(x)}</li>" for x in ex)
        self.detail.setHtml(f"<h3>{e(a['title'])}</h3><p>{e(a['reason'] or '')}</p>"
                            f"<p><b>{e(t('Evidencia'))}</b></p><table cellpadding='3'>{evh}</table>"
                            f"<p><b>{e(t('Confianza'))}:</b> {int(a['confidence'] * 100)} %</p>"
                            f"<p><b>{e(t('Posibles explicaciones'))}</b></p><ul>{exh}</ul>"
                            f"<p><b>{e(t('Recomendación'))}:</b> {e(a['advice'] or '')}</p>")

    def review(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            self.main.store.review_anomaly(self._rows[row]["id"])
            self.refresh()


# =========================================================================== informes
class ReportsPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Network Reports", "Informes diarios, semanales, mensuales o de un periodo, en PDF, HTML y "
                         "CSV. Solo con los datos guardados en este equipo.")
        self.main = main
        c = Card(t("Generar un informe"))
        form = QFormLayout()
        self.period = QComboBox()
        for k in ("diario", "semanal", "mensual", "personalizado"):
            self.period.addItem(t(netreport.PERIOD_LABEL[k]), k)
        self.period.currentIndexChanged.connect(self._period_changed)
        form.addRow(t("Periodo"), self.period)
        self.d_from = QDateEdit(QDate.currentDate().addDays(-7))
        self.d_to = QDateEdit(QDate.currentDate())
        for w in (self.d_from, self.d_to):
            w.setCalendarPopup(True)
            w.setEnabled(False)
        form.addRow(t("Desde"), self.d_from)
        form.addRow(t("Hasta"), self.d_to)
        c.add(form)
        row = QHBoxLayout()
        row.addWidget(button(t("Guardar PDF"), "primary", lambda: self.save("pdf")))
        row.addWidget(button(t("Guardar HTML"), None, lambda: self.save("html")))
        row.addWidget(button(t("Guardar CSV"), None, lambda: self.save("csv")))
        row.addStretch()
        c.add(row)
        self.lay.addWidget(c)
        c = Card(t("Informes programados"), t("Se generan solos al abrir WifiQuién (y cada hora mientras está abierto) "
                                               "cuando toca. Se guardan en la carpeta de informes."))
        self.auto = {}
        for k in ("diario", "semanal", "mensual"):
            cb = QCheckBox(t(netreport.PERIOD_LABEL[k]))
            cb.setChecked(k in main.store.get_setting("auto_reports", "").split(","))
            cb.toggled.connect(self._save_auto)
            self.auto[k] = cb
            c.add(cb)
        row = QHBoxLayout()
        row.addWidget(button(t("Abrir carpeta de informes"), None, self.open_folder))
        row.addStretch()
        c.add(row)
        self.lay.addWidget(c)
        self.table = _table(["Generado", "Periodo", "Desde", "Hasta", "Archivo"])
        _stretch(self.table)
        self.table.setMinimumHeight(200)
        self.lay.addWidget(self.table)
        self.lay.addStretch()

    def _period_changed(self) -> None:
        custom = self.period.currentData() == "personalizado"
        self.d_from.setEnabled(custom)
        self.d_to.setEnabled(custom)

    def _save_auto(self) -> None:
        self.main.store.set_setting("auto_reports", ",".join(k for k, cb in self.auto.items() if cb.isChecked()))

    def open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(netreport.reports_dir())))

    def save(self, fmt: str) -> None:
        net = _net(self.main)
        if not net:
            return
        period = self.period.currentData()
        try:
            if period == "personalizado":
                since = datetime.combine(self.d_from.date().toPython(), datetime.min.time())
                until = datetime.combine(self.d_to.date().toPython(), datetime.max.time().replace(microsecond=0))
                s, u = netreport.period_range(period, since=since, until=until)
            else:
                s, u = netreport.period_range(period)
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        ext = {"pdf": "PDF (*.pdf)", "html": "HTML (*.html)", "csv": "CSV (*.csv)"}[fmt]
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar informe"),
                                              str(netreport.reports_dir() / f"{period}_{u[:10]}.{fmt}"), ext)
        if not path:
            return
        rd = netreport.collect(self.main.store, self.main.alerts, net, s, u, period)
        try:
            if fmt == "csv":
                with open(path, "w", encoding="utf-8-sig", newline="") as f:
                    f.write(netreport.to_csv(rd))
            elif fmt == "html":
                with open(path, "w", encoding="utf-8") as f:
                    f.write(netreport.to_html(rd))
            else:
                from wifiquien.report import save_pdf

                save_pdf(netreport.to_html(rd), path)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        self.main.store.record_report(net, period, s, u, path)
        self.refresh()
        QMessageBox.information(self, APP_NAME, f"{t('Informe guardado en')} {path}")

    def refresh(self) -> None:
        net = _net(self.main)
        if not net:
            return
        rows = self.main.store.reports(net)
        self.table.setRowCount(len(rows))
        for r, x in enumerate(rows):
            for c, v in enumerate([_when(x["at"]), t(netreport.PERIOD_LABEL.get(x["period"], x["period"])),
                                   _when(x["since"]), _when(x["until"]), x["path"] or "—"]):
                self.table.setItem(r, c, colored_item(v))


# =========================================================================== gateway y control
class GatewayPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Gateway y control", "Cómo controla WifiQuién los aparatos de esta red: router guiado, "
                         "OpenWrt o WifiQuién Gateway.")
        self.main = main
        self.lay.addWidget(Notice(t(
            "Un programa en un PC normal NO puede bloquear a los demás aparatos de la red: su tráfico no pasa por "
            "él. Para un control real hace falta que el router lo permita (OpenWrt) o un equipo Linux que haga de "
            "router (WifiQuién Gateway). WifiQuién nunca usa desautenticación wifi, ARP spoofing ni técnicas de "
            "interferencia."), "ojo", "⚠️"))
        c = Card(t("Método de control de esta red"))
        self.backend = QComboBox()
        for k, text in (("router", "Router (guiado: lo aplicas tú en su panel)"),
                        ("openwrt", "OpenWrt por ubus (experimental, sin probar en un router real)"),
                        ("fritzbox", "Fritz!Box por TR-064 (experimental, sin probar en un router real)"),
                        ("mikrotik", "MikroTik por API REST (experimental, sin probar en un router real)"),
                        ("unifi", "UniFi Network (experimental, sin probar en un aparato real)"),
                        ("gateway", "WifiQuién Gateway")):
            self.backend.addItem(t(text), k)
        self.backend.currentIndexChanged.connect(self._backend_changed)
        c.add(self.backend)
        self.lay.addWidget(c)
        self.c_gw = Card(t("WifiQuién Gateway"), t("Dirección y token del gateway (en el gateway: "
                                                   "«python -m wifiquien_gateway token»)."))
        form = QFormLayout()
        self.gw_url = QLineEdit()
        self.gw_url.setPlaceholderText("http://192.168.1.2:8787")
        self.gw_token = QLineEdit()
        self.gw_token.setEchoMode(QLineEdit.Password)
        form.addRow(t("Dirección"), self.gw_url)
        form.addRow(t("Token"), self.gw_token)
        self.c_gw.add(form)
        row = QHBoxLayout()
        row.addWidget(button(t("Guardar y probar"), "primary", self.save_gateway))
        row.addStretch()
        self.c_gw.add(row)
        self.gw_status = label("", "muted", wrap=True, selectable=True)
        self.c_gw.add(self.gw_status)
        self.lay.addWidget(self.c_gw)
        self.c_ow = Card(t("Router con API"), t("Usuario del router para WifiQuién. La contraseña se guarda cifrada "
                                                "(DPAPI) y nunca en texto plano."))
        form = QFormLayout()
        self.ow_user = QLineEdit()
        self.ow_pass = QLineEdit()
        self.ow_pass.setEchoMode(QLineEdit.Password)
        self.ow_pass.setPlaceholderText(t("(sin cambios)"))
        self.api_url = QLineEdit()
        self.api_url.setPlaceholderText("https://192.168.1.1")
        self.api_site = QLineEdit("default")
        self.api_https = QCheckBox(t("Usar HTTPS"))
        self.api_https.setChecked(True)
        self.api_insecure = QCheckBox(t("Certificado propio (no verificar su identidad; solo en tu red local)"))
        self.api_unifi_os = QCheckBox(t("Consola UniFi OS (UDM, Cloud Key Gen2…)"))
        self.api_unifi_os.setChecked(True)
        form.addRow(t("Usuario"), self.ow_user)
        form.addRow(t("Contraseña"), self.ow_pass)
        self.r_url = (t("Dirección de la controladora"), self.api_url)
        self.r_site = (t("Sitio"), self.api_site)
        form.addRow(*self.r_url)
        form.addRow(*self.r_site)
        form.addRow(self.api_https)
        form.addRow(self.api_insecure)
        form.addRow(self.api_unifi_os)
        self.api_form = form
        self.api_help = label("", "muted", wrap=True)
        self.c_ow.add(form)
        self.c_ow.add(self.api_help)
        row = QHBoxLayout()
        row.addWidget(button(t("Guardar y probar"), "primary", self.save_openwrt))
        row.addStretch()
        self.c_ow.add(row)
        self.ow_status = label("", "muted", wrap=True)
        self.c_ow.add(self.ow_status)
        self.lay.addWidget(self.c_ow)
        self.c_dns = Card(t("Filtro DNS del gateway"), t("Un dominio por línea. Solo afecta a los aparatos que usan "
                                                         "el gateway como DNS; quien use otro DNS o DNS cifrado no "
                                                         "queda filtrado."))
        self.dns_list = QPlainTextEdit()
        self.dns_list.setMinimumHeight(120)
        self.c_dns.add(self.dns_list)
        row = QHBoxLayout()
        row.addWidget(button(t("Enviar al gateway"), None, self.send_dns))
        row.addStretch()
        self.c_dns.add(row)
        self.lay.addWidget(self.c_dns)
        self.caps = label("", wrap=True)
        c = Card(t("Lo que se puede hacer ahora con esta red"))
        c.add(self.caps)
        self.lay.addWidget(c)
        self.lay.addStretch()
        self._loading = False

    def _profile(self):
        net = _net(self.main)
        return self.main.store.network_profile(net) if net else None

    def _backend_changed(self) -> None:
        if self._loading or not self.main.local:
            return
        self.main.store.set_network_profile(_net(self.main), control_backend=self.backend.currentData())
        self.main.gateway_status = None
        self.refresh()
        if self.backend.currentData() == "gateway":
            self.main.refresh_gateway_status()

    def save_gateway(self) -> None:
        if not self.main.local:
            return
        from wifiquien import gateway_client

        try:
            url = gateway_client.validate_url(self.gw_url.text())
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        net = _net(self.main)
        token = None
        if self.gw_token.text().strip():
            token = _protect_or_warn(self, self.gw_token.text().strip())
            if token is None:                 # sin cifrado no se guarda nada (y no se cambia el perfil a medias)
                return
        self.main.store.set_network_profile(net, gateway_url=url, control_backend="gateway")
        if token:
            self.main.store.set_setting(f"gateway_token:{net}", token)
            self.gw_token.clear()
        self.gw_status.setText(t("Probando…"))
        self.main.refresh_gateway_status(lambda: self.refresh())

    def save_openwrt(self) -> None:
        if not self.main.local:
            return
        net = _net(self.main)
        backend = self.backend.currentData()
        if backend not in ("openwrt", "fritzbox", "mikrotik", "unifi"):
            return
        if backend == "unifi" and self.api_url.text().strip():
            from wifiquien import gateway_client

            try:
                gateway_client.validate_url(self.api_url.text())
            except ValueError as exc:
                QMessageBox.warning(self, APP_NAME, str(exc))
                return
        password = None
        if self.ow_pass.text():
            password = _protect_or_warn(self, self.ow_pass.text())
            if password is None:
                return
        self.main.store.set_network_profile(net, control_backend=backend)
        self.main.store.set_setting(f"{backend}_user:{net}", self.ow_user.text().strip())
        if password:
            self.main.store.set_setting(f"{backend}_pass:{net}", password)
            self.ow_pass.clear()
        self.main.store.set_setting(f"{backend}_opts:{net}", json.dumps({
            "url": self.api_url.text().strip(), "site": self.api_site.text().strip() or "default",
            "https": self.api_https.isChecked(), "insecure_tls": self.api_insecure.isChecked(),
            "unifi_os": self.api_unifi_os.isChecked()}))
        adapter = self.main.router_adapter()
        self.ow_status.setText(t("Probando…"))

        def job():
            if hasattr(adapter, "login"):
                adapter.login()
            return len(adapter.blocked())

        run_in_thread(self, job, on_done=lambda n: self.ow_status.setText(
            f"{t('Conectado. Reglas de WifiQuién en el router')}: {n}"),
            on_fail=lambda m: self.ow_status.setText(f"{t('No se pudo conectar')}: {m}"))
        self.refresh()

    def send_dns(self) -> None:
        adapter = self.main.router_adapter()
        if not isinstance(adapter, routers.GatewayAdapter) or not adapter.supports(routers.DNS_FILTER):
            QMessageBox.information(self, APP_NAME, t("El gateway no está conectado o no tiene el filtro DNS "
                                                      "configurado (--dnsmasq-file)."))
            return
        domains = [x.strip() for x in self.dns_list.toPlainText().splitlines() if x.strip()]
        run_in_thread(self, adapter.client.set_dns, domains,
                      on_done=lambda r: QMessageBox.information(self, APP_NAME,
                                                                f"{t('Dominios filtrados')}: {r.get('domains')}"),
                      on_fail=lambda m: QMessageBox.warning(self, APP_NAME, m))

    def refresh(self) -> None:
        prof = self._profile()
        backend = (prof["control_backend"] if prof else None) or "router"
        self._loading = True
        self.backend.setCurrentIndex(max(0, self.backend.findData(backend)))
        self._loading = False
        self.c_gw.setVisible(backend == "gateway")
        api = backend in ("openwrt", "fritzbox", "mikrotik", "unifi")
        self.c_ow.setVisible(api)
        if api:
            self.c_ow.title_label.setText(self.backend.currentText().split(" (")[0])
            for (lbl, w), on in ((self.r_url, backend == "unifi"), (self.r_site, backend == "unifi")):
                self.api_form.setRowVisible(w, on)
            self.api_form.setRowVisible(self.api_https, backend == "mikrotik")
            self.api_form.setRowVisible(self.api_insecure, backend in ("mikrotik", "unifi"))
            self.api_form.setRowVisible(self.api_unifi_os, backend == "unifi")
            self.api_help.setText("\n".join(t(n) for n in self.main.router_adapter().guide().notes))
        self.c_dns.setVisible(backend == "gateway")
        if prof and prof["gateway_url"]:
            self.gw_url.setText(prof["gateway_url"])
        net = _net(self.main)
        if net and api:
            user, _pwd, opts = self.main.router_credentials(backend)
            self.ow_user.setText(user)
            self.api_url.setText(opts.get("url", ""))
            self.api_site.setText(opts.get("site", "default"))
            self.api_https.setChecked(opts.get("https", True))
            self.api_insecure.setChecked(opts.get("insecure_tls", False))
            self.api_unifi_os.setChecked(opts.get("unifi_os", True))
        st = self.main.gateway_status
        if backend == "gateway":
            if st is None:
                self.gw_status.setText(self.main.gateway_error or t("Sin comprobar todavía."))
            else:
                probs = st.get("problems") or []
                self.gw_status.setText(
                    f"{t('Conectado')} · v{st.get('version')} · backend {st.get('backend')} · "
                    f"{st.get('rules')} {t('reglas')}, {st.get('schedules')} {t('horarios')}"
                    + (f"\n{t('Problemas del gateway')}: " + "; ".join(probs) if probs else ""))
        adapter = self.main.router_adapter()
        caps = adapter.capabilities()
        lines = [("✓ " if c in caps else "✗ ") + t(routers.CAPABILITY_LABEL[c]) for c in routers.ALL_CAPABILITIES]
        scopes = adapter.scopes() or adapter.guided_scopes()
        lines.append("")
        lines.append(t("Ámbitos de bloqueo disponibles") + ": " +
                     (", ".join(t(routers.SCOPE_LABEL[s]) for s in sorted(scopes)) or t("ninguno")))
        if not getattr(adapter, "tested", True):
            lines.append(t("Atención: este adaptador está hecho según la documentación oficial pero no se ha "
                           "probado en un aparato real."))
        self.caps.setText("\n".join(lines))


# =========================================================================== reglas (bloqueos, pausas, límites)
class RulesPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Reglas", "Bloqueos, pausas y límites de cada aparato, con su ámbito real y su estado "
                         "verificado. Pulsar un botón no significa que esté bloqueado: mira la columna Estado.")
        self.main = main
        self.header.add_action(button(t("Pausar Internet de un aparato"), "primary", self.pause))
        self.header.add_action(button(t("Limitar velocidad"), None, self.limit))
        self.header.add_action(button(t("Comprobar ahora"), None, self.check))
        self.table = _table(["Aparato", "MAC", "Ámbito", "Método", "Estado", "Caduca", "Actualizado"])
        _stretch(self.table)
        self.table.setMinimumHeight(300)
        self.lay.addWidget(self.table)
        self.lay.addWidget(Notice(t("Estados: «Pendiente» (registrado, falta aplicarlo), «Aplicado» (el router o "
                                    "gateway lo aceptó), «Verificado» (comprobado: la regla está cargada o el aparato "
                                    "dejó de aparecer), «Fallido» (no se aplicó), «Sigue conectándose»."), "info"))
        self.lay.addWidget(label(t("Para quitar un bloqueo usa Seguridad → Control de acceso."), "muted"))
        self.lay.addStretch()

    def _pick(self, title: str, with_minutes: bool, with_kbit: bool = False):
        devs = [d for d in self.main.devices if not d.is_self and not d.is_gateway and d.mac]
        if not devs:
            QMessageBox.information(self, APP_NAME, t("Haz un escaneo primero."))
            return None
        dlg = QDialog(self)
        dlg.setWindowTitle(t(title))
        form = QFormLayout(dlg)
        cb = QComboBox()
        for d in devs:
            cb.addItem(f"{d.display_name} · {d.ip or ''} · {d.mac}", d.key)
        form.addRow(t("Aparato"), cb)
        sp = QSpinBox()
        if with_minutes:
            sp.setRange(5, 24 * 60)
            sp.setValue(60)
            sp.setSuffix(" min")
            form.addRow(t("Duración"), sp)
        if with_kbit:
            sp.setRange(64, 1_000_000)
            sp.setValue(2000)
            sp.setSuffix(" kbit/s")
            form.addRow(t("Límite"), sp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        form.addRow(bb)
        if not dlg.exec():
            return None
        return cb.currentData(), sp.value()

    def pause(self) -> None:
        m = self.main
        adapter = m.router_adapter()
        if routers.SCOPE_PAUSE not in adapter.scopes():
            QMessageBox.information(self, APP_NAME, t(
                "Tu método de control actual no puede pausar Internet de un aparato concreto. Hace falta OpenWrt o "
                "WifiQuién Gateway (ver Administración → Gateway). Con el router guiado solo se puede bloquear el "
                "wifi desde su panel."))
            return
        got = self._pick("Pausar Internet", True)
        if not got:
            return
        key, minutes = got
        pc = access.precheck(m.store, _net(m), key, adapter, m.own_macs())
        if not pc.ok:
            QMessageBox.warning(self, APP_NAME, t(pc.problems[0]))
            return
        try:
            status = access.request_block(m.store, _net(m), pc, adapter, t("Pausa temporal"),
                                          scope=routers.SCOPE_PAUSE, minutes=minutes)
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        QMessageBox.information(self, APP_NAME, f"{t('Estado')}: {t(access.STATUS_LABEL[status])}")
        m.refresh_all()

    def limit(self) -> None:
        adapter = self.main.router_adapter()
        if not adapter.supports(routers.RATE_LIMIT):
            QMessageBox.information(self, APP_NAME, t("Limitar la velocidad solo es posible con WifiQuién Gateway."))
            return
        got = self._pick("Limitar velocidad", False, True)
        if not got:
            return
        key, kbit = got
        dev = self.main.store.device(_net(self.main), key)
        run_in_thread(self, adapter.client.limit, dev.mac, kbit, dev.display_name,
                      on_done=lambda r: QMessageBox.information(self, APP_NAME, r.get("detail") or "OK"),
                      on_fail=lambda msg: QMessageBox.warning(self, APP_NAME, msg))

    def check(self) -> None:
        if self.main.local:
            self.main.verify_access()
            self.refresh()

    def refresh(self) -> None:
        net = _net(self.main)
        if not net:
            return
        rows = self.main.store.access_rules(net)
        self.table.setRowCount(len(rows))
        lvl = {access.VERIFIED: "ok", access.FAILED: "riesgo", access.STILL_SEEN: "riesgo", access.PENDING: "ojo"}
        for r, x in enumerate(rows):
            scope = x["scope"] or routers.SCOPE_WIFI
            vals = [x["name"] or "", x["mac"], t(routers.SCOPE_LABEL.get(scope, scope)), x["backend"] or t("guiado"),
                    t(access.STATUS_LABEL.get(x["status"], x["status"])), _when(x["expires_at"]), _when(x["updated_at"])]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, colored_item(v, lvl.get(x["status"]) if c == 4 else None))


# =========================================================================== bloqueos programados
class SchedulesPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Bloqueos programados", "Franjas horarias por aparato (por ejemplo, sin Internet de 22:00 a "
                         "07:00). Se guardan y siguen ahí al cerrar la aplicación.")
        self.main = main
        self.header.add_action(button(t("Nuevo horario"), "primary", self.add))
        self.header.add_action(button(t("Activar / desactivar"), None, self.toggle))
        self.header.add_action(button(t("Borrar"), None, self.delete))
        self.where = Notice("", "info")
        self.lay.addWidget(self.where)
        self.table = _table(["Nombre", "MAC", "Ámbito", "Franja", "Activo", "Última acción"])
        _stretch(self.table)
        self.table.setMinimumHeight(300)
        self.lay.addWidget(self.table)
        self.lay.addStretch()
        self._rows = []

    def add(self) -> None:
        m = self.main
        if not m.local:
            return
        adapter = m.router_adapter()
        scopes = sorted(adapter.scopes() | adapter.guided_scopes())
        devs = [d for d in m.devices if not d.is_self and not d.is_gateway and d.mac]
        if not devs:
            QMessageBox.information(self, APP_NAME, t("Haz un escaneo primero."))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(t("Nuevo horario"))
        form = QFormLayout(dlg)
        cb = QComboBox()
        for d in devs:
            cb.addItem(f"{d.display_name} · {d.mac}", d)
        sc = QComboBox()
        for s in scopes:
            sc.addItem(t(routers.SCOPE_LABEL[s]), s)
        name = QLineEdit()
        start, end = QLineEdit("22:00"), QLineEdit("07:00")
        days = QLineEdit("")
        days.setPlaceholderText(t("L,M,X,J,V (vacío = todos)"))
        d_from, d_to = QLineEdit(""), QLineEdit("")
        d_from.setPlaceholderText("AAAA-MM-DD")
        d_to.setPlaceholderText("AAAA-MM-DD")
        for lbl, w in (("Aparato", cb), ("Ámbito", sc), ("Nombre", name), ("Desde (hora)", start),
                       ("Hasta (hora)", end), ("Días", days), ("Fecha inicio (opcional)", d_from),
                       ("Fecha fin (opcional)", d_to)):
            form.addRow(t(lbl), w)
        form.addRow(label(t(schedules.where_enforced(adapter)), "muted", wrap=True))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        form.addRow(bb)
        if not dlg.exec():
            return
        dev = cb.currentData()
        try:
            schedules.create(m.store, _net(m), adapter, dev.mac, name.text().strip() or dev.display_name,
                             sc.currentData(), start.text().strip(), end.text().strip(), days.text().strip(),
                             d_from.text().strip() or None, d_to.text().strip() or None)
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
        m.run_admin_tick()
        self.refresh()

    def _current(self):
        row = self.table.currentRow()
        return self._rows[row] if 0 <= row < len(self._rows) else None

    def toggle(self) -> None:
        s = self._current()
        if s:
            self.main.store.set_schedule_enabled(s["id"], not s["enabled"])
            self.refresh()

    def delete(self) -> None:
        s = self._current()
        if not s or QMessageBox.question(self, APP_NAME, t("¿Borrar este horario?")) != QMessageBox.Yes:
            return
        adapter = self.main.router_adapter()
        if s["last_action"] == schedules.APPLIED and adapter.supports(routers.ACCESS):
            try:
                adapter.unblock(s["mac"])
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, f"{t('No se pudo quitar el bloqueo en el router')}: {exc}")
        if s["last_action"] == schedules.ON_GATEWAY:
            QMessageBox.information(self, APP_NAME, t("Este horario también está guardado en el gateway: bórralo "
                                                      "allí si ya no lo quieres (se borra solo aquí)."))
        self.main.store.delete_schedule(s["id"])
        self.refresh()

    def refresh(self) -> None:
        net = _net(self.main)
        if not net:
            return
        adapter = self.main.router_adapter()
        self.where.setParent(None)
        self.where = Notice(t(schedules.where_enforced(adapter)), "info")
        self.lay.insertWidget(1, self.where)
        self._rows = self.main.store.schedules(net)
        self.table.setRowCount(len(self._rows))
        for r, s in enumerate(self._rows):
            vals = [s["name"], s["mac"], t(routers.SCOPE_LABEL.get(s["kind"], s["kind"])), schedules.describe(s),
                    t("sí") if s["enabled"] else t("no"), s["last_action"] or "—"]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, colored_item(v))


# =========================================================================== multi-red
class NetworksPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Multi-red", "Todas las redes que WifiQuién ha visto desde este equipo (casa, trabajo, "
                         "segunda residencia…). Los datos de cada una se guardan por separado.")
        self.main = main
        self.header.add_action(button(t("Renombrar"), None, self.rename))
        self.header.add_action(button(t("Borrar datos de la red"), "danger", self.delete))
        self.table = _table(["Red", "Nombre", "Aparatos", "Último escaneo", "Escaneos", "Alertas abiertas", "Control"])
        _stretch(self.table)
        self.table.setMinimumHeight(260)
        self.lay.addWidget(self.table)
        self.lay.addWidget(label(t("Para ver otra red, conéctate a ella y escanea. Gestionar varias ubicaciones a la "
                                   "vez (multi-sitio) está preparado en la base de datos pero no disponible aún."),
                                 "muted", wrap=True))
        self.lay.addStretch()
        self._rows = []

    def _current(self):
        row = self.table.currentRow()
        return self._rows[row] if 0 <= row < len(self._rows) else None

    def rename(self) -> None:
        n = self._current()
        if not n:
            return
        from PySide6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getText(self, APP_NAME, t("Nombre de la red"), text=n["name"] or "")
        if ok:
            self.main.store.set_network_profile(n["network"], name=text)
            self.refresh()

    def delete(self) -> None:
        n = self._current()
        if not n:
            return
        if QMessageBox.question(self, APP_NAME, f"{t('Se borrará TODO lo guardado de la red')} {n['network']} "
                                f"({t('aparatos, historial, alertas, métricas, reglas')}). "
                                f"{t('No se puede deshacer. ¿Seguir?')}") != QMessageBox.Yes:
            return
        self.main.store.delete_network_data(n["network"])
        if self.main.local and str(self.main.local.network) == n["network"]:
            self.main.devices = []
        self.main.refresh_all()

    def refresh(self) -> None:
        self._rows = self.main.store.known_networks()
        self.table.setRowCount(len(self._rows))
        cur = _net(self.main)
        for r, n in enumerate(self._rows):
            vals = [n["network"] + ("  ●" if n["network"] == cur else ""), n["name"] or "—", str(n["devices"]),
                    _when(n["last_scan"]), str(n["scans"]), str(n["open_alerts"]), n["backend"] or t("router")]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, colored_item(v))


# =========================================================================== privacidad
class PrivacyPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Privacidad", "Qué se guarda, cuánto tiempo y a quién se contacta. Todo se queda en este "
                         "equipo salvo lo que actives tú.")
        self.main = main
        c = Card(t("Contactos externos"), t("WifiQuién no envía datos de tu red a ningún servidor sin que lo "
                                            "actives. Estas funciones contactan con Internet solo cuando las usas:"))
        c.add(label("\n".join([
            "• " + t("Test de velocidad: servidores de prueba de velocidad (solo descarga/subida de datos de prueba)."),
            "• " + t("Comprobar IP pública (opcional): 1.1.1.1/cdn-cgi/trace."),
            "• " + t("Actualizar la base de fabricantes: descarga la lista pública del IEEE."),
            "• " + t("Prueba activa / DNS: pings y consultas DNS a los destinos que elijas."),
            "• " + t("MQTT / Home Assistant: solo al servidor que configures tú."),
            "• " + t("Gateway / router con API (OpenWrt, Fritz!Box, MikroTik, UniFi): solo a la dirección de tu "
                     "red local que configures."),
            "• " + t("Asistente IA (opcional, desactivado): el resumen anónimo que tú revisas, a api.anthropic.com, "
                     "solo al pulsar «Enviar»."),
            "• " + t("Aviso de nuevas versiones (opcional, desactivado): api.github.com, como mucho una vez al día."),
        ]), wrap=True))
        self.lay.addWidget(c)
        c = Card(t("Retención de datos"), t("Pasado el detalle, las métricas se resumen por horas; pasado el "
                                            "historial, se borran. Se aplica cada día."))
        form = QFormLayout()
        self.raw = QSpinBox()
        self.raw.setRange(1, 90)
        self.raw.setValue(int(main.store.get_setting("retention_raw_days", "14")))
        self.raw.setSuffix(t(" días"))
        self.hist = QSpinBox()
        self.hist.setRange(30, 3650)
        self.hist.setValue(int(main.store.get_setting("retention_days", "400")))
        self.hist.setSuffix(t(" días"))
        form.addRow(t("Detalle minuto a minuto"), self.raw)
        form.addRow(t("Historial completo"), self.hist)
        c.add(form)
        row = QHBoxLayout()
        row.addWidget(button(t("Guardar y aplicar ahora"), "primary", self.apply))
        row.addWidget(button(t("Exportar todos mis datos (JSON)"), None, self.export))
        row.addStretch()
        c.add(row)
        self.lay.addWidget(c)
        c = Card(t("Lo que hay guardado"))
        self.counts = _table(["Tabla", "Filas"])
        _stretch(self.counts)
        self.counts.setMinimumHeight(260)
        c.add(self.counts)
        self.lay.addWidget(c)
        self.lay.addStretch()

    def apply(self) -> None:
        st = self.main.store
        st.set_setting("retention_raw_days", str(self.raw.value()))
        st.set_setting("retention_days", str(self.hist.value()))
        out = st.apply_retention(self.raw.value(), self.hist.value())
        QMessageBox.information(self, APP_NAME, t("Limpieza hecha") + ": " +
                                ", ".join(f"{k} {v}" for k, v in out.items() if v))
        self.refresh()

    def export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, t("Exportar datos"), "wifiquien_datos.json", "JSON (*.json)")
        if not path:
            return
        st = self.main.store
        data = {"app": APP_NAME, "version": __version__, "exported": datetime.now().isoformat(timespec="seconds"),
                "tables": {}}
        for table in st.table_counts():
            if table == "settings":
                rows = [dict(r) for r in st.conn.execute("SELECT * FROM settings")
                        if not _is_secret_key(str(r["key"]))]
            else:
                rows = [dict(r) for r in st.conn.execute(f"SELECT * FROM {table}")]
            data["tables"][table] = rows
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, default=str)
        QMessageBox.information(self, APP_NAME, t("Exportado (sin contraseñas ni tokens)."))

    def refresh(self) -> None:
        counts = self.main.store.table_counts()
        self.counts.setRowCount(len(counts))
        for r, (k, v) in enumerate(sorted(counts.items())):
            self.counts.setItem(r, 0, colored_item(k))
            self.counts.setItem(r, 1, colored_item(str(v), sort_key=v))


def _is_secret_key(key: str) -> bool:
    """Ajustes que guardan contraseñas, tokens o claves (no se exportan nunca)."""
    k = key.split(":", 1)[0]
    return k.endswith(("_pass", "_token", "_key")) or k in ("gateway_token", "assistant_key")


# =========================================================================== preferencias
class PreferencesPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Preferencias", "Qué ver en el Resumen de red, la edición y lo que está por venir.")
        self.main = main
        c = Card(t("Widgets del Resumen de red"))
        raw = main.store.get_setting("dashboard_widgets", "")
        on = set(raw.split(",")) if raw else set(WIDGETS)
        self.cbs = {}
        for k, text in WIDGETS.items():
            cb = QCheckBox(t(text))
            cb.setChecked(k in on)
            cb.toggled.connect(self.save)
            self.cbs[k] = cb
            c.add(cb)
        self.lay.addWidget(c)
        c = Card(t("Edición"), t("Las ediciones están preparadas pero no hay pagos ni licencias. Esta versión es la "
                                 "de desarrollo: todo está desbloqueado."))
        c.add(label(f"{t('Edición activa')}: {t(editions.LABEL[editions.current()])}"))
        tb = _table(["Función", "Edición mínima"])
        _stretch(tb)
        rows = editions.table()
        tb.setRowCount(len(rows))
        for r, (f, e) in enumerate(rows):
            tb.setItem(r, 0, colored_item(t(f)))
            tb.setItem(r, 1, colored_item(e))
        tb.setMinimumHeight(300)
        c.add(tb)
        self.lay.addWidget(c)
        c = Card(t("Nuevas versiones"), t("El aviso es opcional: consulta en GitHub, como mucho una vez al día, si "
                                          "hay una versión más nueva. «Actualizar ahora» descarga el instalador "
                                          "oficial, comprueba su SHA256 y lo instala; solo cuando lo pulsas."))
        self.upd = QCheckBox(t("Avisarme de nuevas versiones"))
        self.upd.setChecked(main.store.get_setting("update_check", "0") == "1")
        self.upd.toggled.connect(lambda v: main.store.set_setting("update_check", "1" if v else "0"))
        c.add(self.upd)
        row = QHBoxLayout()
        row.addWidget(button(t("Comprobar ahora"), None, self.check_updates))
        self.b_update = button(t("Actualizar ahora"), "primary", self.update_now)
        row.addWidget(self.b_update)
        self.upd_lbl = label("", wrap=True)
        row.addWidget(self.upd_lbl, 1)
        c.add(row)
        self.lay.addWidget(c)
        c = Card(t("En preparación (aún no disponible)"))
        c.add(label("\n".join("• " + t(x) for x in [
            "Mapa 3D de la red.", "Bottleneck Finder avanzado (cable, repetidores, gateway).",
            "Varias ubicaciones a la vez (multi-sitio)."]), wrap=True))
        self.lay.addWidget(c)
        self.lay.addStretch()

    def check_updates(self) -> None:
        from wifiquien import updates

        self.upd_lbl.setText(t("Comprobando…"))
        run_in_thread(self, updates.check, on_done=self._upd_done,
                      on_fail=lambda m: self.upd_lbl.setText(f"{t('No se pudo comprobar')}: {m}"))

    def update_now(self) -> None:
        """Descarga e instala la última versión (solo la versión instalada de Windows)."""
        from wifiquien import paths, updater

        mode = updater.install_mode()
        if mode != "instalada":
            QMessageBox.information(self, APP_NAME, t(updater.manual_steps(mode)))
            return
        self.b_update.setEnabled(False)
        self.upd_lbl.setText(t("Buscando la última versión…"))
        dest = paths.data_dir() / "actualizaciones"

        def work(progress=None):
            return updater.prepare(dest, progress=(lambda d, tot: progress(d, tot)) if progress else None)

        def prog(done, total):
            pct = f" ({100 * done // total} %)" if total else ""
            self.upd_lbl.setText(f"{t('Descargando')}… {done // 1_000_000} MB{pct}")

        def done(res):
            self.b_update.setEnabled(True)
            rel, path = res
            if path is None:
                self.upd_lbl.setText(f"{t('Tienes la última versión')} ({__version__}).")
                return
            self.upd_lbl.setText(f"{t('Versión')} {rel.version} {t('descargada y verificada (SHA256).')}")
            if QMessageBox.question(self, APP_NAME, f"{t('Instalar WifiQuién')} {rel.version}?\n\n"
                                    + t("WifiQuién se cerrará, se instalará la nueva versión y se volverá a abrir. "
                                        "Tus datos y ajustes se conservan."),
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
                return
            try:
                updater.launch_installer(path)
            except (OSError, updater.UpdateError) as exc:
                QMessageBox.warning(self, APP_NAME, f"{t('No se pudo iniciar el instalador')}: {exc}")
                return
            self.main.quit_app()

        def fail(m):
            self.b_update.setEnabled(True)
            self.upd_lbl.setText(f"{t('No se pudo actualizar')}: {t(m)}")

        run_in_thread(self, work, on_done=done, on_fail=fail, on_progress=prog)

    def _upd_done(self, info) -> None:
        from html import escape

        self.main.store.set_setting("update_last", datetime.now().isoformat(timespec="seconds"))
        if info.newer:
            self.upd_lbl.setOpenExternalLinks(True)
            self.upd_lbl.setText(f"{t('Hay una versión nueva')}: {escape(info.latest)} — "
                                 f"<a href='{escape(info.url)}'>{t('ver en GitHub')}</a>")
        else:
            self.upd_lbl.setText(f"{t('Tienes la última versión')} ({__version__}).")

    def save(self) -> None:
        self.main.store.set_setting("dashboard_widgets", ",".join(k for k, cb in self.cbs.items() if cb.isChecked()))
        self.main.pages["overview"].refresh()

    def refresh(self) -> None:
        pass


# =========================================================================== diagnóstico de la instalación
class InstallDiagPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Diagnóstico", "Estado de la instalación: versión, base de datos y herramientas del sistema "
                         "que necesita WifiQuién.")
        self.main = main
        self.header.add_action(button(t("Volver a comprobar"), None, self.refresh))
        self.header.add_action(button(t("Copiar"), None, self.copy))
        self.text = QTextBrowser()
        self.text.setMinimumHeight(420)
        self.lay.addWidget(self.text)
        self._plain = ""

    def copy(self) -> None:
        from PySide6.QtGui import QGuiApplication

        QGuiApplication.clipboard().setText(self._plain)

    def refresh(self) -> None:
        import shutil

        from PySide6 import __version__ as pyside_version
        from wifiquien import db
        from wifiquien.paths import data_dir

        st = self.main.store
        checks = []
        for cmd in (["ping"], ["arp"], ["netsh"] if sys.platform.startswith("win") else ["ip"]):
            checks.append((cmd[0], shutil.which(cmd[0]) is not None))
        lines = [
            f"{APP_NAME} {__version__}",
            f"Python {platform.python_version()} · PySide6 {pyside_version} · {platform.platform()}",
            f"{t('Carpeta de datos')}: {data_dir()}",
            f"{t('Esquema de la base de datos')}: {st.get_setting('schema_version', '?')} "
            f"({t('esperado')} {db.SCHEMA_VERSION})",
            f"{t('Integridad de la base de datos')}: {st.integrity()}",
            f"{t('Cifrado de secretos (DPAPI)')}: {t('disponible') if secret.available() else t('no disponible')}",
            f"{t('Edición')}: {editions.LABEL[editions.current()]}",
            f"{t('Método de control')}: {self.main.router_adapter().name}",
        ] + [f"{t('Orden del sistema')} «{n}»: {'OK' if ok else t('no encontrada')}" for n, ok in checks]
        self._plain = "\n".join(lines)
        self.text.setPlainText(self._plain)
