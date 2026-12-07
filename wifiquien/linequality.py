"""Calidad de la línea: pérdida de paquetes, jitter y prueba de saturación (bufferbloat).

- Pérdida: de N pings, cuántos no vuelven. Con más de un 1-2 % las videollamadas y los juegos
  van a tirones aunque la velocidad sea buena.
- Jitter: cuánto varía el tiempo de respuesta de un ping al siguiente (media de las diferencias).
- Bufferbloat: cuánto sube la latencia cuando la línea está llena (descargando). Un router con
  colas enormes hace que todo vaya lento mientras alguien descarga.

AVISO DE PRIVACIDAD: los pings van a 1.1.1.1 (Cloudflare) y la prueba de saturación descarga
datos de relleno de speed.cloudflare.com. Solo se hace cuando el usuario lo pide.
"""

from __future__ import annotations

import statistics
import threading
import time
from dataclasses import dataclass
from typing import Callable

INTERNET_TARGET = "1.1.1.1"


@dataclass
class LineQuality:
    sent: int
    received: int
    avg_ms: float | None
    jitter_ms: float | None
    min_ms: float | None = None
    max_ms: float | None = None

    @property
    def loss_pct(self) -> float:
        return round(100 * (self.sent - self.received) / self.sent, 1) if self.sent else 0.0


def summarize(samples: list[float | None]) -> LineQuality:
    """Resume una serie de pings (None = no volvió)."""
    good = [s for s in samples if s is not None]
    jitter = None
    if len(good) >= 2:
        jitter = round(statistics.mean(abs(b - a) for a, b in zip(good, good[1:])), 1)
    return LineQuality(sent=len(samples), received=len(good),
                       avg_ms=round(statistics.mean(good), 1) if good else None, jitter_ms=jitter,
                       min_ms=round(min(good), 1) if good else None, max_ms=round(max(good), 1) if good else None)


def measure(target: str = INTERNET_TARGET, count: int = 10, interval: float = 0.2,
            ping: Callable[[str, int], float | None] | None = None) -> LineQuality:
    if ping is None:
        from wifiquien.scanner import ping_ms as ping
    samples = []
    for i in range(count):
        samples.append(ping(target, 1000))
        if i < count - 1 and interval:
            time.sleep(interval)
    return summarize(samples)


def quality_words(q: LineQuality) -> tuple[str, str]:
    """(nivel, texto) para mostrar al usuario."""
    if q.received == 0:
        return "riesgo", "No ha vuelto ningún ping: no hay conexión con Internet."
    loss, jit = q.loss_pct, q.jitter_ms or 0
    if loss >= 5 or jit >= 50:
        return "riesgo", "Línea inestable: se pierden paquetes o la respuesta varía mucho. Las videollamadas y los " \
                         "juegos irán a tirones."
    if loss >= 1 or jit >= 20:
        return "ojo", "Aceptable, pero con alguna pérdida o variación. Si va por wifi, prueba por cable para " \
                      "saber si el problema es el wifi o la línea."
    return "ok", "Línea estable: sin pérdidas y con poca variación."


# --------------------------------------------------------------------------- saturación
@dataclass
class BloatResult:
    idle_ms: float | None
    loaded_ms: float | None
    down_mbps: float | None
    loaded_loss_pct: float = 0.0

    @property
    def increase_ms(self) -> float | None:
        if self.idle_ms is None or self.loaded_ms is None:
            return None
        return round(max(0.0, self.loaded_ms - self.idle_ms), 1)

    @property
    def grade(self) -> str:
        return bloat_grade(self.increase_ms)


def bloat_grade(increase_ms: float | None) -> str:
    """Nota de A+ a F según cuánto sube la latencia con la línea llena."""
    if increase_ms is None:
        return "?"
    for limit, grade in ((5, "A+"), (30, "A"), (60, "B"), (200, "C"), (400, "D")):
        if increase_ms < limit:
            return grade
    return "F"


GRADE_TEXT = {
    "A+": "Excelente: la latencia casi no sube aunque la línea esté llena.",
    "A": "Muy bien: descargar no afecta a las videollamadas ni a los juegos.",
    "B": "Bien: se nota un poco cuando alguien descarga.",
    "C": "Regular: mientras alguien descarga, las videollamadas y los juegos van peor. Si tu router tiene "
         "«QoS» o «SQM», actívalo.",
    "D": "Mal: con descargas la conexión se vuelve muy lenta para todo lo demás. Activa QoS/SQM en el router o "
         "pide a la operadora un router mejor.",
    "F": "Muy mal: la latencia se dispara con la línea llena (bufferbloat grave).",
    "?": "No se pudo medir.",
}


def bufferbloat_test(progress: Callable[[int, int], None] | None = None, seconds: float = 10.0,
                     ping: Callable[[str, int], float | None] | None = None,
                     load: Callable[[float], float | None] | None = None) -> BloatResult:
    """Mide la latencia en reposo y mientras se descarga a toda velocidad."""
    if ping is None:
        from wifiquien.scanner import ping_ms as ping
    if load is None:
        from wifiquien import speedtest

        def load(secs: float) -> float | None:
            return speedtest._parallel(speedtest._download_worker, secs, None)  # noqa: SLF001

    if progress:
        progress(5, 100)
    idle = measure(count=6, interval=0.15, ping=ping)
    if progress:
        progress(25, 100)
    result: dict[str, float | None] = {}
    worker = threading.Thread(target=lambda: result.__setitem__("down", load(seconds)), daemon=True)
    worker.start()
    time.sleep(min(2.0, seconds / 4))     # que la línea se llene antes de medir
    loaded: list[float | None] = []
    start = time.perf_counter()
    while worker.is_alive() and time.perf_counter() - start < seconds + 5:
        loaded.append(ping(INTERNET_TARGET, 1500))
        if progress:
            progress(min(95, 25 + int(70 * (time.perf_counter() - start) / seconds)), 100)
        time.sleep(0.3)
    worker.join(timeout=10)
    q = summarize(loaded)
    good = sorted(s for s in loaded if s is not None)
    loaded_ms = round(statistics.median(good), 1) if good else None
    if progress:
        progress(100, 100)
    return BloatResult(idle_ms=idle.avg_ms, loaded_ms=loaded_ms, down_mbps=result.get("down"),
                       loaded_loss_pct=q.loss_pct)
