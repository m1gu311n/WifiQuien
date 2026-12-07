"""Network Reports: informes diarios, semanales, mensuales o de un periodo elegido, en HTML/PDF y CSV.

Solo incluye lo que hay guardado en el periodo; si una sección no tiene datos lo dice («sin datos»), nunca
la rellena. La generación programada usa `due()`: al abrir la app (y cada hora) se comprueba si toca
generar el informe del periodo y se guarda en la carpeta de informes.
"""

from __future__ import annotations

import csv
import html
import io
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from wifiquien import APP_NAME, __version__

PERIODS = {"diario": 1, "semanal": 7, "mensual": 30}
PERIOD_LABEL = {"diario": "Informe diario", "semanal": "Informe semanal", "mensual": "Informe mensual",
                "personalizado": "Informe del periodo"}


def _iso(d: datetime) -> str:
    return d.isoformat(timespec="seconds")


def period_range(period: str, now: datetime | None = None, since: datetime | None = None,
                 until: datetime | None = None) -> tuple[str, str]:
    now = now or datetime.now()
    if period == "personalizado":
        if not since or not until or until <= since:
            raise ValueError("indica un inicio y un final válidos")
        return _iso(since), _iso(until)
    if period not in PERIODS:
        raise ValueError(f"periodo no válido: {period}")
    return _iso(now - timedelta(days=PERIODS[period])), _iso(now)


@dataclass
class ReportData:
    network: str
    period: str
    since: str
    until: str
    devices_total: int = 0
    devices_new: list = field(default_factory=list)          # (nombre, ip, mac, primera vez)
    availability: float | None = None
    latency_avg: float | None = None
    loss_avg: float | None = None
    samples: int = 0
    outages: list = field(default_factory=list)              # (ámbito, inicio, fin, minutos)
    speeds: list = field(default_factory=list)               # (fecha, bajada, subida, ping)
    anomalies: list = field(default_factory=list)            # (fecha, título, confianza)
    alerts: list = field(default_factory=list)               # (fecha, gravedad, título)
    traffic_gb: dict = field(default_factory=dict)           # {"bajada": gb, "subida": gb} (estimado)
    blocks: list = field(default_factory=list)               # (fecha, aparato, acción, estado)


def collect(store, alert_center, network: str, since: str, until: str, period: str = "personalizado") -> ReportData:
    rd = ReportData(network, period, since, until)
    devs = store.devices(network)
    rd.devices_total = len(devs)
    rd.devices_new = [(d.display_name, d.ip or "", d.mac or "", d.first_seen) for d in devs
                      if since <= d.first_seen <= until]
    lat = [s for s in store.latency(network, hours=(datetime.now() - datetime.fromisoformat(since)).total_seconds()
                                    / 3600 + 1) if since <= s.at <= until]
    rd.samples = len(lat)
    if lat:
        rd.availability = round(100 * sum(1 for s in lat if s.internet_ms is not None) / len(lat), 2)
        vals = [s.internet_ms for s in lat if s.internet_ms is not None]
        rd.latency_avg = round(statistics.mean(vals), 1) if vals else None
        loss = [s.loss_pct for s in lat if s.loss_pct is not None]
        rd.loss_avg = round(statistics.mean(loss), 2) if loss else None
    for o in store.outages(network, limit=500):
        if since <= o.started_at <= until:
            end = o.ended_at
            mins = round((datetime.fromisoformat(end) - datetime.fromisoformat(o.started_at)).total_seconds() / 60, 1) \
                if end else None
            rd.outages.append((o.scope, o.started_at, end or "sigue", mins))
    rd.speeds = [(s.at, s.down_mbps, s.up_mbps, s.ping_ms) for s in store.speeds(network, limit=500)
                 if since <= s.at <= until]
    rd.anomalies = [(r["at"], r["title"], r["confidence"]) for r in store.anomalies(network, days=400)
                    if since <= r["at"] <= until]
    if alert_center is not None:
        rd.alerts = [(a.at, a.severity, a.title) for a in alert_center.list(network, limit=2000)
                     if since <= a.at <= until]
    for direction in ("bajada", "subida"):
        rows = [r for r in store.metric_rows(network, f"{direction}_internet", since, until) if r["value"] is not None]
        if len(rows) >= 2:
            # integración por intervalos (velocidad × tiempo hasta la siguiente medida, máx. 10 min por hueco)
            total = 0.0
            for a, b in zip(rows, rows[1:]):
                dt = min(600.0, (datetime.fromisoformat(b["at"]) - datetime.fromisoformat(a["at"])).total_seconds())
                total += a["value"] * dt / 8
            rd.traffic_gb[direction] = round(total / 1e9, 2)
    try:
        rd.blocks = [(r["at"], r["name"] or r["mac"], r["operation"], r["result"])
                     for r in store.conn.execute("SELECT * FROM access_log WHERE network=? AND at>=? AND at<=? "
                                                 "ORDER BY at", (network, since, until))]
    except Exception:  # noqa: BLE001 - tabla con columnas antiguas
        rd.blocks = []
    return rd


def _e(x) -> str:
    return html.escape(str(x if x is not None else "—"))


def _table(headers, rows) -> str:
    if not rows:
        return "<p class='muted'>Sin datos en este periodo.</p>"
    head = "".join(f"<th align='left'>{_e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table width='100%' cellspacing='0' cellpadding='5' class='list'><tr>{head}</tr>{body}</table>"


def to_html(rd: ReportData) -> str:
    kpis = [("Aparatos registrados", rd.devices_total), ("Aparatos nuevos", len(rd.devices_new)),
            ("Disponibilidad de Internet", f"{rd.availability} %" if rd.availability is not None else "sin datos"),
            ("Latencia media", f"{rd.latency_avg} ms" if rd.latency_avg is not None else "sin datos"),
            ("Pérdida media", f"{rd.loss_avg} %" if rd.loss_avg is not None else "sin datos"),
            ("Cortes", len(rd.outages)), ("Anomalías", len(rd.anomalies)), ("Alertas", len(rd.alerts))]
    if rd.traffic_gb:
        kpis.append(("Tráfico de Internet (estimado)", " / ".join(f"{k} {v} GB" for k, v in rd.traffic_gb.items())))
    kpi_rows = "".join(f"<tr><td>{_e(k)}</td><td><b>{_e(v)}</b></td></tr>" for k, v in kpis)
    sections = [
        ("Resumen", f"<table cellpadding='5' class='list'>{kpi_rows}</table>"
                    f"<p class='muted'>{rd.samples} comprobaciones de conexión en el periodo.</p>"),
        ("Aparatos nuevos", _table(["Nombre", "IP", "MAC", "Primera vez"], rd.devices_new)),
        ("Cortes", _table(["Ámbito", "Inicio", "Fin", "Minutos"], rd.outages)),
        ("Tests de velocidad", _table(["Fecha", "Bajada (Mbit/s)", "Subida (Mbit/s)", "Ping (ms)"], rd.speeds)),
        ("Anomalías", _table(["Fecha", "Qué", "Confianza"], rd.anomalies)),
        ("Alertas", _table(["Fecha", "Gravedad", "Qué"], rd.alerts[:200])),
        ("Bloqueos y accesos", _table(["Fecha", "Aparato", "Acción", "Resultado"], rd.blocks)),
    ]
    body = "".join(f"<h2>{_e(t)}</h2>{c}" for t, c in sections)
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>{_e(PERIOD_LABEL[rd.period])}</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;color:#1d2733;margin:24px}}h1{{color:#0f8f87}}
h2{{border-bottom:1px solid #dde3ea;padding-bottom:4px;margin-top:22px}}.muted{{color:#6b7785}}
table.list td,table.list th{{border-bottom:1px solid #eef1f4;font-size:13px}}.foot{{color:#8a95a3;font-size:12px;margin-top:30px}}</style>
</head><body><h1>{_e(PERIOD_LABEL[rd.period])}</h1>
<p class="muted">Red {_e(rd.network)} · del {_e(rd.since.replace('T', ' '))} al {_e(rd.until.replace('T', ' '))}</p>
{body}<p class="foot">Generado por {APP_NAME} {__version__} con datos guardados en este equipo. Los valores
«estimado» se calculan a partir de medidas periódicas y pueden no ser exactos.</p></body></html>"""


def to_csv(rd: ReportData) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["seccion", "fecha", "campo1", "campo2", "campo3"])
    w.writerow(["resumen", rd.until, "disponibilidad_%", rd.availability, ""])
    w.writerow(["resumen", rd.until, "latencia_media_ms", rd.latency_avg, ""])
    w.writerow(["resumen", rd.until, "perdida_media_%", rd.loss_avg, ""])
    for k, v in rd.traffic_gb.items():
        w.writerow(["resumen", rd.until, f"trafico_{k}_gb_estimado", v, ""])
    for n, ip, mac, first in rd.devices_new:
        w.writerow(["aparato_nuevo", first, n, ip, mac])
    for scope, start, end, mins in rd.outages:
        w.writerow(["corte", start, scope, end, mins])
    for at, d, u, p in rd.speeds:
        w.writerow(["velocidad", at, d, u, p])
    for at, title, conf in rd.anomalies:
        w.writerow(["anomalia", at, title, conf, ""])
    for at, sev, title in rd.alerts:
        w.writerow(["alerta", at, sev, title, ""])
    for at, dev, action, result in rd.blocks:
        w.writerow(["bloqueo", at, dev, action, result])
    return buf.getvalue()


def reports_dir() -> Path:
    from wifiquien.paths import data_dir

    p = data_dir() / "informes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def due(store, network: str, period: str, now: datetime | None = None) -> bool:
    """¿Toca generar el informe programado de este periodo?"""
    if period not in PERIODS:
        return False
    last = store.last_report(network, period)
    if last is None:
        return True
    now = now or datetime.now()
    return now - datetime.fromisoformat(last["at"]) >= timedelta(days=PERIODS[period])


def generate(store, alert_center, network: str, period: str, folder: Path | None = None, pdf: bool = True,
             now: datetime | None = None) -> list[Path]:
    """Genera y guarda el informe (HTML, CSV y, si se puede, PDF). Devuelve las rutas."""
    since, until = period_range(period, now)
    rd = collect(store, alert_center, network, since, until, period)
    folder = folder or reports_dir()
    stem = f"{period}_{until[:10]}_{network.replace('/', '-').replace(':', '-')}"
    out = []
    h = folder / f"{stem}.html"
    h.write_text(to_html(rd), encoding="utf-8")
    out.append(h)
    c = folder / f"{stem}.csv"
    c.write_text(to_csv(rd), encoding="utf-8-sig")
    out.append(c)
    if pdf:
        from wifiquien.report import save_pdf

        p = folder / f"{stem}.pdf"
        save_pdf(h.read_text(encoding="utf-8"), str(p))
        out.append(p)
    store.record_report(network, period, since, until, str(out[0]))
    return out
