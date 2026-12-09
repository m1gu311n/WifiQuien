"""Interfaz del minijuego «Carrera de paquetes» (la lógica está en wifiquien/game.py)."""

from __future__ import annotations

import html
import time
from typing import TYPE_CHECKING

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from wifiquien.game import LIVES, MIN_GAP, RouterGame
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import Card, Notice, button, clear_layout, label

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

RECORD_KEY = "minijuego_record"


class _Lane(QWidget):
    """Dibuja la cinta de paquetes que van hacia el router."""

    def __init__(self, owner: "PacketGame"):
        super().__init__()
        self.owner = owner
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _ev) -> None:  # noqa: N802
        g = self.owner.game
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        dark = theme.is_dark() if hasattr(theme, "is_dark") else False
        p.fillRect(self.rect(), QColor("#11202b" if dark else "#eef3f6"))
        router_w = 120
        lane = QRectF(20, h / 2 - 34, w - router_w - 50, 68)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1d3443" if dark else "#dbe5ec"))
        p.drawRoundedRect(lane, 12, 12)
        # zona de peligro cerca del router
        danger = QRectF(lane.right() - lane.width() * 0.18, lane.top(), lane.width() * 0.18, lane.height())
        p.setBrush(QColor(201, 60, 60, 45))
        p.drawRoundedRect(danger, 12, 12)
        # router
        rbox = QRectF(w - router_w - 20, h / 2 - 50, router_w, 100)
        p.setBrush(QColor(theme.ACCENT))
        p.drawRoundedRect(rbox, 14, 14)
        p.setPen(QColor("white"))
        f = QFont(self.font())
        f.setBold(True)
        f.setPointSize(11)
        p.setFont(f)
        p.drawText(rbox, Qt.AlignCenter, t("TÚ\n(router)"))
        # paquetes
        f.setPointSize(10)
        p.setFont(f)
        # ancho del paquete calculado para que, con la distancia mínima entre paquetes, nunca se pisen
        pw = min(150.0, (lane.width() - 12) * MIN_GAP / (1 + MIN_GAP) - 6)
        ph = 46
        for i, pk in enumerate(g.packets):
            x = lane.left() + 6 + (lane.width() - pw - 12) * min(pk.progress, 1.0)
            y = lane.center().y() - ph / 2
            box = QRectF(x, y, pw, ph)
            head = i == 0
            urgent = pk.progress > 0.82
            p.setPen(QPen(QColor("#c93c3c" if urgent else theme.ACCENT), 3 if head else 1))
            p.setBrush(QColor("#fff7e6" if head else ("#24313b" if dark else "white")))
            p.drawRoundedRect(box, 10, 10)
            p.setPen(QColor("#1a2430" if head or not dark else "#d8e2ea"))
            p.drawText(box, Qt.AlignCenter, ("▶ " if head else "") + pk.dst)
        if g.paused and not g.game_over:
            p.fillRect(self.rect(), QColor(0, 0, 0, 120))
            f.setPointSize(18)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(self.rect(), Qt.AlignCenter, t("¡Nivel") + f" {g.level}!\n"
                       + t("Tabla de rutas nueva: léela antes de enviar."))
        elif g.game_over:
            p.fillRect(self.rect(), QColor(0, 0, 0, 130))
            f.setPointSize(18)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(self.rect(), Qt.AlignCenter, t("Fin de la partida") + f"\n{g.score} " + t("puntos"))
        elif not self.owner.running:
            p.fillRect(self.rect(), QColor(0, 0, 0, 70))
            f.setPointSize(14)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(self.rect(), Qt.AlignCenter, t("Pulsa «Jugar» (o la barra espaciadora)"))
        p.end()


class PacketGame(QWidget):
    def __init__(self, main: "MainWindow | None" = None, seed: int | None = None):
        super().__init__()
        self.main = main
        self.seed = seed
        self.game = RouterGame(seed=seed)
        self.running = False
        self._last = time.monotonic()
        self._record: int | None = None        # récord en memoria: no leer la base de datos en cada fotograma
        self.setFocusPolicy(Qt.StrongFocus)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(Notice(t("¿Aún no te apetece el laboratorio? Calienta aquí. <b>Tú eres el router</b>: llegan "
                               "paquetes y tienes que mandar cada uno por la interfaz correcta de la tabla de rutas "
                               "antes de que se escape. Gana la ruta con el <b>prefijo más largo</b>; si no coincide "
                               "ninguna, la ruta por defecto. Teclas 1–5 o clic en las interfaces."), "info", "🎮"))
        top = QHBoxLayout()
        self.hud = label("", "h3")
        top.addWidget(self.hud, 1)
        self.b_play = button(t("Jugar"), "primary", self.toggle)
        self.b_play.setFocusPolicy(Qt.NoFocus)   # el teclado se queda en el juego (espacio = pausa)
        top.addWidget(self.b_play)
        b_new = button(t("Nueva partida"), None, self.new_game)
        b_new.setFocusPolicy(Qt.NoFocus)
        top.addWidget(b_new)
        lay.addLayout(top)
        self.lane = _Lane(self)
        lay.addWidget(self.lane)
        table = Card(t("Tabla de rutas"), t("Elige por dónde sale el paquete marcado con ▶."))
        self.routes_row = QHBoxLayout()
        table.add(self.routes_row)
        lay.addWidget(table)
        self.feedback = label("", wrap=True)
        lay.addWidget(self.feedback)
        lay.addStretch()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        self._build_routes()
        self._update_hud()

    # ----------------------------------------------------------------------------------------- estado
    def record(self) -> int:
        if self._record is None:
            try:
                self._record = int(self.main.store.get_setting(RECORD_KEY, "0") or 0) if self.main else 0
            except (TypeError, ValueError):
                self._record = 0
        return self._record

    def _save_record(self) -> None:
        if self.game.score > self.record():
            self._record = self.game.score
            if self.main is not None:
                self.main.store.set_setting(RECORD_KEY, str(self.game.score))

    def _build_routes(self) -> None:
        clear_layout(self.routes_row)
        self.route_buttons = []
        for i, rt in enumerate(self.game.routes, 1):
            b = button(f"{i} · {rt.iface}\n{rt.label}", None, lambda _=False, iface=rt.iface: self.send(iface))
            b.setMinimumHeight(56)
            b.setFocusPolicy(Qt.NoFocus)          # si no, el espacio «pulsaría» el último botón usado
            self.routes_row.addWidget(b, 1)
            self.route_buttons.append(b)
        self._shown_level = self.game.level

    def _update_hud(self) -> None:
        g = self.game
        hearts = "❤" * max(g.lives, 0) + "♡" * (LIVES - max(g.lives, 0))
        self.hud.setText(f"{t('Nivel')} {g.level} · {g.score} {t('puntos')} · {hearts} · "
                         f"{t('racha')} {g.streak} · {t('récord')} {max(self.record(), g.score)}"
                         + (f" · {t('faltan')} {g.to_next_level} {t('para subir')}" if not g.game_over else ""))

    # --------------------------------------------------------------------------------------- acciones
    def toggle(self) -> None:
        if self.game.game_over:
            self.new_game()
        self.running = not self.running
        self.b_play.setText(t("Pausa") if self.running else t("Jugar"))
        self._last = time.monotonic()
        if self.running:
            self.timer.start()
            self.setFocus(Qt.OtherFocusReason)
        else:
            self.timer.stop()
        self.lane.update()

    def new_game(self) -> None:
        self.timer.stop()
        self.running = False
        self.game = RouterGame(seed=self.seed)
        self.b_play.setText(t("Jugar"))
        self.feedback.setText("")
        self._build_routes()
        self._update_hud()
        self.lane.update()

    def send(self, iface: str) -> None:
        if not self.running or self.game.game_over:
            return
        out = self.game.route(iface)
        if out:
            self._show(out)
        self._after_change()

    def _show(self, out) -> None:
        color = theme.ACCENT if out.ok else theme.DANGER
        head = (f"✅ +{out.points}" if out.ok else "❌")
        self.feedback.setText(f"<span style='color:{color}; font-weight:600'>{head}</span> {html.escape(out.reason)}")

    def _after_change(self) -> None:
        if self.game.level != self._shown_level:
            self._build_routes()
            self.feedback.setText(self.feedback.text() + "<br><b>" + t("¡Nivel") + f" {self.game.level}! "
                                  + t("Tabla de rutas nueva: léela antes de enviar.") + "</b>")
        if self.game.game_over:
            self.timer.stop()
            self.running = False
            self.b_play.setText(t("Otra partida"))
            self._save_record()
        self._update_hud()
        self.lane.update()

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(now - self._last, 0.25)
        self._last = now
        lost = self.game.tick(dt)
        if lost:
            self._show(lost[-1])
        self._after_change()

    def keyPressEvent(self, ev) -> None:  # noqa: N802
        if ev.key() == Qt.Key_Space:
            self.toggle()
            return
        n = ev.key() - Qt.Key_1
        if 0 <= n < len(self.game.routes):
            self.send(self.game.routes[n].iface)
            return
        super().keyPressEvent(ev)

    def hideEvent(self, ev) -> None:  # noqa: N802
        if self.running:          # no seguir jugando si se cambia de pestaña
            self.toggle()
        super().hideEvent(ev)
