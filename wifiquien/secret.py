"""Guardar secretos (la contraseña del bróker MQTT) sin dejarlos en texto plano.

En Windows se cifran con DPAPI (CryptProtectData): solo tu usuario de Windows en este equipo puede
descifrarlos. En otros sistemas no se guardan: hay que escribir la contraseña en cada sesión.
"""

from __future__ import annotations

import base64
import sys

IS_WINDOWS = sys.platform.startswith("win")
PREFIX = "dpapi:"


def available() -> bool:
    return IS_WINDOWS


def _blob(data: bytes):
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    return DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf, DataBlob


def protect(text: str) -> str:
    if not IS_WINDOWS:
        raise OSError("Solo se pueden guardar secretos cifrados en Windows")
    import ctypes

    blob_in, _keep, DataBlob = _blob(text.encode("utf-8"))
    blob_out = DataBlob()
    ok = ctypes.windll.crypt32.CryptProtectData(ctypes.byref(blob_in), "WifiQuien", None, None, None,
                                                0x01, ctypes.byref(blob_out))   # CRYPTPROTECT_UI_FORBIDDEN
    if not ok:
        raise OSError("No se pudo cifrar")
    try:
        raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    return PREFIX + base64.b64encode(raw).decode("ascii")


def unprotect(token: str) -> str:
    if not IS_WINDOWS or not token.startswith(PREFIX):
        raise OSError("Secreto no válido")
    import ctypes

    blob_in, _keep, DataBlob = _blob(base64.b64decode(token[len(PREFIX):]))
    blob_out = DataBlob()
    ok = ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0x01,
                                                  ctypes.byref(blob_out))
    if not ok:
        raise OSError("No se pudo descifrar (¿otro usuario u otro equipo?)")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
