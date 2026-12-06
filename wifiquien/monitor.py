"""Detector de cortes y latencia: ¿va el wifi? ¿va Internet? ¿de quién es la culpa?

Hace ping al router (tu red local) y a un servidor de Internet. Con las dos respuestas
sabe distinguir un corte del wifi/router de un corte de la operadora, y apunta cuánto
tarda cada uno en responder (la latencia) para dibujar la gráfica de calidad.

AVISO DE PRIVACIDAD: para saber si Internet funciona hay que enviar un ping a un
servidor de fuera (por defecto 1.1.1.1 de Cloudflare). Es lo único que WifiQuién manda
a Internet además de la descarga de la base de fabricantes, y solo si activas esta función.
"""

from __future__ import annotations

from dataclasses import dataclass

from wifiquien.scanner import default_gateway, ping_ms

# Servidor neutro para comprobar si hay Internet. No se le envían datos: solo un ping.
INTERNET_TARGET = "1.1.1.1"

OK = "ok"               # router e Internet van
NO_INTERNET = "sin_internet"   # el router responde pero no hay Internet (culpa de la operadora)
NO_RED = "sin_red"      # ni el router responde (wifi/cable/router)


@dataclass
class ConnState:
    router_ok: bool
    internet_ok: bool
    router_ms: float | None = None
    internet_ms: float | None = None

    @property
    def status(self) -> str:
        if not self.router_ok:
            return NO_RED
        return OK if self.internet_ok else NO_INTERNET

    @property
    def text(self) -> str:
        return {
            OK: "Todo va bien: router e Internet responden.",
            NO_INTERNET: "Tu red funciona, pero no hay Internet. Suele ser culpa de la operadora.",
            NO_RED: "No se llega ni al router. Revisa el wifi o el cable.",
        }[self.status]


def latency_words(ms: float | None) -> str:
    """Cómo de rápida responde la conexión, en palabras."""
    if ms is None:
        return "sin respuesta"
    if ms < 30:
        return "muy rápida"
    if ms < 80:
        return "buena"
    if ms < 150:
        return "algo lenta"
    return "lenta"


def check(gateway: str | None = None, internet_target: str = INTERNET_TARGET) -> ConnState:
    gw = gateway or default_gateway()
    router_ms = ping_ms(gw, timeout_ms=800) if gw else None
    # Solo preguntamos por Internet si el router responde (si no, ya sabemos el resultado)
    internet_ms = ping_ms(internet_target, timeout_ms=1500) if router_ms is not None else None
    return ConnState(router_ok=router_ms is not None, internet_ok=internet_ms is not None,
                     router_ms=router_ms, internet_ms=internet_ms)
