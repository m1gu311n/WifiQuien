//! Bloqueos programados y temporales.
//!
//! - Con WifiQuién Gateway los horarios los cumple él, aunque la aplicación esté cerrada.
//! - Con un router con API los aplica WifiQuién mientras está abierto, y al abrirse recupera el estado.
//! - Con un router sin API solo avisa, para que el usuario lo haga en el panel.

use chrono::NaiveDateTime;

use crate::access;
use crate::db::{Schedule, Store};
use crate::routers::{ACCESS, REMOTE_SCHEDULES, RouterAdapter, scope_label};
use crate::timewin::{Window, short_when};

pub const ON_GATEWAY: &str = "en_gateway";
pub const APPLIED: &str = "aplicado";
pub const REMOVED: &str = "retirado";
pub const ASKED_ON: &str = "aviso_poner";
pub const ASKED_OFF: &str = "aviso_quitar";
pub const FAILED: &str = "fallido";

type Res<T> = Result<T, String>;

fn db<T>(r: crate::db::Result<T>) -> Res<T> {
    r.map_err(|e| e.to_string())
}

pub fn action_label(a: Option<&str>) -> &str {
    match a {
        None => "—",
        Some(ON_GATEWAY) => "Guardado en el gateway",
        Some(APPLIED) => "Bloqueo aplicado",
        Some(REMOVED) => "Bloqueo retirado",
        Some(ASKED_ON) => "Te avisé para ponerlo",
        Some(ASKED_OFF) => "Te avisé para quitarlo",
        Some(FAILED) => "Falló: se reintenta cada minuto",
        Some(o) => o,
    }
}

pub fn where_enforced(a: &dyn RouterAdapter) -> &'static str {
    if a.supports(REMOTE_SCHEDULES) {
        "Lo cumple el gateway, aunque WifiQuién esté cerrado."
    } else if a.supports(ACCESS) {
        "Lo aplica WifiQuién mientras está abierto; al abrirlo recupera el estado correcto. Si está cerrado al acabar la \
         franja, el bloqueo sigue hasta que lo abras."
    } else if a.guided_scopes().is_empty() {
        "El gateway no responde ahora: los horarios que ya tiene guardados se siguen cumpliendo, pero no se pueden cambiar."
    } else {
        "Tu router no se puede controlar desde aquí: WifiQuién te avisará para que lo hagas en su panel."
    }
}

fn window(s: &Schedule) -> Res<Window> {
    Window::new(&s.start_time, &s.end_time, &s.days, s.date_from.as_deref(), s.date_to.as_deref())
}

/// Valida y guarda un horario. Con gateway, además se lo envía.
pub fn create(store: &Store, network: &str, a: &dyn RouterAdapter, mut s: Schedule) -> Res<i64> {
    s.mac = access::normalize_mac(&s.mac).ok_or("MAC no válida.")?;
    window(&s)?;
    if !a.scopes().contains(&s.kind.as_str()) && !a.guided_scopes().contains(&s.kind.as_str()) {
        return Err(format!("«{}» no está disponible con este router.", scope_label(&s.kind)));
    }
    let gateway = a.gateway().filter(|_| a.supports(REMOTE_SCHEDULES));
    if let Some(gw) = gateway {
        gw.add_schedule(&s).map_err(|e| format!("El gateway no lo aceptó, así que no se ha guardado: {e}"))?;
    }
    let id = db(store.add_schedule(network, &s))?;
    if gateway.is_some() {
        db(store.set_schedule_action(id, ON_GATEWAY))?;
    }
    Ok(id)
}

fn find(store: &Store, network: &str, id: i64) -> Res<Schedule> {
    db(store.schedules(network))?.into_iter().find(|s| s.id == id).ok_or_else(|| "Ese horario ya no existe.".into())
}

/// ¿Sigue habiendo otro motivo para que esté bloqueado (a mano u otro horario en marcha)?
fn held(store: &Store, network: &str, s: &Schedule, now: NaiveDateTime) -> Res<bool> {
    if db(store.access_rule(network, &s.mac))?.is_some_and(|r| r.status != access::REMOVING && !access::is_expired(&r, now)) {
        return Ok(true);
    }
    Ok(db(store.schedules(network))?
        .iter()
        .any(|o| o.id != s.id && o.mac == s.mac && o.enabled && window(o).is_ok_and(|w| w.active(now))))
}

/// Deja de aplicar un horario que se va a borrar o desactivar.
fn release(store: &Store, network: &str, a: &dyn RouterAdapter, s: &Schedule, now: NaiveDateTime) -> Res<()> {
    match s.last_action.as_deref() {
        Some(ON_GATEWAY) => match a.gateway() {
            Some(gw) => gw.remove_schedule(s).map(|_| ()).map_err(|e| format!("No se ha podido quitar del gateway: {e}")),
            None => Err("Este horario está guardado en el gateway. Vuelve a elegir el gateway como método de control para \
                         poder cambiarlo."
                .into()),
        },
        Some(APPLIED | FAILED) if a.supports(ACCESS) && !held(store, network, s, now)? => {
            a.unblock(&s.mac).map_err(|e| format!("No se pudo quitar el bloqueo en el router: {e}"))
        }
        _ => Ok(()),
    }
}

pub fn set_enabled(store: &Store, network: &str, a: &dyn RouterAdapter, id: i64, on: bool, now: NaiveDateTime) -> Res<()> {
    let s = find(store, network, id)?;
    if s.enabled == on {
        return Ok(());
    }
    if on {
        if let Some(gw) = a.gateway().filter(|_| a.supports(REMOTE_SCHEDULES)) {
            gw.add_schedule(&s)?;
            db(store.set_schedule_action(id, ON_GATEWAY))?;
        }
    } else {
        release(store, network, a, &s, now)?;
        if s.last_action.is_some() {
            db(store.set_schedule_action(id, REMOVED))?;
        }
    }
    db(store.set_schedule_enabled(id, on))
}

pub fn delete(store: &Store, network: &str, a: &dyn RouterAdapter, id: i64, now: NaiveDateTime) -> Res<()> {
    let s = find(store, network, id)?;
    if s.enabled {
        release(store, network, a, &s, now)?;
    }
    db(store.delete_schedule(id))
}

#[derive(Debug, Clone, PartialEq)]
pub struct Notice {
    /// info, ojo o error
    pub level: &'static str,
    pub text: String,
}

/// Se llama cada minuto. Retira lo que ha vencido, aplica los horarios y devuelve los avisos para mostrar.
pub fn tick(store: &Store, network: &str, a: &dyn RouterAdapter, now: NaiveDateTime) -> Res<Vec<Notice>> {
    let mut out = vec![];
    let gateway_down = a.gateway().is_some() && !a.supports(ACCESS);
    if gateway_down {
        return Ok(out); // él sigue cumpliendo lo suyo; ya se actualizará cuando responda
    }
    // 1) bloqueos temporales vencidos
    for r in db(store.access_rules(network))?.iter().filter(|r| access::is_expired(r, now)) {
        // si ya se pidió retirarlo a mano, no se repite el aviso; con API sí se reintenta en silencio
        let retry = r.status == access::REMOVING;
        if retry && !a.supports(ACCESS) {
            continue;
        }
        let done = access::request_unblock(store, network, &r.mac, a)?;
        if done {
            // si había un horario en marcha para el mismo aparato, se vuelve a aplicar en el paso 2
            for s in db(store.schedules(network))?.iter().filter(|s| s.mac == r.mac && s.last_action.as_deref() == Some(APPLIED)) {
                db(store.set_schedule_action(s.id, REMOVED))?;
            }
        }
        if done || !retry {
            let extra = match (done, a.supports(ACCESS)) {
                (true, _) => "",
                (false, true) => " El router no lo ha confirmado: lo reintentaré.",
                (false, false) => " Quítalo en el panel del router.",
            };
            let level = if done { "info" } else { "ojo" };
            out.push(Notice { level, text: format!("Ha terminado el bloqueo temporal de {}.{extra}", r.label()) });
        }
    }
    // 2) horarios
    if a.supports(REMOTE_SCHEDULES) {
        return Ok(out);
    }
    for s in db(store.schedules(network))? {
        let last = s.last_action.as_deref();
        let Ok(w) = window(&s) else { continue };
        if !s.enabled || last == Some(ON_GATEWAY) {
            continue;
        }
        let (want, label) = (w.active(now), if s.name.is_empty() { &s.mac } else { &s.name });
        if !a.supports(ACCESS) {
            let (action, text) = match (want, last) {
                (true, l) if l != Some(ASKED_ON) => (
                    ASKED_ON,
                    format!(
                        "Empieza el horario «{label}»: bloquea {} en el panel del router (WifiQuién no puede hacerlo en tu \
                         modelo).",
                        s.mac
                    ),
                ),
                (false, Some(ASKED_ON)) => {
                    (ASKED_OFF, format!("Termina el horario «{label}»: quita el bloqueo de {} en el panel del router.", s.mac))
                }
                _ => continue,
            };
            db(store.set_schedule_action(s.id, action))?;
            out.push(Notice { level: "ojo", text });
            continue;
        }
        let check = |expected: bool| -> Res<()> {
            let on = a.blocked()?.iter().any(|m| access::normalize_mac(m).as_deref() == Some(s.mac.as_str()));
            match (on, expected) {
                (true, false) => Err("la regla sigue en el router".into()),
                (false, true) => Err("la regla no aparece en el router".into()),
                _ => Ok(()),
            }
        };
        let (op, done_action, result, good, bad) = if want && last != Some(APPLIED) {
            let r = a.block(&s.mac, &s.kind, None, label).and_then(|_| check(true));
            ("horario_inicio", APPLIED, r, "bloqueo aplicado y comprobado", "no se pudo aplicar")
        } else if !want && matches!(last, Some(APPLIED | FAILED)) {
            if held(store, network, &s, now)? {
                db(store.set_schedule_action(s.id, REMOVED))?;
                let text = format!("Horario «{label}»: ha terminado, pero el aparato sigue bloqueado por otro motivo.");
                out.push(Notice { level: "info", text });
                continue;
            }
            let r = a.unblock(&s.mac).and_then(|_| check(false));
            ("horario_fin", REMOVED, r, "bloqueo retirado", "no se pudo retirar el bloqueo")
        } else {
            continue;
        };
        let (action, log, level, text) = match &result {
            Ok(()) => (done_action, done_action, "info", format!("Horario «{label}»: {good}.")),
            Err(e) => (FAILED, "error", "error", format!("Horario «{label}»: {bad} ({e}).")),
        };
        db(store.set_schedule_action(s.id, action))?;
        if result.is_ok() || last != Some(FAILED) {
            // un fallo repetido se reintenta cada minuto, pero solo se avisa la primera vez
            let detail = result.err().unwrap_or_else(|| "Hecho y comprobado.".into());
            db(store.log_access(network, &s.mac, label, op, log, &format!("[{}] {detail}", s.kind)))?;
            out.push(Notice { level, text });
        }
    }
    Ok(out)
}

/// «22:00–07:00 (L,M,X) · activo ahora · cambia mar 07:00».
pub fn describe(s: &Schedule, now: NaiveDateTime) -> String {
    let Ok(w) = window(s) else { return "Horario no válido".into() };
    let days = if s.days.trim().is_empty() { "todos los días" } else { &s.days };
    let state = if w.active(now) { "activo ahora" } else { "inactivo" };
    let next = w.next_change(now).map(|t| format!(" · cambia {}", short_when(t))).unwrap_or_default();
    format!("{}–{} ({days}) · {state}{next}", s.start_time, s.end_time)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::access::tests::{NET, PHONE, now as today, store};
    use crate::gateway_client::GatewayClient;
    use crate::http::{Request, Response};
    use crate::routers::tests::{FakeRouter, env};
    use crate::routers::{GatewayAdapter, GuidedAdapter, SCOPE_INTERNET, SCOPE_PAUSE, SCOPE_WIFI};
    use chrono::{Duration, NaiveDate};
    use serde_json::{Value, json};
    use std::sync::atomic::Ordering;
    use std::sync::{Arc, Mutex};

    fn at(h: u32, m: u32) -> NaiveDateTime {
        NaiveDate::from_ymd_opt(2026, 12, 7).unwrap().and_hms_opt(h, m, 0).unwrap()
    }
    fn sched(kind: &str) -> Schedule {
        Schedule {
            mac: PHONE.into(),
            name: "Deberes".into(),
            kind: kind.into(),
            start_time: "17:00".into(),
            end_time: "19:00".into(),
            ..Default::default()
        }
    }

    #[test]
    fn applies_and_removes() {
        let (s, r) = (store(), FakeRouter::default());
        create(&s, NET, &r, sched(SCOPE_INTERNET)).unwrap();
        assert!(tick(&s, NET, &r, at(16, 0)).unwrap().is_empty());
        assert!(tick(&s, NET, &r, at(17, 1)).unwrap()[0].text.contains("aplicado y comprobado"));
        assert!(r.has(PHONE));
        assert!(tick(&s, NET, &r, at(18, 0)).unwrap().is_empty(), "sin repetir");
        tick(&s, NET, &r, at(19, 5)).unwrap();
        assert!(!r.has(PHONE));
        let d = describe(&s.schedules(NET).unwrap()[0], at(18, 0));
        assert_eq!(d, "17:00–19:00 (todos los días) · activo ahora · cambia lun 19:00");
    }

    #[test]
    fn failure_warns_once_and_recovers() {
        let (s, r) = (store(), FakeRouter::default());
        create(&s, NET, &r, sched(SCOPE_INTERNET)).unwrap();
        r.offline.store(true, Ordering::Relaxed);
        assert_eq!(tick(&s, NET, &r, at(17, 1)).unwrap()[0].level, "error");
        assert!(tick(&s, NET, &r, at(17, 2)).unwrap().is_empty());
        r.offline.store(false, Ordering::Relaxed);
        assert_eq!(tick(&s, NET, &r, at(17, 3)).unwrap()[0].level, "info");
    }

    #[test]
    fn end_of_schedule_respects_a_manual_block() {
        let (s, r) = (store(), FakeRouter::default());
        let id = create(&s, NET, &r, sched(SCOPE_INTERNET)).unwrap();
        tick(&s, NET, &r, at(17, 1)).unwrap();
        let pc = access::precheck(&s, NET, PHONE, &r, &[]).unwrap();
        access::request_block(&s, NET, &pc, &r, "", None, None, at(17, 30)).unwrap();
        tick(&s, NET, &r, at(19, 5)).unwrap();
        assert!(r.has(PHONE), "lo bloqueó el usuario: se queda");
        delete(&s, NET, &r, id, at(19, 6)).unwrap();
        assert!(r.has(PHONE) && s.schedules(NET).unwrap().is_empty());
    }

    #[test]
    fn disabling_or_deleting_releases_the_device() {
        let (s, r) = (store(), FakeRouter::default());
        let id = create(&s, NET, &r, sched(SCOPE_INTERNET)).unwrap();
        tick(&s, NET, &r, at(17, 1)).unwrap();
        set_enabled(&s, NET, &r, id, false, at(17, 2)).unwrap();
        assert!(!r.has(PHONE));
        set_enabled(&s, NET, &r, id, true, at(17, 3)).unwrap();
        tick(&s, NET, &r, at(17, 4)).unwrap();
        assert!(r.has(PHONE));
        delete(&s, NET, &r, id, at(17, 5)).unwrap();
        assert!(!r.has(PHONE));
    }

    #[test]
    fn temporary_block_expires_and_schedule_takes_over() {
        let (s, r) = (store(), FakeRouter::default());
        let pc = access::precheck(&s, NET, PHONE, &r, &[]).unwrap();
        access::request_block(&s, NET, &pc, &r, "", Some(SCOPE_PAUSE), Some(30), today()).unwrap();
        let n = tick(&s, NET, &r, today() + Duration::minutes(31)).unwrap();
        assert!(n[0].text.contains("bloqueo temporal") && !r.has(PHONE));
        assert!(s.access_rule(NET, PHONE).unwrap().is_none());
        // con un horario en marcha, al vencer la pausa el bloqueo del horario continúa
        create(&s, NET, &r, sched(SCOPE_INTERNET)).unwrap();
        tick(&s, NET, &r, at(17, 1)).unwrap();
        access::request_block(&s, NET, &pc, &r, "", Some(SCOPE_PAUSE), Some(30), at(17, 5)).unwrap();
        tick(&s, NET, &r, at(17, 40)).unwrap();
        assert!(r.has(PHONE));
    }

    #[test]
    fn guided_router_only_warns() {
        let (s, zte) = (store(), GuidedAdapter::new(env("ZTE", "")));
        assert!(create(&s, NET, &zte, sched(SCOPE_INTERNET)).is_err());
        create(&s, NET, &zte, sched(SCOPE_WIFI)).unwrap();
        assert!(tick(&s, NET, &zte, at(17, 30)).unwrap()[0].text.contains("panel del router"));
        assert!(tick(&s, NET, &zte, at(17, 31)).unwrap().is_empty());
        assert!(tick(&s, NET, &zte, at(19, 30)).unwrap()[0].text.contains("quita el bloqueo"));
        assert!(where_enforced(&zte).contains("avisará"));
    }

    #[test]
    fn gateway_keeps_the_schedules() {
        let remote = Arc::new(Mutex::new(vec![]));
        let rs = remote.clone();
        let send: crate::http::Transport = Arc::new(move |r: &Request| {
            let mut rs = rs.lock().unwrap();
            let body: Value = r.body.as_deref().map(|b| serde_json::from_str(b).unwrap()).unwrap_or(Value::Null);
            let out = match (r.method, r.url.rsplit("/api/v1").next().unwrap()) {
                ("POST", "/schedules") => {
                    let mut b = body;
                    b["id"] = 7.into();
                    rs.push(b);
                    json!({"applied_ok": true})
                }
                ("DELETE", "/schedules/7") => {
                    rs.clear();
                    json!({"deleted": true})
                }
                _ => json!({"schedules": *rs, "applied": {}}),
            };
            Ok(Response { status: 200, body: out.to_string(), ..Default::default() })
        });
        let gw = |status| {
            let c = GatewayClient::with_transport("http://10.0.0.3:8787", "t", send.clone()).unwrap();
            GatewayAdapter::new(env("", ""), c, status)
        };
        let (s, up, down) = (store(), gw(Some(json!({"problems": []}))), gw(None));
        let id = create(&s, NET, &up, sched(SCOPE_INTERNET)).unwrap();
        assert_eq!(s.schedules(NET).unwrap()[0].last_action.as_deref(), Some(ON_GATEWAY));
        assert_eq!(remote.lock().unwrap().len(), 1);
        for a in [&up, &down] {
            assert!(tick(&s, NET, a, at(17, 30)).unwrap().is_empty());
        }
        // aunque luego se cambie de método, no se piden a mano horarios que cumple el gateway
        assert!(tick(&s, NET, &GuidedAdapter::new(env("", "")), at(17, 30)).unwrap().is_empty());
        assert!(delete(&s, NET, &GuidedAdapter::new(env("", "")), id, at(17, 30)).is_err());
        delete(&s, NET, &up, id, at(17, 30)).unwrap();
        assert!(remote.lock().unwrap().is_empty() && s.schedules(NET).unwrap().is_empty());
        assert!(create(&s, NET, &down, sched(SCOPE_INTERNET)).is_err());
    }
}
