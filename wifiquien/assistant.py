"""Asistente con IA (opcional, desactivado por defecto).

Qué hace: convierte el diagnóstico de tu red en un RESUMEN ANÓNIMO (solo números y categorías: latencias,
pérdida, señal, canal, nº de aparatos… sin MACs, IPs, nombres de red, nombres de aparatos ni de personas),
te lo enseña tal cual y, SOLO si pulsas «Enviar», lo manda a la API de Claude (Anthropic) con TU clave para
que te lo explique en lenguaje sencillo.

- Nada sale del equipo sin tu consentimiento explícito para ese envío concreto.
- La clave se guarda cifrada con DPAPI (solo tu usuario de Windows puede descifrarla).
- Necesita el paquete opcional `anthropic` (pip install "wifiquien[ia]"). Sin él, la función se muestra
  desactivada con el motivo; el resto de la app no cambia.
- La respuesta es una explicación, no una medida: la app la muestra como tal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MODEL = "claude-opus-5-5"
MAX_TOKENS = 16000

SYSTEM = (
    "Eres el asistente de WifiQuién, una app que analiza la red de casa. Recibes un resumen ANÓNIMO de "
    "medidas reales (y de hipótesis que la app ha calculado). Explícalo en español sencillo para alguien sin "
    "conocimientos técnicos: qué está bien, qué puede fallar y qué puede probar, en orden de facilidad. "
    "Reglas: distingue siempre lo medido de lo que es una hipótesis; no inventes datos que no estén en el "
    "resumen; si faltan datos, dilo y explica cómo conseguirlos; no recomiendes nada que afecte a redes o "
    "aparatos ajenos ni técnicas de ataque; no califiques nada como ataque sin pruebas. Respuesta breve: como "
    "mucho unos 8 puntos o párrafos cortos."
)

_MAC = re.compile(r"\b[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}\b")
_IPV4 = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")
_IPV6 = re.compile(r"\b[0-9A-Fa-f]{1,4}(:[0-9A-Fa-f]{0,4}){2,7}\b")


def available() -> tuple[bool, str]:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False, ('Falta el paquete opcional «anthropic». Instálalo con: pip install "wifiquien[ia]" '
                       "(o pip install anthropic).")
    return True, ""


def scrub(text: str, secrets: list[str] | None = None) -> str:
    """Quita MACs, IPs y cualquier texto sensible conocido (nombre de la red, de aparatos, de personas)."""
    out = _MAC.sub("[MAC]", text)
    out = _IPV4.sub("[IP]", out)
    out = _IPV6.sub("[IP]", out)
    names = {s.strip() for s in (secrets or []) if s and len(s.strip()) >= 3 and s.strip().lower() not in GENERIC}
    for s in sorted(names, key=len, reverse=True):
        out = re.sub(r"(?<!\w)" + re.escape(s) + r"(?!\w)", "[nombre]", out, flags=re.IGNORECASE)
    return out


# Etiquetas que la propia app pone a los aparatos: no identifican a nadie y el resumen las necesita.
GENERIC = {"router", "este equipo", "equipo", "wifi", "wi-fi", "red", "internet", "móvil", "movil", "portátil",
           "portatil", "ordenador", "tele", "televisión", "impresora", "cámara", "camara", "tablet", "consola",
           "altavoz", "desconocido", "aparato", "dns", "ping", "fuente"}


def _f(v, unit="", nd=0):
    if v is None:
        return "sin dato"
    return f"{round(v, nd) if nd else round(v)}{unit}"


def build_summary(diagnosis=None, perf=None, wifi=None, speed=None, devices_online: int | None = None,
                  contracted_down: float | None = None, secrets: list[str] | None = None) -> str:
    """Texto anónimo que se enviaría. Solo números y categorías; se le pasa además `scrub` por si acaso."""
    lines = ["Resumen anónimo de una red doméstica (medidas reales de la app WifiQuién):"]
    if perf is not None:
        lines.append(
            f"- Conexión (últimas horas): disponibilidad {_f(perf.availability_internet, ' %', 1)}, latencia media "
            f"{_f(perf.latency_avg, ' ms')}, p95 {_f(perf.latency_p95, ' ms')}, jitter {_f(perf.jitter_avg, ' ms')}, "
            f"pérdida {_f(perf.loss_avg, ' %', 1)}, latencia al router {_f(perf.router_avg, ' ms')}, cortes "
            f"registrados {len(getattr(perf, 'events', []) or [])}.")
    if wifi is not None and getattr(wifi, "connected", False):
        neigh = len(getattr(wifi, "neighbors", []) or [])
        lines.append(f"- Wifi de este equipo: banda {wifi.band or 'sin dato'}, canal {wifi.channel or 'sin dato'}, "
                     f"señal {_f(wifi.signal, ' %')}, velocidad de enlace {_f(wifi.rx_mbps, ' Mbit/s')}, "
                     f"redes vecinas visibles {neigh}.")
    elif wifi is None:
        lines.append("- Este equipo no está conectado por wifi (cable o sin datos de wifi).")
    if speed is not None:
        lines.append(f"- Último test de velocidad: bajada {_f(getattr(speed, 'down_mbps', None), ' Mbit/s', 1)}, "
                     f"subida {_f(getattr(speed, 'up_mbps', None), ' Mbit/s', 1)}.")
    if contracted_down:
        lines.append(f"- Velocidad contratada indicada por el usuario: {_f(contracted_down, ' Mbit/s')}.")
    if devices_online is not None:
        lines.append(f"- Aparatos conectados ahora: {devices_online}.")
    if diagnosis is not None:
        if diagnosis.facts:
            lines.append("Hechos medidos:")
            lines += [f"  · {f.text} (fuente: {f.source})" for f in diagnosis.facts[:15]]
        if diagnosis.hypotheses:
            lines.append("Hipótesis calculadas por la app (no son hechos):")
            lines += [f"  · {h.title} (confianza {int(h.confidence * 100)} %)" for h in diagnosis.hypotheses[:6]]
        if diagnosis.bottleneck:
            lines.append(f"Tramo con más síntomas según la app: {diagnosis.bottleneck}.")
    lines.append("Pregunta: explícame qué pasa con mi conexión y qué puedo probar.")
    return scrub("\n".join(lines), secrets)


@dataclass
class Reply:
    ok: bool
    text: str
    model: str = ""
    note: str = ""


def _client(api_key: str):
    import anthropic

    return anthropic.Anthropic(api_key=api_key, timeout=120.0)


def explain(summary: str, api_key: str, client=None) -> Reply:
    """Envía el resumen (ya aprobado por el usuario) y devuelve la explicación. `client` se inyecta en tests."""
    if not api_key and client is None:
        return Reply(False, "", note="Falta la clave de la API.")
    try:
        import anthropic
    except ImportError:
        return Reply(False, "", note=available()[1])
    cli = client or _client(api_key)
    try:
        # fallbacks="default": si el modelo rechaza la petición por política, la API la repite en otro modelo
        resp = cli.beta.messages.create(
            model=MODEL, max_tokens=MAX_TOKENS, system=SYSTEM,
            messages=[{"role": "user", "content": summary}],
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
    except anthropic.AuthenticationError:
        return Reply(False, "", note="La clave de la API no es válida.")
    except anthropic.PermissionDeniedError:
        return Reply(False, "", note="La clave no tiene permiso para usar este modelo.")
    except anthropic.RateLimitError:
        return Reply(False, "", note="Límite de uso alcanzado. Prueba más tarde.")
    except anthropic.APIStatusError as exc:
        return Reply(False, "", note=f"Error del servicio ({exc.status_code}). Prueba más tarde.")
    except anthropic.APIConnectionError:
        return Reply(False, "", note="No se pudo conectar con la API. Revisa tu conexión a Internet.")
    if getattr(resp, "stop_reason", None) == "refusal":
        return Reply(False, "", getattr(resp, "model", ""), "El modelo no ha querido responder a esta consulta.")
    text = "\n".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
    note = "Respuesta cortada por longitud." if getattr(resp, "stop_reason", None) == "max_tokens" else ""
    return Reply(bool(text), text, getattr(resp, "model", MODEL), note or ("" if text else "Respuesta vacía."))
