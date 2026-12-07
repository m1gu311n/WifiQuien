"""Optimizador del wifi y mapa de cobertura (heat map por habitaciones).

Optimizador: puntúa la ocupación de cada canal con las redes vecinas que ve este equipo (una red vecina pesa
más cuanto más fuerte se oye, y en 2,4 GHz también estorba a los canales solapados ±4). Recomienda el canal
más libre de cada banda. WifiQuién NO cambia el canal del router: te dice cuál poner y, después de que lo
cambies, compara una medición «antes» con otra «después» (señal, latencia al router y ocupación).

Mapa de cobertura: vas por la casa con el portátil y en cada sitio pulsas «Medir aquí»; se guardan la señal,
la velocidad de enlace, la latencia al router y la banda. Todo son medidas reales de este equipo en ese sitio.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import asdict, dataclass, field
from datetime import datetime

CHANNELS_24 = [1, 6, 11]                # los únicos que no se solapan entre sí
CHANNELS_5 = [36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 149, 153, 157,
              161, 165]
DFS_5 = set(range(52, 145))             # canales con radar (DFS): pueden tardar en arrancar o cambiar solos


def _weight(signal: int | None) -> float:
    s = 50 if signal is None else max(0, min(100, signal))
    return 0.2 + s / 100          # una red que se oye fuerte estorba más


def channel_load(neighbors, own_bssids: set[str] | None = None) -> dict[int, float]:
    """Ocupación estimada de cada canal (sin contar tus propios puntos de acceso)."""
    own = {b.lower() for b in (own_bssids or set())}
    load: dict[int, float] = {}
    for n in neighbors:
        if not n.channel or (n.bssid and n.bssid.lower() in own):
            continue
        w = _weight(n.signal)
        if n.channel <= 14:
            for ch in range(1, 14):
                overlap = max(0, 5 - abs(ch - n.channel)) / 5     # solape 2,4 GHz (canales de 20 MHz)
                if overlap:
                    load[ch] = load.get(ch, 0.0) + w * overlap
        else:
            load[n.channel] = load.get(n.channel, 0.0) + w
    return {k: round(v, 2) for k, v in load.items()}


@dataclass
class Recommendation:
    band: str
    current: int | None
    best: int
    current_load: float | None
    best_load: float
    worth_it: bool
    reason: str


def recommend(status, own_bssids: set[str] | None = None, allow_dfs: bool = False) -> list[Recommendation]:
    load = channel_load(status.neighbors, own_bssids)
    out = []
    for band, chans in (("2,4 GHz", CHANNELS_24), ("5 GHz", [c for c in CHANNELS_5 if allow_dfs or c not in DFS_5])):
        best = min(chans, key=lambda c: (load.get(c, 0.0), c))
        cur = status.channel if status.channel and ((status.channel <= 14) == (band == "2,4 GHz")) else None
        cur_load = load.get(cur, 0.0) if cur else None
        worth = cur is not None and cur != best and (cur_load - load.get(best, 0.0)) >= 0.5
        if cur is None:
            reason = "No estás conectado en esta banda: es el canal más libre por si la configuras."
        elif not worth:
            reason = "Tu canal actual ya está entre los más libres: no merece la pena cambiarlo."
        else:
            reason = (f"El canal {best} está bastante más libre que el {cur} (ocupación {load.get(best, 0.0)} frente "
                      f"a {cur_load}).")
        out.append(Recommendation(band, cur, best, cur_load, load.get(best, 0.0), worth, reason))
    return out


# --------------------------------------------------------------------------- antes / después
@dataclass
class Snapshot:
    at: str
    channel: int | None
    signal: int | None
    rx_mbps: int | None
    router_ms: float | None
    load: float | None


def snapshot(status, router_ms: float | None, own_bssids: set[str] | None = None) -> Snapshot:
    load = channel_load(status.neighbors, own_bssids).get(status.channel or -1, 0.0) if status.channel else None
    return Snapshot(datetime.now().isoformat(timespec="seconds"), status.channel, status.signal, status.rx_mbps,
                    router_ms, load)


def compare(before: Snapshot, after: Snapshot) -> list[tuple[str, str]]:
    """[(qué, veredicto)] comparando dos mediciones reales."""
    out = []

    def diff(name, a, b, better_high, unit):
        if a is None or b is None:
            out.append((name, "sin datos para comparar"))
            return
        d = b - a
        good = d > 0 if better_high else d < 0
        word = "mejor" if good and abs(d) > 0 else ("igual" if d == 0 else "peor")
        out.append((name, f"{a}{unit} → {b}{unit} ({word})"))

    out.append(("Canal", f"{before.channel} → {after.channel}"))
    diff("Señal", before.signal, after.signal, True, " %")
    diff("Velocidad de enlace", before.rx_mbps, after.rx_mbps, True, " Mbit/s")
    diff("Latencia al router", before.router_ms, after.router_ms, False, " ms")
    diff("Ocupación del canal", before.load, after.load, False, "")
    return out


# --------------------------------------------------------------------------- mapa de cobertura
@dataclass
class SurveyPoint:
    place: str
    at: str
    signal: int | None
    rx_mbps: int | None
    router_ms: float | None
    band: str | None
    bssid: str | None


@dataclass
class Survey:
    points: list[SurveyPoint] = field(default_factory=list)

    def add(self, place: str, status, router_ms: float | None) -> SurveyPoint:
        place = (place or "").strip()[:40]
        if not place:
            raise ValueError("Escribe el nombre del sitio (por ejemplo «Salón»).")
        p = SurveyPoint(place, datetime.now().isoformat(timespec="seconds"), status.signal, status.rx_mbps,
                        router_ms, status.band, status.bssid)
        self.points.append(p)
        return p

    def by_place(self) -> list[tuple[str, int | None, float | None, int]]:
        """[(sitio, señal media, latencia media, medidas)] ordenado de peor a mejor señal."""
        groups: dict[str, list[SurveyPoint]] = {}
        for p in self.points:
            groups.setdefault(p.place, []).append(p)
        rows = []
        for place, pts in groups.items():
            sig = [p.signal for p in pts if p.signal is not None]
            lat = [p.router_ms for p in pts if p.router_ms is not None]
            rows.append((place, round(statistics.mean(sig)) if sig else None,
                         round(statistics.mean(lat), 1) if lat else None, len(pts)))
        return sorted(rows, key=lambda r: (r[1] is None, r[1] if r[1] is not None else 0))

    def to_json(self) -> str:
        return json.dumps([asdict(p) for p in self.points[-500:]], ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "Survey":
        try:
            return cls([SurveyPoint(**p) for p in json.loads(text or "[]")])
        except (ValueError, TypeError):
            return cls()


def coverage_level(signal: int | None) -> str:
    if signal is None:
        return "info"
    return "ok" if signal >= 70 else ("ojo" if signal >= 45 else "riesgo")


def coverage_advice(rows) -> list[str]:
    weak = [r[0] for r in rows if r[1] is not None and r[1] < 45]
    out = []
    if weak:
        out.append("Cobertura débil en: " + ", ".join(weak) + ". Acerca el router, quítale obstáculos (paredes, "
                   "muebles metálicos, peceras) o pon un repetidor o un sistema mesh a medio camino.")
    if rows and not weak:
        out.append("Buena cobertura en todos los sitios medidos.")
    return out
