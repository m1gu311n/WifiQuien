"""Seguridad del wifi vista desde este equipo: redes gemelas, puntos de acceso (mesh/repetidores),
fuerza de la contraseña y código QR para invitados.

- Red gemela («evil twin»): alguien crea una red con el mismo nombre que la tuya para que los aparatos
  se conecten a ella. Señales: tu nombre de red con otra seguridad (o abierta), o un punto de acceso
  nuevo con tu nombre. Puede ser un repetidor tuyo recién puesto: por eso se pregunta, no se acusa.
- Puntos de acceso: si tu red tiene varios (router + repetidor, o un sistema mesh), se ve a cuál
  está conectado este equipo y si hay otro con mucha mejor señal.
- Contraseña: se evalúa aquí mismo, en memoria. No se guarda ni se envía a ningún sitio.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

# ------------------------------------------------------------------ redes gemelas


@dataclass
class TwinWarning:
    level: str          # "riesgo" | "ojo"
    bssid: str | None
    title: str
    detail: str


def _norm_auth(auth: str | None) -> str:
    a = (auth or "").lower()
    if not a:
        return ""
    if "abierta" in a or "open" in a or a in ("--", "none", "ninguna"):
        return "abierta"
    if "wpa3" in a or "sae" in a:
        return "wpa3"
    if "wpa2" in a or "wpa" in a or "rsn" in a:
        return "wpa2"
    if "wep" in a:
        return "wep"
    return a


def is_open(auth: str | None) -> bool:
    return _norm_auth(auth) == "abierta"


def own_access_points(st) -> list:
    """Puntos de acceso que anuncian el nombre de tu red (sin contar al que estás conectado)."""
    if not st or not st.connected or not st.ssid:
        return []
    return [n for n in st.neighbors if n.ssid == st.ssid and not (n.bssid and n.bssid == st.bssid)]


def evil_twins(st, known_bssids: set[str]) -> list[TwinWarning]:
    """Busca redes con tu mismo nombre que no encajan. `known_bssids`: los que ya conoces."""
    out: list[TwinWarning] = []
    mine = _norm_auth(st.auth) if st else ""
    for n in own_access_points(st):
        other = _norm_auth(n.auth)
        if is_open(n.auth) and mine != "abierta":
            out.append(TwinWarning("riesgo", n.bssid, "Red abierta con el nombre de tu wifi",
                                   f"El punto de acceso {n.bssid or '?'} anuncia «{n.ssid}» sin contraseña. Tu red tiene "
                                   "contraseña, así que no es tuya: no te conectes a ella y avisa si aparece a menudo."))
        elif mine and other and other != mine and not {mine, other} <= {"wpa2", "wpa3"}:
            out.append(TwinWarning("riesgo", n.bssid, "Tu nombre de wifi con otra seguridad",
                                   f"{n.bssid or '?'} usa {n.auth} y tu red usa {st.auth}. Puede ser un engaño para que "
                                   "tus aparatos se conecten a otra red."))
        elif known_bssids and n.bssid and n.bssid not in known_bssids:
            out.append(TwinWarning("ojo", n.bssid, "Punto de acceso nuevo con tu nombre de wifi",
                                   f"{n.bssid} anuncia «{n.ssid}» y no lo habías visto antes. Si acabas de poner un "
                                   "repetidor o un mesh, márcalo como tuyo; si no, vigílalo."))
    return out


def learn_bssids(st, known: set[str]) -> set[str]:
    """Primera vez: se dan por buenos los puntos de acceso actuales de tu red con tu misma seguridad."""
    if known or not st or not st.connected:
        return known
    base = {st.bssid} if st.bssid else set()
    mine = _norm_auth(st.auth)
    for n in own_access_points(st):
        if n.bssid and (not mine or _norm_auth(n.auth) in ("", mine)):
            base.add(n.bssid)
    return base


# ------------------------------------------------------------------ mesh / repetidores
@dataclass
class MeshInfo:
    current_bssid: str | None
    current_signal: int | None
    points: list                   # todos los puntos de acceso de tu red (Neighbor)
    better: object | None          # uno con bastante mejor señal, si lo hay
    advice: str


def mesh_info(st, margin: int = 20) -> MeshInfo | None:
    if not st or not st.connected:
        return None
    others = own_access_points(st)
    better = None
    if st.signal is not None:
        cands = [n for n in others if n.signal is not None and n.signal >= st.signal + margin]
        better = max(cands, key=lambda n: n.signal) if cands else None
    if not others:
        advice = "Solo se ve un punto de acceso de tu red."
    elif better:
        advice = (f"Hay otro punto de acceso de tu red con mejor señal ({better.signal}% frente a {st.signal}%"
                  f"{', ' + better.band if better.band else ''}). Desconecta y vuelve a conectar el wifi para que el "
                  "equipo se cambie; si pasa a menudo, acerca el repetidor o revisa el modo «roaming» del mesh.")
    else:
        advice = (f"Tu red tiene {len(others) + 1} puntos de acceso (router, repetidores o bandas de 2,4 y 5 GHz). "
                  "Estás en uno con buena señal comparada con los demás.")
    return MeshInfo(st.bssid, st.signal, others, better, advice)


# ------------------------------------------------------------------ contraseña
COMMON = {
    "12345678", "123456789", "1234567890", "87654321", "11111111", "00000000", "password", "password1",
    "passw0rd", "qwertyui", "qwerty123", "iloveyou", "abcd1234", "abc12345", "1q2w3e4r", "1qaz2wsx",
    "contraseña", "contrasena", "micasa", "micasa123", "wifi1234", "wifiwifi", "internet", "admin123",
    "administrador", "barcelona", "realmadrid", "princesa", "teamo123", "tequiero", "familia", "superman",
    "asdfghjk", "zxcvbnm1", "12341234", "123123123", "q1w2e3r4", "football", "baseball", "sunshine",
}
SEQUENCES = ["abcdefghijklmnopqrstuvwxyz", "0123456789", "qwertyuiop", "asdfghjkl", "zxcvbnm"]
GUESSES_PER_SECOND = 1e9       # atacante con varias tarjetas gráficas contra un handshake WPA2


@dataclass
class PasswordCheck:
    score: int          # 0 (muy débil) a 4 (muy fuerte)
    label: str
    entropy_bits: float
    crack_time: str
    issues: list[str]
    valid_wpa: bool


def _has_sequence(pw: str, n: int = 4) -> bool:
    low = pw.lower()
    for seq in SEQUENCES:
        for s in (seq, seq[::-1]):
            for i in range(len(s) - n + 1):
                if s[i:i + n] in low:
                    return True
    return False


def _time_words(seconds: float) -> str:
    if seconds < 1:
        return "al instante"
    for limit, div, unit in ((60, 1, "segundos"), (3600, 60, "minutos"), (86400, 3600, "horas"),
                             (86400 * 365, 86400, "días"), (86400 * 365 * 100, 86400 * 365, "años")):
        if seconds < limit:
            return f"unos {max(1, int(seconds / div))} {unit}"
    return "siglos"


def check_password(pw: str) -> PasswordCheck:
    """Evalúa una contraseña de wifi. No guarda nada."""
    issues: list[str] = []
    n = len(pw)
    valid = 8 <= n <= 63
    if n < 8:
        issues.append("WPA2/WPA3 exige al menos 8 caracteres.")
    if n > 63:
        issues.append("WPA2 admite como mucho 63 caracteres.")
    pool = 0
    if re.search(r"[a-z]", pw):
        pool += 26
    if re.search(r"[A-Z]", pw):
        pool += 26
    if re.search(r"\d", pw):
        pool += 10
    if re.search(r"[^a-zA-Z0-9]", pw):
        pool += 33
    entropy = n * math.log2(pool) if pool else 0.0
    low = pw.lower()
    if low in COMMON or re.sub(r"\d+$", "", low) in COMMON:
        issues.append("Es una de las contraseñas más usadas: se prueba de las primeras.")
        entropy = min(entropy, 10)
    if re.search(r"(.)\1\1", pw):
        issues.append("Tiene caracteres repetidos seguidos.")
        entropy *= 0.8
    if _has_sequence(pw):
        issues.append("Tiene secuencias fáciles (abcd, 1234, qwerty…).")
        entropy *= 0.8
    if pw.isdigit() and n:
        issues.append("Son solo números.")
    if re.search(r"(19|20)\d\d", pw):
        issues.append("Parece contener un año (fecha de nacimiento, aniversario…).")
        entropy *= 0.9
    if n and pool <= 36 and n < 12:
        issues.append("Mezcla mayúsculas, minúsculas, números y símbolos, o hazla más larga (12 o más).")
    if n < 12:
        # las contraseñas cortas suelen ser palabras con cambios (p4ssw0rd): el cálculo por caracteres se pasa
        entropy = min(entropy, 50)
        if not any("12 o más" in i for i in issues):
            issues.append("Con menos de 12 caracteres es mejorable: una frase de 4 o 5 palabras es más segura y "
                          "más fácil de recordar.")
    seconds = (2 ** entropy) / 2 / GUESSES_PER_SECOND if entropy else 0
    if not valid or entropy < 28:
        score, label = 0, "Muy débil"
    elif entropy < 40:
        score, label = 1, "Débil"
    elif entropy < 60:
        score, label = 2, "Aceptable"
    elif entropy < 80:
        score, label = 3, "Fuerte"
    else:
        score, label = 4, "Muy fuerte"
    if not issues and score >= 3:
        issues.append("Bien: larga y variada. Guárdala en un gestor de contraseñas.")
    return PasswordCheck(score, label, round(entropy, 1), _time_words(seconds), issues, valid)


# ------------------------------------------------------------------ QR para invitados
def _qr_escape(text: str) -> str:
    return re.sub(r'([\\;,:"])', r"\\\1", text)


def wifi_qr_payload(ssid: str, password: str, auth: str = "WPA", hidden: bool = False) -> str:
    """Texto estándar que entienden las cámaras de Android e iPhone para unirse a un wifi."""
    if not ssid:
        raise ValueError("falta el nombre de la red")
    kind = {"abierta": "nopass", "wep": "WEP"}.get(_norm_auth(auth), "WPA")
    if kind != "nopass" and not password:
        raise ValueError("falta la contraseña")
    parts = [f"T:{kind}", f"S:{_qr_escape(ssid)}"]
    if kind != "nopass":
        parts.append(f"P:{_qr_escape(password)}")
    if hidden:
        parts.append("H:true")
    return "WIFI:" + ";".join(parts) + ";;"
