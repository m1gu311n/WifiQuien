//! Seguridad: alertas, auditoría, intrusos y anomalías.

use std::collections::HashSet;
use std::time::Duration;

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, State};
use wifiquien_core::alerts::{self as A, Alert, AlertCenter, NewAlert};
use wifiquien_core::analytics::{self, Engine};
use wifiquien_core::anomaly;
use wifiquien_core::audit::{self, AuditInput, AuditResult};
use wifiquien_core::db::{AnomalyRow, AuditRecord, StoredDevice, Store};
use wifiquien_core::dhcp::{self, Offer};
use wifiquien_core::dns_check;
use wifiquien_core::host_security::{self, HostReport};
use wifiquien_core::intrusion;
use wifiquien_core::router_check::{self, RouterFacts};
use wifiquien_core::security;
use wifiquien_core::upnp::{self, PortMapping};
use wifiquien_core::util::iso_hours_ago;

use crate::{AppState, CmdResult, err, network};

/// Todo lo que hay que hacer después de guardar un escaneo: suplantación del router, intrusos,
/// conflictos de IP, aparatos imprescindibles que faltan, métricas y anomalías.
/// Devuelve las alertas nuevas (para avisar en la interfaz).
pub fn after_scan(store: &Store, network: &str, stored: &[StoredDevice], scan_started: &str) -> Vec<Alert> {
    let center = AlertCenter::new(store);
    let mut out = vec![];
    if let Ok(issues) = security::check_and_record(store, network, stored) {
        out.extend(intrusion::record_security_issues(&center, network, &issues).unwrap_or_default());
    }
    let sens = store.get_setting("sensitivity").ok().flatten();
    out.extend(intrusion::analyze(store, &center, network, stored, scan_started, sens.as_deref(), None).unwrap_or_default());
    out.extend(intrusion::record_ip_conflicts(store, &center, network, stored).unwrap_or_default());
    out.extend(intrusion::critical_missing(store, &center, network, stored).unwrap_or_default());
    let engine = Engine::new(store, network);
    let _ = engine.record(&analytics::scan_measurements(stored));
    let new: Vec<StoredDevice> = stored.iter().filter(|d| d.is_new).cloned().collect();
    if let Ok(found) = anomaly::run_all(&engine, Some(stored), &new) {
        for a in found {
            if a.save(store, network).unwrap_or(false) {
                out.extend(
                    center
                        .raise(network, NewAlert {
                            category: A::CAT_ANOMALY,
                            severity: A::MEDIUM,
                            title: a.title.clone(),
                            detail: Some(a.reason.clone()),
                            reason: a.explanations.first().cloned(),
                            advice: Some(a.advice.clone()),
                            device_key: (!a.device_key.is_empty()).then(|| a.device_key.clone()),
                            dedup: Some(format!("anomalia:{}", a.dedup())),
                            quiet_hours: Some(24.0),
                        })
                        .ok()
                        .flatten(),
                );
            }
        }
    }
    out
}

// ------------------------------------------------------------------ alertas
#[derive(Serialize)]
pub struct CategoryView {
    id: &'static str,
    label: &'static str,
    enabled: bool,
    notify: bool,
}

#[tauri::command]
pub fn alerts(
    state: State<AppState>,
    only_open: Option<bool>,
    category: Option<String>,
    min_severity: Option<String>,
) -> CmdResult<Vec<Alert>> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    AlertCenter::new(&store)
        .list(&network, only_open.unwrap_or(false), category.as_deref(), min_severity.as_deref(), 300)
        .map_err(err)
}

#[derive(Serialize)]
pub struct AlertCount {
    open: i64,
    worst: Option<String>,
}

#[tauri::command]
pub fn alert_count(state: State<AppState>) -> CmdResult<AlertCount> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    let c = AlertCenter::new(&store);
    Ok(AlertCount { open: c.open_count(&network).map_err(err)?, worst: c.worst_open(&network).map_err(err)? })
}

#[tauri::command]
pub fn review_alert(state: State<AppState>, id: i64, reviewed: bool) -> CmdResult<()> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    AlertCenter::new(&store).mark_reviewed(&network, id, reviewed).map_err(err)
}

#[tauri::command]
pub fn review_all_alerts(state: State<AppState>) -> CmdResult<usize> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    AlertCenter::new(&store).mark_all_reviewed(&network).map_err(err)
}

#[tauri::command]
pub fn alert_categories(state: State<AppState>) -> Vec<CategoryView> {
    let store = state.store.lock().unwrap();
    let c = AlertCenter::new(&store);
    A::CATEGORIES.iter().map(|(id, label)| CategoryView { id, label, enabled: c.enabled(id), notify: c.notifies(id) }).collect()
}

#[tauri::command]
pub fn set_alert_category(state: State<AppState>, id: String, enabled: bool, notify: bool) -> CmdResult<()> {
    let store = state.store.lock().unwrap();
    let c = AlertCenter::new(&store);
    c.set_enabled(&id, enabled).map_err(err)?;
    c.set_notifies(&id, notify).map_err(err)
}

// ------------------------------------------------------------------ auditoría
#[derive(Clone, Serialize)]
pub struct AuditBundle {
    result: AuditResult,
    counts: Vec<(String, usize)>,
    facts: RouterFacts,
    pub upnp: Vec<PortMapping>,
    pub upnp_error: Option<String>,
    dhcp_offers: Vec<Offer>,
    pub dhcp: (String, String),
    pub dns: Vec<(String, String)>,
    host: HostReport,
    at: String,
}

fn router_done(store: &Store) -> HashSet<String> {
    let raw = store.get_setting("router_done").ok().flatten().unwrap_or_else(|| "[]".into());
    serde_json::from_str(&raw).unwrap_or_default()
}

/// Ejecuta todas las comprobaciones (solo lectura) y calcula la nota.
pub fn run_audit(state: &AppState, progress: &(dyn Fn(u32, u32) + Sync)) -> CmdResult<AuditBundle> {
    let network = network(state)?;
    let (local_ip, mac) = {
        let l = state.local.lock().unwrap();
        let l = l.as_ref().ok_or("No se ha detectado la red.")?;
        (l.ip.clone(), l.mac.clone())
    };
    let devices = state.store.lock().unwrap().devices_with_status(&network).map_err(err)?;
    progress(0, 5);
    // Las comprobaciones son independientes: se hacen a la vez.
    let (facts, upnp_res, offers, dns_rep, host) = std::thread::scope(|s| {
        let ip = local_ip.as_str();
        let facts = s.spawn(move || router_check::gather(Some(ip)));
        let up = s.spawn(move || upnp::list_mappings(Some(ip), 64));
        let dh = s.spawn(|| dhcp::discover(&local_ip, mac.as_deref(), Duration::from_secs(4)));
        let dn = s.spawn(|| dns_check::check(&dns_check::resolve, dns_check::system_servers()));
        let ho = s.spawn(|| host_security::gather(Some(&devices)));
        let facts = facts.join().unwrap_or_default();
        progress(1, 5);
        let up = up.join().unwrap_or_else(|_| Err("fallo interno".into()));
        progress(2, 5);
        let dh = dh.join().unwrap_or_else(|_| Err("fallo interno".into()));
        progress(3, 5);
        let dn = dn.join().unwrap_or_default();
        let ho = ho.join().unwrap_or_default();
        progress(4, 5);
        (facts, up, dh, dn, ho)
    });
    let checks = router_check::run_checks(&facts);
    let (mappings, upnp_error) = match upnp_res {
        Ok(m) => (m, None),
        Err(e) => (vec![], Some(e)),
    };
    let risky = upnp::risky(&mappings);
    let (dhcp_offers, dhcp_verdict) = match offers {
        Ok(o) => {
            let v = dhcp::verdict(&o, facts.gateway.as_deref());
            (o, (v.0.to_string(), v.1))
        }
        Err(e) => (vec![], ("manual".to_string(), e)),
    };
    let dns_lines: Vec<(&str, String)> = dns_check::verdict(&dns_rep, facts.gateway.as_deref());
    let unknown: Vec<StoredDevice> = devices.iter().filter(|d| d.online && !d.known && !d.trusted() && !d.is_self && !d.is_gateway).cloned().collect();

    let store = state.store.lock().unwrap();
    let cleared = store.get_setting(&format!("alerts_cleared:{network}")).ok().flatten().unwrap_or_default();
    let cutoff = iso_hours_ago(24.0 * 7.0);
    let sec: Vec<_> = store.sec_alerts(&network, 50).map_err(err)?.into_iter().filter(|a| a.at >= cutoff && a.at > cleared).collect();
    let result = audit::run(AuditInput {
        router_checks: &checks,
        wifi_auth: facts.wifi.auth.as_deref(),
        router_model: facts.upnp_server.as_deref().filter(|s| *s != "UPnP"),
        upnp_risky: &risky,
        dhcp: Some((dhcp_verdict.0.as_str(), dhcp_verdict.1.as_str())),
        dns: &dns_lines,
        security_alerts: &sec,
        unknown_devices: &unknown,
        manual_done: router_done(&store),
        statuses: store.risk_statuses(&network).map_err(err)?,
        extra: host_security::findings(&host),
    });
    store.record_audit(&network, result.score, &serde_json::to_value(&result.findings).map_err(err)?).map_err(err)?;
    store
        .add_event(
            &network,
            "auditoria",
            &format!("Auditoría: {}/100 ({}), {} riesgo(s) comprobado(s)", result.score, result.grade, result.risks().len()),
            "",
        )
        .map_err(err)?;
    let center = AlertCenter::new(&store);
    for f in result.risks() {
        if f.status == audit::PENDING && (f.severity == A::HIGH || f.severity == A::CRITICAL) {
            let _ = center.raise(&network, NewAlert {
                category: A::CAT_SECURITY,
                severity: if f.severity == A::CRITICAL { A::CRITICAL } else { A::HIGH },
                title: f.title.clone(),
                detail: Some(f.detail.clone()),
                reason: Some("Detectado en la auditoría de seguridad.".into()),
                advice: Some(f.advice.clone()),
                dedup: Some(format!("audit:{}", f.id)),
                quiet_hours: Some(24.0 * 7.0),
                ..Default::default()
            });
        }
    }
    progress(5, 5);
    let bundle = AuditBundle {
        counts: result.counts().into_iter().map(|(k, v)| (k.to_string(), v)).collect(),
        result,
        facts,
        upnp: mappings,
        upnp_error,
        dhcp_offers,
        dhcp: dhcp_verdict,
        dns: dns_lines.into_iter().map(|(l, t)| (l.to_string(), t)).collect(),
        host,
        at: wifiquien_core::util::now_iso(),
    };
    *state.audit.lock().unwrap() = Some(bundle.clone());
    Ok(bundle)
}

#[derive(Clone, Serialize)]
struct StepProgress {
    done: u32,
    total: u32,
}

#[tauri::command]
pub async fn audit_run(app: AppHandle) -> CmdResult<AuditBundle> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let emit = app.clone();
        run_audit(&state, &move |done, total| {
            let _ = emit.emit("audit-progress", StepProgress { done, total });
        })
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub fn last_audit(state: State<AppState>) -> Option<AuditBundle> {
    state.audit.lock().unwrap().clone()
}

#[tauri::command]
pub fn audit_history(state: State<AppState>, limit: Option<i64>) -> CmdResult<Vec<AuditRecord>> {
    let network = network(&state)?;
    state.store.lock().unwrap().audits(&network, limit.unwrap_or(20)).map_err(err)
}

/// pendiente (None), resuelto o aceptado. Las tareas manuales del router se guardan aparte.
#[tauri::command]
pub fn set_risk_status(state: State<AppState>, id: String, status: Option<String>, manual: bool) -> CmdResult<()> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    if manual {
        let mut done = router_done(&store);
        if status.as_deref() == Some(audit::RESOLVED) {
            done.insert(id);
        } else {
            done.remove(&id);
        }
        let mut v: Vec<String> = done.into_iter().collect();
        v.sort();
        return store.set_setting("router_done", &serde_json::to_string(&v).map_err(err)?).map_err(err);
    }
    store.set_risk_status(&network, &id, status.as_deref()).map_err(err)
}

/// El usuario confirma que ha cambiado de router: la MAC actual pasa a ser la de confianza.
#[tauri::command]
pub fn trust_gateway(state: State<AppState>) -> CmdResult<()> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    let gw = store.devices(&network).map_err(err)?.into_iter().find(|d| d.is_gateway).and_then(|d| d.mac);
    let mac = gw.ok_or("Aún no se conoce la MAC del router: escanea primero.")?;
    security::trust_current_gateway(&store, &network, &mac).map_err(err)?;
    store.set_setting(&format!("alerts_cleared:{network}"), &wifiquien_core::util::now_iso()).map_err(err)
}

// ------------------------------------------------------------------ intrusos y anomalías
#[tauri::command]
pub fn anomalies(state: State<AppState>, days: Option<f64>, only_open: Option<bool>) -> CmdResult<Vec<AnomalyRow>> {
    let network = network(&state)?;
    state.store.lock().unwrap().anomalies(&network, days.unwrap_or(30.0), only_open.unwrap_or(false)).map_err(err)
}

#[tauri::command]
pub fn review_anomaly(state: State<AppState>, id: i64) -> CmdResult<()> {
    state.store.lock().unwrap().review_anomaly(id).map_err(err)
}

#[derive(Serialize)]
pub struct GuardSettings {
    sensitivity: String,
    interval: u32,
    watching: bool,
}

#[tauri::command]
pub fn guard_settings(state: State<AppState>) -> GuardSettings {
    let store = state.store.lock().unwrap();
    let get = |k: &str, d: &str| store.get_setting(k).ok().flatten().unwrap_or_else(|| d.to_string());
    GuardSettings {
        sensitivity: get("sensitivity", intrusion::NORMAL),
        interval: get("interval", "15").parse().unwrap_or(15),
        watching: get("alerts", "0") == "1",
    }
}

#[tauri::command]
pub fn set_guard_settings(state: State<AppState>, sensitivity: String, interval: u32, watching: bool) -> CmdResult<()> {
    if ![intrusion::LOW, intrusion::NORMAL, intrusion::HIGH].contains(&sensitivity.as_str()) {
        return Err("Sensibilidad no válida.".into());
    }
    let store = state.store.lock().unwrap();
    store.set_setting("sensitivity", &sensitivity).map_err(err)?;
    store.set_setting("interval", &interval.clamp(5, 240).to_string()).map_err(err)?;
    store.set_setting("alerts", if watching { "1" } else { "0" }).map_err(err)
}
