"""Dibuja el icono de WifiQuién (ondas wifi + lupa) y lo guarda como packaging/wifiquien.ico."""

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

ACCENT = QColor("#14a39a")
OUT = Path(__file__).with_name("wifiquien.ico")


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256

    # fondo redondeado
    p.setPen(Qt.NoPen)
    p.setBrush(ACCENT)
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 52 * s, 52 * s)

    # ondas wifi
    pen = QPen(Qt.white, 20 * s, Qt.SolidLine, Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    cx, cy = 112 * s, 150 * s
    for r in (34, 66, 98):
        rr = r * s
        p.drawArc(QRectF(cx - rr, cy - rr, 2 * rr, 2 * rr), 45 * 16, 90 * 16)
    p.setPen(Qt.NoPen)
    p.setBrush(Qt.white)
    p.drawEllipse(QPointF(cx, cy), 13 * s, 13 * s)

    # lupa
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(Qt.white, 16 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawEllipse(QPointF(176 * s, 176 * s), 30 * s, 30 * s)
    p.setPen(QPen(Qt.white, 22 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(198 * s, 198 * s), QPointF(222 * s, 222 * s))
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    if not draw(256).save(str(OUT), "ICO"):
        raise SystemExit("No se pudo guardar el icono")
    draw(256).save(str(OUT.with_suffix(".png")), "PNG")
    print(OUT)
