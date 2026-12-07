"""Backends del gateway: convierten las reglas en configuración real del sistema.

IMPORTANTE: el gateway solo controla el tráfico que lo ATRAVIESA. Funciona si este equipo Linux hace de
router (los aparatos lo usan como puerta de enlace) o está en medio del camino (puente). Un programa en
un PC normal de la red no puede bloquear a los demás aparatos: su tráfico no pasa por él.

- NftablesBackend: genera una tabla `inet wifiquien` y la carga de forma atómica con `nft -f -`
  (requiere root). Bloqueo de Internet = descartar en la cadena forward lo que entra por la interfaz LAN
  con esa MAC de origen. Red completa = además, descartar en la cadena input (no puede usar ni el DNS ni
  el DHCP del gateway). Límite de velocidad = la conexión se marca (ct mark) y se descartan los paquetes
  que superan la tasa (límite combinado de bajada y subida, por vigilancia simple).
- Dnsmasq (filtro DNS): escribe un archivo `address=/dominio/0.0.0.0` y recarga dnsmasq. Solo afecta a los
  aparatos que usen el gateway como servidor DNS; quien use otro DNS (o DNS cifrado) no queda filtrado.
- Consumo por aparato: una tabla aparte (`inet wifiquien_acct`) que NO se borra al reaplicar reglas, con dos
  conjuntos dinámicos con contador por IP (subida = sale por la LAN hacia fuera; bajada = entra en la LAN). La
  IP se traduce a MAC con la tabla de vecinos del gateway (`ip neigh`). Solo cuenta lo que pasa por el gateway
  y lo que no se ha descartado. Requiere indicar la interfaz LAN (`--lan-if`).
- DryRunBackend: no toca el sistema; guarda lo que habría ejecutado. Para pruebas y para revisar antes.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from wifiquien_gateway.state import SCOPE_FULL, SCOPE_INTERNET, SCOPE_PAUSE

TABLE = "wifiquien"
ACCT_TABLE = "wifiquien_acct"
_RULE_RE = re.compile(r"ether saddr ([0-9a-fA-F:]{17}).*?comment \"wq:([a-z_]+)\"")


@dataclass
class ApplyResult:
    ok: bool
    detail: str = ""
    script: str = ""
    dns_file: str = ""


@dataclass
class NetConfig:
    lan_if: str = ""                 # p. ej. br-lan o eth1 (vacío = cualquier interfaz)
    dnsmasq_file: str = ""           # p. ej. /etc/dnsmasq.d/wifiquien-bloqueos.conf (vacío = sin filtro DNS)
    dnsmasq_reload: list[str] = field(default_factory=lambda: ["systemctl", "restart", "dnsmasq"])


def build_nft(effective: dict[str, dict], cfg: NetConfig) -> str:
    lan = f'iifname "{cfg.lan_if}" ' if cfg.lan_if else ""
    fwd, inp = [], []
    for i, (mac, r) in enumerate(sorted(effective.items()), start=1):
        mac_l = mac.lower()
        scope = r.get("scope")
        if scope in (SCOPE_INTERNET, SCOPE_PAUSE, SCOPE_FULL):
            fwd.append(f'{lan}ether saddr {mac_l} drop comment "wq:{scope}"')
        if scope == SCOPE_FULL:
            inp.append(f'{lan}ether saddr {mac_l} drop comment "wq:{scope}"')
        kbit = r.get("rate_kbit")
        if kbit and scope is None:
            mark = 0x5700 + i
            kbytes = max(1, int(kbit) // 8)
            fwd.append(f'{lan}ether saddr {mac_l} ct mark set {hex(mark)} comment "wq:marca"')
            fwd.append(f'ct mark {hex(mark)} limit rate over {kbytes} kbytes/second drop comment "wq:limite"')
    body_f = "".join(f"\t\t{x}\n" for x in fwd)
    body_i = "".join(f"\t\t{x}\n" for x in inp)
    return (f"table inet {TABLE} {{}}\n"
            f"delete table inet {TABLE}\n"
            f"table inet {TABLE} {{\n"
            f"\tchain forward {{\n\t\ttype filter hook forward priority -10; policy accept;\n{body_f}\t}}\n"
            f"\tchain input {{\n\t\ttype filter hook input priority -10; policy accept;\n{body_i}\t}}\n"
            f"}}\n")


def build_accounting(cfg: NetConfig) -> str:
    """Tabla de contadores por IP. Se crea una vez y se conserva (sus contadores no se pierden al reaplicar)."""
    if not cfg.lan_if:
        return ""
    lan = cfg.lan_if
    return (f"table inet {ACCT_TABLE} {{\n"
            f"\tset up4 {{ type ipv4_addr; size 4096; flags dynamic; }}\n"
            f"\tset down4 {{ type ipv4_addr; size 4096; flags dynamic; }}\n"
            f"\tchain forward {{ type filter hook forward priority 10; policy accept; }}\n"
            f"}}\n"
            f"flush chain inet {ACCT_TABLE} forward\n"
            f'add rule inet {ACCT_TABLE} forward iifname "{lan}" update @up4 {{ ip saddr counter }}\n'
            f'add rule inet {ACCT_TABLE} forward oifname "{lan}" update @down4 {{ ip daddr counter }}\n')


def parse_set_counters(json_text: str) -> dict[str, int]:
    """`nft -j list set …` -> {IP: bytes}."""
    out: dict[str, int] = {}
    try:
        data = json.loads(json_text or "{}")
    except json.JSONDecodeError:
        return out
    for item in data.get("nftables", []):
        st = item.get("set")
        if not st:
            continue
        for el in st.get("elem", []) or []:
            e = el.get("elem", el) if isinstance(el, dict) else None
            if not isinstance(e, dict):
                continue
            val, counter = e.get("val"), e.get("counter") or {}
            if isinstance(val, str):
                out[val] = int(counter.get("bytes", 0))
    return out


def parse_neigh(json_text: str) -> dict[str, str]:
    """`ip -j neigh show` -> {IP: MAC}."""
    try:
        rows = json.loads(json_text or "[]")
    except json.JSONDecodeError:
        return {}
    return {r["dst"]: r["lladdr"].upper() for r in rows if isinstance(r, dict) and r.get("dst") and r.get("lladdr")}


def merge_usage(up: dict[str, int], down: dict[str, int], neigh: dict[str, str]) -> list[dict]:
    ips = sorted(set(up) | set(down))
    return [{"ip": ip, "mac": neigh.get(ip), "up_bytes": up.get(ip, 0), "down_bytes": down.get(ip, 0)} for ip in ips]


def build_dnsmasq(domains: list[str]) -> str:
    lines = ["# Generado por WifiQuién Gateway. No lo edites a mano: se reescribe."]
    for d in domains:
        lines += [f"address=/{d}/0.0.0.0", f"address=/{d}/::"]
    return "\n".join(lines) + "\n"


def parse_applied(nft_text: str) -> dict[str, set[str]]:
    """Lee la tabla cargada (salida de `nft list table`) -> {MAC: {ámbitos}}. Sirve para VERIFICAR."""
    out: dict[str, set[str]] = {}
    for m in _RULE_RE.finditer(nft_text):
        out.setdefault(m.group(1).upper(), set()).add(m.group(2))
    return out


class Backend:
    name = "base"

    def __init__(self, cfg: NetConfig | None = None):
        self.cfg = cfg or NetConfig()

    def apply(self, effective: dict[str, dict], dns_blocklist: list[str]) -> ApplyResult:
        raise NotImplementedError

    def applied(self) -> dict[str, set[str]]:
        raise NotImplementedError

    def check(self) -> list[str]:
        """Problemas que impiden funcionar (lista vacía = listo)."""
        return []

    def setup_accounting(self) -> str:
        """Prepara los contadores por aparato. Devuelve un problema o cadena vacía."""
        return "" if self.cfg.lan_if else "Sin --lan-if no se puede medir el consumo por aparato."

    def usage(self) -> list[dict]:
        """[{ip, mac, up_bytes, down_bytes}] acumulado desde que arrancó el gateway."""
        return []


class DryRunBackend(Backend):
    name = "simulacion"

    def __init__(self, cfg: NetConfig | None = None):
        super().__init__(cfg)
        self.last_script = ""
        self.last_dns = ""
        self.applies = 0
        self.fake_usage: list[dict] = []     # solo pruebas: lo que devolvería el sistema

    def apply(self, effective, dns_blocklist) -> ApplyResult:
        self.last_script = build_nft(effective, self.cfg)
        self.last_dns = build_dnsmasq(dns_blocklist) if self.cfg.dnsmasq_file else ""
        self.applies += 1
        return ApplyResult(True, "Simulación: no se ha cambiado nada en el sistema.", self.last_script, self.last_dns)

    def applied(self) -> dict[str, set[str]]:
        return parse_applied(self.last_script)

    def usage(self) -> list[dict]:
        return [dict(u) for u in self.fake_usage]


class NftablesBackend(Backend):
    name = "nftables"

    def check(self) -> list[str]:
        problems = []
        if not sys.platform.startswith("linux"):
            problems.append("El backend nftables solo funciona en Linux.")
        if not shutil.which("nft"):
            problems.append("No se encuentra la orden «nft» (instala el paquete nftables).")
        try:
            import os

            if hasattr(os, "geteuid") and os.geteuid() != 0:
                problems.append("Hay que ejecutar el gateway como root (o con CAP_NET_ADMIN).")
        except Exception:  # noqa: BLE001
            pass
        try:
            fwd = Path("/proc/sys/net/ipv4/ip_forward").read_text().strip()
            if fwd != "1":
                problems.append("El reenvío IP está desactivado (net.ipv4.ip_forward=0): este equipo no está "
                                "haciendo de router, así que no pasa tráfico de otros aparatos por él.")
        except OSError:
            pass
        return problems

    def apply(self, effective, dns_blocklist) -> ApplyResult:
        script = build_nft(effective, self.cfg)
        p = subprocess.run(["nft", "-f", "-"], input=script, capture_output=True, text=True, timeout=20)
        if p.returncode != 0:
            return ApplyResult(False, f"nft devolvió un error: {p.stderr.strip()[:400]}", script)
        dns = ""
        if self.cfg.dnsmasq_file:
            dns = build_dnsmasq(dns_blocklist)
            path = Path(self.cfg.dnsmasq_file)
            old = path.read_text(encoding="utf-8") if path.exists() else None
            if old != dns:
                path.write_text(dns, encoding="utf-8")
                r = subprocess.run(self.cfg.dnsmasq_reload, capture_output=True, text=True, timeout=30)
                if r.returncode != 0:
                    return ApplyResult(False, f"Reglas cargadas, pero dnsmasq no se recargó: {r.stderr.strip()[:300]}",
                                       script, dns)
        return ApplyResult(True, "Reglas cargadas en nftables.", script, dns)

    def applied(self) -> dict[str, set[str]]:
        p = subprocess.run(["nft", "list", "table", "inet", TABLE], capture_output=True, text=True, timeout=10)
        return parse_applied(p.stdout) if p.returncode == 0 else {}

    def setup_accounting(self) -> str:
        script = build_accounting(self.cfg)
        if not script:
            return super().setup_accounting()
        p = subprocess.run(["nft", "-f", "-"], input=script, capture_output=True, text=True, timeout=20)
        return "" if p.returncode == 0 else f"No se pudieron crear los contadores: {p.stderr.strip()[:300]}"

    def usage(self) -> list[dict]:
        if not self.cfg.lan_if:
            return []

        def read(name):
            p = subprocess.run(["nft", "-j", "list", "set", "inet", ACCT_TABLE, name], capture_output=True,
                               text=True, timeout=10)
            return parse_set_counters(p.stdout) if p.returncode == 0 else {}

        n = subprocess.run(["ip", "-j", "neigh", "show", "dev", self.cfg.lan_if], capture_output=True, text=True,
                           timeout=10)
        return merge_usage(read("up4"), read("down4"), parse_neigh(n.stdout if n.returncode == 0 else ""))


BACKENDS = {"nftables": NftablesBackend, "simulacion": DryRunBackend}
