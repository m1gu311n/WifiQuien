"""Certificado de WifiQuién: acredita que la persona ha completado la ruta de aprendizaje de redes y su mantenimiento.

Genera un HTML autónomo (imprimible a PDF desde el navegador o desde la propia app) con el nombre, la fecha, los temas
superados y un código de verificación. El código es solo un resumen de los datos del propio certificado (nombre + fecha
+ versión); no identifica a nadie ni se envía a ningún sitio. El certificado lo emite WifiQuién de forma local: no es un
título oficial.
"""

from __future__ import annotations

import hashlib
import html
from datetime import date

from wifiquien import __version__, curriculum

TITLE = "Conocimientos en Redes y su mantenimiento"


def verification_code(name: str, day: str) -> str:
    raw = f"WifiQuien|{name.strip().lower()}|{day}|{__version__}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12].upper()


def html_certificate(name: str, day: str | None = None, topics=None) -> str:
    """Devuelve el HTML completo del certificado. `topics`: lista de Topic superados (por defecto, todos).

    Maquetado con tablas e estilos en línea para que se vea igual en un navegador y al exportarlo a PDF desde la
    propia app (el motor de Qt solo entiende un subconjunto de HTML/CSS)."""
    name = html.escape(" ".join((name or "").split())[:80] or "—")
    day = day or date.today().isoformat()
    topics = topics if topics is not None else curriculum.TOPICS
    code = verification_code(name, day)
    # Temas en dos columnas, con una tabla (lo que Qt renderiza bien).
    rows = ""
    for i in range(0, len(topics), 2):
        left = topics[i]
        right = topics[i + 1] if i + 1 < len(topics) else None
        c1 = f"{left.icon} &nbsp;{html.escape(left.name)}"
        c2 = f"{right.icon} &nbsp;{html.escape(right.name)}" if right else ""
        rows += (f"<tr><td style='padding:5px 10px; font-size:15px; color:#111c2e'>{c1}</td>"
                 f"<td style='padding:5px 10px; font-size:15px; color:#111c2e'>{c2}</td></tr>")
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Certificado WifiQuién — {html.escape(name)}</title>
<style>@page {{ size: A4 landscape; margin: 1.2cm; }} body {{ margin: 0; background: #ffffff; }}</style></head>
<body>
<table width="1000" align="center" cellspacing="0" cellpadding="0"
       style="border:3px solid #06b6d4; background:#ffffff;">
 <tr><td style="padding:48px 56px; font-family:'Segoe UI',Arial,sans-serif; color:#0d1524;">
  <table width="100%" cellspacing="0" cellpadding="0"><tr>
    <td style="font-size:20px; font-weight:bold; color:#0891b2;">● &nbsp;WifiQuién</td>
    <td align="right" style="font-size:13px; color:#5a6b80;">Certificado de aprovechamiento</td>
  </tr></table>
  <p style="font-size:40px; font-weight:bold; margin:26px 0 2px; color:#0d1524;">Certificado de aprovechamiento</p>
  <p style="font-size:17px; color:#5a6b80; margin:0 0 28px;">{html.escape(TITLE)}</p>
  <p style="font-size:15px; color:#5a6b80; margin:0 0 4px;">Se expide a</p>
  <table cellspacing="0" cellpadding="0"><tr><td
     style="font-size:34px; font-weight:bold; color:#111c2e; border-bottom:2px solid #06b6d4; padding-bottom:8px;">
     {name}</td></tr></table>
  <p style="font-size:16px; line-height:1.6; color:#0d1524; margin:24px 0 8px;">
    Por haber completado la <b>ruta de aprendizaje de redes</b> de WifiQuién, demostrando conocimientos sobre el
    funcionamiento, la configuración, la seguridad y el mantenimiento de redes de datos, incluida la práctica en el
    laboratorio de red simulada. Temas superados:</p>
  <table width="100%" cellspacing="0" cellpadding="0" style="margin:6px 0 14px;">{rows}</table>
  <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:34px;"><tr>
    <td valign="bottom" style="font-size:13px; color:#5a6b80;">
      ____________________________<br>WifiQuién · herramienta educativa</td>
    <td align="right" valign="bottom" style="font-size:13px; color:#5a6b80;">
      Fecha: <b style="color:#0d1524;">{html.escape(day)}</b><br>
      Versión: <b style="color:#0d1524;">{html.escape(__version__)}</b><br>
      Código de verificación: <b style="color:#0d1524; font-family:Consolas,monospace;">{code}</b></td>
  </tr></table>
  <p style="margin-top:18px; font-size:11px; color:#8a98a8;">Certificado emitido localmente por la aplicación
    WifiQuién. No constituye un título ni una certificación oficial.</p>
 </td></tr>
</table>
</body></html>"""


def save_pdf(path: str, html_text: str) -> bool:
    """Intenta guardar el certificado como PDF con Qt. Devuelve False si Qt no está disponible."""
    try:
        from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
        from PySide6.QtPrintSupport import QPrinter
    except Exception:
        return False
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    printer.setPageSize(QPageSize(QPageSize.A4))
    printer.setPageOrientation(QPageLayout.Landscape)
    doc = QTextDocument()
    doc.setHtml(html_text)
    doc.print_(printer)
    return True
