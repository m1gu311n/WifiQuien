//! Informes: de la red, del periodo y para la operadora. También los programados y el diagnóstico.

use std::path::Path;

use serde::Serialize;
use tauri::{AppHandle, Manager, State};
use wifiquien_core::analytics::Engine;
use wifiquien_core::db::ReportRow;
use wifiquien_core::diagnostics::{self, Diagnosis};
use wifiquien_core::isp_report::{self, Contract, IspSummary, Measures};
use wifiquien_core::netreport;
use wifiquien_core::performance::{self, PerfReport};
use wifiquien_core::report::{self, ReportInput};
use wifiquien_core::util::{mean, parse_iso, round_to};
use wifiquien_core::{privacy, router_check, wifi};

use crate::control::{Ctx, job, now};
use crate::{AppState, CmdResult, err, pdf};

/// Guarda el documento según la extensión elegida.
fn write(app: &AppHandle, html: &str, path: &str) -> CmdResult<()> {
    match Path::new(path).extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase().as_str() {
        "pdf" => pdf::save(app, html, Path::new(path)),
        "html" | "htm" => std::fs::write(path, html).map_err(|e| format!("No se pudo guardar: {e}")),
        _ => Err("Elige un archivo .pdf o .html.".into()),
    }
}

// ------------------------------------------------------------------ informe del periodo
#[derive(Serialize)]
pub struct ReportRowView {
    #[serde(flatten)]
    row: ReportRow,
    label: &'static str,
    /// El archivo sigue donde se guardó.
    exists: bool,
}

#[derive(Serialize)]
pub struct ReportsView {
    rows: Vec<ReportRowView>,
    auto: Vec<String>,
    folder: String,
}

#[tauri::command]
pub async fn reports_view(app: AppHandle) -> CmdResult<ReportsView> {
    job(app, |c| {
        Ok(ReportsView {
            rows: c
                .store
                .reports(&c.net, 50)
                .map_err(err)?
                .into_iter()
                .map(|row| ReportRowView {
                    label: netreport::period_label(&row.period),
                    exists: row.path.as_deref().is_some_and(|p| Path::new(p).is_file()),
                    row,
                })
                .collect(),
            auto: c.setting("auto_reports").split(',').filter(|s| !s.is_empty()).map(String::from).collect(),
            folder: netreport::reports_dir().display().to_string(),
        })
    })
    .await
}

/// `from` y `to` (AAAA-MM-DD) solo se usan en el periodo personalizado.
#[tauri::command]
pub async fn report_save(app: AppHandle, period: String, from: String, to: String, path: String) -> CmdResult<()> {
    job(app.clone(), move |c| {
        let custom = parse_iso(&format!("{from}T00:00:00")).zip(parse_iso(&format!("{to}T23:59:59")));
        let (since, until) = netreport::period_range(&period, now(), custom)?;
        let rd = netreport::collect(&c.store, &c.net, &since, &until, &period).map_err(err)?;
        if path.to_lowercase().ends_with(".csv") {
            std::fs::write(&path, netreport::to_csv(&rd)).map_err(|e| format!("No se pudo guardar: {e}"))?;
        } else {
            write(&app, &netreport::to_html(&rd), &path)?;
        }
        c.store.record_report(&c.net, &period, &since, &until, Some(&path)).map_err(err)
    })
    .await
}

#[tauri::command]
pub async fn reports_auto(app: AppHandle, periods: Vec<String>) -> CmdResult<()> {
    job(app.clone(), move |c| {
        let ok: Vec<&str> = netreport::PERIODS.iter().map(|(p, _)| *p).filter(|p| periods.iter().any(|x| x == p)).collect();
        c.store.set_setting("auto_reports", &ok.join(",")).map_err(err)?;
        if !c.lab {
            scheduled(&app, c);
        }
        Ok(())
    })
    .await
}

/// Genera los informes programados que toquen. Los errores se apuntan en el historial.
pub fn scheduled(app: &AppHandle, c: &Ctx) {
    for period in c.setting("auto_reports").split(',').filter(|s| !s.is_empty()) {
        let last = c.store.last_report_at(&c.net, period).ok().flatten();
        if !netreport::due(last.as_deref(), period, now()) {
            continue;
        }
        let made = (|| -> CmdResult<()> {
            let (since, until) = netreport::period_range(period, now(), None)?;
            let rd = netreport::collect(&c.store, &c.net, &since, &until, period).map_err(err)?;
            let base = netreport::reports_dir().join(netreport::stem(&rd));
            let (html, page) = (netreport::to_html(&rd), base.with_extension("html"));
            std::fs::write(&page, &html).map_err(err)?;
            std::fs::write(base.with_extension("csv"), netreport::to_csv(&rd)).map_err(err)?;
            c.store.record_report(&c.net, period, &since, &until, Some(&page.display().to_string())).map_err(err)?;
            if cfg!(windows) { pdf::save(app, &html, &base.with_extension("pdf")) } else { Ok(()) }
        })();
        if let Err(e) = made {
            let _ = c.store.add_event(&c.net, "config", &format!("Informe {period}: {e}"), "");
        }
    }
}

#[tauri::command]
pub fn open_reports_folder(app: AppHandle) -> CmdResult<()> {
    use tauri_plugin_opener::OpenerExt;
    app.opener().open_path(netreport::reports_dir().display().to_string(), None::<&str>).map_err(err)
}

// ------------------------------------------------------------------ informe de la red
#[tauri::command]
pub async fn network_report_save(app: AppHandle, path: String, student: String) -> CmdResult<()> {
    job(app.clone(), move |c| {
        let devices = c.store.devices_with_status(&c.net).map_err(err)?;
        if devices.is_empty() {
            return Err("Haz un escaneo primero.".into());
        }
        let private = c.setting("report_private") == "1";
        // en el laboratorio no se mezclan datos del equipo real
        let status = (!c.lab).then(wifi::status);
        let tips = status.as_ref().filter(|w| w.connected).map(wifi::advice).unwrap_or_default();
        let lat = c.store.latency(&c.net, 24.0).map_err(err)?;
        let avg = |f: fn(&wifiquien_core::db::LatencySample) -> Option<f64>| {
            mean(&lat.iter().filter_map(f).collect::<Vec<_>>()).map(|v| round_to(v, 1))
        };
        let since = wifiquien_core::util::iso_hours_ago(24.0 * 30.0);
        let security = c.store.sec_alerts(&c.net, 50).map_err(err)?.into_iter().filter(|a| a.at >= since).collect();
        let cache = c.router_cache();
        let audit = if c.lab { None } else { c.state.audit.lock().unwrap().clone() };
        let html = report::build(&ReportInput {
            network: c.net.clone(),
            devices: if private { privacy::anonymize_devices(&devices) } else { devices },
            wifi: status.map(|w| if private { privacy::anonymize_wifi(&w) } else { w }),
            wifi_tips: tips,
            security: Some(security),
            outages: Some(c.store.outages(&c.net, 50).map_err(err)?),
            speed: c.store.speeds(&c.net, 1).map_err(err)?.into_iter().next(),
            router: cache.as_ref().and_then(|x| x.info.summary()),
            checks: cache.map(|x| router_check::run_checks(&x.facts)).unwrap_or_default(),
            dns: audit.as_ref().map(|a| a.dns.clone()).unwrap_or_default(),
            dhcp: audit.as_ref().map(|a| a.dhcp.clone()),
            latency: Some((avg(|s| s.router_ms), avg(|s| s.internet_ms), lat.len())),
            ipv6: if c.lab { None } else { c.state.ipv6.lock().unwrap().clone() },
            upnp: audit.filter(|a| a.upnp_error.is_none()).map(|a| a.upnp),
            student: Some(student.trim().to_string()).filter(|s| !s.is_empty()),
            private,
        });
        write(&app, &html, &path)
    })
    .await
}

// ------------------------------------------------------------------ expediente para la operadora
fn number(text: &str) -> Option<f64> {
    text.trim().replace(',', ".").parse().ok().filter(|v| *v > 0.0)
}

fn measures(c: &Ctx, days: i64) -> CmdResult<Measures> {
    let days = days.clamp(1, 365);
    Ok(Measures::new(
        c.store.speeds(&c.net, 1000).map_err(err)?,
        c.store.outages(&c.net, 1000).map_err(err)?,
        c.store.latency(&c.net, days as f64 * 24.0).map_err(err)?,
        days,
        now(),
    ))
}

#[tauri::command]
pub async fn isp_summary(app: AppHandle, days: i64) -> CmdResult<IspSummary> {
    job(app, move |c| Ok(measures(c, days)?.summary(number(&c.setting("contracted_down"))))).await
}

/// El titular solo va al documento: no se guarda.
#[tauri::command]
pub async fn isp_save(app: AppHandle, days: i64, holder: String, connection: String, path: String) -> CmdResult<()> {
    job(app.clone(), move |c| {
        let contract = Contract {
            down: number(&c.setting("contracted_down")),
            up: number(&c.setting("contracted_up")),
            isp: c.setting("isp_name"),
            holder,
            connection,
        };
        write(&app, &isp_report::build(&measures(c, days)?, &contract), &path)
    })
    .await
}

// ------------------------------------------------------------------ diagnóstico
/// Diagnóstico de las últimas `hours` horas. Lo usan Rendimiento y el asistente.
pub fn diagnose(c: &Ctx, hours: f64, status: Option<&wifi::WifiStatus>) -> CmdResult<(Diagnosis, PerfReport)> {
    let samples = c.store.latency(&c.net, hours).map_err(err)?;
    let dns = Engine::new(&c.store, &c.net).series("dns_ms", hours, None).map_err(err)?;
    let perf = performance::analyze(&samples, &dns);
    let online = c.store.devices_with_status(&c.net).map_err(err)?.iter().filter(|d| d.online).count();
    let d = diagnostics::diagnose(&diagnostics::Input {
        perf: Some(&perf),
        wifi_signal: status.filter(|w| w.connected).and_then(|w| w.signal),
        down_mbps: c.store.speeds(&c.net, 1).map_err(err)?.first().and_then(|s| s.down_mbps),
        contracted_down: number(&c.setting("contracted_down")),
        devices_online: (online > 0).then_some(online),
        traffic_down_bps: None,
    });
    Ok((d, perf))
}

#[tauri::command]
pub async fn diagnosis(app: AppHandle, hours: f64) -> CmdResult<Diagnosis> {
    job(app, move |c| {
        let status = (!c.lab).then(wifi::status);
        Ok(diagnose(c, hours, status.as_ref())?.0)
    })
    .await
}

pub(crate) fn contracted(c: &Ctx) -> Option<f64> {
    number(&c.setting("contracted_down"))
}

// ------------------------------------------------------------------ IP pública
#[derive(Serialize)]
pub struct PublicIp {
    ip: Option<String>,
    since: Option<String>,
}

#[tauri::command]
pub fn public_ip_view(state: State<AppState>) -> CmdResult<PublicIp> {
    let s = state.store.lock().unwrap();
    let get = |k: &str| s.get_setting(k).map_err(err).map(|v| v.filter(|v| !v.is_empty()));
    Ok(PublicIp { ip: get("public_ip")?, since: get("public_ip_since")? })
}

/// Consulta la IP pública y, si ha cambiado, lo apunta y crea una alerta.
pub fn check_public_ip(app: &AppHandle, c: &Ctx) -> CmdResult<()> {
    use wifiquien_core::alerts::{AlertCenter, CAT_CONNECTION, LOW, NewAlert};
    let set = |k: &str, v: &str| c.store.set_setting(k, v).map_err(err);
    let at = wifiquien_core::util::now_iso();
    set("public_ip_checked", &at)?;
    let ip = wifiquien_core::public_ip::fetch()?;
    let prev = c.setting("public_ip");
    if ip == prev {
        return Ok(());
    }
    set("public_ip", &ip)?;
    set("public_ip_since", &at)?;
    if prev.is_empty() {
        return Ok(());
    }
    c.store.add_event(&c.net, "config", &format!("IP pública: {prev} → {ip}"), "").map_err(err)?;
    let alert = AlertCenter::new(&c.store)
        .raise(&c.net, NewAlert {
            category: CAT_CONNECTION,
            severity: LOW,
            title: "Tu IP pública ha cambiado".into(),
            detail: Some(format!("{prev} → {ip}")),
            reason: Some("La operadora asigna IP dinámicas y a veces las cambia.".into()),
            advice: Some(
                "Si entras a casa desde fuera (DNS dinámico, VPN, puertos abiertos), actualiza la dirección. Si no, no hace falta hacer nada."
                    .into(),
            ),
            dedup: Some(format!("publicip:{ip}")),
            ..Default::default()
        })
        .map_err(err)?;
    if let Some(a) = alert {
        crate::notify_alerts(app, &[a]);
    }
    Ok(())
}

#[tauri::command]
pub async fn public_ip_check(app: AppHandle) -> CmdResult<PublicIp> {
    job(app.clone(), move |c| {
        c.real()?;
        check_public_ip(&app, c)?;
        public_ip_view(app.state())
    })
    .await
}
