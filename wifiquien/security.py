"""Alertas de seguridad: cosas raras en la red que conviene mirar.

Todo se deduce de lo que ya se ve en el escaneo. No ataca ni prueba nada: solo avisa.
El caso principal es la suplantación del router (ARP spoofing): si de repente la MAC de
tu router cambia, alguien podría estar haciéndose pasar por él para espiar tu tráfico.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


@dataclass
class Issue:
    kind: str
    detail: str
    level: str  # "ojo" o "riesgo"


# tipos
GATEWAY_MAC_CHANGED = "router_cambiado"
GATEWAY_IMPERSONATED = "router_suplantado"
DUPLICATE_MAC = "mac_duplicada"


def detect(devices, known_gateway_mac: str | None = None) -> list[Issue]:
    """Busca problemas en la lista de dispositivos de un escaneo.

    `devices` son objetos con .mac, .ip, .is_gateway y .display_name.
    `known_gateway_mac` es la MAC que el router tenía la última vez (de la base de datos).
    """
    issues: list[Issue] = []
    gateway = next((d for d in devices if getattr(d, "is_gateway", False)), None)
    gw_mac = (gateway.mac or "").upper() if gateway else None

    # 1. La MAC del router ha cambiado respecto a la última vez
    if gw_mac and known_gateway_mac and gw_mac != known_gateway_mac.upper():
        issues.append(Issue(
            GATEWAY_MAC_CHANGED,
            f"La MAC de tu router ha cambiado (antes {known_gateway_mac}, ahora {gw_mac}). "
            "Puede ser porque has cambiado de router, pero también es la señal típica de que "
            "alguien se está haciendo pasar por él para espiar (ARP spoofing). Si no has tocado "
            "el router, apaga el wifi y avisa a alguien de confianza.",
            "riesgo",
        ))

    # 2. Otro aparato tiene la misma MAC que el router
    if gw_mac:
        impostors = [d for d in devices if not getattr(d, "is_gateway", False)
                     and (d.mac or "").upper() == gw_mac]
        for d in impostors:
            issues.append(Issue(
                GATEWAY_IMPERSONATED,
                f"El aparato {d.ip} tiene la misma MAC que tu router. Dos cosas no pueden ser el "
                "router a la vez: alguien podría estar suplantándolo.",
                "riesgo",
            ))

    # 3. Dos aparatos distintos comparten MAC
    macs = Counter((d.mac or "").upper() for d in devices if d.mac)
    for mac, n in macs.items():
        if n > 1 and mac != (gw_mac or ""):
            ips = [d.ip for d in devices if (d.mac or "").upper() == mac]
            issues.append(Issue(
                DUPLICATE_MAC,
                f"Hay {n} aparatos con la misma MAC ({mac}): {', '.join(ips)}. Puede ser un fallo "
                "o una suplantación.",
                "ojo",
            ))
    return issues


def check_and_record(store, network: str, devices) -> list[Issue]:
    """Ejecuta las comprobaciones, usando y actualizando la MAC conocida del router en la base."""
    key = f"gateway_mac:{network}"
    known = store.get_setting(key)
    issues = detect(devices, known)
    gateway = next((d for d in devices if getattr(d, "is_gateway", False)), None)
    if gateway and gateway.mac:
        # Solo guardamos la MAC como "de confianza" la primera vez; si cambia, avisamos antes.
        if not known:
            store.set_setting(key, gateway.mac.upper())
    for issue in issues:
        store.record_sec_alert(network, issue.kind, issue.detail)
    return issues


def trust_current_gateway(store, network: str, mac: str) -> None:
    """El usuario confirma que el router nuevo es suyo: guardamos su MAC como de confianza."""
    store.set_setting(f"gateway_mac:{network}", mac.upper())
