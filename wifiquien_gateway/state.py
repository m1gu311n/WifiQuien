"""Estado persistente del gateway (un JSON en disco, escrito de forma atómica).

Guarda las reglas por aparato, los horarios, la lista de dominios filtrados y las MAC protegidas. Al
arrancar, el gateway relee este archivo y vuelve a aplicar las reglas: los bloqueos sobreviven a un
reinicio del gateway y no dependen de que la aplicación de escritorio esté abierta.
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

SCOPE_INTERNET = "internet"     # sin salida a Internet (el tráfico hacia la WAN se descarta)
SCOPE_FULL = "red_completa"     # tampoco puede hablar con el gateway (DNS/DHCP del gateway incluidos)
SCOPE_PAUSE = "pausa"           # como internet, pero pensado para pausas cortas
SCOPES = (SCOPE_INTERNET, SCOPE_FULL, SCOPE_PAUSE)

_MAC = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
_DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def norm_mac(mac: str) -> str:
    m = (mac or "").strip().upper().replace("-", ":")
    if not _MAC.fullmatch(m):
        raise ValueError(f"MAC no válida: {mac!r}")
    return m


def norm_domain(d: str) -> str:
    x = (d or "").strip().lower().rstrip(".")
    if x.startswith("*."):
        x = x[2:]
    if not _DOMAIN.fullmatch(x):
        raise ValueError(f"dominio no válido: {d!r}")
    return x


@dataclass
class Rule:
    mac: str
    scope: str | None = None          # None = sin bloqueo (p. ej. solo límite de velocidad)
    until: str | None = None          # fin de un bloqueo temporal (ISO)
    rate_kbit: int | None = None      # límite de velocidad de bajada+subida
    name: str = ""
    created: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


@dataclass
class Schedule:
    id: int
    mac: str
    scope: str
    start: str
    end: str
    days: str = ""
    date_from: str | None = None
    date_to: str | None = None
    enabled: bool = True
    name: str = ""


class State:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.rules: dict[str, Rule] = {}
        self.schedules: list[Schedule] = []
        self.dns_blocklist: list[str] = []
        self.protected: set[str] = set()
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.rules = {r["mac"]: Rule(**r) for r in data.get("rules", [])}
        self.schedules = [Schedule(**s) for s in data.get("schedules", [])]
        self.dns_blocklist = list(data.get("dns_blocklist", []))
        self.protected = set(data.get("protected", []))

    def save(self) -> None:
        with self.lock:
            data = {"version": 1, "rules": [asdict(r) for r in self.rules.values()],
                    "schedules": [asdict(s) for s in self.schedules], "dns_blocklist": self.dns_blocklist,
                    "protected": sorted(self.protected)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)

    # --- reglas ---------------------------------------------------------------
    def set_block(self, mac: str, scope: str, until: str | None = None, name: str = "") -> Rule:
        mac = norm_mac(mac)
        if scope not in SCOPES:
            raise ValueError(f"ámbito no válido: {scope}")
        if mac in self.protected:
            raise PermissionError("Esa MAC está protegida (el propio gateway o un equipo de administración).")
        with self.lock:
            r = self.rules.get(mac) or Rule(mac)
            r.scope, r.until, r.name = scope, until, (name or r.name)[:60]
            self.rules[mac] = r
            self.save()
            return r

    def clear_block(self, mac: str) -> bool:
        mac = norm_mac(mac)
        with self.lock:
            r = self.rules.get(mac)
            if not r or r.scope is None:
                return False
            r.scope = r.until = None
            if r.rate_kbit is None:
                del self.rules[mac]
            self.save()
            return True

    def set_limit(self, mac: str, kbit: int | None, name: str = "") -> None:
        mac = norm_mac(mac)
        if kbit is not None and not 64 <= int(kbit) <= 10_000_000:
            raise ValueError("el límite va de 64 kbit/s a 10 Gbit/s")
        if mac in self.protected:
            raise PermissionError("Esa MAC está protegida.")
        with self.lock:
            r = self.rules.get(mac) or Rule(mac, name=name)
            r.rate_kbit = int(kbit) if kbit is not None else None
            if r.rate_kbit is None and r.scope is None:
                self.rules.pop(mac, None)
            else:
                self.rules[mac] = r
            self.save()

    def expire(self, now: datetime) -> list[str]:
        """Quita los bloqueos temporales vencidos. Devuelve las MAC liberadas."""
        out = []
        with self.lock:
            for mac, r in list(self.rules.items()):
                if r.scope and r.until and datetime.fromisoformat(r.until) <= now:
                    out.append(mac)
                    r.scope = r.until = None
                    if r.rate_kbit is None:
                        del self.rules[mac]
            if out:
                self.save()
        return out

    def set_dns_blocklist(self, domains: list[str]) -> list[str]:
        clean = sorted({norm_domain(d) for d in domains if d and d.strip()})
        if len(clean) > 20000:
            raise ValueError("demasiados dominios (máximo 20 000)")
        with self.lock:
            self.dns_blocklist = clean
            self.save()
        return clean

    def add_schedule(self, mac: str, scope: str, start: str, end: str, days: str = "", date_from=None,
                     date_to=None, name: str = "") -> Schedule:
        from wifiquien_gateway import timewin

        mac = norm_mac(mac)
        if scope not in SCOPES:
            raise ValueError(f"ámbito no válido: {scope}")
        if mac in self.protected:
            raise PermissionError("Esa MAC está protegida.")
        timewin.validate(start, end, days, date_from, date_to)
        with self.lock:
            sid = max((s.id for s in self.schedules), default=0) + 1
            s = Schedule(sid, mac, scope, start, end, days or "", date_from, date_to, True, name[:60])
            self.schedules.append(s)
            self.save()
            return s

    def delete_schedule(self, sid: int) -> bool:
        with self.lock:
            before = len(self.schedules)
            self.schedules = [s for s in self.schedules if s.id != sid]
            if len(self.schedules) != before:
                self.save()
                return True
            return False

    def effective(self, now: datetime) -> dict[str, dict]:
        """Lo que hay que aplicar ahora: {mac: {"scope": …, "rate_kbit": …}} (reglas + horarios activos)."""
        from wifiquien_gateway import timewin

        out: dict[str, dict] = {}
        with self.lock:
            for r in self.rules.values():
                active_block = r.scope if (r.scope and not (r.until and datetime.fromisoformat(r.until) <= now)) \
                    else None
                if active_block or r.rate_kbit:
                    out[r.mac] = {"scope": active_block, "rate_kbit": r.rate_kbit}
            for s in self.schedules:
                if s.enabled and s.mac not in self.protected and \
                        timewin.active(s.start, s.end, s.days, now, s.date_from, s.date_to):
                    cur = out.setdefault(s.mac, {"scope": None, "rate_kbit": None})
                    # el ámbito más estricto gana
                    if cur["scope"] != SCOPE_FULL:
                        cur["scope"] = SCOPE_FULL if s.scope == SCOPE_FULL else (cur["scope"] or s.scope)
        return out
