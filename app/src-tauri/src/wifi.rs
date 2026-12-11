//! Wifi: calidad, canales, cobertura por habitaciones, redes gemelas, contraseña y QR para invitados.

use std::collections::{BTreeMap, HashSet};

use serde::Serialize;
use tauri::{AppHandle, Manager, State};
use wifiquien_core::scanner::ping_ms;
use wifiquien_core::wifi::{self, WifiStatus};
use wifiquien_core::wifi_optimizer::{self as opt, PlaceSummary, Recommendation, Snapshot, Survey};
use wifiquien_core::wifi_safety::{self as safety, MeshInfo, PasswordCheck, TwinWarning};

use crate::{AppState, CmdResult, err, gateway_ip, network};

fn known_key(ssid: &str) -> String {
    format!("known_bssids:{ssid}")
}

fn read_set(state: &AppState, key: &str) -> HashSet<String> {
    let raw = state.store.lock().unwrap().get_setting(key).ok().flatten().unwrap_or_default();
    serde_json::from_str(&raw).unwrap_or_default()
}

fn write_set(state: &AppState, key: &str, set: &HashSet<String>) -> CmdResult<()> {
    let mut v: Vec<&String> = set.iter().collect();
    v.sort();
    state.store.lock().unwrap().set_setting(key, &serde_json::to_string(&v).map_err(err)?).map_err(err)
}

fn router_ms(state: &AppState) -> Option<f64> {
    let network = network(state).ok()?;
    gateway_ip(state, &network).and_then(|g| ping_ms(&g, 800))
}

#[derive(Serialize)]
pub struct WifiView {
    status: WifiStatus,
    signal_words: &'static str,
    advice: Vec<String>,
    same_channel: usize,
    /// ocupación de cada canal (canal, carga)
    load: BTreeMap<u32, f64>,
    recommendations: Vec<Recommendation>,
    twins: Vec<TwinWarning>,
    mesh: Option<MeshInfo>,
    known_bssids: Vec<String>,
}

/// Mide el wifi una vez y devuelve todo lo que se deduce de esa medida.
#[tauri::command]
pub async fn wifi_overview(app: AppHandle, allow_dfs: Option<bool>) -> CmdResult<WifiView> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let st = wifi::status();
        let mut known = HashSet::new();
        if let Some(ssid) = st.ssid.as_ref().filter(|_| st.connected) {
            known = read_set(&state, &known_key(ssid));
            let learned = safety::learn_bssids(&st, &known);
            if learned != known {
                write_set(&state, &known_key(ssid), &learned)?;
                known = learned;
            }
        }
        let mut known_list: Vec<String> = known.iter().cloned().collect();
        known_list.sort();
        Ok(WifiView {
            signal_words: wifi::signal_words(st.signal),
            advice: wifi::advice(&st),
            same_channel: st.same_channel().len(),
            load: opt::channel_load(&st.neighbors, &known),
            recommendations: if st.connected { opt::recommend(&st, &known, allow_dfs.unwrap_or(false)) } else { vec![] },
            twins: safety::evil_twins(&st, &known),
            mesh: safety::mesh_info(&st, 20),
            known_bssids: known_list,
            status: st,
        })
    })
    .await
    .map_err(err)?
}

/// El usuario confirma que un punto de acceso con el nombre de su wifi es suyo (repetidor, mesh).
#[tauri::command]
pub fn trust_bssid(state: State<AppState>, ssid: String, bssid: String) -> CmdResult<()> {
    let mut set = read_set(&state, &known_key(&ssid));
    set.insert(bssid);
    write_set(&state, &known_key(&ssid), &set)
}

// ------------------------------------------------------------------ antes y después
#[derive(Serialize)]
pub struct Comparison {
    before: Option<Snapshot>,
    after: Option<Snapshot>,
    rows: Vec<(String, String)>,
}

#[tauri::command]
pub async fn wifi_snapshot(app: AppHandle, which: String) -> CmdResult<Comparison> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let st = wifi::status();
        if !st.connected {
            return Err("No estás conectado por wifi.".into());
        }
        let own = st.ssid.as_ref().map(|s| read_set(&state, &known_key(s))).unwrap_or_default();
        let snap = opt::snapshot(&st, router_ms(&state), &own);
        let key = if which == "after" { "wifi_after" } else { "wifi_before" };
        {
            let store = state.store.lock().unwrap();
            store.set_setting(key, &serde_json::to_string(&snap).map_err(err)?).map_err(err)?;
            if key == "wifi_before" {
                store.set_setting("wifi_after", "").map_err(err)?;
            }
        }
        comparison(&state)
    })
    .await
    .map_err(err)?
}

fn comparison(state: &AppState) -> CmdResult<Comparison> {
    let store = state.store.lock().unwrap();
    let get = |k: &str| -> Option<Snapshot> { serde_json::from_str(&store.get_setting(k).ok().flatten()?).ok() };
    let (before, after) = (get("wifi_before"), get("wifi_after"));
    let rows = match (&before, &after) {
        (Some(b), Some(a)) => opt::compare(b, a),
        _ => vec![],
    };
    Ok(Comparison { before, after, rows })
}

#[tauri::command]
pub fn wifi_comparison(state: State<AppState>) -> CmdResult<Comparison> {
    comparison(&state)
}

// ------------------------------------------------------------------ mapa de cobertura
#[derive(Serialize)]
pub struct SurveyView {
    places: Vec<PlaceSummary>,
    advice: Vec<String>,
    points: usize,
}

fn survey_key(state: &AppState) -> String {
    format!("wifi_survey:{}", network(state).unwrap_or_default())
}

fn load_survey(state: &AppState) -> Survey {
    let raw = state.store.lock().unwrap().get_setting(&survey_key(state)).ok().flatten().unwrap_or_default();
    Survey::from_json(&raw)
}

fn view(s: &Survey) -> SurveyView {
    let places = s.by_place();
    SurveyView { advice: opt::coverage_advice(&places), points: s.points.len(), places }
}

#[tauri::command]
pub fn survey(state: State<AppState>) -> SurveyView {
    view(&load_survey(&state))
}

#[tauri::command]
pub async fn survey_measure(app: AppHandle, place: String) -> CmdResult<SurveyView> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let st = wifi::status();
        if !st.connected {
            return Err("No estás conectado por wifi: el mapa se hace con el portátil conectado al wifi.".into());
        }
        let mut s = load_survey(&state);
        s.add(&place, &st, router_ms(&state))?;
        state.store.lock().unwrap().set_setting(&survey_key(&state), &s.to_json()).map_err(err)?;
        Ok(view(&s))
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub fn survey_clear(state: State<AppState>) -> CmdResult<SurveyView> {
    state.store.lock().unwrap().set_setting(&survey_key(&state), "[]").map_err(err)?;
    Ok(view(&Survey::default()))
}

// ------------------------------------------------------------------ contraseña y QR
/// Se evalúa en memoria: no se guarda ni se envía.
#[tauri::command]
pub fn check_password(password: String) -> PasswordCheck {
    safety::check_password(&password)
}

#[derive(Serialize)]
pub struct QrView {
    payload_ok: bool,
    svg: String,
}

/// QR para que las visitas se conecten. La contraseña no se guarda.
#[tauri::command]
pub fn wifi_qr(ssid: String, password: String, auth: String, hidden: bool) -> CmdResult<QrView> {
    let payload = safety::wifi_qr_payload(&ssid, &password, &auth, hidden)?;
    Ok(QrView { payload_ok: true, svg: safety::qr_svg(&payload)? })
}
