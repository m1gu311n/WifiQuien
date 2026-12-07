"""Gráficas sencillas dibujadas a mano (sin QtCharts, para que el .exe pese menos)."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from wifiquien.ui import theme


class LineChart(QWidget):
    """Gráfica de líneas en el tiempo. series: [(nombre, color, [(datetime, valor|None), ...])].

    Un valor None corta la línea (sin respuesta) y se marca con una raya roja abajo.
    """

    def __init__(self, unit: str = "ms", empty_text: str = "Todavía no hay datos", fmt=None,
                 min_y: float = 10.0, fill: bool = False, axis_width: int = 52):
        super().__init__()
        self.unit = unit
        self.fmt = fmt or (lambda v: f"{v:.0f} {self.unit}")
        self.min_y = min_y
        self.fill = fill
        self.axis_width = axis_width
        self.empty_text = empty_text
        self.series: list[tuple[str, str, list[tuple[datetime, float | None]]]] = []
        self.setMinimumHeight(230)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self._plot = QRectF()
        self._range = (None, None, 0.0)

    def set_series(self, series) -> None:
        self.series = series
        self.update()

    def _bounds(self):
        pts = [(x, y) for _, _, s in self.series for x, y in s]
        if not pts:
            return None
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts if p[1] is not None]
        x0, x1 = min(xs), max(xs)
        if x0 == x1:
            x1 = datetime.fromtimestamp(x0.timestamp() + 60)
        ymax = max(ys) if ys else 10
        ymax = max(self.min_y, ymax * 1.15)
        return x0, x1, ymax

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(self.axis_width, 14, -16, -42)
        self._plot = QRectF(rect)
        small = QFont(theme.FONT, 8)
        p.setFont(small)
        bounds = self._bounds()
        if not bounds:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, self.empty_text)
            return
        x0, x1, ymax = bounds
        self._range = (x0, x1, ymax)
        span = (x1 - x0).total_seconds()

        def px(x: datetime) -> float:
            return rect.left() + (x - x0).total_seconds() / span * rect.width()

        def py(y: float) -> float:
            return rect.bottom() - y / ymax * rect.height()

        # rejilla
        grid = QPen(QColor(theme.CHART_GRID))
        p.setPen(grid)
        for i in range(5):
            y = rect.bottom() - i * rect.height() / 4
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(0, y - 8, rect.left() - 8, 16), Qt.AlignRight | Qt.AlignVCenter,
                       self.fmt(ymax * i / 4))
            p.setPen(grid)
        # eje X: 5 marcas de hora
        p.setPen(QColor(theme.MUTED))
        fmt = "%H:%M" if span <= 36 * 3600 else "%d/%m"
        for i in range(5):
            x = datetime.fromtimestamp(x0.timestamp() + span * i / 4)
            xx = px(x)
            p.drawText(QRectF(xx - 30, rect.bottom() + 6, 60, 16), Qt.AlignCenter, x.strftime(fmt))

        # series
        for _name, color, pts in self.series:
            pen = QPen(QColor(color), 2)
            p.setPen(pen)
            path = QPainterPath()
            started = False
            for x, y in pts:
                if y is None:
                    started = False
                    p.save()
                    p.setPen(QPen(QColor(theme.DANGER), 3))
                    p.drawLine(QPointF(px(x), rect.bottom() - 1), QPointF(px(x), rect.bottom() - 7))
                    p.restore()
                    continue
                pt = QPointF(px(x), py(min(y, ymax)))
                if started:
                    path.lineTo(pt)
                else:
                    path.moveTo(pt)
                    started = True
            if self.fill and pts:
                area = QPainterPath(path)
                valid = [x for x, y in pts if y is not None]
                if valid:
                    area.lineTo(QPointF(px(valid[-1]), rect.bottom()))
                    area.lineTo(QPointF(px(valid[0]), rect.bottom()))
                    area.closeSubpath()
                    c = QColor(color)
                    c.setAlpha(38)
                    p.setPen(Qt.NoPen)
                    p.fillPath(area, c)
            p.setPen(pen)
            p.drawPath(path)
            if len([1 for _, y in pts if y is not None]) <= 30:
                p.setBrush(QColor(color))
                for x, y in pts:
                    if y is not None:
                        p.drawEllipse(QPointF(px(x), py(min(y, ymax))), 2.5, 2.5)
                p.setBrush(Qt.NoBrush)

        # leyenda
        lx = rect.left()
        ly = self.height() - 14
        for name, color, _ in self.series:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(lx, ly - 5, 14, 4), 2, 2)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QPointF(lx + 20, ly), name)
            lx += 26 + p.fontMetrics().horizontalAdvance(name) + 16
        if any(y is None for _, _, pts in self.series for _x, y in pts):
            p.setPen(QColor(theme.MUTED))
            p.drawText(QPointF(lx, ly), "│ raya roja = sin respuesta")

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        x0, x1, _ = self._range
        if not x0 or not self._plot.contains(event.position()):
            return
        frac = (event.position().x() - self._plot.left()) / self._plot.width()
        target = x0.timestamp() + frac * (x1 - x0).total_seconds()
        lines = []
        for name, _c, pts in self.series:
            if not pts:
                continue
            x, y = min(pts, key=lambda pt: abs(pt[0].timestamp() - target))
            lines.append(f"{name}: {'sin respuesta' if y is None else self.fmt(y)}")
            when = x.strftime("%d/%m %H:%M")
        if lines:
            QToolTip.showText(event.globalPosition().toPoint(), when + "\n" + "\n".join(lines), self)


class BarChart(QWidget):
    """Barras verticales sencillas: [(etiqueta, valor, destacada)]."""

    def __init__(self, empty_text: str = "Sin datos"):
        super().__init__()
        self.bars: list[tuple[str, float, bool]] = []
        self.empty_text = empty_text
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def set_bars(self, bars) -> None:
        self.bars = bars
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(QFont(theme.FONT, 8))
        rect = self.rect().adjusted(10, 18, -10, -22)
        if not self.bars:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, self.empty_text)
            return
        vmax = max(1.0, max(v for _, v, _ in self.bars))
        n = len(self.bars)
        slot = rect.width() / n
        bw = max(6.0, min(34.0, slot * 0.62))
        for i, (lab, v, hl) in enumerate(self.bars):
            cx = rect.left() + slot * (i + 0.5)
            h = v / vmax * rect.height()
            color = QColor(theme.ACCENT if hl else theme.CHART_BAR)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(cx - bw / 2, rect.bottom() - h, bw, max(h, 2)), 3, 3)
            p.setPen(QColor(theme.TEXT if hl else theme.MUTED))
            p.drawText(QRectF(cx - slot / 2, rect.bottom() + 4, slot, 16), Qt.AlignCenter, lab)
            if v:
                p.drawText(QRectF(cx - slot / 2, rect.bottom() - h - 16, slot, 14), Qt.AlignCenter, f"{v:g}")
