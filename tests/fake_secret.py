"""Cifrado de secretos de mentira para las pruebas en sistemas sin DPAPI (Linux, macOS).

La app real solo guarda secretos en Windows (DPAPI). Para poder probar el resto del flujo en Linux y macOS, las
pruebas de interfaz sustituyen `secret.protect` / `secret.unprotect` por una codificación reversible que conserva el
prefijo `dpapi:`. Nunca se usa fuera de las pruebas.
"""

import base64
from unittest import mock

from wifiquien import secret


def _protect(text: str) -> str:
    return secret.PREFIX + base64.b64encode(("prueba:" + text).encode("utf-8")).decode("ascii")


def _unprotect(token: str) -> str:
    if not token.startswith(secret.PREFIX):
        raise OSError("Secreto no válido")
    raw = base64.b64decode(token[len(secret.PREFIX):]).decode("utf-8")
    if not raw.startswith("prueba:"):
        raise OSError("Secreto no válido")
    return raw[len("prueba:"):]


def install():
    """Devuelve una lista de parches activos (vacía en Windows). Hay que pararlos con stop()."""
    if secret.available():
        return []
    ps = [mock.patch.object(secret, "protect", _protect), mock.patch.object(secret, "unprotect", _unprotect)]
    for p in ps:
        p.start()
    return ps


def stop(patches):
    for p in patches:
        p.stop()
