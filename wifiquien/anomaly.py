"""Anomaly Detection: detecta lo que se sale de lo normal SIN llamarlo ataque.

Cada anomalía lleva: qué se observó (evidencia con valores), por qué se considera anómalo, confianza (0-1),
una puntuación (desviaciones robustas respecto a la mediana), posibles explicaciones (varias, empezando
por las inocentes) y una recomendación. Se usa estadística robusta (mediana y MAD) para que un pico
aislado no estropee la referencia.

Reglas que se evalúan (solo con datos reales y referencia suficiente):
- latencia a Internet muy por encima de lo habitual;
- pérdida de paquetes muy por encima de lo habitual;
- número de aparatos conectados muy por encima de lo habitual;
- tráfico de Internet (bajada/subida) muy por encima de lo habitual;
- aparato conectado a una hora en la que casi nunca está (desde device_intel);
- aparato nuevo y desconocido conectado de madrugada;
- muchos aparatos nuevos en poco tiempo.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

MIN_BASELINE = 30          # medidas mínimas para tener referencia
Z_ALERT = 4.0              # desviaciones robustas para considerarlo anómalo


@dataclass
class Anomaly:
    kind: str
    title: str
    evidence: dict
    reason: str
    confidence: float
    score: float
    explanations: list[str]
    advice: str
    device_key: str = ""
    at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    @property
    def dedup(self) -> str:
        return f"{self.kind}:{self.device_key}"


def robust_z(value: float, baseline: list[float]) -> tuple[float, float, float] | None:
    """(z, mediana, mad) o None si no hay referencia suficiente. MAD escalada (×1,4826)."""
    vals = [v for v in baseline if v is not None]
    if len(vals) < MIN_BASELINE:
        return None
    med = statistics.median(vals)
    mad = statistics.median(abs(v - med) for v in vals) * 1.4826
    if mad == 0:
        mad = max(abs(med) * 0.05, 1e-9)
    return (value - med) / mad, med, mad


def _confidence(z: float, n: int) -> float:
    return round(min(0.95, 0.35 + min(z, 12) / 24 + min(n, 500) / 2000), 2)


def metric_spike(kind: str, title: str, value: float, baseline: list[float], unit: str, explanations: list[str],
                 advice: str, min_abs: float = 0.0, device_key: str = "") -> Anomaly | None:
    """Valor actual muy por encima de lo habitual (solo hacia arriba)."""
    r = robust_z(value, baseline)
    if r is None:
        return None
    z, med, mad = r
    if z < Z_ALERT or value - med < min_abs:
        return None
    return Anomaly(kind, title,
                   {"valor_actual": f"{round(value, 1)} {unit}", "habitual_mediana": f"{round(med, 1)} {unit}",
                    "medidas_de_referencia": len([v for v in baseline if v is not None]),
                    "desviaciones": round(z, 1)},
                   f"El valor actual está {round(z, 1)} desviaciones por encima de lo habitual.",
                   _confidence(z, len(baseline)), round(z, 2), explanations, advice, device_key)


def check_latency(engine, hours: float = 168) -> list[Anomaly]:
    out = []
    rows = engine.series("latencia_internet", hours)
    if len(rows) > MIN_BASELINE:
        recent = [r["value"] for r in rows[-3:] if r["value"] is not None]
        base = [r["value"] for r in rows[:-3]]
        if len(recent) == 3:
            a = metric_spike("latencia", "Latencia a Internet mucho más alta de lo normal", statistics.median(recent),
                             base, "ms",
                             ["Alguien está descargando o subiendo mucho (copias en la nube, juegos, vídeos).",
                              "El wifi de este equipo tiene mala señal o interferencias.",
                              "Problema puntual del proveedor de Internet."],
                             "Mira en Conexión → Tráfico si hay mucho tráfico y en Conexión → Rendimiento si el router "
                             "también tarda (red local) o solo Internet (proveedor).", min_abs=30)
            if a:
                out.append(a)
    rows = engine.series("perdida", hours)
    if len(rows) > MIN_BASELINE:
        recent = [r["value"] for r in rows[-3:] if r["value"] is not None]
        if len(recent) == 3 and min(recent) > 0:
            a = metric_spike("perdida", "Pérdida de paquetes por encima de lo normal", statistics.median(recent),
                             [r["value"] for r in rows[:-3]], "%",
                             ["Mala señal wifi o interferencias.", "Router o cable en mal estado.",
                              "Saturación de la línea."],
                             "Prueba por cable: si se arregla, es el wifi. Si sigue, reinicia el router y avisa al "
                             "proveedor si persiste.", min_abs=10)
            if a:
                out.append(a)
    return out


def check_device_count(engine, current: int, hours: float = 336) -> Anomaly | None:
    base = [r["value"] for r in engine.series("aparatos", hours)][:-1]
    return metric_spike("aparatos", "Más aparatos conectados de lo habitual", current, base, "aparatos",
                        ["Tienes visitas o has conectado aparatos nuevos.",
                         "Aparatos que normalmente duermen se han despertado (actualizaciones nocturnas).",
                         "Alguien que no conoces está usando tu wifi."],
                        "Revisa la lista de aparatos: marca los conocidos y, si hay alguno que no reconoces, cambia "
                        "la contraseña del wifi.", min_abs=3)


def check_traffic(engine, scope: str = "internet", hours: float = 168) -> list[Anomaly]:
    out = []
    for direction, label in (("bajada", "Descarga"), ("subida", "Subida")):
        rows = engine.series(f"{direction}_{scope}", hours)
        if len(rows) <= MIN_BASELINE:
            continue
        recent = [r["value"] for r in rows[-3:] if r["value"] is not None]
        if len(recent) < 3:
            continue
        a = metric_spike(f"trafico_{direction}", f"{label} mucho mayor de lo habitual", statistics.median(recent) / 1e6,
                         [r["value"] / 1e6 for r in rows[:-3] if r["value"] is not None], "Mbit/s",
                         ["Una actualización grande (sistema, consola, juegos).",
                          "Copia de seguridad o sincronización en la nube." if direction == "subida" else
                          "Alguien viendo vídeo en alta calidad o descargando.",
                          "Un aparato haciendo algo que no esperas."],
                         "Si te molesta, mira qué aparatos están conectados ahora. No hay datos de qué aplicación es: "
                         "los contadores del router solo dan el total.", min_abs=2)
        if a:
            out.append(a)
    return out


def check_new_devices(new_devices, now: datetime | None = None) -> list[Anomaly]:
    """Aparatos nuevos y sin marcar: si llegan de madrugada o muchos a la vez, se avisa (sin llamarlo ataque)."""
    now = now or datetime.now()
    out = []
    unknown = [d for d in new_devices if not getattr(d, "known", False) and not getattr(d, "trusted", False)]
    if 1 <= now.hour < 6:
        for d in unknown:
            out.append(Anomaly("nuevo_madrugada", "Aparato nuevo conectado de madrugada",
                               {"aparato": d.display_name, "ip": d.ip, "mac": d.mac, "hora": now.strftime("%H:%M")},
                               "Es la primera vez que se ve y ha aparecido a una hora con poca actividad.",
                               0.5, 1.0,
                               ["Un aparato tuyo que se ha actualizado o reiniciado y ha cambiado de MAC.",
                                "Un móvil con MAC aleatoria que se ha vuelto a conectar.",
                                "Alguien que no conoces se ha conectado a tu wifi."],
                               "Si no lo reconoces por la mañana, cambia la contraseña del wifi.", d.key))
    if len(unknown) >= 5:
        out.append(Anomaly("muchos_nuevos", "Muchos aparatos nuevos a la vez",
                           {"nuevos": len(unknown), "ejemplos": ", ".join(d.display_name for d in unknown[:5])},
                           "Han aparecido 5 o más aparatos desconocidos en un mismo escaneo.",
                           0.55, float(len(unknown)),
                           ["Primer escaneo de una red nueva.", "Reinicio del router con aparatos que cambian de MAC.",
                            "Visitas con varios aparatos.", "Acceso no autorizado al wifi."],
                           "Revisa la lista y marca los conocidos. Si sobran, cambia la contraseña del wifi."))
    return out


def from_deviation(dev) -> Anomaly:
    return Anomaly("hora_inusual", dev.title, dev.evidence, dev.reason, dev.confidence, 1.0,
                   ["Cambio de rutina (vacaciones, horario distinto).", "Actualización automática nocturna.",
                    "Alguien usando el aparato a una hora poco habitual."],
                   "Solo es informativo: compruébalo si te parece raro.", dev.key)


def run_all(engine, current_devices=None, new_devices=None, profiles=None) -> list[Anomaly]:
    out = check_latency(engine) + check_traffic(engine)
    if current_devices is not None:
        a = check_device_count(engine, len(current_devices))
        if a:
            out.append(a)
    if new_devices:
        out += check_new_devices(new_devices)
    for dev in profiles or []:
        out.append(from_deviation(dev))
    return out


def recent_window(hours: float) -> str:
    return (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
