"""Analytics Engine: un único sitio por donde pasan todas las mediciones, con su procedencia.

Cada medición lleva valor, fecha y hora, aparato (si aplica), fuente, método, fiabilidad (0-1), unidad y
tipo de dato:
- MEASURED     medido directamente (ping, contadores del router, del gateway o de este equipo);
- CALCULATED   calculado a partir de medidas (medias, jitter, disponibilidad…);
- ESTIMATED    deducido con supuestos (p. ej. tiempo conectado a partir de los escaneos);
- UNAVAILABLE  no hay ninguna fuente que lo mida (se muestra así, nunca se rellena).

Los proveedores (`Provider`) son intercambiables: cada uno sabe leer una fuente (tablas que ya existían,
el gateway, el router…) y devuelve mediciones. Añadir una fuente nueva = añadir un proveedor.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

MEASURED, CALCULATED, ESTIMATED, UNAVAILABLE = "medido", "calculado", "estimado", "no_disponible"
KIND_LABEL = {MEASURED: "Medido", CALCULATED: "Calculado", ESTIMATED: "Estimado", UNAVAILABLE: "No disponible"}

# fuentes
SRC_SCAN, SRC_PING, SRC_ROUTER, SRC_GATEWAY, SRC_LOCAL, SRC_ACTIVE = (
    "escaneo", "ping", "router", "gateway", "este_equipo", "prueba_activa")
SOURCE_LABEL = {SRC_SCAN: "Escaneo ARP/ping", SRC_PING: "Ping periódico", SRC_ROUTER: "Router (UPnP)",
                SRC_GATEWAY: "WifiQuién Gateway", SRC_LOCAL: "Tarjeta de red de este equipo",
                SRC_ACTIVE: "Prueba activa"}


@dataclass
class Measurement:
    metric: str
    value: float | None
    unit: str
    source: str
    method: str
    kind: str = MEASURED
    reliability: float = 1.0
    at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    device_key: str = ""

    def __post_init__(self):
        if self.kind not in KIND_LABEL:
            raise ValueError(f"tipo de dato no válido: {self.kind}")
        if not 0.0 <= self.reliability <= 1.0:
            raise ValueError("la fiabilidad va de 0 a 1")
        if self.kind == UNAVAILABLE:
            self.value = None

    def row(self, network: str) -> tuple:
        return (network, self.at, self.metric, self.value, self.unit, self.device_key, self.source, self.method,
                self.kind, self.reliability)


def unavailable(metric: str, unit: str, why: str) -> Measurement:
    return Measurement(metric, None, unit, "ninguna", why, UNAVAILABLE, 0.0)


@dataclass
class Summary:
    metric: str
    unit: str
    n: int
    avg: float | None
    vmin: float | None
    vmax: float | None
    p95: float | None
    kind: str
    sources: list[str]


def summarize(rows) -> Summary | None:
    vals = [r["value"] for r in rows if r["value"] is not None]
    if not rows:
        return None
    vals_sorted = sorted(vals)
    p95 = vals_sorted[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))] if vals else None
    kinds = {r["kind"] for r in rows}
    kind = MEASURED if kinds == {MEASURED} else (ESTIMATED if ESTIMATED in kinds else CALCULATED)
    return Summary(rows[0]["metric"], rows[0]["unit"], len(vals), round(statistics.mean(vals), 2) if vals else None,
                   min(vals) if vals else None, max(vals) if vals else None, p95, kind,
                   sorted({r["source"] for r in rows}))


class Provider:
    """Una fuente de datos. `collect()` devuelve mediciones nuevas desde la última vez."""
    name = "base"

    def collect(self, store, network: str) -> list[Measurement]:
        raise NotImplementedError


class Engine:
    def __init__(self, store, network: str):
        self.store = store
        self.network = network

    def record(self, items: list[Measurement]) -> int:
        return self.store.add_metrics([m.row(self.network) for m in items if m.kind != UNAVAILABLE])

    def collect(self, providers: list[Provider]) -> int:
        total = 0
        for p in providers:
            total += self.record(p.collect(self.store, self.network))
        return total

    def series(self, metric: str, hours: float = 24, device_key: str | None = None):
        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        return self.store.metric_rows(self.network, metric, since, device_key=device_key)

    def summary(self, metric: str, hours: float = 24, device_key: str | None = None) -> Summary | None:
        return summarize(self.series(metric, hours, device_key))

    def bucketed(self, metric: str, hours: float, bucket_minutes: int = 60, agg: str = "avg",
                 device_key: str | None = None) -> list[tuple[str, float]]:
        """Agrupa por intervalos (para gráficas). Solo con datos reales: los huecos quedan vacíos."""
        out: dict[str, list[float]] = {}
        for r in self.series(metric, hours, device_key):
            if r["value"] is None:
                continue
            dt = datetime.fromisoformat(r["at"])
            minute = (dt.hour * 60 + dt.minute) // bucket_minutes * bucket_minutes
            key = dt.replace(hour=minute // 60, minute=minute % 60, second=0).isoformat(timespec="minutes")
            out.setdefault(key, []).append(r["value"])
        fn = {"avg": statistics.mean, "sum": sum, "max": max}[agg]
        return [(k, round(fn(v), 2)) for k, v in sorted(out.items())]


# --------------------------------------------------------------------------- proveedores sobre datos existentes
class LatencyProvider(Provider):
    """Convierte la última comprobación de conexión (monitor.ConnState) en mediciones."""
    name = "latencia"

    def __init__(self, state):
        self.state = state

    def collect(self, store, network: str) -> list[Measurement]:
        s = self.state
        out = [Measurement("disponible_red", 1.0 if s.router_ok else 0.0, "bool", SRC_PING, "ping al router"),
               Measurement("disponible_internet", 1.0 if s.internet_ok else 0.0, "bool", SRC_PING,
                           "ping a 1.1.1.1")]
        if s.router_ms is not None:
            out.append(Measurement("latencia_router", s.router_ms, "ms", SRC_PING, "ping ICMP al router"))
        if s.internet_ms is not None:
            out.append(Measurement("latencia_internet", s.internet_ms, "ms", SRC_PING, "media de 4 pings a 1.1.1.1",
                                   CALCULATED))
        if s.loss_pct is not None:
            out.append(Measurement("perdida", s.loss_pct, "%", SRC_PING, "pings perdidos de 4", CALCULATED, 0.6))
        if s.jitter_ms is not None:
            out.append(Measurement("jitter", s.jitter_ms, "ms", SRC_PING, "media de diferencias entre pings",
                                   CALCULATED, 0.6))
        return out


class ScanProvider(Provider):
    """Aparatos conectados en cada escaneo (total, desconocidos) y presencia de cada aparato."""
    name = "escaneo"

    def __init__(self, devices):
        self.devices = devices

    def collect(self, store, network: str) -> list[Measurement]:
        unknown = sum(1 for d in self.devices if not d.known and not d.trusted)
        out = [Measurement("aparatos", len(self.devices), "aparatos", SRC_SCAN, "barrido ping + tabla ARP"),
               Measurement("desconocidos", unknown, "aparatos", SRC_SCAN, "sin marcar como conocidos")]
        out += [Measurement("presente", 1.0, "bool", SRC_SCAN, "respondió al escaneo", device_key=d.key)
                for d in self.devices]
        return out


class TrafficDeltaProvider(Provider):
    """Velocidad de un intervalo de tráfico (traffic.Delta) como medición."""
    name = "trafico"

    def __init__(self, scope: str, delta, device_key: str = "", source: str = SRC_ROUTER):
        self.scope, self.delta, self.device_key, self.source = scope, delta, device_key, source

    def collect(self, store, network: str) -> list[Measurement]:
        d = self.delta
        method = {"internet": "contadores WAN del router (UPnP)", "equipo": "contadores de la tarjeta de red"}.get(
            self.scope, "contadores del gateway")
        return [Measurement(f"bajada_{self.scope}", d.down_bps, "bit/s", self.source, method, CALCULATED,
                            device_key=self.device_key),
                Measurement(f"subida_{self.scope}", d.up_bps, "bit/s", self.source, method, CALCULATED,
                            device_key=self.device_key)]


class GatewayUsageProvider(Provider):
    """Consumo por aparato a partir de los contadores del gateway (bytes acumulados por IP/MAC).

    Recibe dos lecturas seguidas y guarda, por aparato, los bytes del intervalo (medido: diferencia de
    contadores) y la velocidad media (calculado). Si un contador baja (gateway reiniciado), ese intervalo se
    descarta: no se inventa nada.
    """
    name = "gateway_aparatos"

    def __init__(self, previous: dict[str, dict], current: list[dict], seconds: float, at: str | None = None):
        self.previous, self.current, self.seconds, self.at = previous, current, seconds, at

    def collect(self, store, network: str) -> list[Measurement]:
        out: list[Measurement] = []
        if self.seconds <= 0:
            return out
        extra = {"at": self.at} if self.at else {}
        for d in self.current:
            mac = (d.get("mac") or "").upper()
            prev = self.previous.get(d.get("ip"))
            if not mac or not prev:
                continue
            down = d.get("down_bytes", 0) - prev.get("down_bytes", 0)
            up = d.get("up_bytes", 0) - prev.get("up_bytes", 0)
            if down < 0 or up < 0:
                continue
            out += [
                Measurement("bytes_bajada_aparato", down, "B", SRC_GATEWAY, "diferencia de contadores nftables",
                            MEASURED, device_key=mac, **extra),
                Measurement("bytes_subida_aparato", up, "B", SRC_GATEWAY, "diferencia de contadores nftables",
                            MEASURED, device_key=mac, **extra),
                Measurement("bajada_aparato", down * 8 / self.seconds, "bit/s", SRC_GATEWAY,
                            "bytes del intervalo / segundos", CALCULATED, device_key=mac, **extra),
                Measurement("subida_aparato", up * 8 / self.seconds, "bit/s", SRC_GATEWAY,
                            "bytes del intervalo / segundos", CALCULATED, device_key=mac, **extra),
            ]
        return out


def device_totals(store, network: str, hours: float = 24) -> dict[str, tuple[int, int]]:
    """{MAC: (bytes bajada, bytes subida)} en el periodo, sumando los intervalos medidos por el gateway."""
    since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    out: dict[str, list[int]] = {}
    for i, metric in enumerate(("bytes_bajada_aparato", "bytes_subida_aparato")):
        for r in store.conn.execute("SELECT device_key, SUM(value) FROM metrics WHERE network=? AND metric=? "
                                    "AND at>=? GROUP BY device_key", (network, metric, since)):
            out.setdefault(r[0], [0, 0])[i] = int(r[1] or 0)
    return {k: (v[0], v[1]) for k, v in out.items()}
