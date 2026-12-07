"""Network Performance: latencia, jitter, pérdida, disponibilidad, estabilidad y tiempo de respuesta DNS.

Las medidas periódicas (cada minuto con la vigilancia activada) ya se guardan en `latency`. Aquí:
- `probe()` hace una prueba activa ampliada: router, servidores DNS (tiempo de respuesta) y destinos externos
  que el usuario configure (por defecto 1.1.1.1);
- `analyze()` recorre las medidas guardadas y detecta microcortes, caídas, latencia elevada, pérdida
  recurrente, problemas DNS e inestabilidad, y separa los problemas de la red local de los del proveedor.
"""

from __future__ import annotations

import ipaddress
import statistics
from dataclasses import dataclass, field
from datetime import datetime

from wifiquien import analytics as AN

DEFAULT_TARGETS = ["1.1.1.1"]
HIGH_LATENCY_MS = 100
HIGH_LOCAL_MS = 20


def parse_targets(text: str) -> list[str]:
    """Destinos externos escritos por el usuario (IP o nombre), separados por comas. Valida cada uno."""
    out = []
    for raw in text.replace(";", ",").split(","):
        t = raw.strip()
        if not t:
            continue
        try:
            ipaddress.ip_address(t)
        except ValueError:
            if not all(part.isalnum() or "-" in part for part in t.split(".")) or len(t) > 253:
                raise ValueError(f"destino no válido: {t}") from None
        out.append(t)
    return out[:8]


@dataclass
class ProbeResult:
    measurements: list[AN.Measurement]
    lines: list[str]


def probe(gateway: str | None, dns_servers: list[str], targets: list[str], ping=None, dns_query=None,
          samples: int = 4) -> ProbeResult:
    """Prueba activa: N pings al router y a cada destino, y una consulta DNS a cada servidor."""
    from wifiquien import dns_bench, linequality

    if ping is None:
        from wifiquien.scanner import ping_ms as ping
    dns_query = dns_query or dns_bench.query_ms
    ms: list[AN.Measurement] = []
    lines = []
    for label, host, metric in ([("Router", gateway, "router")] if gateway else []) + \
            [(t, t, f"destino:{t}") for t in targets]:
        q = linequality.summarize([ping(host, 1000) for _ in range(samples)])
        ms.append(AN.Measurement(f"latencia_{metric}", q.avg_ms, "ms", AN.SRC_ACTIVE, f"media de {samples} pings",
                                 AN.CALCULATED if q.avg_ms is not None else AN.UNAVAILABLE))
        ms.append(AN.Measurement(f"perdida_{metric}", q.loss_pct, "%", AN.SRC_ACTIVE, f"pings perdidos de {samples}",
                                 AN.CALCULATED, 0.7))
        if q.jitter_ms is not None:
            ms.append(AN.Measurement(f"jitter_{metric}", q.jitter_ms, "ms", AN.SRC_ACTIVE, "diferencias entre pings",
                                     AN.CALCULATED, 0.7))
        lines.append(f"{label}: {q.avg_ms if q.avg_ms is not None else 'sin respuesta'} ms, pérdida {q.loss_pct} %"
                     + (f", jitter {q.jitter_ms} ms" if q.jitter_ms is not None else ""))
    for server in dns_servers:
        t = dns_query(server, "www.google.com")
        ms.append(AN.Measurement("dns_ms", t, "ms", AN.SRC_ACTIVE, f"consulta A a {server}",
                                 AN.MEASURED if t is not None else AN.UNAVAILABLE, device_key=f"dns:{server}"))
        lines.append(f"DNS {server}: {t if t is not None else 'no contesta'} ms")
    return ProbeResult(ms, lines)


# --------------------------------------------------------------------------- análisis de lo guardado
@dataclass
class PerfEvent:
    kind: str              # microcorte | caida | latencia_alta | perdida | dns | inestable
    start: str
    end: str | None
    scope: str             # local | proveedor | dns
    detail: str


@dataclass
class PerfReport:
    samples: int
    availability_internet: float | None      # %
    availability_local: float | None
    latency_avg: float | None
    latency_p95: float | None
    router_avg: float | None
    jitter_avg: float | None
    loss_avg: float | None
    stability: int | None                    # 0-100
    events: list[PerfEvent] = field(default_factory=list)
    dns_avg: float | None = None
    dns_fail_pct: float | None = None

    @property
    def verdict(self) -> tuple[str, str]:
        if not self.samples:
            return "info", "Aún no hay medidas: activa la vigilancia de la conexión."
        local = [e for e in self.events if e.scope == "local"]
        isp = [e for e in self.events if e.scope == "proveedor"]
        if local and len(local) >= len(isp):
            return "ojo", "La mayoría de problemas están en tu red local (wifi o router)."
        if isp:
            return "ojo", "La mayoría de problemas parecen del proveedor de Internet (el router respondía)."
        if self.stability is not None and self.stability >= 90:
            return "ok", "Conexión estable en el periodo medido."
        return "info", "Sin incidencias destacadas."


def _p95(vals):
    if not vals:
        return None
    v = sorted(vals)
    return round(v[min(len(v) - 1, int(round(0.95 * (len(v) - 1))))], 1)


def analyze(samples, dns_rows=None) -> PerfReport:
    """samples: LatencySample ordenados (una por minuto aprox.). dns_rows: filas de la métrica dns_ms."""
    n = len(samples)
    if not n:
        return PerfReport(0, None, None, None, None, None, None, None, None)
    local_ok = [s.router_ms is not None for s in samples]
    inet_ok = [s.internet_ms is not None for s in samples]
    i_ms = [s.internet_ms for s in samples if s.internet_ms is not None]
    r_ms = [s.router_ms for s in samples if s.router_ms is not None]
    jit = [s.jitter_ms for s in samples if getattr(s, "jitter_ms", None) is not None]
    loss = [s.loss_pct for s in samples if getattr(s, "loss_pct", None) is not None]
    events: list[PerfEvent] = []

    # caídas y microcortes: tramos seguidos sin respuesta. 1 muestra (≈1 min) = microcorte.
    def runs(flags, scope_fn):
        i = 0
        while i < n:
            if flags[i]:
                i += 1
                continue
            j = i
            while j < n and not flags[j]:
                j += 1
            scope = scope_fn(i, j)
            length = j - i
            kind = "microcorte" if length == 1 else "caida"
            events.append(PerfEvent(kind, samples[i].at, samples[j].at if j < n else None, scope,
                                    f"{length} comprobación(es) seguidas sin respuesta"))
            i = j

    runs(local_ok, lambda i, j: "local")
    runs([inet_ok[k] or not local_ok[k] for k in range(n)], lambda i, j: "proveedor")

    # latencia elevada sostenida (3 o más medidas seguidas por encima del umbral)
    streak = []
    for s in samples + [None]:
        if s is not None and s.internet_ms is not None and s.internet_ms > HIGH_LATENCY_MS:
            streak.append(s)
            continue
        if len(streak) >= 3:
            local_high = statistics.median([x.router_ms for x in streak if x.router_ms is not None] or [0]) > \
                HIGH_LOCAL_MS
            events.append(PerfEvent("latencia_alta", streak[0].at, streak[-1].at, "local" if local_high else
                                    "proveedor", f"{len(streak)} medidas por encima de {HIGH_LATENCY_MS} ms"
                                    + (" (el router también tardaba)" if local_high else "")))
        streak = []

    # pérdida recurrente: más del 20 % de las comprobaciones con pérdida
    lossy = [s for s in samples if getattr(s, "loss_pct", None)]
    if loss and len(lossy) / len(loss) > 0.2:
        events.append(PerfEvent("perdida", lossy[0].at, lossy[-1].at, "proveedor",
                                f"{len(lossy)} de {len(loss)} comprobaciones con paquetes perdidos"))

    dns_avg = dns_fail = None
    if dns_rows:
        vals = [r["value"] for r in dns_rows if r["value"] is not None]
        dns_avg = round(statistics.mean(vals), 1) if vals else None
        dns_fail = round(100 * (len(dns_rows) - len(vals)) / len(dns_rows), 1)
        if dns_fail > 10 or (dns_avg or 0) > 200:
            events.append(PerfEvent("dns", dns_rows[0]["at"], dns_rows[-1]["at"], "dns",
                                    f"DNS: {dns_fail} % sin respuesta, media {dns_avg} ms"))

    avail_i = round(100 * sum(inet_ok) / n, 2)
    avail_l = round(100 * sum(local_ok) / n, 2)
    jitter_avg = round(statistics.mean(jit), 1) if jit else None
    loss_avg = round(statistics.mean(loss), 2) if loss else None
    stability = round(max(0, min(100, avail_i - (jitter_avg or 0) * 0.5 - (loss_avg or 0) * 2
                                 - 5 * sum(1 for e in events if e.kind == "microcorte"))))
    return PerfReport(n, avail_i, avail_l, round(statistics.mean(i_ms), 1) if i_ms else None, _p95(i_ms),
                      round(statistics.mean(r_ms), 1) if r_ms else None, jitter_avg, loss_avg, stability,
                      events, dns_avg, dns_fail)


EVENT_LABEL = {"microcorte": "Microcorte", "caida": "Caída", "latencia_alta": "Latencia elevada",
               "perdida": "Pérdida de paquetes recurrente", "dns": "Problemas de DNS", "inestable": "Inestable"}
SCOPE_LABEL = {"local": "Red local (wifi/router)", "proveedor": "Proveedor de Internet", "dns": "DNS"}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
