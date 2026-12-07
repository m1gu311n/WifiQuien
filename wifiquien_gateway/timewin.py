"""Ventanas de tiempo para bloqueos programados (lo usan el gateway y la aplicación).

Un horario tiene hora de inicio y fin («HH:MM»), días de la semana («L,M,X,J,V,S,D» o vacío = todos) y,
opcionalmente, fechas de inicio y fin («AAAA-MM-DD»). Si el fin es anterior al inicio, la ventana cruza
la medianoche (p. ej. 22:00-07:00): el tramo de después de medianoche pertenece al día en que empezó.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

DAY_CODES = ["L", "M", "X", "J", "V", "S", "D"]
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def parse_hhmm(text: str) -> time:
    m = _HHMM.match((text or "").strip())
    if not m:
        raise ValueError(f"hora no válida (usa HH:MM): {text!r}")
    return time(int(m.group(1)), int(m.group(2)))


def parse_days(text: str | None) -> set[int]:
    """«L,M,X» -> {0,1,2}. Vacío = todos los días."""
    if not text or not text.strip():
        return set(range(7))
    out = set()
    for part in re.split(r"[,\s]+", text.strip().upper()):
        if not part:
            continue
        if part not in DAY_CODES:
            raise ValueError(f"día no válido: {part!r} (usa L, M, X, J, V, S, D)")
        out.add(DAY_CODES.index(part))
    return out


def days_text(days: set[int]) -> str:
    return ",".join(DAY_CODES[d] for d in sorted(days))


def _parse_date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def validate(start: str, end: str, days: str | None = None, date_from: str | None = None,
             date_to: str | None = None) -> None:
    s, e = parse_hhmm(start), parse_hhmm(end)
    if s == e:
        raise ValueError("la hora de inicio y la de fin no pueden ser iguales")
    parse_days(days)
    df, dt = _parse_date(date_from), _parse_date(date_to)
    if df and dt and dt < df:
        raise ValueError("la fecha de fin es anterior a la de inicio")


def active(start: str, end: str, days: str | None, now: datetime, date_from: str | None = None,
           date_to: str | None = None) -> bool:
    """¿La ventana está activa en `now`?"""
    s, e = parse_hhmm(start), parse_hhmm(end)
    allowed = parse_days(days)
    df, dt = _parse_date(date_from), _parse_date(date_to)
    t = now.time().replace(second=0, microsecond=0)
    if s < e:
        start_day = now.date() if s <= t < e else None
    else:  # cruza la medianoche
        if t >= s:
            start_day = now.date()
        elif t < e:
            start_day = now.date() - timedelta(days=1)
        else:
            start_day = None
    if start_day is None or start_day.weekday() not in allowed:
        return False
    if df and start_day < df:
        return False
    if dt and start_day > dt:
        return False
    return True


def next_change(start: str, end: str, days: str | None, now: datetime, date_from: str | None = None,
                date_to: str | None = None, horizon_days: int = 8) -> datetime | None:
    """Próximo minuto en que cambia el estado (para mostrarlo en la interfaz)."""
    cur = active(start, end, days, now, date_from, date_to)
    t = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(horizon_days * 24 * 60):
        if active(start, end, days, t, date_from, date_to) != cur:
            return t
        t += timedelta(minutes=1)
    return None
