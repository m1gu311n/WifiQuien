//! Vigilancia en segundo plano, en un hilo aparte:
//! - cada minuto: aplica los horarios y retira los bloqueos temporales vencidos;
//! - cada minuto, si está activada: comprueba la conexión, apunta los cortes y lee el tráfico;
//! - cada N minutos, si está activada: escanea la red y genera las alertas;
//! - una vez al día: borra las medidas antiguas según la retención configurada.

use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};
use wifiquien_core::db::Store;

use crate::{AppState, conn, do_scan};

#[derive(Clone, Serialize)]
struct Notice {
    text: String,
}

fn setting(state: &AppState, key: &str, default: &str) -> String {
    state.store.lock().unwrap().get_setting(key).ok().flatten().unwrap_or_else(|| default.to_string())
}

/// Los cortes también son una categoría de alerta («Cortes de conexión»): se notifican si está activada.
fn notify_connection(app: &AppHandle, state: &AppState, text: &str) {
    use tauri_plugin_notification::NotificationExt;
    let wanted = {
        let store = state.store.lock().unwrap();
        let c = wifiquien_core::alerts::AlertCenter::new(&store);
        c.enabled(wifiquien_core::alerts::CAT_CONNECTION) && c.notifies(wifiquien_core::alerts::CAT_CONNECTION)
    };
    if wanted {
        let _ = app.notification().builder().title("Conexión").body(text).show();
    }
}

/// Tareas opcionales: IP pública, aviso de versiones e informes programados (cada hora).
fn chores(app: &AppHandle, last_reports: &mut Option<Instant>) {
    let state = app.state::<AppState>();
    let Ok(c) = crate::control::Ctx::new(&state) else { return };
    let last = Some(c.setting("public_ip_checked")).filter(|s| !s.is_empty());
    if c.setting("public_ip_check") == "1" && wifiquien_core::public_ip::due(last.as_deref()) {
        let _ = crate::reports::check_public_ip(app, &c);
    }
    crate::settings::daily_update_check(app, &c);
    if last_reports.is_none_or(|t| t.elapsed() >= Duration::from_secs(3600)) {
        *last_reports = Some(Instant::now());
        crate::reports::scheduled(app, &c);
    }
}

pub fn start(app: AppHandle) {
    std::thread::spawn(move || {
        let mut last_scan = Instant::now();
        let mut last_cleanup: Option<Instant> = None;
        // al abrir la aplicación se recupera enseguida el estado de los horarios
        std::thread::sleep(Duration::from_secs(8));
        let mut last_reports: Option<Instant> = None;
        if !*app.state::<AppState>().lab.lock().unwrap() {
            crate::control::tick(&app);
            chores(&app, &mut last_reports);
        }
        loop {
            std::thread::sleep(Duration::from_secs(60));
            let state = app.state::<AppState>();
            // en el laboratorio no se vigila nada: la red es inventada
            if *state.lab.lock().unwrap() {
                continue;
            }
            crate::control::tick(&app);
            chores(&app, &mut last_reports);

            if setting(&state, "monitor", "0") == "1" {
                if let Ok((s, notice)) = conn::check_and_record(&state) {
                    let _ = app.emit("conn-state", &s);
                    crate::tray::refresh(&app);
                    if let Some(text) = notice {
                        notify_connection(&app, &state, &text);
                        let _ = app.emit("conn-notice", Notice { text });
                    }
                }
                if let (Ok(network), Ok(store)) = (crate::network(&state), Store::open(None)) {
                    let mac = state.local.lock().unwrap().as_ref().and_then(|l| l.mac.clone());
                    let now = conn::sample_traffic(&state, &store, &network, mac.as_deref());
                    let _ = app.emit("traffic", &now);
                }
            }

            let minutes: u64 = setting(&state, "interval", "15").parse().unwrap_or(15).clamp(5, 240);
            if setting(&state, "alerts", "0") == "1" && last_scan.elapsed() >= Duration::from_secs(minutes * 60) {
                last_scan = Instant::now();
                if let Ok(summary) = do_scan(&app, false) {
                    let _ = app.emit("scan-done", summary.new_count);
                }
            }

            if last_cleanup.is_none_or(|t| t.elapsed() >= Duration::from_secs(24 * 3600)) {
                last_cleanup = Some(Instant::now());
                let raw: f64 = setting(&state, "retention_raw_days", "14").parse().unwrap_or(14.0);
                let hist: f64 = setting(&state, "retention_days", "400").parse().unwrap_or(400.0);
                let _ = state.store.lock().unwrap().apply_retention(raw, hist);
            }
        }
    });
}
