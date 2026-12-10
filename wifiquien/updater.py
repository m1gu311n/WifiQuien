"""Actualización desde la propia app (0.9.0).

Pasos, todos a la vista del usuario y solo cuando pulsa «Actualizar»:

1. Pregunta a GitHub por la última versión publicada (api.github.com, la misma consulta que el aviso de versiones).
2. Descarga el instalador de esa versión y `SHA256SUMS.txt`, solo desde las descargas del repositorio oficial
   (`github.com/m1gu311n/WifiQuien/releases/download/…`; GitHub redirige a su almacén de archivos).
3. Comprueba el SHA256 del instalador contra `SHA256SUMS.txt`. Si no coincide, lo borra y no instala nada.
4. Lanza el instalador en modo silencioso (`/SILENT /RELANZAR=1`), cierra WifiQuién y el instalador lo vuelve a
   abrir al terminar. Los datos (base de datos, ajustes) no se tocan.

Solo es automático en la versión instalada de Windows. En la portátil o al ejecutar desde el código fuente se
explica qué hacer (descargar el nuevo .exe, `pip install -U` o `git pull`).

Límite: el SHA256 comprueba que el archivo no se ha corrompido ni cambiado respecto a lo publicado en la misma
versión, pero los ejecutables aún no están firmados digitalmente.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from wifiquien import __version__
from wifiquien.updates import API, REPO, is_newer

DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
ALLOWED_HOSTS = {"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
MAX_SIZE = 300 * 1024 * 1024
CHUNK = 256 * 1024


class UpdateError(Exception):
    pass


@dataclass
class Asset:
    name: str
    url: str
    size: int


@dataclass
class Release:
    version: str
    newer: bool
    assets: dict[str, Asset]
    notes: str

    @property
    def installer(self) -> Asset | None:
        return self.assets.get(f"WifiQuien-{self.version}-instalador.exe")

    @property
    def sums(self) -> Asset | None:
        return self.assets.get("SHA256SUMS.txt")


def _get(url: str, timeout: float = 10.0) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"WifiQuien/{__version__}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL fija HTTPS)
        return r.read(2_000_000)


def latest(fetch=_get) -> Release:
    data = json.loads(fetch(API).decode("utf-8"))
    tag = str(data.get("tag_name") or "")
    if not tag:
        raise UpdateError("GitHub no ha devuelto número de versión.")
    version = tag.lstrip("v")
    assets = {}
    for a in data.get("assets") or []:
        url = str(a.get("browser_download_url") or "")
        if url.startswith(DOWNLOAD_PREFIX):          # nunca descargar de otro sitio
            assets[str(a.get("name"))] = Asset(str(a.get("name")), url, int(a.get("size") or 0))
    return Release(version, is_newer(tag), assets, str(data.get("body") or "")[:4000])


def parse_sums(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if m:
            out[Path(m.group(2).strip()).name] = m.group(1).lower()
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def _check_url(url: str) -> None:
    host = urllib.parse.urlparse(url).hostname or ""
    if urllib.parse.urlparse(url).scheme != "https" or host not in ALLOWED_HOSTS:
        raise UpdateError(f"Descarga desde un sitio no permitido: {host or url}")


def download(asset: Asset, dest_dir: Path, progress=None, opener=urllib.request.urlopen) -> Path:
    if not asset.url.startswith(DOWNLOAD_PREFIX):
        raise UpdateError("El archivo no viene de las descargas oficiales del repositorio.")
    if asset.size > MAX_SIZE:
        raise UpdateError("El archivo es demasiado grande.")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / Path(asset.name).name
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(asset.url, headers={"User-Agent": f"WifiQuien/{__version__}"})
    with opener(req, timeout=30) as r:  # noqa: S310
        final = r.geturl() if hasattr(r, "geturl") else asset.url
        _check_url(final)
        total = int(r.headers.get("Content-Length") or asset.size or 0) if hasattr(r, "headers") else asset.size
        done = 0
        with open(tmp, "wb") as f:
            while True:
                block = r.read(CHUNK)
                if not block:
                    break
                done += len(block)
                if done > MAX_SIZE:
                    raise UpdateError("La descarga supera el tamaño máximo.")
                f.write(block)
                if progress:
                    progress(done, total)
    tmp.replace(dest)
    return dest


def verify(path: Path, sums_text: str) -> str:
    expected = parse_sums(sums_text).get(path.name)
    if not expected:
        raise UpdateError(f"{path.name} no aparece en SHA256SUMS.txt: no se instala.")
    got = sha256_file(path)
    if got != expected:
        try:
            path.unlink()
        except OSError:
            pass
        raise UpdateError("El SHA256 del instalador no coincide con el publicado: se ha borrado y no se instala.")
    return got


def install_mode() -> str:
    """'instalada' (exe con desinstalador de Inno), 'portatil' (exe suelto) o 'codigo' (Python)."""
    if not getattr(sys, "frozen", False):
        return "codigo"
    exe_dir = Path(sys.executable).resolve().parent
    if sys.platform.startswith("win") and any(exe_dir.glob("unins*.exe")):
        return "instalada"
    return "portatil"


def manual_steps(mode: str) -> str:
    if mode == "portatil":
        return ("Estás usando la versión portátil: descarga el nuevo WifiQuien.exe desde la página de versiones y "
                "sustituye el que tienes. Tus datos no se pierden.")
    if mode == "codigo":
        return ("Estás ejecutando WifiQuién desde Python: actualiza con «pip install -U wifiquien» o, si es una "
                "copia del repositorio, con «git pull». Tus datos no se pierden.")
    return ""


def launch_installer(path: Path, popen=subprocess.Popen) -> None:
    """Instalación silenciosa; el instalador cierra WifiQuién si sigue abierto y lo vuelve a abrir al acabar."""
    if not sys.platform.startswith("win"):
        raise UpdateError("La instalación automática solo está disponible en Windows.")
    flags = 0x00000008 | 0x00000200            # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/RELANZAR=1"],
          creationflags=flags, close_fds=True, cwd=os.path.dirname(str(path)))


def prepare(dest_dir: Path, progress=None, fetch=_get, opener=urllib.request.urlopen) -> tuple[Release, Path | None]:
    """Busca la última versión y, si es más nueva y hay instalador, lo descarga y verifica. Devuelve la ruta lista
    para instalar (o None si ya estás al día)."""
    rel = latest(fetch)
    if not rel.newer:
        return rel, None
    if not rel.installer or not rel.sums:
        raise UpdateError(f"La versión {rel.version} no trae instalador o SHA256SUMS.txt: actualiza a mano desde "
                          "la página de versiones.")
    sums = fetch(rel.sums.url).decode("utf-8", "replace")
    path = download(rel.installer, dest_dir, progress, opener)
    verify(path, sums)
    return rel, path
