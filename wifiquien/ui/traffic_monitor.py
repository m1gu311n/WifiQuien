"""Muestreo del tráfico en segundo plano para la ventana.

Cada pocos segundos lee los contadores de este equipo (en el hilo de la ventana: es una llamada
al sistema de microsegundos) y los del router (en un hilo aparte: es una petición HTTP a la red
local). Guarda una ventana corta en memoria para las gráficas en tiempo real y vuelca lo medido
a SQLite una vez por minuto para el histórico.
"""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QObject, QTimer, Signal

from wifiquien import traffic
from wifiquien.ui.common import run_in_thread

SAMPLE_MS = 5000
FLUSH_EVERY = 12          # muestras (= 1 minuto)
LIVE_POINTS = 120         # 10 minutos en memoria


class TrafficMonitor(QObject):
    updated = Signal()

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.router = None
        self.last: dict[str, traffic.Sample | None] = {traffic.LOCAL: None, traffic.INTERNET: None}
        self.live: dict[str, deque] = {s: deque(maxlen=LIVE_POINTS) for s in self.last}
        self.current: dict[str, traffic.Delta | None] = {s: None for s in self.last}
        self.pending: dict[str, list[int | float]] = {s: [0, 0, 0.0] for s in self.last}
        self._ticks = 0
        self._router_busy = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    @property
    def router_error(self) -> str | None:
        return self.router.error if self.router else None

    def start(self) -> None:
        if not self.timer.isActive():
            self.timer.start(SAMPLE_MS)
            self.tick()

    def stop(self) -> None:
        self.timer.stop()
        self.flush()

    def reset_network(self) -> None:
        self.flush()
        self.router = None
        self.last = {s: None for s in self.last}
        for q in self.live.values():
            q.clear()

    def tick(self) -> None:
        local = self.main.local
        if local is None:
            return
        self._accept(traffic.LOCAL, traffic.read_local(local.mac, local.interface))
        if self.router is None:
            self.router = traffic.RouterCounters(local.ip)
        if not self._router_busy:
            self._router_busy = True
            run_in_thread(self, self.router.read, on_done=self._router_done, on_fail=self._router_failed)
        self._ticks += 1
        if self._ticks % FLUSH_EVERY == 0:
            self.flush()
        self.updated.emit()

    def _router_done(self, sample) -> None:
        self._router_busy = False
        self._accept(traffic.INTERNET, sample)

    def _router_failed(self, _msg) -> None:
        self._router_busy = False

    def _accept(self, scope: str, sample: traffic.Sample | None) -> None:
        if sample is None:
            return
        d = traffic.delta(self.last[scope], sample)
        self.last[scope] = sample
        self.current[scope] = d
        if d is None:
            return
        self.live[scope].append((d.down_bps, d.up_bps))
        acc = self.pending[scope]
        acc[0] += d.rx
        acc[1] += d.tx
        acc[2] += d.seconds

    def flush(self) -> None:
        local = self.main.local
        if local is None:
            return
        for scope, acc in self.pending.items():
            if acc[2] > 0:
                try:
                    self.main.store.record_traffic(str(local.network), scope, int(acc[0]), int(acc[1]), acc[2])
                    from wifiquien import analytics as AN

                    AN.Engine(self.main.store, str(local.network)).collect([AN.TrafficDeltaProvider(
                        scope, traffic.Delta(int(acc[0]), int(acc[1]), acc[2]),
                        source=AN.SRC_ROUTER if scope == "internet" else AN.SRC_LOCAL)])
                except Exception:  # noqa: BLE001  (base cerrada al salir)
                    pass
            self.pending[scope] = [0, 0, 0.0]
