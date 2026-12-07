"""Informe de la red en HTML o PDF: para entregar una práctica o guardar una foto del estado.

El HTML es una página autocontenida (un solo archivo) que se abre en cualquier navegador.
El PDF se genera a partir del mismo HTML con Qt (hace falta PySide6).
El maquetado usa tablas sencillas para que se vea igual en el navegador y en el PDF.
"""

from __future__ import annotations

import html
from datetime import datetime

from wifiquien import APP_NAME, __version__
from wifiquien.classify import icon, label

ACCENT = "#0f8f87"
STATUS_COLOR = {"ok": "#0f8f87", "ojo": "#b97a00", "riesgo": "#c93c3c", "manual": "#5b6b7a"}
STATUS_TEXT = {"ok": "Bien", "ojo": "Revisar", "riesgo": "Riesgo", "manual": "Compruébalo tú"}


def _esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def _ip_sort(d) -> list[int]:
    try:
        return [int(p) for p in (d.ip or "0.0.0.0").split(".")]
    except ValueError:
        return [0, 0, 0, 0]


def _status_rows(items: list[tuple[str, str, str]]) -> str:
    """items: (nivel, título, texto)."""
    rows = ""
    for level, title, text in items:
        col = STATUS_COLOR.get(level, "#555")
        rows += (f"<tr><td width='110' style='color:{col}; font-weight:bold'>{STATUS_TEXT.get(level, level)}</td>"
                 f"<td><b>{_esc(title)}</b>{'<br>' if title and text else ''}{_esc(text)}</td></tr>")
    return f"<table class='list' width='100%' cellspacing='0' cellpadding='6'>{rows}</table>"


def build(network: str, devices, checks=None, wifi=None, wifi_tips=None, *, security=None,
          outages=None, speed=None, router=None, dns=None, dhcp=None, latency=None,
          ipv6=None, upnp=None, student: str | None = None, private: bool = False) -> str:
    """Construye el informe. Todo lo que no sea red y dispositivos es opcional.

    security: lista de alertas (con .at, .detail) · outages: lista de cortes · speed: SpeedResult
    router: RouterInfo · dns: lista de (nivel, texto) · dhcp: (nivel, texto)
    latency: (media_router_ms, media_internet_ms, muestras) · ipv6: Ipv6Info · upnp: lista PortMapping
    """
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    known = sum(1 for d in devices if d.known)
    sections: list[str] = []

    # Resumen
    summary = [f"<b>{len(devices)}</b> dispositivos ({known} conocidos, {len(devices) - known} desconocidos)"]
    if wifi and getattr(wifi, "connected", False):
        summary.append(f"Wifi <b>{_esc(wifi.ssid)}</b>: señal {_esc(wifi.signal)}%, "
                       f"{_esc(wifi.band or '')} canal {_esc(wifi.channel)}")
    if speed:
        summary.append(f"Velocidad: <b>{_esc(speed.down_mbps)}</b> Mbps de bajada, "
                       f"<b>{_esc(speed.up_mbps)}</b> de subida, {_esc(speed.ping_ms)} ms")
    if router and getattr(router, "summary", None):
        summary.append(f"Router: <b>{_esc(router.summary)}</b>")
    if security is not None:
        summary.append(f"Alertas de seguridad: <b>{len(security)}</b>")
    sections.append("<h2>Resumen</h2><ul>" + "".join(f"<li>{s}</li>" for s in summary) + "</ul>")

    # Dispositivos
    rows = ""
    for d in sorted(devices, key=_ip_sort):
        estado = "Conocido" if d.known else "Desconocido"
        color = ACCENT if d.known else "#b97a00"
        room = getattr(d, "room", None) or ""
        rows += (
            f"<tr><td>{_esc(icon(d.device_type))} {_esc(label(d.device_type))}</td>"
            f"<td>{_esc(d.display_name)}</td><td>{_esc(room)}</td><td>{_esc(d.vendor)}</td>"
            f"<td class='mono'>{_esc(d.ip)}</td><td class='mono'>{_esc(d.mac)}</td>"
            f"<td style='color:{color}'>{estado}</td></tr>"
        )
    sections.append(
        "<h2>Dispositivos</h2><table class='grid' width='100%' cellspacing='0' cellpadding='5'>"
        "<tr><th>Tipo</th><th>Nombre</th><th>Habitación</th><th>Fabricante</th><th>IP</th><th>MAC</th>"
        f"<th>Estado</th></tr>{rows}</table>")

    # Wifi
    if wifi and getattr(wifi, "connected", False):
        tips = "".join(f"<li>{_esc(t)}</li>" for t in (wifi_tips or []))
        sections.append(
            f"<h2>Calidad del wifi</h2><p>Red <b>{_esc(wifi.ssid)}</b> · banda {_esc(wifi.band)} · canal "
            f"{_esc(wifi.channel)} · señal {_esc(wifi.signal)}% · {len(wifi.neighbors)} redes vecinas.</p>"
            + (f"<ul>{tips}</ul>" if tips else ""))

    # Conexión
    conn_parts = []
    if latency and latency[2]:
        r_ms, i_ms, n = latency
        conn_parts.append(f"<p>Latencia media (últimas 24 h, {n} medidas): router "
                          f"<b>{_esc(r_ms)}</b> ms · Internet <b>{_esc(i_ms)}</b> ms.</p>")
    if outages is not None:
        if outages:
            items = "".join(
                f"<li>{_esc(o.started_at.replace('T', ' ')[:16])}: se cortó "
                f"{'Internet' if o.scope == 'internet' else 'la red'}"
                f"{'' if o.ended_at else ' (sigue)'}</li>" for o in outages[:15])
            conn_parts.append(f"<p>Cortes registrados:</p><ul>{items}</ul>")
        else:
            conn_parts.append("<p>No hay cortes registrados.</p>")
    if conn_parts:
        sections.append("<h2>Conexión</h2>" + "".join(conn_parts))

    # Seguridad
    sec_items: list[tuple[str, str, str]] = []
    if security is not None:
        if security:
            sec_items += [("riesgo", a.at.replace("T", " ")[:16], a.detail) for a in security[:10]]
        else:
            sec_items.append(("ok", "Suplantación del router", "Sin alertas."))
    if dhcp:
        sec_items.append((dhcp[0], "Servidores DHCP", dhcp[1]))
    for level, text in (dns or []):
        sec_items.append((level, "DNS", text))
    if upnp is not None:
        if upnp:
            listing = ", ".join(f"{m.external_port}→{m.internal_client}:{m.internal_port}" for m in upnp)
            sec_items.append(("ojo", "Puertos abiertos hacia Internet (UPnP)", listing))
        else:
            sec_items.append(("ok", "Puertos abiertos hacia Internet (UPnP)", "Ninguno."))
    if sec_items:
        sections.append("<h2>Seguridad</h2>" + _status_rows(sec_items))

    # Router
    if checks or router:
        items = []
        if router and getattr(router, "summary", None):
            items.append(("manual", "Modelo", router.summary))
        for c in checks or []:
            items.append((c.status, c.title, c.detail + (f" → {c.fix}" if c.fix else "")))
        sections.append("<h2>Revisión del router</h2>" + _status_rows(items))

    # IPv6
    if ipv6 is not None:
        n = sum(len(v) for v in ipv6.neighbors.values())
        state = "con IPv6 pública" if ipv6.has_global else "solo con IPv6 local (fe80::)"
        sections.append(f"<h2>IPv6</h2><p>Este equipo está {state}. Se ven {n} direcciones IPv6 "
                        f"de {len(ipv6.neighbors)} aparatos vecinos.</p>")

    who = f" · Alumno/a: <b>{_esc(student)}</b>" if student else ""
    private_note = ("<p class='muted'>Modo privacidad: los nombres de los aparatos, las MAC completas y el nombre "
                    "del wifi se han ocultado.</p>") if private else ""
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Informe de red — {APP_NAME}</title>
<style>
  body {{ font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width: 960px; margin: 2rem auto;
         padding: 0 1rem; color: #1a2430; font-size: 10.5pt; }}
  h1 {{ color: {ACCENT}; margin-bottom: 2px; font-size: 20pt; }}
  h2 {{ color: #1a2430; border-bottom: 2px solid {ACCENT}; padding-bottom: 3px; margin-top: 22px; font-size: 13pt; }}
  .muted {{ color: #6b7a89; }}
  table.grid th {{ background: #eef3f6; text-align: left; }}
  table.grid td, table.grid th {{ border-bottom: 1px solid #e3e8ee; }}
  table.list td {{ border-bottom: 1px solid #eef1f4; vertical-align: top; }}
  .mono {{ font-family: Consolas, monospace; }}
  .foot {{ margin-top: 26px; color: #6b7a89; font-size: 8.5pt; }}
</style></head><body>
<h1>Informe de red</h1>
<p class="muted">Red {_esc(network)} · {now}{who}</p>
{private_note}{''.join(sections)}
<p class="foot">Generado por {APP_NAME} {__version__}. Herramienta para mirar tu propia red, no para entrar en otras.</p>
</body></html>"""


def save_pdf(html_text: str, path: str) -> None:
    """Convierte el informe a PDF con Qt (A4)."""
    from PySide6.QtGui import QGuiApplication, QPageLayout, QPageSize, QPdfWriter, QTextDocument
    from PySide6.QtCore import QMarginsF

    app = QGuiApplication.instance()
    if app is None:  # desde la línea de comandos
        import os
        import sys

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QGuiApplication(sys.argv[:1])
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(14, 14, 14, 14), QPageLayout.Millimeter)
    writer.setResolution(110)
    writer.setTitle("Informe de red")
    writer.setCreator(f"{APP_NAME} {__version__}")
    doc = QTextDocument()
    doc.setHtml(html_text)
    doc.setPageSize(writer.pageLayout().paintRectPixels(writer.resolution()).size().toSizeF())
    doc.print_(writer)
