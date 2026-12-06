"""Informe HTML de la red: para entregar una práctica o guardar una foto del estado.

Es una página autocontenida (un solo archivo .html) que se abre en cualquier navegador.
"""

from __future__ import annotations

import html
from datetime import datetime

from wifiquien import APP_NAME, __version__
from wifiquien.classify import icon, label

STATUS_COLOR = {"ok": "#14a39a", "ojo": "#d08c00", "riesgo": "#d64545", "manual": "#5b6b7a"}
STATUS_TEXT = {"ok": "Bien", "ojo": "Revisar", "riesgo": "Riesgo", "manual": "Compruébalo tú"}


def _esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def build(network: str, devices, checks=None, wifi=None, wifi_tips=None) -> str:
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    rows = ""
    for d in sorted(devices, key=lambda x: [int(p) for p in (x.ip or "0.0.0.0").split(".")]):
        estado = "Conocido" if d.known else "Desconocido"
        color = "#14a39a" if d.known else "#d08c00"
        rows += (
            f"<tr><td>{_esc(icon(d.device_type))} {_esc(label(d.device_type))}</td>"
            f"<td>{_esc(d.display_name)}</td><td>{_esc(d.vendor)}</td>"
            f"<td class='mono'>{_esc(d.ip)}</td><td class='mono'>{_esc(d.mac)}</td>"
            f"<td style='color:{color}'>{estado}</td></tr>"
        )

    wifi_html = ""
    if wifi and getattr(wifi, "connected", False):
        tips = "".join(f"<li>{_esc(t)}</li>" for t in (wifi_tips or []))
        wifi_html = f"""
        <h2>Wifi</h2>
        <p>Red <b>{_esc(wifi.ssid)}</b> · banda {_esc(wifi.band)} · canal {_esc(wifi.channel)}
        · señal {_esc(wifi.signal)}% · {_esc(len(wifi.neighbors))} redes vecinas detectadas.</p>
        {f'<ul>{tips}</ul>' if tips else ''}"""

    checks_html = ""
    if checks:
        items = ""
        for c in checks:
            col = STATUS_COLOR.get(c.status, "#555")
            fix = f"<div class='fix'>{_esc(c.fix)}</div>" if c.fix else ""
            items += (f"<div class='check' style='border-left-color:{col}'>"
                      f"<b>{_esc(c.title)}</b> <span style='color:{col}'>{STATUS_TEXT.get(c.status, '')}</span>"
                      f"<div>{_esc(c.detail)}</div>{fix}</div>")
        checks_html = f"<h2>Revisión del router</h2>{items}"

    known = sum(1 for d in devices if d.known)
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Informe de red — {APP_NAME}</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; max-width: 900px; margin: 2rem auto;
         padding: 0 1rem; color: #1a2430; }}
  h1 {{ color: #14a39a; margin-bottom: .2rem; }}
  .muted {{ color: #6b7a89; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; }}
  th, td {{ text-align: left; padding: .5rem .6rem; border-bottom: 1px solid #e3e8ee; }}
  th {{ background: #f3f6f9; }}
  .mono {{ font-family: Consolas, monospace; font-size: .9em; }}
  .check {{ border-left: 5px solid #ccc; background: #f9fbfc; padding: .5rem .8rem; margin: .5rem 0;
            border-radius: 4px; }}
  .fix {{ color: #4a5a68; font-style: italic; margin-top: .25rem; }}
  footer {{ margin-top: 2rem; color: #6b7a89; font-size: .85em; }}
</style></head><body>
<h1>Informe de red</h1>
<p class="muted">Red {_esc(network)} · {_esc(len(devices))} dispositivos ({known} conocidos) · {now}</p>
<h2>Dispositivos</h2>
<table><thead><tr><th>Tipo</th><th>Nombre</th><th>Fabricante</th><th>IP</th><th>MAC</th><th>Estado</th></tr></thead>
<tbody>{rows}</tbody></table>
{wifi_html}
{checks_html}
<footer>Generado por {APP_NAME} {__version__}. Herramienta para mirar tu propia red, no para entrar en otras.</footer>
</body></html>"""
