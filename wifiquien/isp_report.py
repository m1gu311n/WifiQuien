"""Expediente para reclamar a la operadora: velocidad medida frente a la contratada, cortes y latencia.

Todo sale de las medidas que WifiQuién ha guardado en este equipo. El documento explica cómo se ha
medido y sus límites (si los test se hicieron por wifi, el wifi también influye), para que sea un
apoyo honesto en la reclamación y no una prueba pericial.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta

from wifiquien import APP_NAME, __version__
from wifiquien.report import ACCENT, _esc


@dataclass
class IspSummary:
    days: int
    tests: int
    down_avg: float | None
    down_min: float | None
    up_avg: float | None
    pct_down: float | None              # media de bajada respecto a lo contratado (%)
    below_half: int                     # test por debajo del 50 % de lo contratado
    below_80: int
    outages: int
    outage_minutes: float
    internet_outages: int
    latency_avg: float | None
    latency_p95: float | None
    loss_avg: float | None
    samples: int


def _p95(values: list[float]) -> float | None:
    if not values:
        return None
    vals = sorted(values)
    return round(vals[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))], 1)


def _minutes(start: str, end: str | None, now: datetime) -> float:
    try:
        a = datetime.fromisoformat(start)
        b = datetime.fromisoformat(end) if end else now
    except ValueError:
        return 0.0
    return max(0.0, (b - a).total_seconds() / 60)


def summarize(speeds, outages, latency, contracted_down: float | None, days: int = 30,
              now: datetime | None = None) -> IspSummary:
    now = now or datetime.now()
    since = (now - timedelta(days=days)).isoformat(timespec="seconds")
    sp = [s for s in speeds if s.at >= since and s.down_mbps is not None]
    downs = [s.down_mbps for s in sp]
    ups = [s.up_mbps for s in sp if s.up_mbps is not None]
    outs = [o for o in outages if (o.ended_at or now.isoformat()) >= since]
    lat = [x for x in latency if x.at >= since]
    i_ms = [x.internet_ms for x in lat if x.internet_ms is not None]
    losses = [x.loss_pct for x in lat if getattr(x, "loss_pct", None) is not None]
    down_avg = round(statistics.mean(downs), 1) if downs else None
    pct = round(100 * down_avg / contracted_down, 0) if down_avg is not None and contracted_down else None
    return IspSummary(
        days=days, tests=len(sp), down_avg=down_avg, down_min=round(min(downs), 1) if downs else None,
        up_avg=round(statistics.mean(ups), 1) if ups else None, pct_down=pct,
        below_half=sum(1 for d in downs if contracted_down and d < contracted_down * 0.5),
        below_80=sum(1 for d in downs if contracted_down and d < contracted_down * 0.8),
        outages=len(outs), outage_minutes=round(sum(_minutes(o.started_at, o.ended_at, now) for o in outs), 0),
        internet_outages=sum(1 for o in outs if o.scope == "internet"),
        latency_avg=round(statistics.mean(i_ms), 1) if i_ms else None, latency_p95=_p95(i_ms),
        loss_avg=round(statistics.mean(losses), 2) if losses else None, samples=len(lat),
    )


def build(summary: IspSummary, speeds, outages, *, contracted_down: float | None, contracted_up: float | None,
          isp: str = "", holder: str = "", connection: str = "", now: datetime | None = None) -> str:
    now = now or datetime.now()
    since = (now - timedelta(days=summary.days)).isoformat(timespec="seconds")
    s = summary

    def val(v, unit=""):
        return "—" if v is None else f"{v}{unit}"

    rows = [
        ("Velocidad contratada", f"{val(contracted_down, ' Mbps')} de bajada · {val(contracted_up, ' Mbps')} de subida"),
        ("Test de velocidad realizados", str(s.tests)),
        ("Bajada media medida", f"{val(s.down_avg, ' Mbps')}" + (f" ({s.pct_down:.0f} % de lo contratado)"
                                                               if s.pct_down is not None else "")),
        ("Bajada más baja medida", val(s.down_min, " Mbps")),
        ("Subida media medida", val(s.up_avg, " Mbps")),
        ("Test por debajo del 80 % de lo contratado", f"{s.below_80} de {s.tests}" if contracted_down else "—"),
        ("Test por debajo del 50 % de lo contratado", f"{s.below_half} de {s.tests}" if contracted_down else "—"),
        ("Cortes registrados", f"{s.outages} ({s.internet_outages} de Internet con el router funcionando), "
                               f"{s.outage_minutes:.0f} minutos en total"),
        ("Latencia media a Internet", f"{val(s.latency_avg, ' ms')} (el 95 % de las medidas por debajo de "
                                      f"{val(s.latency_p95, ' ms')})"),
        ("Pérdida media de paquetes", val(s.loss_avg, " %")),
        ("Medidas de latencia", str(s.samples)),
    ]
    summary_html = "".join(f"<tr><td width='42%'><b>{_esc(a)}</b></td><td>{_esc(b)}</td></tr>" for a, b in rows)

    sp_rows = ""
    for t in sorted((x for x in speeds if x.at >= since), key=lambda x: x.at):
        pct = (f"{100 * t.down_mbps / contracted_down:.0f} %" if contracted_down and t.down_mbps is not None else "—")
        sp_rows += (f"<tr><td>{_esc(t.at.replace('T', ' '))}</td><td>{_esc(val(t.down_mbps))}</td>"
                    f"<td>{_esc(val(t.up_mbps))}</td><td>{_esc(val(t.ping_ms))}</td><td>{pct}</td></tr>")
    out_rows = ""
    for o in sorted((x for x in outages if (x.ended_at or now.isoformat()) >= since), key=lambda x: x.started_at):
        what = "Sin Internet (el router respondía)" if o.scope == "internet" else "Sin red local (router o wifi)"
        out_rows += (f"<tr><td>{_esc(o.started_at.replace('T', ' '))}</td>"
                     f"<td>{_esc((o.ended_at or 'sigue').replace('T', ' '))}</td>"
                     f"<td>{_minutes(o.started_at, o.ended_at, now):.0f} min</td><td>{what}</td></tr>")

    who = []
    if holder:
        who.append(f"Titular: <b>{_esc(holder)}</b>")
    if isp:
        who.append(f"Operadora: <b>{_esc(isp)}</b>")
    if connection:
        who.append(f"Cómo se midió: <b>{_esc(connection)}</b>")
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Expediente de calidad de conexión</title>
<style>
  body {{ font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem;
         color: #1a2430; font-size: 10.5pt; }}
  h1 {{ color: {ACCENT}; font-size: 19pt; margin-bottom: 2px; }}
  h2 {{ border-bottom: 2px solid {ACCENT}; padding-bottom: 3px; margin-top: 20px; font-size: 13pt; }}
  table td, table th {{ border-bottom: 1px solid #e3e8ee; text-align: left; }}
  th {{ background: #eef3f6; }}
  .muted {{ color: #6b7a89; }}
</style></head><body>
<h1>Expediente de calidad de la conexión</h1>
<p class="muted">Periodo: últimos {s.days} días (hasta el {now.strftime('%d/%m/%Y %H:%M')}) · {' · '.join(who)}</p>
<h2>Resumen</h2>
<table width="100%" cellspacing="0" cellpadding="6">{summary_html}</table>
<h2>Test de velocidad</h2>
{'<table width="100%" cellspacing="0" cellpadding="5"><tr><th>Fecha</th><th>Bajada (Mbps)</th><th>Subida (Mbps)</th>'
 '<th>Latencia (ms)</th><th>% contratado</th></tr>' + sp_rows + '</table>' if sp_rows else
 '<p>No hay test de velocidad en este periodo.</p>'}
<h2>Cortes</h2>
{'<table width="100%" cellspacing="0" cellpadding="5"><tr><th>Empezó</th><th>Terminó</th><th>Duración</th>'
 '<th>Tipo</th></tr>' + out_rows + '</table>' if out_rows else '<p>No hay cortes registrados en este periodo.</p>'}
<h2>Cómo se ha medido</h2>
<ul>
<li>Velocidad: descarga y subida simultánea con 4 conexiones contra speed.cloudflare.com, unos 8 segundos cada una.</li>
<li>Cortes y latencia: un ping al router y varios a 1.1.1.1 cada minuto mientras la vigilancia estaba activada. Un
«corte de Internet» significa que el router respondía pero Internet no.</li>
<li>Solo hay datos de los momentos en que WifiQuién estaba abierto en este equipo.</li>
<li>Si los test se hicieron por wifi, el wifi también influye. Para reclamar, lo más sólido son test por cable,
con el resto de aparatos sin descargar.</li>
</ul>
<h2>Cómo reclamar</h2>
<ol>
<li>Llama o escribe primero a tu operadora y guarda el número de incidencia o de reclamación.</li>
<li>Adjunta este documento y, si puedes, repite algunos test por cable en distintas horas.</li>
<li>En España, si la operadora no responde en un mes o la respuesta no te convence, puedes acudir a la
Oficina de Atención al Usuario de Telecomunicaciones (OAUT) del Ministerio, o a consumo de tu comunidad.</li>
</ol>
<p class="muted">Generado por {APP_NAME} {__version__} con medidas guardadas en este equipo. Documento de apoyo, no es
un certificado oficial.</p>
</body></html>"""
