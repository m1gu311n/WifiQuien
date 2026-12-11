//! App de escritorio de WifiQuién: une el núcleo en Rust con la interfaz en Svelte.
//!
//! Cada función marcada con `#[tauri::command]` es algo que la interfaz puede pedir.
//! Las que tardan (escanear, revisar puertos) se ejecutan fuera del hilo de la ventana.

use std::sync::Mutex;
use std::time::Duration;

use serde::Serialize;
use tauri::{Emitter, Manager, State};
use wifiquien_core::classify;
use wifiquien_core::db::{Event, StoredDevice, Store};
use wifiquien_core::net::{self, LocalNetwork};
use wifiquien_core::ports::{self, PortInfo};
use wifiquien_core::{oui, scanner};

/// Estado compartido: la base de datos y la última red detectada.
struct AppState {
    store: Mutex<Store>,
    local: Mutex<Option<LocalNetwork>>,
}

type CmdResult<T> = Result<T, String>;

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// La red con la que trabajar: la última detectada o, si no hay, la que se detecte ahora.
fn network(state: &AppState) -> CmdResult<String> {
    let mut local = state.local.lock().unwrap();
    if local.is_none() {
        *local = Some(net::detect()?);
    }
    Ok(local.as_ref().unwrap().network.to_string())
}

#[derive(Serialize)]
struct NetworkInfo {
    ip: String,
    network: String,
    interface: Option<String>,
}

#[derive(Serialize)]
struct DeviceView {
    #[serde(flatten)]
    device: StoredDevice,
    name: String,
    type_id: String,
    type_label: &'static str,
    icon: &'static str,
    private_mac: bool,
    seen_ago: String,
}

impl From<StoredDevice> for DeviceView {
    fn from(d: StoredDevice) -> Self {
        let type_id = d.device_type();
        Self {
            name: d.display_name(),
            type_label: classify::label(Some(&type_id)),
            icon: classify::icon(Some(&type_id)),
            private_mac: d.private_mac(),
            seen_ago: wifiquien_core::util::ago(&d.last_seen, None),
            type_id,
            device: d,
        }
    }
}

#[derive(Serialize)]
struct ScanSummary {
    network: String,
    devices: Vec<DeviceView>,
    new_count: usize,
}

#[derive(Clone, Serialize)]
struct Progress {
    done: usize,
    total: usize,
}

#[tauri::command]
fn network_info(state: State<AppState>) -> CmdResult<NetworkInfo> {
    let local = net::detect()?;
    let info = NetworkInfo { ip: local.ip.clone(), network: local.network.to_string(), interface: local.interface.clone() };
    *state.local.lock().unwrap() = Some(local);
    Ok(info)
}

#[tauri::command]
async fn scan(app: tauri::AppHandle) -> CmdResult<ScanSummary> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let local = net::detect()?;
        let emitter = app.clone();
        let progress = move |done: usize, total: usize| {
            let _ = emitter.emit("scan-progress", Progress { done, total });
        };
        let found = scanner::scan(&local, Some(&progress));
        let network = local.network.to_string();
        *state.local.lock().unwrap() = Some(local);
        let stored = state.store.lock().unwrap().record_scan(&network, &found).map_err(err)?;
        let new_count = stored.iter().filter(|d| d.is_new).count();
        Ok(ScanSummary { network, devices: stored.into_iter().map(DeviceView::from).collect(), new_count })
    })
    .await
    .map_err(err)?
}

#[tauri::command]
fn devices(state: State<AppState>) -> CmdResult<Vec<DeviceView>> {
    let network = network(&state)?;
    let list = state.store.lock().unwrap().devices_with_status(&network).map_err(err)?;
    Ok(list.into_iter().map(DeviceView::from).collect())
}

#[tauri::command]
fn events(state: State<AppState>, limit: Option<i64>) -> CmdResult<Vec<Event>> {
    let network = network(&state)?;
    state.store.lock().unwrap().events(&network, limit.unwrap_or(200)).map_err(err)
}

#[tauri::command]
fn rename_device(state: State<AppState>, key: String, alias: String) -> CmdResult<bool> {
    let network = network(&state)?;
    state.store.lock().unwrap().rename(&network, &key, alias.trim()).map_err(err)
}

#[tauri::command]
fn set_known(state: State<AppState>, key: String, known: bool) -> CmdResult<bool> {
    let network = network(&state)?;
    state.store.lock().unwrap().set_known(&network, &key, known).map_err(err)
}

#[tauri::command]
fn set_type(state: State<AppState>, key: String, type_id: Option<String>) -> CmdResult<bool> {
    let network = network(&state)?;
    state.store.lock().unwrap().set_type(&network, &key, type_id.as_deref()).map_err(err)
}

#[derive(Serialize)]
struct TypeOption {
    id: &'static str,
    icon: &'static str,
    label: &'static str,
}

#[tauri::command]
fn device_types() -> Vec<TypeOption> {
    classify::TYPES.iter().map(|&(id, icon, label)| TypeOption { id, icon, label }).collect()
}

#[tauri::command]
async fn check_ports(app: tauri::AppHandle, key: String) -> CmdResult<Vec<PortInfo>> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let network = network(&state)?;
        let ip = state
            .store
            .lock()
            .unwrap()
            .device(&network, &key)
            .map_err(err)?
            .and_then(|d| d.ip)
            .ok_or("No encuentro ese aparato.")?;
        let open = scanner::scan_ports(&ip, None, Duration::from_millis(500));
        state.store.lock().unwrap().set_ports(&network, &key, &open).map_err(err)?;
        Ok(open.into_iter().map(ports::explain).collect())
    })
    .await
    .map_err(err)?
}

#[tauri::command]
fn get_setting(state: State<AppState>, key: String) -> CmdResult<Option<String>> {
    state.store.lock().unwrap().get_setting(&key).map_err(err)
}

#[tauri::command]
fn set_setting(state: State<AppState>, key: String, value: String) -> CmdResult<()> {
    state.store.lock().unwrap().set_setting(&key, &value).map_err(err)
}

#[tauri::command]
fn app_version() -> &'static str {
    wifiquien_core::VERSION
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            if let Ok(dir) = app.path().resource_dir() {
                oui::set_bundled_file(dir.join("data").join("oui.csv"));
            }
            let store = Store::open(None).map_err(|e| format!("No puedo abrir la base de datos: {e}"))?;
            app.manage(AppState { store: Mutex::new(store), local: Mutex::new(None) });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            network_info,
            scan,
            devices,
            events,
            rename_device,
            set_known,
            set_type,
            device_types,
            check_ports,
            get_setting,
            set_setting,
            app_version,
        ])
        .run(tauri::generate_context!())
        .expect("no se pudo iniciar WifiQuién");
}
