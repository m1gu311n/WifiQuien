"""Utilidades pequeñas y compartidas."""

from __future__ import annotations

from datetime import datetime


def ago(iso: str, now: datetime | None = None) -> str:
    """'hace 5 minutos', 'hace 2 días'... a partir de una fecha ISO."""
    try:
        then = datetime.fromisoformat(iso)
    except (ValueError, TypeError):
        return "alguna vez"
    now = now or datetime.now()
    secs = int((now - then).total_seconds())
    if secs < 0:
        return "ahora mismo"
    if secs < 60:
        return "hace un momento"
    if secs < 3600:
        m = secs // 60
        return f"hace {m} minuto{'s' if m != 1 else ''}"
    if secs < 86400:
        h = secs // 3600
        return f"hace {h} hora{'s' if h != 1 else ''}"
    d = secs // 86400
    return f"hace {d} día{'s' if d != 1 else ''}"
