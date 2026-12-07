"""Test de velocidad opcional (bajada, subida y latencia).

AVISO DE PRIVACIDAD: para medir la velocidad hay que descargar y subir datos a un
servidor de Internet. Se usa el de Cloudflare (speed.cloudflare.com), el mismo que usa
su web de test de velocidad. Cloudflare verá tu IP pública, como cualquier web que
visitas. No se envía ningún dato tuyo: solo bytes de relleno. Solo se ejecuta cuando
tú pulsas el botón.
"""

from __future__ import annotations

import os
import socket
import statistics
import threading
import time
import urllib.request
from dataclasses import dataclass
from typing import Callable

from wifiquien import __version__

BASE = "https://speed.cloudflare.com"
UA = {"User-Agent": f"WifiQuien/{__version__}"}

ProgressFn = Callable[[int, int], None]


@dataclass
class SpeedTest:
    down_mbps: float | None
    up_mbps: float | None
    ping_ms: float | None


def mbps(nbytes: int, seconds: float) -> float:
    return (nbytes * 8 / 1_000_000) / seconds if seconds > 0 else 0.0


def speed_words(down: float | None) -> str:
    if down is None:
        return "sin medir"
    if down >= 300:
        return "muy rápida: puedes con todo a la vez"
    if down >= 100:
        return "rápida: varias películas en 4K a la vez"
    if down >= 30:
        return "buena: vídeo en HD y videollamadas sin problema"
    if down >= 10:
        return "justa: vídeo en HD para una o dos personas"
    return "lenta: el vídeo puede ir a trompicones"


STREAMS = 4   # conexiones a la vez, como hacen los test de velocidad de verdad


def _latency(samples: int = 6, timeout: float = 3) -> float | None:
    """Tiempo de abrir una conexión TCP con el servidor (una ida y vuelta)."""
    host = BASE.split("//", 1)[1]
    times = []
    for _ in range(samples):
        start = time.perf_counter()
        try:
            with socket.create_connection((host, 443), timeout=timeout):
                pass
        except OSError:
            continue
        times.append((time.perf_counter() - start) * 1000)
    return round(statistics.median(times), 1) if times else None


def _parallel(worker, seconds: float, progress: Callable[[], None] | None) -> float | None:
    """Lanza STREAMS hilos que llaman a worker(deadline, sumar) y devuelve los Mbps totales."""
    lock = threading.Lock()
    total = {"bytes": 0}
    start = time.perf_counter()
    deadline = start + seconds

    def add(n: int) -> None:
        with lock:
            total["bytes"] += n

    threads = [threading.Thread(target=worker, args=(deadline, add), daemon=True) for _ in range(STREAMS)]
    for t in threads:
        t.start()
    while any(t.is_alive() for t in threads) and time.perf_counter() < deadline + 5:
        time.sleep(0.5)
        if progress:
            progress()
    elapsed = min(time.perf_counter(), deadline) - start
    return round(mbps(total["bytes"], elapsed), 1) if total["bytes"] else None


def _download_worker(deadline: float, add) -> None:
    while time.perf_counter() < deadline:
        try:
            req = urllib.request.Request(f"{BASE}/__down?bytes=25000000", headers=UA)
            with urllib.request.urlopen(req, timeout=15) as resp:
                while time.perf_counter() < deadline:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    add(len(chunk))
        except Exception:  # noqa: BLE001
            return


def _upload_worker(deadline: float, add) -> None:
    payload = os.urandom(2_000_000)
    while time.perf_counter() < deadline:
        try:
            req = urllib.request.Request(f"{BASE}/__up", data=payload, method="POST",
                                         headers={**UA, "Content-Type": "application/octet-stream"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                resp.read()
            if time.perf_counter() <= deadline + 1:
                add(len(payload))
        except Exception:  # noqa: BLE001
            return


def _download(seconds: float, progress: Callable[[], None] | None) -> float | None:
    return _parallel(_download_worker, seconds, progress)


def _upload(seconds: float, progress: Callable[[], None] | None) -> float | None:
    return _parallel(_upload_worker, seconds, progress)


def run_test(progress: ProgressFn | None = None, seconds: float = 8.0) -> SpeedTest:
    """Mide latencia, bajada y subida. `progress(hecho, total)` va de 0 a 100."""
    step = {"n": 0}

    def tick(base: int, span: int):
        def inner():
            step["n"] = min(span - 1, step["n"] + 1)
            if progress:
                progress(base + step["n"] * 3, 100)
        return inner

    if progress:
        progress(2, 100)
    ping = _latency()
    if progress:
        progress(10, 100)
    step["n"] = 0
    down = _download(seconds, tick(10, 15))
    if progress:
        progress(55, 100)
    step["n"] = 0
    up = _upload(seconds, tick(55, 15))
    if progress:
        progress(100, 100)
    if down is None and up is None:
        raise RuntimeError("No se ha podido conectar con el servidor del test. ¿Tienes Internet?")
    return SpeedTest(down_mbps=down, up_mbps=up, ping_ms=ping)
