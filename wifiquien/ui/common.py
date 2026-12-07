"""Piezas comunes de la interfaz: hilos, tarjetas, cabeceras, botones y etiquetas de estado."""

from __future__ import annotations

import ipaddress

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor, QCursor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from wifiquien.i18n import t
from wifiquien.ui import theme


# ------------------------------------------------------------------ hilos
class _Worker(QObject):
    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)

    def __init__(self, fn, *args, with_progress: bool = False):
        super().__init__()
        self.fn, self.args, self.with_progress = fn, args, with_progress

    def run(self) -> None:
        try:
            if self.with_progress:
                result = self.fn(*self.args, progress=lambda d, n: self.progress.emit(d, n))
            else:
                result = self.fn(*self.args)
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc) or exc.__class__.__name__)


class _Relay(QObject):
    """Vive en el hilo de la ventana: los resultados siempre se procesan ahí
    (SQLite y Qt no se pueden usar desde el hilo de trabajo)."""

    def __init__(self, owner, on_done, on_fail, on_progress):
        super().__init__(owner)
        self.on_done, self.on_fail, self.on_progress = on_done, on_fail, on_progress

    @Slot(object)
    def done(self, result) -> None:
        self.on_done(result)
        self.deleteLater()

    @Slot(str)
    def fail(self, msg: str) -> None:
        if self.on_fail:
            self.on_fail(msg)
        self.deleteLater()

    @Slot(int, int)
    def progress(self, d: int, n: int) -> None:
        if self.on_progress:
            self.on_progress(d, n)


_running: set[QThread] = set()


def run_in_thread(owner: QObject, fn, *args, on_done, on_fail=None, on_progress=None) -> QThread:
    """Ejecuta fn(*args) en segundo plano y llama a on_done(resultado) en el hilo de la ventana."""
    thread = QThread(owner)
    worker = _Worker(fn, *args, with_progress=on_progress is not None)
    relay = _Relay(owner, on_done, on_fail, on_progress)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.finished.connect(relay.done)
    worker.failed.connect(relay.fail)
    worker.progress.connect(relay.progress)
    worker.finished.connect(thread.quit)
    worker.failed.connect(thread.quit)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(lambda: _running.discard(thread))
    thread._worker = worker  # que no lo recoja el recolector de basura
    _running.add(thread)
    thread.start()
    return thread


def wait_all_threads(ms: int = 3000) -> None:
    for th in list(_running):
        th.quit()
        th.wait(ms)


# ------------------------------------------------------------------ utilidades
def ip_key(ip: str | None) -> int:
    try:
        return int(ipaddress.IPv4Address(ip or "0.0.0.0"))
    except ValueError:
        return 0


class SortItem(QTableWidgetItem):
    """Ordena por la clave guardada en UserRole+1 (IP numérica, estado...)."""

    def __lt__(self, other: QTableWidgetItem) -> bool:
        a, b = self.data(Qt.UserRole + 1), other.data(Qt.UserRole + 1)
        if a is not None and b is not None:
            try:
                return a < b
            except TypeError:
                return str(a) < str(b)
        # sin clave en alguna de las dos: por texto (llamar a super() aquí entra en bucle infinito en PySide6)
        return self.text().lower() < other.text().lower()


def label(text: str = "", role: str | None = None, wrap: bool = False, selectable: bool = False) -> QLabel:
    lbl = QLabel(text)
    if role:
        lbl.setObjectName(role)
    lbl.setWordWrap(wrap)
    if selectable:
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl


def button(text: str, kind: str | None = None, on_click=None, tooltip: str | None = None) -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    b.setCursor(QCursor(Qt.PointingHandCursor))
    if on_click:
        b.clicked.connect(on_click)
    if tooltip:
        b.setToolTip(tooltip)
    return b


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()            # que desaparezca ya, no al procesar el borrado
            w.setParent(None)
            w.deleteLater()
        elif item.layout():
            clear_layout(item.layout())
            item.layout().deleteLater()


class Card(QFrame):
    """Tarjeta blanca con bordes redondeados. Opcionalmente con título y clic."""

    clicked = Signal()

    def __init__(self, title: str | None = None, subtitle: str | None = None, clickable: bool = False,
                 margins: int = 16, spacing: int = 8):
        super().__init__()
        self.setObjectName("card")
        self.setProperty("clickable", "true" if clickable else "false")
        if clickable:
            self.setCursor(QCursor(Qt.PointingHandCursor))
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(margins, margins, margins, margins)
        self.body.setSpacing(spacing)
        if title:
            self.title_label = label(title, "h3")
            self.body.addWidget(self.title_label)
        if subtitle:
            self.body.addWidget(label(subtitle, "small", wrap=True))

    def add(self, widget_or_layout, stretch: int = 0):
        if isinstance(widget_or_layout, QWidget):
            self.body.addWidget(widget_or_layout, stretch)
        else:
            self.body.addLayout(widget_or_layout, stretch)
        return widget_or_layout

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self.property("clickable") == "true" and event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class Pill(QLabel):
    """Etiqueta de estado redondeada: Bien / Revisar / Riesgo..."""

    def __init__(self, level: str = "info", text: str | None = None):
        super().__init__()
        self.set(level, text)

    def set(self, level: str, text: str | None = None) -> None:
        color, soft, default = theme.LEVELS.get(level, theme.LEVELS["info"])
        self.setText(t(text or default))
        self.setStyleSheet(f"background:{soft}; color:{color}; border-radius:10px; padding:2px 10px;"
                           "font-weight:600; font-size:8.8pt;")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class StatCard(Card):
    """Tarjeta del panel de inicio: icono, título, cifra grande, frase y estado."""

    def __init__(self, icon: str, title: str):
        super().__init__(clickable=True, margins=16, spacing=4)
        top = QHBoxLayout()
        from wifiquien.ui import icons

        ic = label()
        if icon in icons.PATHS:
            ic.setPixmap(icons.pixmap(icon, theme.ACCENT, 18))
        else:
            ic.setText(icon)
            ic.setStyleSheet("font-size:15pt;")
        top.addWidget(ic)
        top.addSpacing(2)
        top.addWidget(label(t(title).upper(), "eyebrow"))
        top.addStretch()
        self.pill = Pill("info", "—")
        top.addWidget(self.pill)
        self.add(top)
        self.value = label("—", "metric")
        self.add(self.value)
        self.detail = label("", "small", wrap=True)
        self.detail.setMinimumHeight(30)
        self.detail.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.add(self.detail)
        self.setMinimumHeight(118)

    def update_card(self, value: str, detail: str, level: str, pill_text: str | None = None) -> None:
        self.value.setText(value)
        self.detail.setText(detail)
        self.pill.set(level, pill_text)
        color = theme.LEVELS.get(level, theme.LEVELS["info"])[0]
        self.value.setStyleSheet(f"color:{color if level in ('riesgo', 'ojo') else theme.TEXT};")


class PageHeader(QWidget):
    """Título de página, explicación de una línea y hueco para botones a la derecha."""

    def __init__(self, title: str, description: str = ""):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 4)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = label(t(title), "h1")
        text.addWidget(self.title)
        self.description = label(t(description), "muted", wrap=True)
        if description:
            text.addWidget(self.description)
        lay.addLayout(text, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        lay.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> QWidget:
        self.actions.addWidget(widget, 0, Qt.AlignBottom)
        return widget


class Notice(QFrame):
    """Aviso de color suave (privacidad, consejos...)."""

    def __init__(self, text: str, level: str = "info", icon: str = "ℹ️"):
        super().__init__()
        self.setObjectName("soft")
        color, soft, _ = theme.LEVELS.get(level, theme.LEVELS["info"])
        self.setStyleSheet(f"QFrame#soft {{ background:{soft}; border:1px solid {soft}; border-radius:8px; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        ic = label(icon)
        ic.setAlignment(Qt.AlignTop)
        lay.addWidget(ic)
        self.text = label(text, wrap=True)
        self.text.setStyleSheet(f"color:{theme.TEXT};")
        self.text.setTextFormat(Qt.RichText)
        self.text.setOpenExternalLinks(True)
        lay.addWidget(self.text, 1)


class EmptyState(QWidget):
    def __init__(self, icon: str, title: str, text: str = ""):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        ic = label(icon)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet("font-size:34pt;")
        lay.addWidget(ic)
        tl = label(t(title), "h2")
        tl.setAlignment(Qt.AlignCenter)
        lay.addWidget(tl)
        if text:
            tx = label(t(text), "muted", wrap=True)
            tx.setAlignment(Qt.AlignCenter)
            tx.setMaximumWidth(460)
            lay.addWidget(tx, 0, Qt.AlignHCenter)


class StatusRow(QFrame):
    """Fila de resultado: barra de color a la izquierda, título, estado y explicación."""

    def __init__(self, level: str, title: str, text: str = "", extra: str = ""):
        super().__init__()
        color, _soft, _ = theme.LEVELS.get(level, theme.LEVELS["info"])
        self.setObjectName("card")
        self.setStyleSheet(f"QFrame#card {{ background:{theme.SURFACE}; border:1px solid {theme.BORDER};"
                           f"border-left:4px solid {color}; border-radius:8px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)
        top = QHBoxLayout()
        if title:
            top.addWidget(label(title, "h3", wrap=True), 1)
        else:  # sin título: el texto va en la misma línea que el estado
            top.addWidget(label(text, wrap=True, selectable=True), 1)
        pill = Pill(level)
        top.addWidget(pill, 0, Qt.AlignTop)
        lay.addLayout(top)
        if text and title:
            body = label(text, wrap=True, selectable=True)
            lay.addWidget(body)
        if extra:
            ex = label(extra, "small", wrap=True, selectable=True)
            lay.addWidget(ex)


def scroll_page(inner: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(inner)
    return area


class Page(QWidget):
    """Página con desplazamiento vertical y márgenes cómodos."""

    def __init__(self, title: str, description: str = "", scroll: bool = True):
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        inner.setObjectName("page")
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(28, 22, 28, 22)
        self.lay.setSpacing(14)
        self.header = PageHeader(title, description)
        self.lay.addWidget(self.header)
        if scroll:
            outer.addWidget(scroll_page(inner))
        else:
            outer.addWidget(inner)

    def retranslate(self) -> None:
        pass


def colored_item(text: str, level: str | None = None, sort_key=None) -> SortItem:
    item = SortItem(text)
    if level:
        item.setForeground(QColor(theme.LEVELS[level][0]))
    if sort_key is not None:
        item.setData(Qt.UserRole + 1, sort_key)
    return item


SEVERITY_TEXT = {"info": "Informativa", "baja": "Baja", "media": "Media", "alta": "Alta", "critica": "Crítica"}


class SeverityPill(QLabel):
    """Etiqueta de gravedad (informativa, baja, media, alta, crítica)."""

    def __init__(self, severity: str = "info", text: str | None = None):
        super().__init__()
        self.set(severity, text)

    def set(self, severity: str, text: str | None = None) -> None:
        color, soft = theme.SEVERITY.get(severity, theme.SEVERITY["info"])
        self.setText(t(text or SEVERITY_TEXT.get(severity, severity)))
        self.setStyleSheet(f"background:{soft}; color:{color}; border-radius:9px; padding:2px 9px;"
                           "font-weight:700; font-size:8.3pt;")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


def severity_item(severity: str) -> SortItem:
    from wifiquien.alerts import SEVERITIES

    item = SortItem("●  " + t(SEVERITY_TEXT.get(severity, severity)))
    color = theme.SEVERITY.get(severity, theme.SEVERITY["info"])
    item.setForeground(QColor(color[1] if severity == "critica" else color[0]))
    item.setData(Qt.UserRole + 1, SEVERITIES.index(severity) if severity in SEVERITIES else 0)
    return item


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    return line


class ScoreRing(QWidget):
    """Anillo con la puntuación de seguridad (0-100)."""

    def __init__(self, size: int = 132):
        super().__init__()
        self.score: int | None = None
        self.setFixedSize(size, size)

    def set_score(self, score: int | None) -> None:
        self.score = score
        self.update()

    def color(self) -> str:
        if self.score is None:
            return theme.FAINT
        return theme.ACCENT if self.score >= 75 else theme.WARN if self.score >= 50 else theme.DANGER

    def paintEvent(self, _e) -> None:  # noqa: N802
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QFont, QPainter, QPen

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(9, 9, self.width() - 18, self.height() - 18)
        p.setPen(QPen(QColor(theme.NEUTRAL_SOFT), 11, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 0, 360 * 16)
        if self.score is not None:
            p.setPen(QPen(QColor(self.color()), 11, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, int(-360 * 16 * self.score / 100))
        p.setPen(QColor(theme.TEXT))
        p.setFont(QFont(theme.FONT, int(self.width() / 5.2), QFont.DemiBold))
        p.drawText(self.rect().adjusted(0, -8, 0, -8), Qt.AlignCenter, "—" if self.score is None else str(self.score))
        p.setPen(QColor(theme.MUTED))
        p.setFont(QFont(theme.FONT, 8))
        p.drawText(self.rect().adjusted(0, 34, 0, 34), Qt.AlignCenter, "/ 100")
