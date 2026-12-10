"""Autorización de acciones administrativas (0.9.0).

Las acciones que afectan a otros aparatos (bloquear, pausar, expulsar, enviar avisos de desconexión) piden
siempre confirmación y, si el usuario ha puesto un **PIN de administración**, también el PIN.

- El PIN nunca se guarda: solo un hash PBKDF2-HMAC-SHA256 con sal aleatoria y 200 000 iteraciones.
- Tras introducirlo bien, la sesión queda desbloqueada unos minutos (por defecto 5).
- Cinco fallos seguidos bloquean el PIN 60 segundos.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

ITERATIONS = 200_000
UNLOCK_SECONDS = 300
MAX_FAILS = 5
LOCKOUT_SECONDS = 60
SETTING = "admin_pin_hash"


def hash_pin(pin: str, salt: bytes | None = None, iterations: int = ITERATIONS) -> str:
    check_pin_format(pin)
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    try:
        algo, it, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", (pin or "").encode("utf-8"), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, AttributeError):
        return False


def check_pin_format(pin: str) -> None:
    if not pin or len(pin) < 4 or len(pin) > 32:
        raise ValueError("El PIN debe tener entre 4 y 32 caracteres.")


class AdminSession:
    """Estado en memoria del desbloqueo. `store` es la base de datos (get_setting/set_setting)."""

    def __init__(self, store, clock=time.monotonic):
        self.store = store
        self.clock = clock
        self._until = 0.0
        self._fails = 0
        self._locked_until = 0.0

    @property
    def has_pin(self) -> bool:
        return bool(self.store.get_setting(SETTING, ""))

    def set_pin(self, new_pin: str, current_pin: str | None = None) -> None:
        if self.has_pin and not verify_pin(current_pin or "", self.store.get_setting(SETTING, "")):
            raise PermissionError("El PIN actual no es correcto.")
        self.store.set_setting(SETTING, hash_pin(new_pin))
        self.lock()

    def remove_pin(self, current_pin: str) -> None:
        if self.has_pin and not verify_pin(current_pin or "", self.store.get_setting(SETTING, "")):
            raise PermissionError("El PIN actual no es correcto.")
        self.store.set_setting(SETTING, "")
        self.lock()

    @property
    def unlocked(self) -> bool:
        return not self.has_pin or self.clock() < self._until

    @property
    def locked_out(self) -> float:
        """Segundos que faltan del bloqueo por fallos (0 si no hay)."""
        return max(0.0, self._locked_until - self.clock())

    def unlock(self, pin: str, seconds: int = UNLOCK_SECONDS) -> bool:
        if not self.has_pin:
            return True
        if self.locked_out:
            raise PermissionError(f"Demasiados intentos. Espera {int(self.locked_out) + 1} s.")
        if verify_pin(pin, self.store.get_setting(SETTING, "")):
            self._fails = 0
            self._until = self.clock() + seconds
            return True
        self._fails += 1
        if self._fails >= MAX_FAILS:
            self._fails = 0
            self._locked_until = self.clock() + LOCKOUT_SECONDS
        return False

    def lock(self) -> None:
        self._until = 0.0
