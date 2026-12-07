"""Aviso de nuevas versiones (opcional, desactivado por defecto).

Si lo activas en Preferencias, WifiQuién consulta como mucho una vez al día la última versión publicada en
GitHub (https://api.github.com/repos/<repo>/releases/latest). Solo se envía la petición estándar de HTTPS
(sin datos de tu red). Si hay una versión más nueva, te avisa y te da el enlace: NO descarga ni instala nada.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta

from wifiquien import __version__

REPO = "m1gu311n/WifiQuien"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"


def parse_version(text: str) -> tuple[int, ...]:
    m = re.search(r"(\d+(?:\.\d+)*)", text or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(remote: str, local: str = __version__) -> bool:
    r, lo = parse_version(remote), parse_version(local)
    n = max(len(r), len(lo))
    return bool(r) and r + (0,) * (n - len(r)) > lo + (0,) * (n - len(lo))


@dataclass
class UpdateInfo:
    latest: str
    newer: bool
    url: str
    notes: str = ""


def _fetch(url: str, timeout: float = 8.0) -> str:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"WifiQuien/{__version__}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL fija HTTPS)
        return r.read(200_000).decode("utf-8", "replace")


def check(fetch=_fetch) -> UpdateInfo:
    data = json.loads(fetch(API))
    tag = str(data.get("tag_name") or data.get("name") or "")
    if not tag:
        raise ValueError("La respuesta no trae número de versión.")
    url = str(data.get("html_url") or RELEASES_PAGE)
    if not url.startswith(f"https://github.com/{REPO}/"):
        url = RELEASES_PAGE                   # nunca enlazar a otro sitio
    return UpdateInfo(tag.lstrip("v"), is_newer(tag), url, str(data.get("body") or "")[:2000])


def due(last_iso: str | None, now: datetime | None = None) -> bool:
    if not last_iso:
        return True
    try:
        return (now or datetime.now()) - datetime.fromisoformat(last_iso) >= timedelta(days=1)
    except ValueError:
        return True
