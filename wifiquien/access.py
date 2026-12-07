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
from wifiquien.routers import ACCESS, SCOPE_LABEL, VERIFY_BY_SCAN, NotSupported, RouterAdapter

BLOCK = "bloquear"
PENDING, APPLIED, VERIFIED, STILL_SEEN, REMOVING = "pendiente", "aplicado", "verificado", "sigue_conectado", "retirando"
FAILED = "fallido"
REQUESTED = "solicitado"     # (estado lógico) pedido pero aún sin respuesta del router/gateway
STATUS_LABEL = {
    PENDING: "Pendiente de aplicar en el router",
    APPLIED: "Aplicado · comprobando",
    VERIFIED: "Verificado",
    STILL_SEEN: "Sigue conectándose",
    REMOVING: "Pendiente de quitar en el router",
    FAILED: "Fallido: el router/gateway no lo aplicó",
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


def request_block(store: db.Store, network: str, pc: Precheck, adapter: RouterAdapter, reason: str,
                  scope: str | None = None, minutes: int | None = None) -> str:
    """Registra (y, si el router lo admite, aplica) el bloqueo. Devuelve el estado resultante.

    `scope`: ámbito (wifi, internet, red_completa, pausa). Por defecto el del adaptador. `minutes`: bloqueo
    temporal (se retira solo al vencer; si el backend no sabe caducar, lo retira el programador de WifiQuién).
    La interfaz NUNCA muestra «bloqueado» por haber pulsado: muestra este estado.
    """
    if not pc.ok or pc.device is None:
        raise ValueError(pc.problems[0] if pc.problems else "No se puede bloquear")
    dev = pc.device
    mac = normalize_mac(dev.mac)
    reason = (reason or "").strip()[:200]
    scope = scope or adapter.default_scope
    if pc.automatic and scope not in adapter.scopes():
        raise ValueError(f"Este router no puede aplicar «{SCOPE_LABEL.get(scope, scope)}».")
    if not pc.automatic and scope not in adapter.guided_scopes():
        raise ValueError(f"«{SCOPE_LABEL.get(scope, scope)}» no se puede hacer con este router (ni a mano con la "
                         "guía). Para eso hace falta WifiQuién Gateway u otro router con esa función.")
    status = PENDING
    result, detail = "registrado", "Pendiente de aplicar en el panel del router."
    if pc.automatic:
        try:
            if scope == adapter.default_scope and not minutes:
                adapter.block(mac)
            elif minutes:
                adapter.block(mac, scope, minutes)
            else:
                adapter.block(mac, scope)
            confirmed = mac in {normalize_mac(m) for m in adapter.blocked()}
            status = APPLIED if confirmed else FAILED
            result = "aplicado" if confirmed else "sin_confirmar"
            detail = ("El router confirma que la regla está cargada." if confirmed
                      else "El router aceptó la orden pero la regla no aparece en su lista.")
        except NotSupported as exc:
            detail = str(exc)
        except Exception as exc:  # noqa: BLE001
            status, result, detail = FAILED, "error", f"El router devolvió un error: {exc}"
    store.save_access_rule(network, mac, dev.key, dev.display_name, BLOCK, reason, status)
    expires = None
    if minutes:
        from datetime import datetime, timedelta

        expires = (datetime.now() + timedelta(minutes=int(minutes))).isoformat(timespec="seconds")
    store.set_access_meta(network, mac, scope, adapter.name, expires)
    store.log_access(network, mac, dev.display_name, "bloquear", result, f"[{scope}] {detail}")
    store.add_event(network, db.BLOCK, f"Bloqueo solicitado ({SCOPE_LABEL.get(scope, scope)}; {result}). "
                                       f"Motivo: {reason or 'sin indicar'}", dev.key)
    return status


def confirm_applied(store: db.Store, network: str, mac: str) -> None:
    rule = _rule(store, network, mac)
    store.set_access_status(network, rule["mac"], APPLIED)
    store.log_access(network, rule["mac"], rule["name"], "confirmar", "aplicado",
                     "El usuario indica que lo ha aplicado en el router.")


def verify(store: db.Store, network: str, adapter: RouterAdapter | None = None) -> list[tuple[str, str, str]]:
    """Comprueba los bloqueos aplicados.

    - Ámbito wifi (filtro MAC del router): con los escaneos posteriores (si no vuelve a aparecer, verificado).
    - Red completa sin adaptador automático: también con los escaneos.
    - Ámbito Internet / pausa: el aparato SIGUE en la red local, así que el escaneo no sirve. Se verifica
      preguntando al router/gateway si la regla está cargada; sin un adaptador que lo sepa, queda «aplicado».
    Devuelve los cambios de estado: [(mac, nombre, estado nuevo)].
    """
    changes = []
    for r in store.access_rules(network):
        scope = _col(r, "scope") or "wifi"
        by_adapter = scope != "wifi" and adapter is not None and adapter.supports(ACCESS)
        if by_adapter or scope not in VERIFY_BY_SCAN:
            if by_adapter and r["status"] in (APPLIED, VERIFIED, FAILED):
                try:
                    ok = normalize_mac(r["mac"]) in {normalize_mac(m) for m in adapter.blocked()}
                except Exception:  # noqa: BLE001 - sin conexión: no se cambia nada
                    continue
                new = VERIFIED if ok else FAILED
                if new != r["status"]:
                    store.set_access_status(network, r["mac"], new)
                    store.log_access(network, r["mac"], r["name"], "verificar", new,
                                     "La regla está cargada en el router/gateway." if ok
                                     else "La regla ya no aparece en el router/gateway.")
                    changes.append((r["mac"], r["name"], new))
            continue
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
    if rule["status"] in (PENDING, FAILED) and not adapter.supports(ACCESS):  # nunca llegó al router
        store.delete_access_rule(network, rule["mac"])
        store.log_access(network, rule["mac"], rule["name"], "cancelar", "cancelado",
                         "Se cancela antes de aplicarlo en el router.")
        store.add_event(network, db.UNBLOCK, "Bloqueo cancelado antes de aplicarlo.", rule["device_key"] or "")
        return True
    if adapter.supports(ACCESS):
        try:
            adapter.unblock(rule["mac"])
            still = normalize_mac(rule["mac"]) in {normalize_mac(m) for m in adapter.blocked()}
        except Exception as exc:  # noqa: BLE001
            store.set_access_status(network, rule["mac"], REMOVING)
            store.log_access(network, rule["mac"], rule["name"], "desbloquear", "error", f"El router devolvió: {exc}")
            return False
        if still:
            store.set_access_status(network, rule["mac"], REMOVING)
            store.log_access(network, rule["mac"], rule["name"], "desbloquear", "sin_confirmar",
                             "El router aceptó la orden pero la regla sigue en su lista.")
            return False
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


def _col(row, name: str):
    try:
        return row[name]
    except (IndexError, KeyError):
        return None


def expired(store: db.Store, network: str, now=None) -> list:
    """Bloqueos temporales vencidos (los retira el programador)."""
    from datetime import datetime

    now = (now or datetime.now()).isoformat(timespec="seconds")
    return [r for r in store.access_rules(network) if _col(r, "expires_at") and r["expires_at"] <= now]


def _rule(store: db.Store, network: str, mac: str):
    m = normalize_mac(mac)
    rule = store.access_rule(network, m) if m else None
    if rule is None:
        raise ValueError("No hay ningún bloqueo registrado para esa MAC.")
    return rule
