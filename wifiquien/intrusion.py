"""Detector de intrusos: aparatos nuevos o inesperados en tu red.

Compara cada escaneo con lo que la base de datos ya sabe y genera alertas en el motor central
(`alerts.AlertCenter`). Reglas importantes:
- Un aparato desconocido NO es malicioso por serlo: suele ser una visita, un enchufe nuevo
  o un móvil que ha cambiado de MAC privada. Las alertas lo dicen así.
- La MAC se puede cambiar o falsificar: no es una prueba de identidad. Se usa como pista,
  junto con el nombre de red y el fabricante.
- Nada se bloquea solo. El detector solo avisa; decidir es cosa del dueño de la red.

Sensibilidad (ajustable): baja, normal o alta. Cambia cuántas cosas avisan y cuándo se da
por desaparecido a un aparato habitual.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from wifiquien import alerts as A
from wifiquien import db
from wifiquien.classify import label as type_label

LOW, NORMAL, HIGH = "baja", "normal", "alta"


@dataclass(frozen=True)
class Sensitivity:
    unknown_alerts: str        # "nunca", "sin_identificar", "todos"
    ip_changes: bool           # avisar de cambios de IP (suelen ser normales: DHCP)
    gone_after_hours: float    # horas sin verlo para avisar de que un habitual falta
    habitual_ratio: float      # en qué proporción de escaneos tiene que aparecer para ser «habitual»
    burst_new: int             # cuántos aparatos nuevos de golpe son una anomalía


PROFILES = {
    LOW: Sensitivity("nunca", False, 72, 0.8, 5),
    NORMAL: Sensitivity("sin_identificar", False, 24, 0.6, 3),
    HIGH: Sensitivity("todos", True, 6, 0.5, 2),
}


def profile(name: str | None) -> Sensitivity:
    return PROFILES.get(name or NORMAL, PROFILES[NORMAL])


def _describe(d: db.StoredDevice) -> str:
    parts = [d.display_name if (d.alias or d.hostname) else type_label(d.device_type)]
    if d.vendor:
        parts.append(f"({d.vendor})")
    parts.append(f"IP {d.ip}")
    if d.mac:
        parts.append(f"MAC {d.mac}")
    return " ".join(parts)


def analyze(store: db.Store, center: A.AlertCenter, network: str, devices: list[db.StoredDevice],
            scan_started: str, sensitivity: str | None = None, now: datetime | None = None) -> list[A.Alert]:
    """Genera las alertas de un escaneo recién guardado. Devuelve solo las alertas nuevas.

    `devices` es lo que devolvió `Store.record_scan` (con .is_new y .online).
    `scan_started` es la hora (ISO) justo antes de guardar el escaneo: los eventos de cambio de IP o
    MAC posteriores a esa hora son de este escaneo.
    """
    prof = profile(sensitivity)
    now = now or datetime.now()
    out: list[A.Alert] = []

    def add(alert: A.Alert | None) -> None:
        if alert:
            out.append(alert)

    new = [d for d in devices if d.is_new]
    online_keys = {d.key for d in devices}

    # 1. Aparatos nuevos
    for d in new:
        add(center.raise_alert(
            network, A.CAT_NEW, A.MEDIUM if not d.identified else A.LOW,
            f"Nuevo aparato: {d.display_name if (d.alias or d.hostname) else type_label(d.device_type)}",
            device_key=d.key,
            detail=_describe(d),
            reason="Es la primera vez que esta MAC aparece en tu red.",
            advice=("Si lo reconoces (una visita, un aparato nuevo), márcalo como de confianza. Si no, "
                    "comprueba quién tiene la contraseña del wifi y cámbiala. Un aparato nuevo no es "
                    "malicioso por serlo; los móviles con MAC privada también aparecen como nuevos."),
            dedup=f"nuevo:{d.key}", quiet_hours=24 * 365,
        ))

    # 2. Aparatos desconocidos que siguen en la red (no nuevos, sin confianza)
    if prof.unknown_alerts != "nunca":
        for d in devices:
            if d.is_new or d.known or d.trusted:
                continue
            if prof.unknown_alerts == "sin_identificar" and d.identified:
                continue
            add(center.raise_alert(
                network, A.CAT_UNKNOWN, A.LOW,
                f"Aparato sin identificar conectado: {d.ip}",
                device_key=d.key, detail=_describe(d),
                reason="Está en tu red y todavía no lo has marcado como conocido o de confianza.",
                advice="Ábrelo, ponle nombre y márcalo como de confianza si es tuyo.",
                dedup=f"desconocido:{d.key}", quiet_hours=24,
            ))

    # 3. Aparatos conocidos con cambios (IP o MAC) en este escaneo
    by_key = {d.key: d for d in store.devices(network)}
    for e in store.events_between(network, since=scan_started, kinds=[db.IP_CHANGE, db.MAC_CHANGE], limit=200):
        d = by_key.get(e.key)
        if d is None or not (d.known or d.trusted):
            continue
        if e.kind == db.IP_CHANGE:
            if not prof.ip_changes:
                continue
            add(center.raise_alert(
                network, A.CAT_CHANGED, A.INFO, f"{d.display_name} ha cambiado de IP",
                device_key=d.key, detail=e.detail,
                reason="El router le ha dado otra dirección. Es lo normal con DHCP.",
                advice="No hace falta hacer nada. Si quieres que no cambie, reserva su IP en el router.",
                dedup=f"ip:{d.key}:{e.detail}",
            ))
        else:
            add(center.raise_alert(
                network, A.CAT_CHANGED, A.LOW, f"{d.display_name} ha cambiado de MAC",
                device_key=d.key, detail=e.detail,
                reason=("Un aparato con el mismo nombre de red aparece con otra MAC privada. Casi siempre es "
                        "un móvil que la ha renovado; también podría ser otro aparato usando ese nombre."),
                advice="Si el aparato es tuyo y está en casa, no hace falta hacer nada.",
                dedup=f"mac:{d.key}:{e.detail}",
            ))

    # 4. Aparatos habituales que han desaparecido
    limit = (now - timedelta(hours=prof.gone_after_hours)).isoformat(timespec="seconds")
    for d in by_key.values():
        if d.key in online_keys or d.is_self or d.is_gateway:
            continue
        if not (d.trusted or d.watch):
            continue
        if d.last_seen > limit:
            continue
        seen, total = store.scan_history(network, d.key, last=30)
        if total < 5 or seen / total < prof.habitual_ratio:
            continue
        add(center.raise_alert(
            network, A.CAT_GONE, A.INFO, f"{d.display_name} lleva tiempo sin aparecer",
            device_key=d.key, detail=f"Visto por última vez: {d.last_seen.replace('T', ' ')[:16]}",
            reason=f"Solía estar en la red ({seen} de los últimos {total} escaneos) y no aparece desde hace "
                   f"más de {int(prof.gone_after_hours)} h.",
            advice="Puede estar apagado o fuera de casa. Si es un aparato fijo (cámara, NAS), compruébalo.",
            dedup=f"gone:{d.key}:{d.last_seen[:10]}", quiet_hours=24 * 7,
        ))

    # 5. Anomalía: muchos aparatos nuevos de golpe
    if len(new) >= prof.burst_new:
        add(center.raise_alert(
            network, A.CAT_ANOMALY, A.HIGH, f"{len(new)} aparatos nuevos en un solo escaneo",
            detail=", ".join(d.ip for d in new[:10]),
            reason="Es poco habitual que entren tantos aparatos a la vez.",
            advice=("Si no has conectado nada nuevo ni tienes visitas, cambia la contraseña del wifi y "
                    "revisa que el router no tenga activado WPS."),
            dedup=f"burst:{scan_started[:13]}",
        ))
    return out


SECURITY_SEVERITY = {"riesgo": A.HIGH, "ojo": A.MEDIUM}


def record_security_issues(center: A.AlertCenter, network: str, issues) -> list[A.Alert]:
    """Pasa las alertas de suplantación del router / MAC duplicada al motor central."""
    out = []
    titles = {
        "router_cambiado": "La MAC del router ha cambiado",
        "router_suplantado": "Otro aparato usa la MAC del router",
        "mac_duplicada": "Dos aparatos comparten MAC",
    }
    for i in issues:
        a = center.raise_alert(
            network, A.CAT_SECURITY, SECURITY_SEVERITY.get(i.level, A.MEDIUM), titles.get(i.kind, i.kind),
            detail=i.detail, reason="Detectado comparando el escaneo con el estado anterior de tu red.",
            advice=("Si has cambiado de router, confírmalo en Seguridad. Si no, desconecta el wifi y revisa "
                    "los aparatos de la red."),
            dedup=f"sec:{i.kind}:{i.detail[:80]}",
        )
        if a:
            out.append(a)
    return out


# --------------------------------------------------------------------------- 0.5.0
def critical_missing(store: db.Store, center: A.AlertCenter, network: str,
                     devices: list[db.StoredDevice]) -> list[A.Alert]:
    """Aparatos marcados como imprescindibles (cámara, NAS, alarma…) que dejan de responder.

    Se espera a que falten en los dos últimos escaneos para no avisar por un ping perdido.
    """
    online = {d.key for d in devices}
    out = []
    for d in store.devices(network):
        if not d.critical or d.key in online or not store.missed_last_scans(network, d.key, 2):
            continue
        a = center.raise_alert(
            network, A.CAT_GONE, A.MEDIUM, f"{d.display_name} no responde",
            detail=f"{_describe(d)} · visto por última vez {d.seen_ago}",
            reason="Lo marcaste como imprescindible y no ha aparecido en los dos últimos escaneos.",
            advice="Comprueba que esté encendido y conectado. Si es una cámara o una alarma, revisa su app.",
            device_key=d.key, dedup=f"critical:{d.key}", quiet_hours=6)
        if a:
            out.append(a)
    return out


def ip_conflicts(claims: dict[str, list[tuple[str, str]]], min_switches: int = 3) -> list[tuple[str, list[str]]]:
    """IP que van y vienen entre dos o más MAC en poco tiempo: posible conflicto de IP.

    claims: IP -> [(fecha, MAC), ...] ordenado. Devuelve [(ip, [macs])].
    """
    out = []
    for ip, seq in claims.items():
        macs = [m for _, m in seq]
        if len(set(macs)) < 2:
            continue
        switches = sum(1 for a, b in zip(macs, macs[1:]) if a != b)
        if switches >= min_switches:
            out.append((ip, sorted(set(macs))))
    return out


def duplicate_ips(devices) -> list[tuple[str, list[str]]]:
    """La misma IP con dos MAC en un mismo escaneo."""
    seen: dict[str, set[str]] = {}
    for d in devices:
        if d.ip and d.mac:
            seen.setdefault(d.ip, set()).add(d.mac)
    return [(ip, sorted(m)) for ip, m in seen.items() if len(m) > 1]


def record_ip_conflicts(store: db.Store, center: A.AlertCenter, network: str, found) -> list[A.Alert]:
    """Guarda qué MAC tenía cada IP y avisa de los posibles conflictos."""
    store.record_ip_claims(network, [(d.ip, d.mac) for d in found if d.ip and d.mac])
    out = []
    names = {d.mac: d.display_name for d in store.devices(network) if d.mac}
    for ip, macs in duplicate_ips(found) + ip_conflicts(store.ip_claims(network, 24)):
        who = ", ".join(f"{names.get(m, 'Sin nombre')} ({m})" for m in macs)
        a = center.raise_alert(
            network, A.CAT_ANOMALY, A.MEDIUM, f"Posible conflicto de IP en {ip}",
            detail=f"La IP {ip} ha ido pasando de un aparato a otro: {who}.",
            reason="Dos aparatos parecen usar la misma IP. Es una deducción a partir de los escaneos, no una certeza.",
            advice="Suele pasar cuando un aparato tiene una IP fija puesta a mano dentro del rango del DHCP. Pon esa IP "
                   "fuera del rango o, mejor, reserva la IP en el router (Dispositivos → Reservar IP).",
            dedup=f"ipconflict:{ip}", quiet_hours=24)
        if a:
            out.append(a)
    return out
