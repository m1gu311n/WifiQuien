"""Device Intelligence: perfil de actividad, tiempo conectado, sesiones, comparación con su comportamiento
habitual y sistema operativo estimado (solo cuando hay pruebas).

Todo sale de los escaneos guardados (`scans` + `scan_devices`): un aparato «está» en un escaneo si respondió.
El tiempo conectado y las sesiones son ESTIMACIONES: entre dos escaneos no se sabe qué pasó, así que se
supone que siguió conectado si el hueco es menor que `gap_minutes` (por defecto 3 intervalos de escaneo).
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass
class Session:
    start: str
    end: str

    @property
    def minutes(self) -> float:
        return (datetime.fromisoformat(self.end) - datetime.fromisoformat(self.start)).total_seconds() / 60


@dataclass
class OsGuess:
    name: str                      # «Desconocido» si no hay pruebas
    confidence: float              # 0-1
    evidence: list[str] = field(default_factory=list)


@dataclass
class DeviceProfile:
    key: str
    scans_total: int
    scans_seen: int
    hours: list[int]               # 24 valores: escaneos en los que se vio, por hora del día
    weekdays: list[int]            # 7 valores (lunes=0)
    sessions: list[Session]
    connected_minutes: float       # estimado
    first_seen: str | None
    last_seen: str | None
    os: OsGuess | None = None

    @property
    def presence_pct(self) -> float:
        return round(100 * self.scans_seen / self.scans_total, 1) if self.scans_total else 0.0

    @property
    def usual_hours(self) -> list[int]:
        """Horas en las que suele estar (al menos la mitad que en su hora más habitual)."""
        top = max(self.hours) if self.hours else 0
        return [h for h, n in enumerate(self.hours) if top and n >= top / 2]

    @property
    def pattern_text(self) -> str:
        if self.scans_seen < 5:
            return "Aún no hay datos suficientes para saber su horario habitual."
        if self.presence_pct >= 90:
            return "Siempre conectado (posiblemente un aparato fijo: router, televisor, enchufe…)."
        hrs = self.usual_hours
        if not hrs:
            return "Sin un horario claro."
        return "Suele estar conectado hacia las " + ", ".join(f"{h}:00" for h in hrs[:8]) + \
            ("…" if len(hrs) > 8 else "") + "."


def scan_timeline(store, network: str, days: float = 14) -> list[tuple[str, set[str]]]:
    """[(fecha, {claves vistas})] de los escaneos de los últimos `days` días, en orden."""
    since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    rows = store.conn.execute("SELECT id, at FROM scans WHERE network=? AND at>=? ORDER BY at", (network, since))
    scans = [(r["id"], r["at"]) for r in rows]
    seen: dict[int, set[str]] = {sid: set() for sid, _ in scans}
    if scans:
        for r in store.conn.execute(
                f"SELECT scan_id, key FROM scan_devices WHERE scan_id IN ({','.join('?' * len(scans))})",
                [sid for sid, _ in scans]):
            seen[r["scan_id"]].add(r["key"])
    return [(at, seen[sid]) for sid, at in scans]


def typical_interval(timeline) -> float:
    """Minutos típicos entre escaneos (mediana)."""
    ts = [datetime.fromisoformat(at) for at, _ in timeline]
    gaps = [(b - a).total_seconds() / 60 for a, b in zip(ts, ts[1:]) if b > a]
    return statistics.median(gaps) if gaps else 5.0


def sessions_for(key: str, timeline, gap_minutes: float | None = None) -> list[Session]:
    gap = gap_minutes or max(5.0, 3 * typical_interval(timeline))
    out: list[Session] = []
    cur_start = cur_end = None
    for at, keys in timeline:
        if key not in keys:
            continue
        t = datetime.fromisoformat(at)
        if cur_end is not None and (t - cur_end).total_seconds() / 60 <= gap:
            cur_end = t
            continue
        if cur_start is not None:
            out.append(Session(cur_start.isoformat(timespec="seconds"), cur_end.isoformat(timespec="seconds")))
        cur_start = cur_end = t
    if cur_start is not None:
        out.append(Session(cur_start.isoformat(timespec="seconds"), cur_end.isoformat(timespec="seconds")))
    return out


def profile(key: str, timeline, device=None) -> DeviceProfile:
    hours = [0] * 24
    weekdays = [0] * 7
    seen_at = []
    for at, keys in timeline:
        if key in keys:
            t = datetime.fromisoformat(at)
            hours[t.hour] += 1
            weekdays[t.weekday()] += 1
            seen_at.append(at)
    sess = sessions_for(key, timeline)
    interval = typical_interval(timeline)
    # una sesión de un solo escaneo cuenta como un intervalo de escaneo
    minutes = sum(max(s.minutes, interval) for s in sess)
    return DeviceProfile(key, len(timeline), len(seen_at), hours, weekdays, sess, round(minutes, 1),
                         seen_at[0] if seen_at else None, seen_at[-1] if seen_at else None,
                         estimate_os(device) if device is not None else None)


# --------------------------------------------------------------------------- comparación con lo habitual
@dataclass
class Deviation:
    key: str
    title: str
    evidence: dict
    reason: str
    confidence: float


def unusual_now(prof: DeviceProfile, now: datetime | None = None, min_seen: int = 20) -> Deviation | None:
    """¿Está conectado a una hora en la que casi nunca lo está? Solo con historial suficiente."""
    now = now or datetime.now()
    if prof.scans_seen < min_seen or prof.presence_pct >= 90:
        return None
    share = prof.hours[now.hour] / prof.scans_seen
    if share > 0.01:
        return None
    return Deviation(prof.key, "Conectado a una hora poco habitual",
                     {"hora": f"{now.hour}:00", "veces_vista_a_esa_hora": prof.hours[now.hour],
                      "escaneos_en_que_se_vio": prof.scans_seen},
                     "En su historial casi nunca aparece a esta hora.",
                     round(min(0.9, 0.4 + prof.scans_seen / 400), 2))


# --------------------------------------------------------------------------- sistema operativo con pruebas
_HOST_RULES = [
    (r"^(desktop|laptop)-[a-z0-9]{6,}", "Windows", 0.7, "nombre con el formato por defecto de Windows"),
    (r"^android[-_]", "Android", 0.75, "nombre con el formato por defecto de Android"),
    (r"(iphone|ipad)", "iOS / iPadOS", 0.75, "el nombre contiene iPhone/iPad"),
    (r"(macbook|imac|mac-?mini|-mbp)", "macOS", 0.7, "el nombre indica un Mac"),
    (r"(raspberrypi|ubuntu|debian|fedora)", "Linux", 0.6, "el nombre indica una distribución Linux"),
    (r"(galaxy|redmi|xiaomi|pixel|oneplus|huawei)", "Android", 0.55, "el nombre indica un móvil Android"),
]
_PORT_RULES = [
    ({135, 445, 3389}, "Windows", 0.55, "puertos típicos de Windows abiertos"),
    ({62078}, "iOS / iPadOS", 0.6, "puerto de sincronización de Apple (62078) abierto"),
    ({548}, "macOS", 0.45, "puerto AFP (548) abierto"),
    ({22}, "Linux / Unix", 0.3, "SSH (22) abierto"),
]


def estimate_os(device) -> OsGuess:
    """Solo afirma algo si hay pruebas; si no, «Desconocido». Las pruebas se suman por sistema."""
    votes: dict[str, float] = {}
    evidence: dict[str, list[str]] = {}

    def vote(name, conf, why):
        votes[name] = 1 - (1 - votes.get(name, 0.0)) * (1 - conf)
        evidence.setdefault(name, []).append(why)

    host = (getattr(device, "hostname", None) or "").lower()
    for pattern, name, conf, why in _HOST_RULES:
        if host and re.search(pattern, host):
            vote(name, conf, f"{why} («{device.hostname}»)")
    ports = set(getattr(device, "open_ports", None) or [])
    for needed, name, conf, why in _PORT_RULES:
        if ports & needed:
            vote(name, conf, why)
    vendor = (getattr(device, "vendor", None) or "").lower()
    if "apple" in vendor:
        apple = [n for n in votes if n in ("iOS / iPadOS", "macOS")]
        if apple:
            for n in apple:
                vote(n, 0.3, "fabricante de la tarjeta: Apple")
        else:
            vote("Apple (iOS o macOS)", 0.5, "fabricante de la tarjeta: Apple")
    if not votes:
        why = ["No hay nombre, puertos ni fabricante que lo indiquen."]
        if getattr(device, "mac", None) and _random_mac(device.mac):
            why.append("Usa una dirección MAC aleatoria (privada), habitual en móviles modernos.")
        return OsGuess("Desconocido", 0.0, why)
    best = max(votes, key=votes.get)
    return OsGuess(best, round(votes[best], 2), evidence[best])


def _random_mac(mac: str) -> bool:
    try:
        return bool(int(mac.replace("-", ":").split(":")[0], 16) & 0x02)
    except (ValueError, IndexError):
        return False


# --------------------------------------------------------------------------- resumen para la tarjeta
def connected_text(minutes: float) -> str:
    if minutes < 60:
        return f"≈{int(minutes)} min"
    h = minutes / 60
    return f"≈{h:.1f} h" if h < 48 else f"≈{h / 24:.1f} días"


def top_devices(store, network: str, days: float = 7, limit: int = 10) -> list[tuple[str, float]]:
    """Aparatos con más tiempo conectado (estimado) en el periodo."""
    tl = scan_timeline(store, network, days)
    keys = Counter(k for _, ks in tl for k in ks)
    out = [(k, profile(k, tl).connected_minutes) for k, _ in keys.most_common(60)]
    return sorted(out, key=lambda x: -x[1])[:limit]
