"""Práctica guiada: una ficha de laboratorio que se corrige sola con los datos de tu red.

El alumno busca cada dato con los comandos del sistema (ipconfig, arp, ping...) y lo
escribe. WifiQuién lo compara con lo que ha medido él y explica la respuesta. Al final
se puede guardar la hoja en HTML para entregarla.
"""

from __future__ import annotations

import html
import ipaddress
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from wifiquien import APP_NAME, __version__
from wifiquien.learn import LearnContext

IS_WINDOWS = sys.platform.startswith("win")


@dataclass
class Step:
    id: str
    question: str
    command: str
    hint: str
    expected: Callable[[LearnContext, int], str | None]     # respuesta correcta (o None si no se sabe)
    compare: Callable[[str, str], bool]


@dataclass
class Result:
    step: Step
    answer: str
    expected: str | None
    ok: bool | None   # None = no se puede comprobar (falta un escaneo)


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text.strip().lower())


def _same(a: str, b: str) -> bool:
    return _norm(a) == _norm(b)


def _same_mac(a: str, b: str) -> bool:
    clean = lambda s: re.sub(r"[^0-9a-f]", "", s.lower())  # noqa: E731
    return clean(a) == clean(b) and len(clean(a)) == 12


def _same_number(a: str, b: str) -> bool:
    m = re.search(r"\d+", a.replace(".", "").replace(",", ""))
    return bool(m) and int(m.group()) == int(b)


def _contains(a: str, b: str) -> bool:
    first = _norm(b.split()[0]) if b.split() else ""
    return bool(first) and first in _norm(a)


def _same_mask(a: str, b: str) -> bool:
    """Acepta /24, 24 o 255.255.255.0."""
    prefix = int(b)
    text = a.strip().lstrip("/")
    if text.isdigit():
        return int(text) == prefix
    try:
        return ipaddress.IPv4Network(f"0.0.0.0/{text}").prefixlen == prefix
    except ValueError:
        return False


def _one_of(a: str, b: str) -> bool:
    return any(_same(a, x) for x in b.split(" o "))


def _net(ctx: LearnContext) -> ipaddress.IPv4Network | None:
    try:
        return ipaddress.IPv4Network(ctx.network) if ctx.network else None
    except ValueError:
        return None


def steps() -> list[Step]:
    ipconfig = "ipconfig /all" if IS_WINDOWS else "ip addr"
    route = "route print -4" if IS_WINDOWS else "ip route"
    arp = "arp -a" if IS_WINDOWS else "ip neigh"
    wlan = "netsh wlan show interfaces" if IS_WINDOWS else "nmcli dev wifi"
    return [
        Step("ip", "¿Cuál es la dirección IPv4 de tu equipo?", ipconfig,
             "Busca «Dirección IPv4» en el adaptador que está conectado.",
             lambda c, n: c.local_ip, _same),
        Step("mask", "¿Qué máscara de subred tiene tu red? (vale 255.255.255.0 o /24)", ipconfig,
             "Busca «Máscara de subred».",
             lambda c, n: str(_net(c).prefixlen) if _net(c) else None, _same_mask),
        Step("gateway", "¿Cuál es la IP de tu puerta de enlace (el router)?", route,
             "En la línea 0.0.0.0, la columna «Puerta de enlace».",
             lambda c, n: c.gateway_ip, _same),
        Step("gwmac", "¿Cuál es la MAC de tu router?", arp,
             "Busca la IP del router en la tabla ARP: la columna de al lado es su MAC.",
             lambda c, n: c.gateway_mac, _same_mac),
        Step("vendor", "¿Qué fabricante hizo tu router? (míralo por los 3 primeros bytes de su MAC)",
             "https://www.wireshark.org/tools/oui-lookup.html",
             "Busca los 3 primeros bytes de la MAC del router en una base de datos OUI.",
             lambda c, n: c.gateway_vendor, _contains),
        Step("hosts", "¿Cuántos aparatos caben como máximo en tu subred?", ipconfig,
             "Con /24 quedan 8 bits para aparatos: 2⁸ = 256, menos la dirección de red y la de broadcast.",
             lambda c, n: str(_net(c).num_addresses - 2) if _net(c) else None, _same_number),
        Step("broadcast", "¿Cuál es la dirección de broadcast de tu red?", ipconfig,
             "Es la última dirección de la subred (todos los bits de aparato a 1).",
             lambda c, n: str(_net(c).broadcast_address) if _net(c) else None, _same),
        Step("count", "¿Cuántos dispositivos ha encontrado WifiQuién en tu red ahora mismo?", "WifiQuién",
             "Mira el número grande de la pantalla de Dispositivos.",
             lambda c, n: str(n) if n else None, _same_number),
        Step("dns", "¿A qué servidor DNS pregunta tu equipo? (escribe uno)", ipconfig,
             "Busca «Servidores DNS».",
             lambda c, n: " o ".join(c.dns_servers) if c.dns_servers else None, _one_of),
        Step("channel", "¿En qué canal va tu wifi?", wlan,
             "Busca «Canal».",
             lambda c, n: str(c.wifi_channel) if c.wifi_channel else None, _same_number),
        Step("private", "Tu IP, ¿es privada o pública?", ipconfig,
             "Las que empiezan por 10., 172.16-31. o 192.168. son privadas.",
             lambda c, n: ("privada" if ipaddress.IPv4Address(c.local_ip).is_private else "pública")
             if c.local_ip else None, _same),
    ]


def grade(step: Step, answer: str, ctx: LearnContext, device_count: int = 0) -> Result:
    try:
        expected = step.expected(ctx, device_count)
    except (ValueError, TypeError):
        expected = None
    if expected is None or not answer.strip():
        return Result(step, answer, expected, None if expected is None else False)
    try:
        ok = step.compare(answer, expected)
    except (ValueError, TypeError):
        ok = False
    return Result(step, answer, expected, ok)


def score(results: list[Result]) -> tuple[int, int]:
    graded = [r for r in results if r.ok is not None]
    return sum(1 for r in graded if r.ok), len(graded)


def worksheet_html(results: list[Result], student: str = "", network: str = "") -> str:
    good, total = score(results)
    rows = ""
    for i, r in enumerate(results, 1):
        mark, color = {True: ("Bien", "#0f8f87"), False: ("Mal", "#c93c3c"), None: ("Sin corregir", "#5b6b7a")}[r.ok]
        rows += (f"<tr><td>{i}</td><td>{html.escape(r.step.question)}<br><span class='muted'>Comando: "
                 f"<code>{html.escape(r.step.command)}</code></span></td>"
                 f"<td class='mono'>{html.escape(r.answer or '—')}</td>"
                 f"<td class='mono'>{html.escape(r.expected or '—')}</td>"
                 f"<td style='color:{color}; font-weight:bold'>{mark}</td></tr>")
    when = datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<title>Práctica de redes — {APP_NAME}</title>
<style>
 body {{ font-family: 'Segoe UI', Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color:#1a2430 }}
 h1 {{ color:#0f8f87 }} .muted {{ color:#6b7a89; font-size:.9em }}
 table {{ border-collapse: collapse; width: 100% }} th, td {{ text-align:left; padding:.5rem; border-bottom:1px solid #e3e8ee; vertical-align: top }}
 th {{ background:#eef3f6 }} .mono {{ font-family: Consolas, monospace }}
</style></head><body>
<h1>Práctica: conoce tu red</h1>
<p>Alumno/a: <b>{html.escape(student or '________________')}</b> · Red {html.escape(network)} · {when}</p>
<p><b>Nota: {good} de {total}</b> preguntas comprobables.</p>
<table><tr><th>#</th><th>Pregunta</th><th>Respuesta</th><th>Valor medido</th><th>Resultado</th></tr>{rows}</table>
<p class="muted">Corregido automáticamente por {APP_NAME} {__version__} con los datos reales de la red.</p>
</body></html>"""
