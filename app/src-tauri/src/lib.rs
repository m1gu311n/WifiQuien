//! App de escritorio de WifiQuién: une el núcleo en Rust con la interfaz en Svelte.
//!
//! Cada función marcada con `#[tauri::command]` es algo que la interfaz puede pedir.
//! Las que tardan (escanear, revisar puertos) se ejecutan fuera del hilo de la ventana.

mod background;
pub mod cli;
mod conn;
mod control;
mod devices;
mod guard;
mod i18n;
mod learn;
mod messages;
mod pdf;
mod reports;
mod settings;
mod tray;
mod wifi;

use std::sync::Mutex;
use std::time::Duration;

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, State};
use wifiquien_core::alerts::Alert;
use wifiquien_core::classify;
use wifiquien_core::db::{Event, StoredDevice, Store};
use wifiquien_core::monitor::ConnState;
use wifiquien_core::net::{self, LocalNetwork};
use wifiquien_core::ports::{self, PortInfo};
use wifiquien_core::{oui, scanner};

/// Estado compartido: la base de datos, la última red detectada y los últimos resultados.
pub(crate) struct AppState {
    store: Mutex<Store>,
    local: Mutex<Option<LocalNetwork>>,
    conn: Mutex<Option<ConnState>>,
    traffic: Mutex<conn::TrafficState>,
    audit: Mutex<Option<guard::AuditBundle>>,
    /// Modo laboratorio: red simulada en una base de datos aparte.
    lab: Mutex<bool>,
    /// Vecinos IPv6 del último escaneo real.
    ipv6: Mutex<Option<wifiquien_core::ipv6::Ipv6Info>>,
    /// Desbloqueo temporal con el PIN de administración.
    admin: Mutex<wifiquien_core::adminauth::AdminSession>,
    /// Último estado y consumo leídos de WifiQuién Gateway.
    gateway: Mutex<control::GatewayState>,
    /// Agente que recibe avisos, si está encendido.
    agent: Mutex<Option<wifiquien_core::messenger::Agent>>,
}

pub(crate) type CmdResult<T> = Result<T, String>;

pub(crate) fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// La red con la que trabajar: la última detectada o, si no hay, la que se detecte ahora.
pub(crate) fn network(state: &AppState) -> CmdResult<String> {
    let mut local = state.local.lock().unwrap();
    if local.is_none() {
        *local = Some(if *state.lab.lock().unwrap() { learn_lab_network() } else { net::detect()? });
    }
    Ok(local.as_ref().unwrap().network.to_string())
}

fn learn_lab_network() -> LocalNetwork {
    wifiquien_core::learn::lab::local_network()
}

/// IP del router: la del último escaneo o, si aún no hay, la puerta de enlace del sistema.
pub(crate) fn gateway_ip(state: &AppState, network: &str) -> Option<String> {
    let known = state.store.lock().unwrap().devices(network).ok()?.into_iter().find(|d| d.is_gateway).and_then(|d| d.ip);
    known.or_else(scanner::default_gateway)
}

#[derive(Serialize)]
struct NetworkInfo {
    ip: String,
    network: String,
    interface: Option<String>,
}

#[derive(Serialize)]
pub(crate) struct DeviceView {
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
pub(crate) struct ScanSummary {
    network: String,
    devices: Vec<DeviceView>,
    new_count: usize,
    alerts: Vec<Alert>,
}

#[derive(Clone, Serialize)]
struct Progress {
    done: usize,
    total: usize,
}

#[tauri::command]
fn network_info(state: State<AppState>) -> CmdResult<NetworkInfo> {
    let local = if *state.lab.lock().unwrap() { learn_lab_network() } else { net::detect()? };
    let info = NetworkInfo { ip: local.ip.clone(), network: local.network.to_string(), interface: local.interface.clone() };
    *state.local.lock().unwrap() = Some(local);
    Ok(info)
}

/// Escanea, guarda y genera las alertas. Lo usan el botón y la vigilancia automática.
pub(crate) fn do_scan(app: &AppHandle, show_progress: bool) -> CmdResult<ScanSummary> {
    let state = app.state::<AppState>();
    let (local, found) = if *state.lab.lock().unwrap() {
        learn::lab_scan(&state)?
    } else {
        let local = net::detect()?;
        let emitter = app.clone();
        let progress = move |done: usize, total: usize| {
            let _ = emitter.emit("scan-progress", Progress { done, total });
        };
        let found = scanner::scan(&local, if show_progress { Some(&progress) } else { None });
        devices::refresh_ipv6(&state);
        (local, found)
    };
    let network = local.network.to_string();
    *state.local.lock().unwrap() = Some(local);
    let started = wifiquien_core::util::now_iso();
    let mut store = state.store.lock().unwrap();
    let before: std::collections::HashMap<String, bool> = store
        .presence(&network)
        .unwrap_or_default()
        .into_iter()
        .map(|p| (p.device.key.clone(), p.at_home))
        .collect();
    let stored = store.record_scan(&network, &found).map_err(err)?;
    let mut alerts = guard::after_scan(&store, &network, &stored, &started);
    let arrivals = devices::presence_changes(&store, &network, &before);
    drop(store);
    alerts.extend(control::after_scan(&state));
    devices::notify_presence(app, &arrivals);
    if !alerts.is_empty() {
        let _ = app.emit("alerts-new", &alerts);
        notify_alerts(app, &alerts);
    }
    settings::publish_mqtt(app, &stored);
    tray::refresh(app);
    let new_count = stored.iter().filter(|d| d.is_new).count();
    Ok(ScanSummary { network, devices: stored.into_iter().map(DeviceView::from).collect(), new_count, alerts })
}

pub(crate) fn notify(app: &AppHandle, title: &str, body: &str) {
    use tauri_plugin_notification::NotificationExt;
    let _ = app.notification().builder().title(i18n::t(title)).body(i18n::t(body)).show();
}

/// Notificación de Windows para las alertas cuya categoría lo tiene activado (Alertas → Qué avisar).
pub(crate) fn notify_alerts(app: &AppHandle, alerts: &[Alert]) {
    let state = app.state::<AppState>();
    let store = state.store.lock().unwrap();
    let center = wifiquien_core::alerts::AlertCenter::new(&store);
    let wanted: Vec<&Alert> = alerts.iter().filter(|a| center.notifies(&a.category)).collect();
    drop(store);
    // varias a la vez se agrupan en una sola notificación
    let (title, body) = match wanted.as_slice() {
        [] => return,
        [a] => (a.title.clone(), a.detail.clone().unwrap_or_default()),
        many => (format!("{} alertas nuevas", many.len()), many.iter().map(|a| a.title.as_str()).collect::<Vec<_>>().join("\n")),
    };
    notify(app, &title, &body);
}

#[tauri::command]
async fn scan(app: AppHandle) -> CmdResult<ScanSummary> {
    tauri::async_runtime::spawn_blocking(move || do_scan(&app, true)).await.map_err(err)?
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
    if wifiquien_core::db::is_secret_key(&key) {
        return Err("Ese ajuste no se puede leer desde aquí.".into());
    }
    state.store.lock().unwrap().get_setting(&key).map_err(err)
}

#[tauri::command]
fn set_setting(app: AppHandle, state: State<AppState>, key: String, value: String) -> CmdResult<()> {
    if wifiquien_core::db::is_secret_key(&key) {
        return Err("Ese ajuste no se puede cambiar desde aquí.".into());
    }
    state.store.lock().unwrap().set_setting(&key, &value).map_err(err)?;
    if key == "language" {
        i18n::set(&value);
        tray::refresh(&app);
    }
    Ok(())
}

#[tauri::command]
fn app_version() -> &'static str {
    wifiquien_core::VERSION
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // abrirla otra vez enseña la que ya está en marcha (puede estar junto al reloj)
        .plugin(tauri_plugin_single_instance::init(|app, _, _| tray::show(app)))
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            if let Ok(dir) = app.path().resource_dir() {
                oui::set_bundled_file(dir.join("data").join("oui.csv"));
            }
            let store = Store::open(None).map_err(|e| format!("No puedo abrir la base de datos: {e}"))?;
            i18n::set(&store.get_setting("language").ok().flatten().unwrap_or_default());
            app.manage(AppState {
                store: Mutex::new(store),
                local: Mutex::new(None),
                conn: Mutex::new(None),
                traffic: Mutex::new(conn::TrafficState::default()),
                audit: Mutex::new(None),
                lab: Mutex::new(false),
                ipv6: Mutex::new(None),
                admin: Mutex::default(),
                gateway: Mutex::default(),
                agent: Mutex::default(),
            });
            app.manage(settings::Pending::default());
            let handle = app.handle();
            if let Err(e) = tray::build(handle) {
                eprintln!("Sin icono junto al reloj: {e}");
            }
            if !std::env::args().any(|a| a == "--minimized") || handle.tray_by_id("wifiquien").is_none() {
                tray::show(handle);
            }
            let agent_on = app.state::<AppState>().store.lock().unwrap().get_setting("agent_enabled").ok().flatten();
            if agent_on.as_deref() == Some("1")
                && let Err(e) = messages::start(handle)
            {
                notify(handle, "WifiQuién", &e);
            }
            background::start(app.handle().clone());
            Ok(())
        })
        .on_window_event(tray::on_window_event)
        .invoke_handler(tauri::generate_handler![
            control::control_view,
            control::control_precheck,
            control::control_block,
            control::control_unblock,
            control::control_applied,
            control::control_removed,
            control::control_guide,
            control::control_lists,
            control::control_verify,
            control::control_limit,
            control::device_control,
            control::device_disconnect,
            control::router_clients,
            control::schedule_add,
            control::schedule_enable,
            control::schedule_delete,
            control::device_usage,
            control::gateway_view,
            control::control_set_backend,
            control::gateway_save,
            control::router_api_save,
            control::gateway_dns,
            control::router_view,
            control::router_review,
            control::router_set_serial,
            control::admin_unlock,
            reports::reports_view,
            reports::report_save,
            reports::reports_auto,
            reports::open_reports_folder,
            reports::network_report_save,
            reports::isp_summary,
            reports::isp_save,
            reports::diagnosis,
            reports::public_ip_view,
            reports::public_ip_check,
            settings::settings_view,
            settings::startup_set,
            settings::open_data_dir,
            settings::vendors_update,
            settings::pin_change,
            settings::mqtt_save,
            settings::networks,
            settings::network_rename,
            settings::network_delete,
            settings::table_counts,
            settings::retention_apply,
            settings::data_export,
            settings::install_diag,
            settings::update_check,
            settings::update_download,
            settings::update_install,
            settings::assistant_key,
            settings::assistant_prepare,
            settings::assistant_send,
            messages::agent_view,
            messages::agent_set,
            messages::agent_name,
            messages::agent_mute,
            messages::agent_code,
            messages::agent_revoke,
            messages::agent_answer,
            messages::messages_view,
            messages::message_hello,
            messages::message_pair,
            messages::message_send,
            messages::message_reply,
            devices::device_full,
            devices::device_update,
            devices::wake_device,
            devices::diag_ping,
            devices::diag_stats,
            devices::diag_trace,
            devices::diag_resolve,
            devices::diag_reverse,
            devices::diag_tcp,
            devices::diag_availability,
            devices::device_intel,
            devices::presence,
            devices::people,
            devices::all_devices,
            devices::scan_list,
            devices::scan_diff,
            devices::overview,
            devices::ipv6_summary,
            devices::explain_ports,
            devices::history_events,
            devices::export_events_csv,
            devices::export_devices_csv,
            devices::reservations,
            devices::open_saved,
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
            conn::check_connection,
            conn::last_connection,
            conn::latency_history,
            conn::outages,
            conn::speed_test,
            conn::speeds,
            conn::line_quality,
            conn::bufferbloat_test,
            conn::dns_benchmark,
            conn::performance_report,
            conn::performance_probe,
            conn::traffic_now,
            conn::traffic_history,
            wifi::wifi_overview,
            wifi::trust_bssid,
            wifi::wifi_snapshot,
            wifi::wifi_comparison,
            wifi::survey,
            wifi::survey_measure,
            wifi::survey_clear,
            wifi::check_password,
            wifi::wifi_qr,
            guard::alerts,
            guard::alert_count,
            guard::review_alert,
            guard::review_all_alerts,
            guard::alert_categories,
            guard::set_alert_category,
            guard::audit_run,
            guard::last_audit,
            guard::audit_history,
            guard::set_risk_status,
            guard::trust_gateway,
            guard::anomalies,
            guard::review_anomaly,
            guard::guard_settings,
            guard::set_guard_settings,
            learn::learn_overview,
            learn::learn_cards,
            learn::learn_lessons,
            learn::learn_progress,
            learn::learn_topic_quiz,
            learn::learn_topic_result,
            learn::learn_reset_progress,
            learn::learn_cert_name,
            learn::learn_save_certificate,
            learn::learn_quiz,
            learn::learn_cases,
            learn::learn_glossary,
            learn::learn_commands,
            learn::learn_exam,
            learn::learn_grade_exam,
            learn::practice_steps,
            learn::practice_grade,
            learn::save_worksheet,
            learn::export_for_teacher,
            learn::teacher_import,
            learn::teacher_export_csv,
            learn::calc_ipv4,
            learn::calc_split,
            learn::calc_vlsm,
            learn::calc_ipv6,
            learn::my_network_facts,
            learn::pcap_open,
            learn::lab_state,
            learn::lab_enter,
            learn::lab_exit,
            learn::lab_reset,
        ])
        .run(context())
        .expect("no se pudo iniciar WifiQuién");
}

/// Una sola copia de la interfaz dentro del ejecutable, aunque se use en dos sitios.
fn context() -> tauri::Context<tauri::Wry> {
    tauri::generate_context!()
}

/// Para `wifiquien informe x.pdf`: arranca el motor de la ventana sin abrir ninguna, imprime y sale.
pub(crate) fn pdf_without_window(html: String, path: std::path::PathBuf) -> Result<(), String> {
    use std::sync::{Arc, Mutex};
    let result: Arc<Mutex<Option<Result<(), String>>>> = Arc::new(Mutex::new(None));
    let slot = result.clone();
    let mut ctx = context();
    ctx.config_mut().app.windows.clear();
    let app = tauri::Builder::default()
        .setup(move |app| {
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                let r = pdf::save(&handle, &html, &path);
                *slot.lock().unwrap() = Some(r);
                handle.exit(0);
            });
            Ok(())
        })
        .build(ctx)
        .map_err(|e| format!("No se pudo preparar el PDF: {e}"))?;
    let done = result.clone();
    app.run_return(move |_, event| {
        // Cerrar la ventana oculta de impresión no debe terminar antes de tiempo.
        if let tauri::RunEvent::ExitRequested { code: None, api, .. } = event
            && done.lock().unwrap().is_none()
        {
            api.prevent_exit();
        }
    });
    result.lock().unwrap().take().unwrap_or_else(|| Err("No se pudo crear el PDF.".into()))
}
