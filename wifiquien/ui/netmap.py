"""Mapa de la red: Internet arriba, el router en el centro y los aparatos alrededor.

Es un dibujo para entender la red de un vistazo (y para explicarla en clase), no un
mapa físico: todos los aparatos de una red doméstica cuelgan del router.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem, QGraphicsScene, QGraphicsSimpleTextItem,
    QGraphicsView,
)

from wifiquien import classify
from wifiquien.ui import theme

NODE = 46          # diámetro de un aparato
ROUTER = 74


def _status_color(d) -> str:
    if not getattr(d, "online", True):
        return theme.FAINT
    if d.is_new:
        return theme.DANGER
    if d.is_camera or not d.known:
        return theme.WARN
    return theme.ACCENT


class _Node(QGraphicsEllipseItem):
    def __init__(self, x: float, y: float, size: float, fill: str, border: str, emoji: str, name: str,
                 tooltip: str, on_click=None, key: str | None = None, bold: bool = False):
        super().__init__(-size / 2, -size / 2, size, size)
        self.setPos(x, y)
        self.setBrush(QBrush(QColor(fill)))
        self.setPen(QPen(QColor(border), 3 if bold else 2.4))
        self.setToolTip(tooltip)
        self.setZValue(2)
        self.setAcceptHoverEvents(True)
        self.on_click, self.key = on_click, key
        if on_click:
            self.setCursor(Qt.PointingHandCursor)
        icon = QGraphicsSimpleTextItem(emoji, self)
        icon.setFont(QFont("Segoe UI Emoji", int(size * 0.36)))
        r = icon.boundingRect()
        icon.setPos(-r.width() / 2, -r.height() / 2)
        text = QGraphicsSimpleTextItem(name, self)
        f = QFont(theme.FONT, 8)
        f.setBold(bold)
        text.setFont(f)
        text.setBrush(QColor(theme.TEXT))
        tr = text.boundingRect()
        text.setPos(-tr.width() / 2, size / 2 + 4)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802
        self.setScale(1.08)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802
        self.setScale(1.0)
        super().hoverLeaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self.on_click and self.key and event.button() == Qt.LeftButton:
            self.on_click(self.key)
        super().mouseReleaseEvent(event)


def _short(name: str, n: int = 16) -> str:
    return name if len(name) <= n else name[: n - 1] + "…"


class NetworkMap(QGraphicsView):
    def __init__(self, on_click=None):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.on_click = on_click
        self.setMinimumHeight(420)

    def draw(self, devices, group_by_room: bool = False, network: str = "", own_link: str = "No determinado") -> None:
        sc = self.scene()
        sc.clear()
        gateway = next((d for d in devices if d.is_gateway), None)
        others = [d for d in devices if d is not gateway]

        # Internet
        inet = _Node(0, -230 if others else -150, 54, theme.NEUTRAL_SOFT, theme.FAINT, "🌐", "Internet",
                     "Internet: lo que hay fuera de tu casa")
        sc.addItem(inet)
        line = QGraphicsLineItem(0, inet.y() + 27, 0, -ROUTER / 2)
        line.setPen(QPen(QColor(theme.FAINT), 2, Qt.DashLine))
        sc.addItem(line)

        # router
        gw_name = (gateway.display_name if gateway else "Router")
        gw_tip = (f"{gw_name}\nIP {gateway.ip}\nMAC {gateway.mac}\n{gateway.vendor or ''}" if gateway
                  else "Router (no encontrado en el escaneo)")
        sc.addItem(_Node(0, 0, ROUTER, theme.ACCENT_SOFT, theme.ACCENT, "📡", _short(gw_name, 20), gw_tip,
                         self.on_click, gateway.key if gateway else None, bold=True))

        if not others:
            self._fit()
            return

        # orden: por habitación (si se agrupa) y luego por tipo, para que lo parecido quede junto
        def room_of(d):
            return (d.room or "Sin habitación") if group_by_room else ""

        others.sort(key=lambda d: (room_of(d) == "Sin habitación", room_of(d).lower(),
                                   d.device_type, d.display_name.lower()))
        groups: list[tuple[str, list]] = []
        for d in others:
            if groups and groups[-1][0] == room_of(d):
                groups[-1][1].append(d)
            else:
                groups.append((room_of(d), [d]))

        n = len(others)
        per_ring = 14
        rings = math.ceil(n / per_ring)
        base_r = 190
        gap = 0.35 if group_by_room and len(groups) > 1 else 0.0   # hueco entre habitaciones (radianes)
        total_gap = gap * len(groups)
        # arco disponible: dejamos libre la zona de arriba (donde está Internet)
        arc_start, arc_len = math.radians(-60), math.radians(300) - total_gap
        idx = 0
        angle = arc_start
        for room, members in groups:
            first_angle = None
            for d in members:
                ring = idx % rings
                r = base_r + ring * 95
                step = arc_len / max(1, n - 1) if n > 1 else 0
                a = angle
                x, y = r * math.cos(a), r * math.sin(a)
                if first_angle is None:
                    first_angle = a
                line = QGraphicsLineItem(0, 0, x, y)
                online = getattr(d, "online", True)
                pen = QPen(QColor(theme.LINK_LINE if online else theme.FAINT), 2.0 if d.is_self else 1.4)
                if not online:
                    pen.setStyle(Qt.DotLine)
                line.setPen(pen)
                line.setZValue(0)
                sc.addItem(line)
                color = _status_color(d)
                state = "NUEVO" if d.is_new else ("conocido" if d.known else "desconocido")
                activity = "conectado" if online else f"desconectado (visto {d.seen_ago})"
                state += f" · {activity}\nConexión: " + (own_link if d.is_self else "no determinable desde fuera")
                tip = (f"{d.display_name}  ({classify.label(d.device_type)})\nIP {d.ip}\nMAC {d.mac or '—'}\n"
                       f"{d.vendor or ''}\nEstado: {state}" + (f"\nHabitación: {d.room}" if d.room else ""))
                sc.addItem(_Node(x, y, NODE, theme.SURFACE, color, classify.icon(d.device_type),
                                 _short(d.display_name if d.display_name != "Sin nombre"
                                        else (d.vendor or d.ip or "?")),
                                 tip, self.on_click, d.key))
                idx += 1
                angle += step
            if group_by_room and room:
                mid = (first_angle + angle - (arc_len / max(1, n - 1) if n > 1 else 0)) / 2
                lr = base_r + (rings - 1) * 95 + 78
                lab = QGraphicsSimpleTextItem(room.upper())
                f = QFont(theme.FONT, 8)
                f.setBold(True)
                lab.setFont(f)
                lab.setBrush(QColor(theme.MUTED))
                br = lab.boundingRect()
                lab.setPos(lr * math.cos(mid) - br.width() / 2, lr * math.sin(mid) - br.height() / 2)
                sc.addItem(lab)
            angle += gap
        self._fit()

    def _fit(self) -> None:
        rect = self.scene().itemsBoundingRect().adjusted(-40, -30, 40, 40)
        self.scene().setSceneRect(rect)
        self.fitInView(rect, Qt.KeepAspectRatio)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.scene().items():
            self.fitInView(self.scene().sceneRect(), Qt.KeepAspectRatio)

    def wheelEvent(self, event) -> None:  # noqa: N802
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
