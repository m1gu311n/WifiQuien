//! Conexión: estado, latencia, cortes, test de velocidad, calidad de la línea, DNS, rendimiento y tráfico.

use std::time::Duration;

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, State};
use wifiquien_core::analytics::{self, Engine, SRC_LOCAL, SRC_ROUTER};
use wifiquien_core::db::{LatencySample, Outage, SpeedResult, Store};
use wifiquien_core::dns_bench::{self, DnsBench};
use wifiquien_core::dns_check;
use wifiquien_core::linequality::{self, BloatResult, LineQuality};
use wifiquien_core::monitor::{self, ConnState};
use wifiquien_core::performance::{self, PerfReport, ProbeResult};
use wifiquien_core::scanner::ping_ms;
use wifiquien_core::speedtest::{self, SpeedTest};
use wifiquien_core::traffic::{self, Delta, RouterCounters, Sample};

use crate::{AppState, CmdResult, err, gateway_ip, network};

/// Últimas lecturas de los contadores de tráfico, para calcular la velocidad entre dos.
#[derive(Default)]
pub struct TrafficState {
    pub local_prev: Option<Sample>,
    pub router: Option<RouterCounters>,
    pub router_prev: Option<Sample>,
}

#[derive(Clone, Serialize)]
pub struct StepProgress {
    pub done: u32,
    pub total: u32,
}

fn emitter(app: &AppHandle, event: &'static str) -> impl Fn(u32, u32) + Sync + use<> {
    let app = app.clone();
    move |done, total| {
        let _ = app.emit(event, StepProgress { done, total });
    }
}

/// Comprueba la conexión ahora, guarda la medida y apunta los cortes. Devuelve el aviso si cambia.
pub fn check_and_record(state: &AppState) -> Result<(ConnState, Option<String>), String> {
    let network = network(state)?;
    let gw = gateway_ip(state, &network);
    let s = monitor::check(gw.as_deref());
    let notice = {
        let store = state.store.lock().unwrap();
        store.record_latency(&network, s.router_ms, s.internet_ms, s.loss_pct, s.jitter_ms).map_err(err)?;
        Engine::new(&store, &network).record(&analytics::latency_measurements(&s)).map_err(err)?;
        store.record_connectivity(&network, s.status).map_err(err)?
    };
    *state.conn.lock().unwrap() = Some(s.clone());
    Ok((s, notice))
}

#[derive(Serialize)]
pub struct ConnView {
    #[serde(flatten)]
    state: ConnState,
    latency_words: &'static str,
    notice: Option<String>,
}

#[tauri::command]
pub async fn check_connection(app: AppHandle) -> CmdResult<ConnView> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let (s, notice) = check_and_record(&state)?;
        Ok(ConnView { latency_words: monitor::latency_words(s.internet_ms), state: s, notice })
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub fn last_connection(state: State<AppState>) -> Option<ConnView> {
    state.conn.lock().unwrap().clone().map(|s| ConnView { latency_words: monitor::latency_words(s.internet_ms), state: s, notice: None })
}

#[tauri::command]
pub fn latency_history(state: State<AppState>, hours: Option<f64>) -> CmdResult<Vec<LatencySample>> {
    let network = network(&state)?;
    state.store.lock().unwrap().latency(&network, hours.unwrap_or(24.0)).map_err(err)
}

#[derive(Serialize)]
pub struct OutageView {
    #[serde(flatten)]
    outage: Outage,
    label: &'static str,
    duration: String,
}

#[tauri::command]
pub fn outages(state: State<AppState>, limit: Option<i64>) -> CmdResult<Vec<OutageView>> {
    let network = network(&state)?;
    let list = state.store.lock().unwrap().outages(&network, limit.unwrap_or(50)).map_err(err)?;
    Ok(list
        .into_iter()
        .map(|o| {
            let end = o.ended_at.clone().unwrap_or_else(wifiquien_core::util::now_iso);
            OutageView {
                label: if o.scope == "internet" { "Se cortó Internet (operadora)" } else { "Se cortó la red (wifi/router)" },
                duration: wifiquien_core::db::minutes_between(&o.started_at, &end),
                outage: o,
            }
        })
        .collect())
}

#[tauri::command]
pub async fn speed_test(app: AppHandle) -> CmdResult<SpeedTest> {
    tauri::async_runtime::spawn_blocking(move || {
        let progress = emitter(&app, "speed-progress");
        let r = speedtest::run_test(&progress, 10.0)?;
        let state = app.state::<AppState>();
        let network = network(&state)?;
        state.store.lock().unwrap().record_speed(&network, r.down_mbps, r.up_mbps, r.ping_ms).map_err(err)?;
        Ok(r)
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub fn speeds(state: State<AppState>, limit: Option<i64>) -> CmdResult<Vec<SpeedResult>> {
    let network = network(&state)?;
    state.store.lock().unwrap().speeds(&network, limit.unwrap_or(30)).map_err(err)
}

#[derive(Serialize)]
pub struct LineView {
    #[serde(flatten)]
    q: LineQuality,
    level: &'static str,
    words: &'static str,
}

#[tauri::command]
pub async fn line_quality(count: Option<usize>) -> CmdResult<LineView> {
    tauri::async_runtime::spawn_blocking(move || {
        let q = linequality::measure(linequality::INTERNET_TARGET, count.unwrap_or(20), Duration::from_millis(200), &ping_ms);
        let (level, words) = linequality::quality_words(&q);
        Ok(LineView { q, level, words })
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub async fn bufferbloat_test(app: AppHandle) -> CmdResult<BloatResult> {
    tauri::async_runtime::spawn_blocking(move || {
        let progress = emitter(&app, "bloat-progress");
        Ok(linequality::bufferbloat_test(&progress, 10.0))
    })
    .await
    .map_err(err)?
}

#[derive(Serialize)]
pub struct DnsBenchView {
    results: Vec<DnsBench>,
    verdict: String,
}

#[tauri::command]
pub async fn dns_benchmark(app: AppHandle) -> CmdResult<DnsBenchView> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let network = network(&state)?;
        let gw = gateway_ip(&state, &network);
        let servers = dns_bench::servers_to_test(&dns_check::system_servers(), gw.as_deref());
        let progress = emitter(&app, "dns-progress");
        let p = |d: usize, t: usize| progress(d as u32, t as u32);
        let results = dns_bench::bench(&servers, 3, &p, &|s: &str, n: &str| dns_bench::query_ms(s, n, Duration::from_secs(2)));
        let verdict = dns_bench::verdict(&results);
        Ok(DnsBenchView { results, verdict })
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub fn performance_report(state: State<AppState>, hours: Option<f64>) -> CmdResult<PerfReport> {
    let network = network(&state)?;
    let hours = hours.unwrap_or(24.0);
    let store = state.store.lock().unwrap();
    let samples = store.latency(&network, hours).map_err(err)?;
    let dns = Engine::new(&store, &network).series("dns_ms", hours, None).map_err(err)?;
    Ok(performance::analyze(&samples, &dns))
}

#[tauri::command]
pub async fn performance_probe(app: AppHandle, targets: String) -> CmdResult<ProbeResult> {
    tauri::async_runtime::spawn_blocking(move || {
        let list = performance::parse_targets(&targets)?;
        let state = app.state::<AppState>();
        let network = network(&state)?;
        state.store.lock().unwrap().set_setting("perf_targets", &list.join(", ")).map_err(err)?;
        let gw = gateway_ip(&state, &network);
        let servers = dns_check::system_servers();
        let r = performance::probe(gw.as_deref(), &servers, &list, 5, &ping_ms, &|s: &str, n: &str| {
            dns_bench::query_ms(s, n, Duration::from_secs(2))
        });
        let store = state.store.lock().unwrap();
        Engine::new(&store, &network).record(&r.measurements).map_err(err)?;
        Ok(r)
    })
    .await
    .map_err(err)?
}

#[derive(Serialize)]
pub struct TrafficNow {
    internet: Option<Delta>,
    equipo: Option<Delta>,
    router_error: Option<String>,
}

/// Lee los contadores y guarda la velocidad desde la lectura anterior (lo llama la vigilancia).
pub fn sample_traffic(state: &AppState, store: &Store, network: &str, local_mac: Option<&str>) -> TrafficNow {
    let mut t = state.traffic.lock().unwrap();
    let local = traffic::read_local(local_mac);
    let equipo = traffic::delta(t.local_prev, local);
    if local.is_some() {
        t.local_prev = local;
    }
    if t.router.is_none() {
        let ip = state.local.lock().unwrap().as_ref().map(|l| l.ip.clone());
        t.router = Some(RouterCounters::new(ip));
    }
    let router_now = t.router.as_mut().unwrap().read();
    let internet = traffic::delta(t.router_prev, router_now);
    if router_now.is_some() {
        t.router_prev = router_now;
    }
    let engine = Engine::new(store, network);
    for (scope, d, src) in [(traffic::INTERNET, internet, SRC_ROUTER), (traffic::LOCAL, equipo, SRC_LOCAL)] {
        if let Some(d) = d {
            let _ = store.record_traffic(network, scope, d.rx, d.tx, d.seconds);
            let _ = engine.record(&analytics::traffic_measurements(scope, d.down_bps, d.up_bps, src));
        }
    }
    TrafficNow { internet, equipo, router_error: t.router.as_ref().and_then(|r| r.error.clone()) }
}

#[tauri::command]
pub async fn traffic_now(app: AppHandle) -> CmdResult<TrafficNow> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<AppState>();
        let network = network(&state)?;
        let mac = state.local.lock().unwrap().as_ref().and_then(|l| l.mac.clone());
        // la base se abre aparte para no bloquear la interfaz mientras responde el router
        let store = Store::open(None).map_err(err)?;
        Ok(sample_traffic(&state, &store, &network, mac.as_deref()))
    })
    .await
    .map_err(err)?
}

#[derive(Serialize)]
pub struct TrafficPoint {
    at: String,
    rx: i64,
    tx: i64,
}

#[derive(Serialize)]
pub struct TrafficHistory {
    series: Vec<TrafficPoint>,
    rx_total: i64,
    tx_total: i64,
    rx_human: String,
    tx_human: String,
    peaks: Vec<(String, f64)>,
}

#[tauri::command]
pub fn traffic_history(state: State<AppState>, scope: String, hours: Option<f64>) -> CmdResult<TrafficHistory> {
    let network = network(&state)?;
    let hours = hours.unwrap_or(24.0);
    let bucket = if hours <= 24.0 { "hour" } else { "day" };
    let store = state.store.lock().unwrap();
    let raw = store.traffic_series(&network, &scope, hours, bucket).map_err(err)?;
    let (rx_total, tx_total, _) = store.traffic_total(&network, &scope, hours).map_err(err)?;
    let sums: Vec<(String, f64)> = raw.iter().map(|(at, rx, tx)| (at.clone(), (rx + tx) as f64)).collect();
    Ok(TrafficHistory {
        peaks: traffic::peaks(&sums, 3),
        series: raw.into_iter().map(|(at, rx, tx)| TrafficPoint { at, rx, tx }).collect(),
        rx_human: traffic::human_bytes(Some(rx_total as f64)),
        tx_human: traffic::human_bytes(Some(tx_total as f64)),
        rx_total,
        tx_total,
    })
}
