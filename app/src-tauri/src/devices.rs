//! Dispositivos (fase 4): ficha completa, diagnóstico, identificación, personas, presencia,
//! IPv6 y el resumen del periodo.

use serde::Serialize;
use tauri::{AppHandle, Manager, State};
use wifiquien_core::db::Store;
use wifiquien_core::analytics::Engine;
use wifiquien_core::db::{Event, Person, ScanDiff, ScanInfo, StoredDevice};
use wifiquien_core::device_intel::{self, DeviceProfile, OsGuess};
use wifiquien_core::netdiag::{self, Availability, LookupResult, PingResult, TcpResult, TraceResult};
use wifiquien_core::{ipv6, performance, util};

use crate::{AppState, CmdResult, DeviceView, err, network};

async fn blocking<T: Send + 'static>(
    app: AppHandle,
    job: impl FnOnce(&AppState) -> CmdResult<T> + Send + 'static,
) -> CmdResult<T> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        job(&state)
    })
    .await
    .map_err(err)?
}

// ------------------------------------------------------------------------------------------------- IPv6
/// Vecinos IPv6 del último escaneo (MAC -> direcciones).
pub(crate) fn refresh_ipv6(state: &AppState) {
    let info = ipv6::gather(true);
    *state.ipv6.lock().unwrap() = Some(info);
}

pub(crate) fn ipv6_of(state: &AppState, mac: Option<&str>) -> Vec<String> {
    let cache = state.ipv6.lock().unwrap();
    let (Some(info), Some(mac)) = (cache.as_ref(), mac) else { return vec![] };
    info.neighbors.get(&mac.to_uppercase()).cloned().unwrap_or_default()
}

pub(crate) fn own_ipv6(state: &AppState) -> Vec<String> {
    state.ipv6.lock().unwrap().as_ref().map(|i| i.own.clone()).unwrap_or_default()
}

#[derive(Serialize)]
pub struct Ipv6Summary {
    has_global: bool,
    own: Vec<String>,
    devices_with_v6: usize,
}

#[tauri::command]
pub fn ipv6_summary(state: State<AppState>) -> Ipv6Summary {
    let cache = state.ipv6.lock().unwrap();
    match cache.as_ref() {
        Some(i) => Ipv6Summary { has_global: i.has_global, own: i.own.clone(), devices_with_v6: i.neighbors.len() },
        None => Ipv6Summary { has_global: false, own: vec![], devices_with_v6: 0 },
    }
}

// ------------------------------------------------------------------------------------------------- ficha
#[derive(Serialize)]
pub struct DeviceFull {
    device: DeviceView,
    ipv6: Vec<String>,
    events: Vec<Event>,
    seen: i64,
    total: i64,
    rooms: Vec<String>,
    owners: Vec<String>,
    os: OsGuess,
    router_serial: Option<String>,
}

#[tauri::command]
pub fn device_full(state: State<AppState>, key: String) -> CmdResult<DeviceFull> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    let mut d = store.device(&network, &key).map_err(err)?.ok_or("Ese aparato ya no está en la base de datos.")?;
    if let Some(last) = store.last_scan(&network).map_err(err)? {
        d.online = store.scan_keys(last.id).map_err(err)?.contains(&d.key);
    }
    let (seen, total) = store.scan_history(&network, &d.key, 30).map_err(err)?;
    let router_serial = if d.is_gateway {
        store.get_setting(&format!("router_serial:{network}")).ok().flatten().filter(|s| !s.is_empty())
    } else {
        None
    };
    let out = DeviceFull {
        events: store.device_events(&network, &d.key, 200).map_err(err)?,
        rooms: store.rooms(&network).map_err(err)?,
        owners: store.owners(&network).map_err(err)?,
        os: device_intel::estimate_os(&d),
        seen,
        total,
        router_serial,
        ipv6: vec![],
        device: DeviceView::from(d),
    };
    drop(store);
    let ipv6 = if out.device.device.is_self { own_ipv6(&state) } else { ipv6_of(&state, out.device.device.mac.as_deref()) };
    Ok(DeviceFull { ipv6, ..out })
}

/// Un cambio de la ficha. `field` dice qué se cambia.
#[tauri::command]
pub fn device_update(state: State<AppState>, key: String, field: String, value: serde_json::Value) -> CmdResult<bool> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    let text = value.as_str().unwrap_or("").to_string();
    let flag = value.as_bool().unwrap_or(false);
    let r = match field.as_str() {
        "room" => store.set_room(&network, &key, &text),
        "notes" => store.set_notes(&network, &key, &text),
        "watch" => store.set_watch(&network, &key, flag),
        "critical" => store.set_critical(&network, &key, flag),
        "trust" => store.set_trust(&network, &key, value.as_str().filter(|s| !s.is_empty())),
        "tags" => {
            let tags: Vec<String> = text.split(',').filter(|x| !x.trim().is_empty()).map(String::from).collect();
            store.set_tags(&network, &key, &tags)
        }
        "owner" => {
            let ok = store.set_owner(&network, &key, Some(&text)).map_err(err)?;
            if let Some(d) = store.device(&network, &key).map_err(err)? {
                let who = d.owner.clone().unwrap_or_else(|| "ninguna".into());
                store
                    .add_event(&network, "config", &format!("Persona de {}: {who}", d.display_name()), &d.key)
                    .map_err(err)?;
            }
            Ok(ok)
        }
        "router_serial" => {
            store.set_setting(&format!("router_serial:{network}"), text.trim()).map_err(err)?;
            Ok(true)
        }
        other => return Err(format!("Campo desconocido: {other}")),
    };
    r.map_err(err)
}

#[tauri::command]
pub fn wake_device(state: State<AppState>, key: String) -> CmdResult<()> {
    if *state.lab.lock().unwrap() {
        return Err("En el modo laboratorio no se envía nada a la red.".into());
    }
    let network = network(&state)?;
    let d = state.store.lock().unwrap().device(&network, &key).map_err(err)?.ok_or("Aparato desconocido")?;
    let mac = d.mac.ok_or("Este aparato no tiene MAC conocida.")?;
    netdiag::wake(&mac).map_err(|e| format!("No se pudo enviar: {e}"))
}

// ------------------------------------------------------------------------------------------ diagnóstico
fn real_only(state: &AppState) -> CmdResult<()> {
    if *state.lab.lock().unwrap() {
        return Err("En el modo laboratorio la red es inventada: estas pruebas solo funcionan en tu red real.".into());
    }
    Ok(())
}

#[tauri::command]
pub async fn diag_ping(app: AppHandle, target: String) -> CmdResult<PingResult> {
    blocking(app, move |s| {
        real_only(s)?;
        netdiag::ping_once(&target, 1000)
    })
    .await
}

#[tauri::command]
pub fn diag_stats(results: Vec<PingResult>) -> netdiag::PingStats {
    netdiag::stats(&results)
}

#[tauri::command]
pub async fn diag_trace(app: AppHandle, target: String, hops: u32) -> CmdResult<TraceResult> {
    blocking(app, move |s| {
        real_only(s)?;
        netdiag::traceroute(&target, hops, 1000)
    })
    .await
}

#[tauri::command]
pub async fn diag_resolve(app: AppHandle, target: String) -> CmdResult<LookupResult> {
    blocking(app, move |_| netdiag::resolve(&target)).await
}

#[tauri::command]
pub async fn diag_reverse(app: AppHandle, ip: String) -> CmdResult<LookupResult> {
    blocking(app, move |_| netdiag::reverse(&ip)).await
}

#[tauri::command]
pub async fn diag_tcp(app: AppHandle, target: String, port: u16) -> CmdResult<TcpResult> {
    blocking(app, move |s| {
        real_only(s)?;
        let net = network(s)?;
        netdiag::tcp_check(&target, port, Some(&net), 2.0)
    })
    .await
}

#[tauri::command]
pub async fn diag_availability(app: AppHandle, ip: String) -> CmdResult<Availability> {
    blocking(app, move |s| {
        real_only(s)?;
        let net = network(s)?;
        let in_arp = {
            let store = s.store.lock().unwrap();
            store.devices_with_status(&net).map_err(err)?.iter().any(|d| d.online && d.ip.as_deref() == Some(&ip))
        };
        netdiag::availability(&ip, Some(&net), Some(in_arp))
    })
    .await
}

// ----------------------------------------------------------------------------------------- identificación
#[derive(Serialize)]
pub struct IntelRow {
    device: DeviceView,
    profile: DeviceProfile,
    connected: String,
}

#[tauri::command]
pub fn device_intel(state: State<AppState>, days: f64) -> CmdResult<Vec<IntelRow>> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    let timeline = store.scan_timeline(&network, days).map_err(err)?;
    let mut rows: Vec<IntelRow> = store
        .devices(&network)
        .map_err(err)?
        .into_iter()
        .filter_map(|d| {
            let p = device_intel::profile(&d.key, &timeline, Some(&d));
            (p.scans_seen > 0).then(|| IntelRow { connected: device_intel::connected_text(p.connected_minutes), profile: p, device: DeviceView::from(d) })
        })
        .collect();
    rows.sort_by(|a, b| b.profile.connected_minutes.total_cmp(&a.profile.connected_minutes));
    Ok(rows)
}

// ------------------------------------------------------------------------------------------ personas
#[derive(Serialize)]
pub struct PresenceRow {
    device: DeviceView,
    at_home: bool,
    since: String,
    since_ago: String,
}

#[tauri::command]
pub fn presence(state: State<AppState>) -> CmdResult<Vec<PresenceRow>> {
    let network = network(&state)?;
    let list = state.store.lock().unwrap().presence(&network).map_err(err)?;
    Ok(list
        .into_iter()
        .map(|p| PresenceRow { since_ago: util::ago(&p.since, None), since: p.since, at_home: p.at_home, device: DeviceView::from(p.device) })
        .collect())
}

/// Quién ha llegado o se ha ido desde el escaneo anterior (solo si se pidió el aviso).
pub(crate) fn presence_changes(store: &Store, network: &str, before: &std::collections::HashMap<String, bool>) -> Vec<String> {
    if before.is_empty() || store.get_setting("presence_alerts").ok().flatten().as_deref() != Some("1") {
        return vec![];
    }
    store
        .presence(network)
        .unwrap_or_default()
        .into_iter()
        .filter(|p| before.get(&p.device.key).is_some_and(|was| *was != p.at_home))
        .map(|p| format!("{} {}.", p.device.display_name(), if p.at_home { "ha llegado a casa" } else { "se ha ido" }))
        .collect()
}

pub(crate) fn notify_presence(app: &AppHandle, lines: &[String]) {
    use tauri_plugin_notification::NotificationExt;
    for line in lines {
        let _ = app.notification().builder().title("WifiQuién").body(line).show();
    }
}

#[derive(Serialize)]
pub struct PersonRow {
    name: String,
    at_home: bool,
    devices: Vec<DeviceView>,
    last_seen: String,
}

#[tauri::command]
pub fn people(state: State<AppState>) -> CmdResult<Vec<PersonRow>> {
    let network = network(&state)?;
    let list: Vec<Person> = state.store.lock().unwrap().people(&network).map_err(err)?;
    Ok(list
        .into_iter()
        .map(|p| PersonRow {
            last_seen: p.devices.iter().map(|d| d.last_seen.clone()).max().unwrap_or_default(),
            name: p.name,
            at_home: p.at_home,
            devices: p.devices.into_iter().map(DeviceView::from).collect(),
        })
        .collect())
}

/// Todos los aparatos guardados (también los desconectados), para el mapa y los selectores.
#[tauri::command]
pub fn all_devices(state: State<AppState>) -> CmdResult<Vec<DeviceView>> {
    let network = network(&state)?;
    let list: Vec<StoredDevice> = state.store.lock().unwrap().devices_with_status(&network).map_err(err)?;
    Ok(list.into_iter().map(DeviceView::from).collect())
}

// ------------------------------------------------------------------------------------- comparar escaneos
#[tauri::command]
pub fn scan_list(state: State<AppState>) -> CmdResult<Vec<ScanInfo>> {
    let network = network(&state)?;
    state.store.lock().unwrap().scans(&network, 100).map_err(err)
}

#[derive(Serialize)]
pub struct DiffView {
    from: Option<ScanInfo>,
    to: Option<ScanInfo>,
    added: Vec<DeviceView>,
    removed: Vec<DeviceView>,
    stayed: usize,
}

/// Qué ha cambiado: entre dos escaneos o, sin ellos, desde hace `hours` horas hasta el último.
#[tauri::command]
pub fn scan_diff(state: State<AppState>, old: Option<i64>, new: Option<i64>, hours: Option<f64>) -> CmdResult<DiffView> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    let scans = store.scans(&network, 1000).map_err(err)?;
    let find = |id: i64| scans.iter().find(|s| s.id == id).cloned();
    let to = match new {
        Some(id) => find(id),
        None => scans.first().cloned(),
    };
    let from = match (old, hours) {
        (Some(id), _) => find(id),
        (None, h) => store.scan_near(&network, h.unwrap_or(24.0)).map_err(err)?,
    };
    let (Some(a), Some(b)) = (&from, &to) else {
        return Ok(DiffView { from, to, added: vec![], removed: vec![], stayed: 0 });
    };
    let d: ScanDiff = store.diff(&network, a.id, b.id).map_err(err)?;
    Ok(DiffView {
        added: d.added.into_iter().map(DeviceView::from).collect(),
        removed: d.removed.into_iter().map(DeviceView::from).collect(),
        stayed: d.stayed,
        from,
        to,
    })
}

// ---------------------------------------------------------------------------------- resumen del periodo
pub const WIDGETS: [(&str, &str); 7] = [
    ("aparatos", "Aparatos"),
    ("disponibilidad", "Disponibilidad"),
    ("latencia", "Latencia"),
    ("anomalias", "Anomalías abiertas"),
    ("bloqueos", "Bloqueos activos"),
    ("grafica_latencia", "Gráfica de latencia"),
    ("grafica_aparatos", "Gráfica de aparatos conectados"),
];

#[derive(Serialize)]
pub struct Overview {
    widgets: Vec<String>,
    online: usize,
    unknown: usize,
    availability: Option<f64>,
    checks: usize,
    latency_avg: Option<f64>,
    latency_p95: Option<f64>,
    open_anomalies: usize,
    blocks: usize,
    blocks_verified: usize,
    latency_series: Vec<(String, f64)>,
    device_series: Vec<(String, usize)>,
}

#[tauri::command]
pub fn overview(state: State<AppState>, hours: f64) -> CmdResult<Overview> {
    let network = network(&state)?;
    let store = state.store.lock().unwrap();
    let raw = store.get_setting("dashboard_widgets").map_err(err)?.unwrap_or_default();
    let widgets: Vec<String> = if raw.is_empty() {
        WIDGETS.iter().map(|(k, _)| k.to_string()).collect()
    } else {
        raw.split(',').map(String::from).collect()
    };
    let devs = store.devices_with_status(&network).map_err(err)?;
    let online: Vec<&StoredDevice> = devs.iter().filter(|d| d.online).collect();
    let unknown = online.iter().filter(|d| !d.known && !d.trusted()).count();
    let samples = store.latency(&network, hours).map_err(err)?;
    let perf = performance::analyze(&samples, &[]);
    let open_anomalies = store.anomalies(&network, hours / 24.0, true).map_err(err)?.len();
    let statuses: Vec<String> = {
        let mut st = store.conn.prepare("SELECT status FROM access_rules WHERE network=?").map_err(err)?;
        st.query_map([&network], |r| r.get(0)).map_err(err)?.collect::<Result<_, _>>().map_err(err)?
    };
    let mut latency_series = Engine::new(&store, &network).bucketed("latencia_internet", hours, 60, "avg").map_err(err)?;
    if latency_series.is_empty() {
        // aún sin métricas nuevas: usa las comprobaciones guardadas
        latency_series = samples.iter().filter_map(|s| s.internet_ms.map(|v| (s.at.clone(), v))).collect();
    }
    let device_series = store
        .scan_timeline(&network, hours / 24.0)
        .map_err(err)?
        .into_iter()
        .map(|(at, keys)| (at, keys.len()))
        .collect();
    Ok(Overview {
        widgets,
        online: online.len(),
        unknown,
        availability: perf.availability_internet,
        checks: perf.samples,
        latency_avg: perf.latency_avg,
        latency_p95: perf.latency_p95,
        open_anomalies,
        blocks_verified: statuses.iter().filter(|s| *s == "verificado").count(),
        blocks: statuses.len(),
        latency_series,
        device_series,
    })
}

/// Explicación de unos puertos ya guardados (sin volver a revisarlos).
#[tauri::command]
pub fn explain_ports(ports: Vec<u16>) -> Vec<wifiquien_core::ports::PortInfo> {
    ports.into_iter().map(wifiquien_core::ports::explain).collect()
}

// ------------------------------------------------------------------------------------------ historial
#[tauri::command]
pub fn history_events(
    state: State<AppState>,
    since: Option<String>,
    until: Option<String>,
    kind: Option<String>,
    text: String,
) -> CmdResult<Vec<Event>> {
    let network = network(&state)?;
    let kinds: Vec<&str> = kind.as_deref().into_iter().collect();
    state
        .store
        .lock()
        .unwrap()
        .events_between(&network, since.as_deref(), until.as_deref(), &kinds, &text, 2000)
        .map_err(err)
}

/// Igual que la 0.9.1: «;» como separador y marca BOM para que Excel lo abra bien.
#[tauri::command]
pub fn export_events_csv(events: Vec<Event>, path: String) -> CmdResult<usize> {
    let mut out = String::from("\u{feff}");
    let mut w = csv::WriterBuilder::new().delimiter(b';').from_writer(vec![]);
    w.write_record(["Fecha", "Hora", "Tipo", "Aparato", "IP", "MAC/clave", "Detalle"]).map_err(err)?;
    for e in &events {
        let name = if e.key.is_empty() { "" } else { e.name.as_str() };
        w.write_record([
            e.at.get(..10).unwrap_or(""),
            e.at.get(11..19).unwrap_or(""),
            &e.kind,
            name,
            e.ip.as_deref().unwrap_or(""),
            &e.key,
            e.detail.as_deref().unwrap_or(""),
        ])
        .map_err(err)?;
    }
    out.push_str(&String::from_utf8(w.into_inner().map_err(err)?).map_err(err)?);
    std::fs::write(&path, out).map_err(err)?;
    Ok(events.len())
}

// --------------------------------------------------------------------------------------- lista: extras
/// Lista de aparatos en CSV (como la 0.9.1: «;» y BOM para Excel).
#[tauri::command]
pub fn export_devices_csv(state: State<AppState>, path: String) -> CmdResult<usize> {
    let network = network(&state)?;
    let devs = state.store.lock().unwrap().devices(&network).map_err(err)?;
    write_devices_csv(&devs, std::path::Path::new(&path))
}

/// También la usa la línea de comandos (`wifiquien export`).
pub fn write_devices_csv(devs: &[wifiquien_core::db::StoredDevice], path: &std::path::Path) -> CmdResult<usize> {
    let mut w = csv::WriterBuilder::new().delimiter(b';').from_writer(vec![]);
    w.write_record([
        "Nombre", "Tipo", "Habitación", "IP", "MAC", "Fabricante", "Conocido", "Confianza", "Etiquetas", "Persona",
        "Imprescindible", "Puertos abiertos", "Notas", "Visto por primera vez", "Visto por última vez",
    ])
    .map_err(err)?;
    let yes = |b: bool| if b { "Sí" } else { "No" };
    for d in devs {
        let ports = d.open_ports.as_ref().map(|p| p.iter().map(u16::to_string).collect::<Vec<_>>().join(", ")).unwrap_or_default();
        w.write_record([
            d.display_name().as_str(),
            wifiquien_core::classify::label(Some(&d.device_type())),
            d.room.as_deref().unwrap_or(""),
            d.ip.as_deref().unwrap_or(""),
            d.mac.as_deref().unwrap_or(""),
            d.vendor.as_deref().unwrap_or(""),
            yes(d.known),
            d.trust.as_deref().unwrap_or(""),
            &d.tags.join(", "),
            d.owner.as_deref().unwrap_or(""),
            yes(d.critical),
            &ports,
            d.notes.as_deref().unwrap_or(""),
            &d.first_seen,
            &d.last_seen,
        ])
        .map_err(err)?;
    }
    let body = String::from_utf8(w.into_inner().map_err(err)?).map_err(err)?;
    std::fs::write(path, format!("\u{feff}{body}")).map_err(err)?;
    Ok(devs.len())
}

#[derive(Serialize)]
pub struct ReservationsView {
    items: Vec<wifiquien_core::reservations::Reservation>,
    steps: Vec<String>,
    text: String,
    panel_url: Option<String>,
}

#[tauri::command]
pub fn reservations(state: State<AppState>) -> CmdResult<ReservationsView> {
    use wifiquien_core::reservations as R;
    let network = network(&state)?;
    let devs = state.store.lock().unwrap().devices_with_status(&network).map_err(err)?;
    let online: Vec<StoredDevice> = devs.iter().filter(|d| d.online).cloned().collect();
    let gw = devs.iter().find(|d| d.is_gateway);
    let panel_url = gw.and_then(|g| g.ip.clone()).map(|ip| format!("http://{ip}"));
    let vendor = gw.and_then(|g| g.vendor.clone()).unwrap_or_default().to_lowercase();
    let brand = [("zte", "ZTE"), ("tp-link", "TP-Link"), ("asus", "ASUS"), ("huawei", "Huawei")]
        .iter()
        .find(|(k, _)| vendor.contains(k))
        .map(|(_, b)| *b)
        .unwrap_or("");
    let items = R::suggest(&online);
    Ok(ReservationsView { text: R::as_text(&items), steps: R::steps(panel_url.as_deref(), brand), items, panel_url })
}

/// Abre con su programa un archivo que la app acaba de guardar (solo documentos, nunca ejecutables).
#[tauri::command]
pub fn open_saved(app: AppHandle, path: String) -> CmdResult<()> {
    use tauri_plugin_opener::OpenerExt;
    let file = std::path::Path::new(&path);
    let ext = file.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase();
    if !matches!(ext.as_str(), "html" | "pdf" | "csv" | "json" | "txt") || !file.is_file() {
        return Err("Ese archivo no se puede abrir desde aquí.".into());
    }
    app.opener().open_path(path, None::<&str>).map_err(err)
}
