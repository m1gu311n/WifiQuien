"""Smart Diagnostics: separa HECHOS (lo medido) de HIPÓTESIS (lo que podría explicarlo).

Un hecho siempre cita su fuente y su valor. Una hipótesis lleva la evidencia que la apoya, una confianza
y cómo comprobarla. Nunca se presenta una hipótesis como hecho.

Bottleneck Finder (base): recorre el camino este equipo → wifi → router → proveedor → DNS y señala en qué
tramo están los síntomas, con las medidas que lo apoyan. Es una primera versión basada en reglas; queda
preparada para añadir más tramos (cable, repetidores, gateway) cuando haya datos de esas fuentes.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Fact:
    text: str
    source: str
    value: str = ""


@dataclass
class Hypothesis:
    title: str
    confidence: float
    evidence: list[str]
    how_to_check: str
    against: list[str] = field(default_factory=list)


@dataclass
class Diagnosis:
    facts: list[Fact]
    hypotheses: list[Hypothesis]
    bottleneck: str | None              # tramo: equipo_wifi | router | proveedor | dns | None
    bottleneck_reason: str = ""

    @property
    def summary(self) -> str:
        if not self.facts:
            return "No hay medidas suficientes para diagnosticar. Activa la vigilancia de la conexión un rato."
        if not self.hypotheses:
            return "Las medidas no muestran problemas."
        h = max(self.hypotheses, key=lambda x: x.confidence)
        return f"Lo más probable: {h.title.lower()} (confianza {int(h.confidence * 100)} %). Es una hipótesis."


SEGMENT_LABEL = {"equipo_wifi": "Este equipo / su wifi", "router": "Router o red local",
                 "proveedor": "Proveedor de Internet", "dns": "Servidores DNS"}


def diagnose(perf=None, wifi=None, speed=None, contracted_down: float | None = None, devices_online: int | None = None,
             traffic_down_bps: float | None = None) -> Diagnosis:
    """perf: performance.PerfReport; wifi: wifi_quality.WifiStatus o None (cable); speed: SpeedResult o None."""
    facts: list[Fact] = []
    hyps: list[Hypothesis] = []
    scores = {"equipo_wifi": 0.0, "router": 0.0, "proveedor": 0.0, "dns": 0.0}
    why: dict[str, list[str]] = {k: [] for k in scores}

    if perf is not None and perf.samples:
        facts.append(Fact(f"Disponibilidad de Internet: {perf.availability_internet} % de "
                          f"{perf.samples} comprobaciones", "Ping periódico", f"{perf.availability_internet} %"))
        facts.append(Fact(f"El router respondió en el {perf.availability_local} % de las comprobaciones",
                          "Ping periódico", f"{perf.availability_local} %"))
        if perf.latency_avg is not None:
            facts.append(Fact(f"Latencia media a Internet {perf.latency_avg} ms (p95 {perf.latency_p95} ms)",
                              "Ping periódico", f"{perf.latency_avg} ms"))
        if perf.router_avg is not None:
            facts.append(Fact(f"Latencia media al router {perf.router_avg} ms", "Ping periódico",
                              f"{perf.router_avg} ms"))
        if perf.jitter_avg is not None:
            facts.append(Fact(f"Jitter medio {perf.jitter_avg} ms", "Ping periódico", f"{perf.jitter_avg} ms"))
        if perf.loss_avg is not None:
            facts.append(Fact(f"Pérdida media {perf.loss_avg} %", "Ping periódico", f"{perf.loss_avg} %"))
        for e in perf.events:
            facts.append(Fact(f"{e.kind.replace('_', ' ').capitalize()} desde {e.start}"
                              + (f" hasta {e.end}" if e.end else "") + f": {e.detail}", "Ping periódico"))
        local_events = [e for e in perf.events if e.scope == "local"]
        isp_events = [e for e in perf.events if e.scope == "proveedor"]
        if perf.router_avg is not None and perf.router_avg > 20:
            scores["router"] += 1
            scores["equipo_wifi"] += 1
            why["equipo_wifi"].append(f"el router tarda {perf.router_avg} ms en responder (normal < 10 ms)")
        if local_events:
            scores["equipo_wifi"] += len(local_events)
            scores["router"] += len(local_events) * 0.7
            why["router"].append(f"{len(local_events)} cortes en los que ni el router respondía")
        if isp_events:
            scores["proveedor"] += len(isp_events)
            why["proveedor"].append(f"{len(isp_events)} problemas con el router respondiendo bien")
        if perf.dns_fail_pct is not None:
            facts.append(Fact(f"DNS: {perf.dns_fail_pct} % sin respuesta, media {perf.dns_avg} ms",
                              "Prueba activa"))
            if perf.dns_fail_pct > 10 or (perf.dns_avg or 0) > 200:
                scores["dns"] += 2
                why["dns"].append("los servidores DNS fallan o tardan mucho")

    if wifi is not None and getattr(wifi, "signal", None) is not None:
        facts.append(Fact(f"Señal wifi de este equipo: {wifi.signal} %", "Tarjeta de red de este equipo",
                          f"{wifi.signal} %"))
        if wifi.signal < 45:
            scores["equipo_wifi"] += 2
            why["equipo_wifi"].append(f"la señal wifi es baja ({wifi.signal} %)")

    if speed is not None and speed.down_mbps is not None:
        facts.append(Fact(f"Último test de velocidad: {speed.down_mbps} Mbit/s de bajada", "Test de velocidad",
                          f"{speed.down_mbps} Mbit/s"))
        if contracted_down:
            pct = round(100 * speed.down_mbps / contracted_down)
            facts.append(Fact(f"Eso es el {pct} % de lo contratado ({contracted_down} Mbit/s)", "Cálculo"))
            if pct < 50:
                scores["proveedor"] += 1
                scores["equipo_wifi"] += 1
                why["proveedor"].append(f"la velocidad medida es el {pct} % de la contratada")
    if devices_online is not None:
        facts.append(Fact(f"{devices_online} aparatos conectados en el último escaneo", "Escaneo ARP/ping"))
    if traffic_down_bps is not None:
        facts.append(Fact(f"Bajada total ahora: {round(traffic_down_bps / 1e6, 1)} Mbit/s", "Router (UPnP)"))

    # hipótesis
    if scores["equipo_wifi"] >= 2:
        hyps.append(Hypothesis("El problema está en el wifi de este equipo", _conf(scores["equipo_wifi"]),
                               why["equipo_wifi"] or ["varias medidas locales malas"],
                               "Conecta este equipo por cable o acércate al router y repite la prueba: si mejora, "
                               "es la cobertura wifi."))
    if scores["router"] >= 1.5:
        hyps.append(Hypothesis("El router se satura o se cuelga", _conf(scores["router"]), why["router"],
                               "Reinícialo y mira si los cortes vuelven. Si tiene muchos años, valora cambiarlo.",
                               ["podría ser solo la cobertura wifi de este equipo"]))
    if scores["proveedor"] >= 1:
        hyps.append(Hypothesis("El problema viene del proveedor de Internet", _conf(scores["proveedor"]),
                               why["proveedor"],
                               "Genera el informe para el proveedor (Mi conexión) y llámales con las fechas.",
                               ["si alguien descargaba mucho en esos momentos, la línea podía estar llena"]))
    if scores["dns"] >= 2:
        hyps.append(Hypothesis("Los servidores DNS van mal", _conf(scores["dns"]), why["dns"],
                               "Compara servidores en Mi conexión → DNS y cambia a uno más rápido en el router."))
    if traffic_down_bps is not None and contracted_down and traffic_down_bps / 1e6 > 0.8 * contracted_down:
        hyps.append(Hypothesis("La línea está llena por descargas de algún aparato", 0.6,
                               [f"bajada actual {round(traffic_down_bps / 1e6, 1)} Mbit/s, cerca de lo contratado"],
                               "Mira qué aparatos están conectados y pausa las descargas grandes."))
    best = max(scores, key=scores.get)
    bottleneck = best if scores[best] >= 1.5 else None
    return Diagnosis(facts, sorted(hyps, key=lambda h: -h.confidence), bottleneck,
                     "; ".join(why[best]) if bottleneck else "")


def _conf(score: float) -> float:
    return round(min(0.85, 0.3 + score * 0.12), 2)
