//! Control de acceso: registrar un bloqueo, aplicarlo (si el router lo permite) y comprobar si funciona.
//!
//! La interfaz nunca dice «bloqueado» por haber pulsado un botón: muestra el estado comprobado. Solo se
//! usan los mecanismos de administración del router del usuario.

use chrono::{Duration, NaiveDateTime};
use serde::Serialize;

use crate::db::{AccessRule, Store, StoredDevice};
use crate::oui;
use crate::routers::{ACCESS, RouterAdapter, SCOPE_WIFI, scope_label, verify_by_scan};

pub const PENDING: &str = "pendiente";
pub const APPLIED: &str = "aplicado";
pub const VERIFIED: &str = "verificado";
pub const STILL_SEEN: &str = "sigue_conectado";
pub const REMOVING: &str = "retirando";
pub const FAILED: &str = "fallido";

pub const MIN_SCANS_TO_VERIFY: i64 = 2;
const EV_BLOCK: &str = "bloqueo";
const EV_UNBLOCK: &str = "desbloqueo";

pub fn status_label(s: &str) -> &str {
    match s {
        PENDING => "Pendiente de aplicar en el router",
        APPLIED => "Aplicado · comprobando",
        VERIFIED => "Verificado",
        STILL_SEEN => "Sigue conectándose",
        REMOVING => "Pendiente de quitar en el router",
        FAILED => "Fallido: el router/gateway no lo aplicó",
        other => other,
    }
}

type Res<T> = Result<T, String>;

fn db<T>(r: crate::db::Result<T>) -> Res<T> {
    r.map_err(|e| e.to_string())
}

pub fn normalize_mac(mac: &str) -> Option<String> {
    let m = mac.trim().to_uppercase().replace('-', ":");
    let parts: Vec<&str> = m.split(':').collect();
    (parts.len() == 6 && parts.iter().all(|p| p.len() == 2 && p.bytes().all(|b| b.is_ascii_hexdigit()))).then_some(m)
}

fn loaded(a: &dyn RouterAdapter, mac: &str) -> Res<bool> {
    Ok(a.blocked()?.iter().any(|m| normalize_mac(m).as_deref() == Some(mac)))
}

#[derive(Debug, Serialize)]
pub struct Precheck {
    pub device: Option<StoredDevice>,
    /// Impiden seguir.
    pub problems: Vec<String>,
    /// Se avisan en la confirmación.
    pub warnings: Vec<String>,
    pub automatic: bool,
}

pub fn precheck(store: &Store, network: &str, ident: &str, a: &dyn RouterAdapter, own_macs: &[String]) -> Res<Precheck> {
    let found = db(store.devices_with_status(network))?.into_iter().find(|d| d.key == ident || d.mac.as_deref() == Some(ident));
    let mut pc = Precheck { device: found, problems: vec![], warnings: vec![], automatic: a.supports(ACCESS) };
    let Some(d) = &pc.device else {
        pc.problems.push("Ese aparato ya no está en la lista. Vuelve a escanear.".into());
        return Ok(pc);
    };
    let Some(mac) = d.mac.as_deref().and_then(normalize_mac) else {
        pc.problems.push("No se conoce la MAC de este aparato: no se puede bloquear por MAC.".into());
        return Ok(pc);
    };
    if d.is_self || own_macs.iter().any(|m| normalize_mac(m).as_ref() == Some(&mac)) {
        pc.problems.push("Es el equipo desde el que usas WifiQuién. Está protegido para que no te quedes sin red.".into());
    }
    if d.is_gateway {
        pc.problems.push("Es tu router. Bloquearlo dejaría sin Internet a toda la casa.".into());
    }
    if db(store.access_rule(network, &mac))?.is_some() {
        pc.problems.push("Este aparato ya tiene un bloqueo registrado.".into());
    }
    if oui::is_private_mac(Some(&mac)) {
        pc.warnings.push(
            "Usa una MAC privada (aleatoria): puede cambiarla y volver a conectarse. Si es un intruso, lo eficaz es cambiar \
             la contraseña del wifi."
                .into(),
        );
    }
    if d.trusted() {
        pc.warnings.push("Lo tienes marcado como de confianza.".into());
    }
    if !d.online {
        let seen: String = d.last_seen.replace('T', " ").chars().take(16).collect();
        pc.warnings.push(format!("Ahora no está conectado (visto por última vez {seen})."));
    }
    Ok(pc)
}

/// Registra (y, si el router lo admite, aplica) el bloqueo. Devuelve el estado resultante.
/// `minutes`: bloqueo temporal; si el router no sabe caducar, lo retira el programador de WifiQuién.
#[allow(clippy::too_many_arguments)]
pub fn request_block(
    store: &Store,
    network: &str,
    pc: &Precheck,
    a: &dyn RouterAdapter,
    reason: &str,
    scope: Option<&str>,
    minutes: Option<u32>,
    now: NaiveDateTime,
) -> Res<&'static str> {
    if let Some(p) = pc.problems.first() {
        return Err(p.clone());
    }
    let d = pc.device.as_ref().ok_or("No se puede bloquear.")?;
    let mac = d.mac.as_deref().and_then(normalize_mac).ok_or("MAC no válida.")?;
    let scope = scope.unwrap_or(a.default_scope());
    if minutes.is_some_and(|m| !(1..=43_200).contains(&m)) {
        return Err("La duración va de 1 minuto a 30 días.".into());
    }
    if pc.automatic && !a.scopes().contains(&scope) {
        return Err(format!("Este router no puede aplicar «{}».", scope_label(scope)));
    }
    if !pc.automatic && !a.guided_scopes().contains(&scope) {
        return Err(if a.guided_scopes().is_empty() {
            a.why_not()
        } else {
            format!(
                "«{}» no se puede hacer con este router (ni a mano con la guía). Para eso hace falta WifiQuién Gateway u \
                 otro router con esa función.",
                scope_label(scope)
            )
        });
    }
    let name = d.display_name();
    let (status, result, detail) = if !pc.automatic {
        (PENDING, "registrado", "Pendiente de aplicar en el panel del router.".to_string())
    } else {
        match a.block(&mac, scope, minutes, &name).and_then(|_| loaded(a, &mac)) {
            Ok(true) => (APPLIED, "aplicado", "El router confirma que la regla está cargada.".into()),
            Ok(false) => (FAILED, "sin_confirmar", "El router aceptó la orden pero la regla no aparece en su lista.".into()),
            Err(e) => (FAILED, "error", format!("El router devolvió un error: {e}")),
        }
    };
    let reason: String = reason.trim().chars().take(200).collect();
    let expires = minutes.map(|m| (now + Duration::minutes(m.into())).format("%Y-%m-%dT%H:%M:%S").to_string());
    db(store.save_access_rule(
        network,
        &AccessRule {
            mac: mac.clone(),
            device_key: Some(d.key.clone()),
            name: Some(name.clone()),
            reason: Some(reason.clone()),
            status: status.into(),
            scope: Some(scope.into()),
            backend: Some(a.name().into()),
            expires_at: expires,
            ..Default::default()
        },
    ))?;
    db(store.log_access(network, &mac, &name, "bloquear", result, &format!("[{scope}] {detail}")))?;
    let why = if reason.is_empty() { "sin indicar" } else { &reason };
    db(store.add_event(
        network,
        EV_BLOCK,
        &format!("Bloqueo solicitado ({}; {}). Motivo: {why}", scope_label(scope), result.replace('_', " ")),
        &d.key,
    ))?;
    Ok(status)
}

fn rule(store: &Store, network: &str, mac: &str) -> Res<AccessRule> {
    let found = match normalize_mac(mac) {
        Some(m) => db(store.access_rule(network, &m))?,
        None => None,
    };
    found.ok_or_else(|| "No hay ningún bloqueo registrado para esa MAC.".into())
}

/// El usuario indica que ya lo ha aplicado a mano en el router.
pub fn confirm_applied(store: &Store, network: &str, mac: &str) -> Res<()> {
    let r = rule(store, network, mac)?;
    db(store.set_access_status(network, &r.mac, APPLIED))?;
    db(store.log_access(network, &r.mac, r.label(), "confirmar", "aplicado", "El usuario indica que lo ha aplicado en el router."))
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Change {
    pub mac: String,
    pub name: String,
    pub status: &'static str,
}

/// Comprueba los bloqueos aplicados y devuelve los que cambian de estado.
///
/// - Wifi sin API (y red completa sin API): con los escaneos posteriores.
/// - Con un adaptador que sabe aplicarlo: preguntándole si la regla está cargada. Un aparato sin Internet
///   sigue en la red local, así que para esos ámbitos el escaneo no dice nada.
pub fn verify(store: &Store, network: &str, adapter: Option<&dyn RouterAdapter>, now: NaiveDateTime) -> Res<Vec<Change>> {
    let mut out = vec![];
    let mut change = |r: &AccessRule, status: &'static str, detail: &str| -> Res<()> {
        db(store.set_access_status(network, &r.mac, status))?;
        db(store.log_access(network, &r.mac, r.label(), "verificar", status, detail))?;
        out.push(Change { mac: r.mac.clone(), name: r.label().into(), status });
        Ok(())
    };
    let auto = adapter.filter(|a| a.supports(ACCESS));
    let mut list: Option<Option<Vec<String>>> = None; // se pregunta una vez, y solo si hace falta
    for r in db(store.access_rules(network))? {
        if is_expired(&r, now) {
            continue; // lo retira el programador
        }
        let scope = r.scope.as_deref().unwrap_or(SCOPE_WIFI);
        if scope != SCOPE_WIFI {
            if let Some(a) = auto {
                if [APPLIED, VERIFIED, FAILED].contains(&r.status.as_str()) {
                    let list = list.get_or_insert_with(|| {
                        a.blocked().ok().map(|l| l.iter().filter_map(|m| normalize_mac(m)).collect())
                    });
                    let Some(list) = list else { continue }; // sin conexión con el router: no se cambia nada
                    let (status, detail) = if list.contains(&r.mac) {
                        (VERIFIED, "La regla está cargada en el router/gateway.")
                    } else {
                        (FAILED, "La regla ya no aparece en el router/gateway.")
                    };
                    if status != r.status {
                        change(&r, status, detail)?;
                    }
                }
                continue;
            }
            if !verify_by_scan(scope) {
                continue;
            }
        }
        let Some(key) = r.device_key.as_deref().filter(|_| [APPLIED, STILL_SEEN].contains(&r.status.as_str())) else { continue };
        if db(store.seen_since(network, key, &r.updated_at))? {
            if r.status != STILL_SEEN {
                change(&r, STILL_SEEN, "Ha vuelto a aparecer en la red después de aplicar el bloqueo.")?;
            }
        } else if db(store.scans_since(network, &r.updated_at))? >= MIN_SCANS_TO_VERIFY {
            change(&r, VERIFIED, &format!("No ha aparecido en {MIN_SCANS_TO_VERIFY} o más escaneos desde que se aplicó."))?;
        }
    }
    Ok(out)
}

/// Empieza a retirar un bloqueo. `true` si ya está retirado del todo.
pub fn request_unblock(store: &Store, network: &str, mac: &str, a: &dyn RouterAdapter) -> Res<bool> {
    let r = rule(store, network, mac)?;
    if a.supports(ACCESS) {
        let (result, detail) = match a.unblock(&r.mac).and_then(|_| loaded(a, &r.mac)) {
            Ok(false) => {
                confirm_removed(store, network, &r.mac)?;
                return Ok(true);
            }
            Ok(true) => ("sin_confirmar", "El router aceptó la orden pero la regla sigue en su lista.".to_string()),
            Err(e) => ("error", format!("El router devolvió: {e}")),
        };
        db(store.set_access_status(network, &r.mac, REMOVING))?;
        db(store.log_access(network, &r.mac, r.label(), "desbloquear", result, &detail))?;
        return Ok(false);
    }
    if a.guided_scopes().is_empty() {
        return Err(a.why_not());
    }
    if r.status == PENDING {
        // nunca llegó al router
        db(store.delete_access_rule(network, &r.mac))?;
        db(store.log_access(network, &r.mac, r.label(), "cancelar", "cancelado", "Se cancela antes de aplicarlo en el router."))?;
        db(store.add_event(network, EV_UNBLOCK, "Bloqueo cancelado antes de aplicarlo.", r.device_key.as_deref().unwrap_or("")))?;
        return Ok(true);
    }
    db(store.set_access_status(network, &r.mac, REMOVING))?;
    db(store.log_access(network, &r.mac, r.label(), "desbloquear", "registrado", "Pendiente de quitar en el panel del router."))?;
    Ok(false)
}

pub fn confirm_removed(store: &Store, network: &str, mac: &str) -> Res<()> {
    let r = rule(store, network, mac)?;
    db(store.delete_access_rule(network, &r.mac))?;
    db(store.log_access(network, &r.mac, r.label(), "desbloquear", "retirado", "Bloqueo retirado."))?;
    db(store.add_event(network, EV_UNBLOCK, "Bloqueo retirado.", r.device_key.as_deref().unwrap_or("")))
}

pub fn is_expired(r: &AccessRule, now: NaiveDateTime) -> bool {
    r.expires_at.as_deref().and_then(crate::util::parse_iso).is_some_and(|t| t <= now)
}

/// Las MAC bloqueadas, una por línea, para copiarlas en el panel del router.
pub fn blocklist_text(rules: &[AccessRule]) -> String {
    rules.iter().map(|r| format!("{}  # {}", r.mac, r.name.as_deref().unwrap_or(""))).collect::<Vec<_>>().join("\n")
}

/// MAC de los aparatos propios o de confianza (para la «lista blanca» del router).
pub fn allowlist_text(devices: &[StoredDevice]) -> String {
    devices
        .iter()
        .filter(|d| d.trusted())
        .filter_map(|d| Some(format!("{}  # {}", normalize_mac(d.mac.as_deref()?)?, d.display_name())))
        .collect::<Vec<_>>()
        .join("\n")
}

#[cfg(test)]
pub mod tests {
    use super::*;
    use crate::routers::tests::{FakeRouter, env};
    use crate::routers::{GuidedAdapter, SCOPE_INTERNET, SCOPE_PAUSE};
    use crate::scanner::Device;

    pub const NET: &str = "192.168.50.0/24";
    pub const PHONE: &str = "AA:00:00:00:00:20";

    fn dev(ip: &str, mac: &str) -> Device {
        Device { mac: Some(mac.into()), ..Device::new(ip) }
    }
    fn all() -> Vec<Device> {
        vec![
            Device { is_gateway: true, ..dev("192.168.50.1", "10:00:00:00:00:01") },
            Device { is_self: true, ..dev("192.168.50.10", "10:00:00:00:00:99") },
            dev("192.168.50.20", PHONE),
        ]
    }
    pub fn store() -> Store {
        let mut s = Store::in_memory().unwrap();
        s.record_scan(NET, &all()).unwrap();
        s
    }
    pub fn now() -> NaiveDateTime {
        chrono::Local::now().naive_local()
    }
    /// Retrasa la fecha de la regla para que los escaneos de la prueba sean «posteriores».
    fn age(s: &Store) {
        s.conn.execute("UPDATE access_rules SET updated_at='2020-01-01T00:00:00'", []).unwrap();
        s.conn.execute("DELETE FROM scan_devices", []).unwrap();
    }

    #[test]
    fn protects_this_pc_and_the_router() {
        let s = store();
        let a = GuidedAdapter::new(env("", ""));
        for mac in ["10:00:00:00:00:01", "10:00:00:00:00:99"] {
            assert!(!precheck(&s, NET, mac, &a, &[]).unwrap().problems.is_empty());
        }
        assert!(!precheck(&s, NET, PHONE, &a, &["aa-00-00-00-00-20".into()]).unwrap().problems.is_empty());
        assert!(!precheck(&s, NET, "no-existe", &a, &[]).unwrap().problems.is_empty());
        let pc = precheck(&s, NET, PHONE, &a, &[]).unwrap();
        assert!(pc.problems.is_empty() && pc.warnings.iter().any(|w| w.contains("MAC privada")));
    }

    #[test]
    fn guided_flow_is_verified_by_scans() {
        let mut s = store();
        let a = GuidedAdapter::new(env("ZTE", ""));
        let pc = precheck(&s, NET, PHONE, &a, &[]).unwrap();
        assert!(request_block(&s, NET, &pc, &a, "", Some(SCOPE_INTERNET), None, now()).is_err(), "no promete lo que no puede");
        assert_eq!(request_block(&s, NET, &pc, &a, "intruso", None, None, now()), Ok(PENDING));
        assert!(!precheck(&s, NET, PHONE, &a, &[]).unwrap().problems.is_empty(), "ya registrado");
        confirm_applied(&s, NET, "aa-00-00-00-00-20").unwrap();
        age(&s);
        s.record_scan(NET, &all()).unwrap();
        assert_eq!(verify(&s, NET, None, now()).unwrap()[0].status, STILL_SEEN);
        confirm_applied(&s, NET, PHONE).unwrap();
        age(&s);
        s.record_scan(NET, &all()[..2]).unwrap();
        assert!(verify(&s, NET, None, now()).unwrap().is_empty(), "un solo escaneo no basta");
        s.record_scan(NET, &all()[..2]).unwrap();
        assert_eq!(verify(&s, NET, None, now()).unwrap()[0].status, VERIFIED);
        assert_eq!(request_unblock(&s, NET, PHONE, &a), Ok(false), "hay que quitarlo a mano");
        assert_eq!(s.access_rule(NET, PHONE).unwrap().unwrap().status, REMOVING);
        confirm_removed(&s, NET, PHONE).unwrap();
        assert!(s.access_rules(NET).unwrap().is_empty() && s.access_log(NET, 50).unwrap().len() >= 6);
    }

    #[test]
    fn internet_block_is_verified_by_the_router() {
        let mut s = store();
        let r = FakeRouter::default();
        let pc = precheck(&s, NET, PHONE, &r, &[]).unwrap();
        assert_eq!(request_block(&s, NET, &pc, &r, "", None, None, now()), Ok(APPLIED));
        s.record_scan(NET, &all()).unwrap(); // sigue en la red local: es lo esperado
        assert!(verify(&s, NET, None, now()).unwrap().is_empty(), "sin router no se decide nada");
        assert_eq!(verify(&s, NET, Some(&r), now()).unwrap()[0].status, VERIFIED);
        r.offline.store(true, std::sync::atomic::Ordering::Relaxed);
        assert!(verify(&s, NET, Some(&r), now()).unwrap().is_empty(), "sin conexión no se da por fallido");
        assert_eq!(request_unblock(&s, NET, PHONE, &r), Ok(false));
        r.offline.store(false, std::sync::atomic::Ordering::Relaxed);
        s.set_access_status(NET, PHONE, VERIFIED).unwrap();
        r.list.lock().unwrap().clear(); // alguien la quitó en el router
        assert_eq!(verify(&s, NET, Some(&r), now()).unwrap()[0].status, FAILED);
        assert_eq!(request_unblock(&s, NET, PHONE, &r), Ok(true));
    }

    #[test]
    fn never_says_blocked_if_it_was_not_applied() {
        let s = store();
        let r = FakeRouter { ignores: true, ..Default::default() };
        let pc = precheck(&s, NET, PHONE, &r, &[]).unwrap();
        assert_eq!(request_block(&s, NET, &pc, &r, "", Some(SCOPE_PAUSE), Some(30), now()), Ok(FAILED));
        let rule = s.access_rule(NET, PHONE).unwrap().unwrap();
        assert_eq!((rule.scope.as_deref(), rule.backend.as_deref()), (Some("pausa"), Some("Router de pruebas")));
        assert!(!is_expired(&rule, now()) && is_expired(&rule, now() + Duration::minutes(31)));
        assert!(request_block(&s, NET, &pc, &r, "", None, Some(0), now()).is_err());
    }

    #[test]
    fn lists() {
        let s = store();
        let devs = s.devices(NET).unwrap();
        assert_eq!(allowlist_text(&devs).lines().count(), 2);
        assert_eq!(normalize_mac(" aa-bb-cc-00-11-22 ").as_deref(), Some("AA:BB:CC:00:11:22"));
        assert_eq!(normalize_mac("AA:BB:CC:00:11"), None);
    }
}
