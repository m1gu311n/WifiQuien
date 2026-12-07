"""Control de acceso: bloquear y desbloquear aparatos de forma segura y comprobable.

Flujo de bloqueo (lo usa la ventana; aquí no hay nada de Qt):
1. Identificar el aparato y comprobar que existe en la base de datos.
2. Protecciones: nunca este equipo ni el router; aviso si la MAC es privada (puede cambiar).
3. Capacidades del router (ver `routers.py`). Si el adaptador sabe bloquear por un mecanismo
   documentado, se hace y se comprueba. Si no (caso actual de todos los routers soportados),
   se registra la petición y se guía al usuario para aplicarla en el panel del router.
4. El usuario confirma que lo ha aplicado → estado «aplicado».
5. Verificación real: si el aparato no vuelve a aparecer en al menos dos escaneos, el bloqueo
   queda «verificado»; si aparece, «sigue conectado» (el filtro no ha funcionado o ha cambiado de MAC).
6. Todo queda en el registro de operaciones y en el historial.

Nunca se bloquea nada automáticamente ni se usan técnicas de ataque (desautenticación wifi,
ARP spoofing, inundación…): solo los mecanismos de administración del propio router.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from wifiquien import db, oui
from wifiquien.routers import ACCESS, NotSupported, RouterAdapter

BLOCK = "bloquear"
PENDING, APPLIED, VERIFIED, STILL_SEEN, REMOVING = "pendiente", "aplicado", "verificado", "sigue_conectado", "retirando"
STATUS_LABEL = {
    PENDING: "Pendiente de aplicar en el router",
    APPLIED: "Aplicado · comprobando",
    VERIFIED: "Verificado: ya no se conecta",
    STILL_SEEN: "Sigue conectándose",
    REMOVING: "Pendiente de quitar en el router",
}
MIN_SCANS_TO_VERIFY = 2
_MAC = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")


@dataclass
class Precheck:
    device: db.StoredDevice | None
    problems: list[str] = field(default_factory=list)   # impiden seguir
    warnings: list[str] = field(default_factory=list)   # se avisan en la confirmación
    automatic: bool = False

    @property
    def ok(self) -> bool:
        return not self.problems


def normalize_mac(mac: str | None) -> str | None:
    if not mac:
        return None
    m = mac.strip().upper().replace("-", ":")
    return m if _MAC.match(m) else None


def precheck(store: db.Store, network: str, ident: str, adapter: RouterAdapter,
             own_macs: set[str] | None = None) -> Precheck:
    dev = store.device(network, ident)
    pc = Precheck(dev, automatic=adapter.supports(ACCESS))
    if dev is None:
        pc.problems.append("Ese aparato ya no está en la lista. Vuelve a escanear.")
        return pc
    mac = normalize_mac(dev.mac)
    if not mac:
        pc.problems.append("No se conoce la MAC de este aparato: no se puede bloquear por MAC.")
        return pc
    own = {normalize_mac(m) for m in (own_macs or set())}
    if dev.is_self or mac in own:
        pc.problems.append("Es el equipo desde el que usas WifiQuién. Está protegido para que no te quedes sin red.")
    if dev.is_gateway:
        pc.problems.append("Es tu router. Bloquearlo dejaría sin Internet a toda la casa.")
    if store.access_rule(network, mac):
        pc.problems.append("Este aparato ya tiene un bloqueo registrado.")
    if oui.is_private_mac(mac):
        pc.warnings.append("Usa una MAC privada (aleatoria): puede cambiarla y volver a conectarse. "
                           "Si es un intruso, lo eficaz es cambiar la contraseña del wifi.")
    if dev.trusted:
        pc.warnings.append("Lo tienes marcado como de confianza.")
    if not dev.online:
        pc.warnings.append(f"Ahora no está conectado (visto por última vez {dev.last_seen.replace('T', ' ')[:16]}).")
    return pc


def request_block(store: db.Store, network: str, pc: Precheck, adapter: RouterAdapter, reason: str) -> str:
    """Registra (y, si el router lo admite, aplica) el bloqueo. Devuelve el estado resultante."""
    if not pc.ok or pc.device is None:
        raise ValueError(pc.problems[0] if pc.problems else "No se puede bloquear")
    dev = pc.device
    mac = normalize_mac(dev.mac)
    reason = (reason or "").strip()[:200]
    status = PENDING
    result, detail = "registrado", "Pendiente de aplicar en el panel del router."
    if pc.automatic:
        try:
            adapter.block(mac)
            confirmed = mac in {normalize_mac(m) for m in adapter.blocked()}
            status = APPLIED if confirmed else PENDING
            result = "aplicado" if confirmed else "sin_confirmar"
            detail = ("El router confirma el bloqueo." if confirmed
                      else "El router aceptó la orden pero no aparece en su lista de bloqueados.")
        except NotSupported as exc:
            detail = str(exc)
        except Exception as exc:  # noqa: BLE001
            result, detail = "error", f"El router devolvió un error: {exc}"
    store.save_access_rule(network, mac, dev.key, dev.display_name, BLOCK, reason, status)
    store.log_access(network, mac, dev.display_name, "bloquear", result, detail)
    store.add_event(network, db.BLOCK, f"Bloqueo solicitado ({result}). Motivo: {reason or 'sin indicar'}", dev.key)
    return status


def confirm_applied(store: db.Store, network: str, mac: str) -> None:
    rule = _rule(store, network, mac)
    store.set_access_status(network, rule["mac"], APPLIED)
    store.log_access(network, rule["mac"], rule["name"], "confirmar", "aplicado",
                     "El usuario indica que lo ha aplicado en el router.")


def verify(store: db.Store, network: str) -> list[tuple[str, str, str]]:
    """Comprueba los bloqueos aplicados con los escaneos posteriores.

    Devuelve los cambios de estado: [(mac, nombre, estado nuevo)].
    """
    changes = []
    for r in store.access_rules(network):
        if r["status"] not in (APPLIED, STILL_SEEN) or not r["device_key"]:
            continue
        since = r["updated_at"]
        if store.seen_since(network, r["device_key"], since):
            if r["status"] != STILL_SEEN:
                store.set_access_status(network, r["mac"], STILL_SEEN)
                store.log_access(network, r["mac"], r["name"], "verificar", "sigue_conectado",
                                 "Ha vuelto a aparecer en la red después de aplicar el bloqueo.")
                changes.append((r["mac"], r["name"], STILL_SEEN))
        elif store.scans_since(network, since) >= MIN_SCANS_TO_VERIFY:
            store.set_access_status(network, r["mac"], VERIFIED)
            store.log_access(network, r["mac"], r["name"], "verificar", "verificado",
                             f"No ha aparecido en {MIN_SCANS_TO_VERIFY} o más escaneos desde que se aplicó.")
            changes.append((r["mac"], r["name"], VERIFIED))
    return changes


def request_unblock(store: db.Store, network: str, mac: str, adapter: RouterAdapter) -> bool:
    """Empieza a retirar un bloqueo. Devuelve True si ya está retirado del todo."""
    rule = _rule(store, network, mac)
    if rule["status"] == PENDING:   # nunca llegó al router: basta con borrarlo
        store.delete_access_rule(network, rule["mac"])
        store.log_access(network, rule["mac"], rule["name"], "cancelar", "cancelado",
                         "Se cancela antes de aplicarlo en el router.")
        store.add_event(network, db.UNBLOCK, "Bloqueo cancelado antes de aplicarlo.", rule["device_key"] or "")
        return True
    if adapter.supports(ACCESS):
        adapter.unblock(rule["mac"])
        return confirm_removed(store, network, rule["mac"]) or True
    store.set_access_status(network, rule["mac"], REMOVING)
    store.log_access(network, rule["mac"], rule["name"], "desbloquear", "registrado",
                     "Pendiente de quitar en el panel del router.")
    return False


def confirm_removed(store: db.Store, network: str, mac: str) -> bool:
    rule = _rule(store, network, mac)
    store.delete_access_rule(network, rule["mac"])
    store.log_access(network, rule["mac"], rule["name"], "desbloquear", "retirado", "Bloqueo retirado.")
    store.add_event(network, db.UNBLOCK, "Bloqueo retirado.", rule["device_key"] or "")
    return False


def blocklist_text(store: db.Store, network: str) -> str:
    """Las MAC bloqueadas, una por línea, para copiarlas en el panel del router (y como copia de seguridad)."""
    return "\n".join(f"{r['mac']}  # {r['name'] or ''}" for r in store.access_rules(network))


def allowlist_text(devices: list[db.StoredDevice]) -> str:
    """MAC de los aparatos propios o de confianza (para la «lista blanca» del router, si la usas)."""
    rows = [d for d in devices if d.trusted and normalize_mac(d.mac)]
    return "\n".join(f"{normalize_mac(d.mac)}  # {d.display_name}" for d in rows)


def _rule(store: db.Store, network: str, mac: str):
    m = normalize_mac(mac)
    rule = store.access_rule(network, m) if m else None
    if rule is None:
        raise ValueError("No hay ningún bloqueo registrado para esa MAC.")
    return rule
