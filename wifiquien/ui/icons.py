"""Iconos vectoriales de WifiQuién (dibujados para el proyecto, trazo de 1,8 px en rejilla de 24).

`icon(nombre, color)` devuelve un QIcon nítido a cualquier escala. Para la barra lateral,
`nav_icon` añade la variante «seleccionada» en blanco.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

PATHS = {
    "home": '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
    "devices": '<rect x="3" y="4" width="14" height="10" rx="1.5"/><path d="M7 18h6M10 14v4"/>'
               '<rect x="17.5" y="9" width="4" height="10" rx="1"/>',
    "map": '<circle cx="12" cy="12" r="2.6"/><circle cx="4.5" cy="5" r="2"/><circle cx="19.5" cy="5" r="2"/>'
           '<circle cx="4.5" cy="19" r="2"/><circle cx="19.5" cy="19" r="2"/>'
           '<path d="M6 6.5 10 10.2M18 6.5 14 10.2M6 17.5l4-3.7M18 17.5l-4-3.7"/>',
    "history": '<path d="M3.5 12a8.5 8.5 0 1 0 2.5-6"/><path d="M3 4v4h4"/><path d="M12 7.5V12l3 2"/>',
    "presence": '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.4 2.7-6 6-6s6 2.6 6 6"/>'
                '<path d="M16 5.2a3.2 3.2 0 0 1 0 5.6M18 14.4c1.8.8 3 2.9 3 5.6"/>',
    "people": '<circle cx="7" cy="8" r="2.6"/><circle cx="17" cy="8" r="2.6"/><circle cx="12" cy="6" r="2.4"/>'
              '<path d="M2.5 19c0-2.8 2-4.8 4.5-4.8M21.5 19c0-2.8-2-4.8-4.5-4.8"/><path d="M7 19c0-3 2.2-5.4 5-5.4s5 2.4 5 5.4"/>',
    "wifi": '<path d="M2.5 9a14 14 0 0 1 19 0"/><path d="M5.5 12.4a9.5 9.5 0 0 1 13 0"/>'
            '<path d="M8.6 15.7a5 5 0 0 1 6.8 0"/><circle cx="12" cy="19" r="1" fill="C"/>',
    "speed": '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4.5-5.5"/><circle cx="12" cy="17" r="1.3" fill="C"/>',
    "traffic": '<path d="M8 20V5M4 9l4-4 4 4"/><path d="M16 4v15M12 15l4 4 4-4"/>',
    "intrusion": '<path d="M12 3 4.5 6v5.5c0 4.6 3.2 8.1 7.5 9.5 4.3-1.4 7.5-4.9 7.5-9.5V6z"/>'
                 '<circle cx="11.5" cy="11.5" r="2.8"/><path d="m13.6 13.6 2.6 2.6"/>',
    "audit": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1"/>'
             '<path d="m8.5 12.5 2.3 2.3 4.7-4.8"/>',
    "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>'
            '<path d="M12 14.5v2.5"/>',
    "router": '<rect x="3" y="12" width="18" height="7" rx="2"/><path d="M7 15.5h.01M10.5 15.5h.01"/>'
              '<path d="M8 12 6.5 6M16 12l1.5-6"/><path d="M14.5 8.5a3 3 0 0 1 4.2-1.8"/>',
    "learn": '<path d="M3 6.5 12 3l9 3.5-9 3.5z"/><path d="M7 8.3V13c0 1.6 2.2 3 5 3s5-1.4 5-3V8.3"/>'
             '<path d="M21 6.5V12"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
    "scan": '<path d="M20 11a8 8 0 0 0-14.3-4.6L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.6L20 16"/>'
            '<path d="M20 20v-4h-4"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5 5"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2'
           'M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "alert": '<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.5h.01"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.5h.01"/>',
    "download": '<path d="M12 4v11M7.5 10.5 12 15l4.5-4.5"/><path d="M4.5 19.5h15"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
    "dots": '<circle cx="5" cy="12" r="1.2" fill="C"/><circle cx="12" cy="12" r="1.2" fill="C"/>'
            '<circle cx="19" cy="12" r="1.2" fill="C"/>',
    "ban": '<circle cx="12" cy="12" r="8.5"/><path d="m6 6 12 12"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
    "logo": '<path d="M12 2.8 4.5 5.8v5.7c0 4.6 3.2 8.2 7.5 9.7 4.3-1.5 7.5-5.1 7.5-9.7V5.8z"/>'
            '<path d="M8 11.3a5.6 5.6 0 0 1 8 0"/><path d="M9.8 13.4a3 3 0 0 1 4.4 0"/>'
            '<circle cx="12" cy="15.6" r=".9" fill="C"/>',
}


def svg(name: str, color: str, stroke: float = 1.8) -> str:
    body = PATHS.get(name, PATHS["info"]).replace('fill="C"', f'fill="{color}"')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, size: int = 18, ratio: float = 2.0, stroke: float = 1.8) -> QPixmap:
    from PySide6.QtSvg import QSvgRenderer

    px = QPixmap(int(size * ratio), int(size * ratio))
    px.fill(Qt.transparent)
    renderer = QSvgRenderer(QByteArray(svg(name, color, stroke).encode()))
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p, QRectF(0, 0, px.width(), px.height()))
    p.end()
    px.setDevicePixelRatio(ratio)
    return px


def icon(name: str, color: str, size: int = 18) -> QIcon:
    return QIcon(pixmap(name, color, size))


def nav_icon(name: str, color: str, selected: str = "#ffffff", size: int = 18) -> QIcon:
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size), QIcon.Normal)
    ic.addPixmap(pixmap(name, selected, size), QIcon.Selected)
    ic.addPixmap(pixmap(name, selected, size), QIcon.Active)
    return ic
