//! Informe de la red en una página HTML autocontenida: para entregar una práctica o guardar una foto del estado.
//!
//! El maquetado usa tablas sencillas para que se vea igual en el navegador y en el PDF (que genera la
//! aplicación a partir de este mismo HTML).

use crate::classify;
use crate::db::{Outage, SecAlert, SpeedResult, StoredDevice};
use crate::ipv6::Ipv6Info;
use crate::router_check::Check;
use crate::upnp::PortMapping;
use crate::wifi::WifiStatus;

pub const ACCENT: &str = "#0f8f87";

/// Al imprimir: sin márgenes propios (los pone la página) y sin partir filas entre dos hojas.
pub const PRINT_CSS: &str = "@media print { body { margin: 0; max-width: none; padding: 0; } tr, li { break-inside: avoid; } h2 { break-after: avoid; } }\n";

pub fn esc(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for c in text.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&#x27;"),
            c => out.push(c),
        }
    }
    out
}

/// Número con unidad, o «—» si no hay dato.
pub fn val(v: Option<f64>, unit: &str) -> String {
    v.map_or_else(|| "—".into(), |v| format!("{v}{unit}"))
}

/// Fecha ISO como «2026-05-10 12:30».
pub fn when(iso: &str) -> String {
    iso.replace('T', " ").chars().take(16).collect()
}

fn opt(v: &Option<String>) -> String {
    esc(v.as_deref().unwrap_or(""))
}

fn ip_sort(d: &StoredDevice) -> u32 {
    d.ip.as_deref().and_then(|i| i.parse::<std::net::Ipv4Addr>().ok()).map_or(0, u32::from)
}

/// Lo que entra en el informe. Todo lo que no sea red y aparatos es opcional.
#[derive(Default)]
pub struct ReportInput {
    pub network: String,
    pub devices: Vec<StoredDevice>,
    pub wifi: Option<WifiStatus>,
    pub wifi_tips: Vec<String>,
    pub security: Option<Vec<SecAlert>>,
    pub outages: Option<Vec<Outage>>,
    pub speed: Option<SpeedResult>,
    pub router: Option<String>,
    pub checks: Vec<Check>,
    pub dns: Vec<(String, String)>,
    pub dhcp: Option<(String, String)>,
    /// (media al router, media a Internet, número de medidas)
    pub latency: Option<(Option<f64>, Option<f64>, usize)>,
    pub ipv6: Option<Ipv6Info>,
    pub upnp: Option<Vec<PortMapping>>,
    pub student: Option<String>,
    pub private: bool,
}

type StatusRow = (String, String, String);

fn status_rows(items: &[StatusRow]) -> String {
    let rows: String = items
        .iter()
        .map(|(level, title, text)| {
            let (color, label) = match level.as_str() {
                "ok" => (ACCENT, "Bien"),
                "ojo" => ("#b97a00", "Revisar"),
                "riesgo" => ("#c93c3c", "Riesgo"),
                "manual" => ("#5b6b7a", "Compruébalo tú"),
                other => ("#555", other),
            };
            let br = if title.is_empty() || text.is_empty() { "" } else { "<br>" };
            format!(
                "<tr><td width='110' style='color:{color}; font-weight:bold'>{}</td><td><b>{}</b>{br}{}</td></tr>",
                esc(label),
                esc(title),
                esc(text)
            )
        })
        .collect();
    format!("<table class='list' width='100%' cellspacing='0' cellpadding='6'>{rows}</table>")
}

fn row(level: &str, title: &str, text: impl Into<String>) -> StatusRow {
    (level.into(), title.into(), text.into())
}

pub fn build(r: &ReportInput) -> String {
    let mut sections: Vec<String> = vec![];
    let total = r.devices.len();
    let known = r.devices.iter().filter(|d| d.known).count();
    let wifi = r.wifi.as_ref().filter(|w| w.connected);

    let mut summary = vec![format!("<b>{total}</b> dispositivos ({known} conocidos, {} desconocidos)", total - known)];
    if let Some(w) = wifi {
        summary.push(format!(
            "Wifi <b>{}</b>: señal {}%, {} canal {}",
            opt(&w.ssid),
            w.signal.unwrap_or(0),
            opt(&w.band),
            w.channel.map(|c| c.to_string()).unwrap_or_default()
        ));
    }
    if let Some(s) = &r.speed {
        summary.push(format!(
            "Velocidad: <b>{}</b> de bajada, <b>{}</b> de subida, {}",
            val(s.down_mbps, " Mbps"),
            val(s.up_mbps, " Mbps"),
            val(s.ping_ms, " ms")
        ));
    }
    if let Some(m) = &r.router {
        summary.push(format!("Router: <b>{}</b>", esc(m)));
    }
    if let Some(s) = &r.security {
        summary.push(format!("Alertas de seguridad: <b>{}</b>", s.len()));
    }
    sections.push(format!("<h2>Resumen</h2><ul>{}</ul>", summary.iter().map(|s| format!("<li>{s}</li>")).collect::<String>()));

    let mut devs: Vec<&StoredDevice> = r.devices.iter().collect();
    devs.sort_by_key(|d| ip_sort(d));
    let rows: String = devs
        .iter()
        .map(|d| {
            let t = d.device_type();
            let (state, color) = if d.known { ("Conocido", ACCENT) } else { ("Desconocido", "#b97a00") };
            format!(
                "<tr><td>{} {}</td><td>{}</td><td>{}</td><td>{}</td><td class='mono'>{}</td><td class='mono'>{}</td>\
                 <td style='color:{color}'>{state}</td></tr>",
                classify::icon(Some(&t)),
                esc(classify::label(Some(&t))),
                esc(&d.display_name()),
                opt(&d.room),
                opt(&d.vendor),
                opt(&d.ip),
                opt(&d.mac)
            )
        })
        .collect();
    sections.push(format!(
        "<h2>Dispositivos</h2><table class='grid' width='100%' cellspacing='0' cellpadding='5'><tr><th>Tipo</th><th>Nombre</th>\
         <th>Habitación</th><th>Fabricante</th><th>IP</th><th>MAC</th><th>Estado</th></tr>{rows}</table>"
    ));

    if let Some(w) = wifi {
        let tips: String = r.wifi_tips.iter().map(|t| format!("<li>{}</li>", esc(t))).collect();
        sections.push(format!(
            "<h2>Calidad del wifi</h2><p>Red <b>{}</b> · banda {} · canal {} · señal {}% · {} redes vecinas.</p>{}",
            opt(&w.ssid),
            opt(&w.band),
            w.channel.map(|c| c.to_string()).unwrap_or_default(),
            w.signal.unwrap_or(0),
            w.neighbors.len(),
            if tips.is_empty() { String::new() } else { format!("<ul>{tips}</ul>") }
        ));
    }

    let mut conn = String::new();
    if let Some((router, inet, n)) = r.latency.filter(|l| l.2 > 0) {
        conn += &format!(
            "<p>Latencia media (últimas 24 h, {n} medidas): router <b>{}</b> · Internet <b>{}</b>.</p>",
            val(router, " ms"),
            val(inet, " ms")
        );
    }
    match r.outages.as_deref() {
        Some([]) => conn += "<p>No hay cortes registrados.</p>",
        Some(list) => {
            let items: String = list
                .iter()
                .take(15)
                .map(|o| {
                    let what = if o.scope == "internet" { "Internet" } else { "la red" };
                    let open = if o.ended_at.is_some() { "" } else { " (sigue)" };
                    format!("<li>{}: se cortó {what}{open}</li>", esc(&when(&o.started_at)))
                })
                .collect();
            conn += &format!("<p>Cortes registrados:</p><ul>{items}</ul>");
        }
        None => {}
    }
    if !conn.is_empty() {
        sections.push(format!("<h2>Conexión</h2>{conn}"));
    }

    let mut sec = vec![];
    match r.security.as_deref() {
        Some([]) => sec.push(row("ok", "Suplantación del router", "Sin alertas.")),
        Some(list) => sec.extend(list.iter().take(10).map(|a| row("riesgo", &when(&a.at), a.detail.clone()))),
        None => {}
    }
    if let Some((level, text)) = &r.dhcp {
        sec.push(row(level, "Servidores DHCP", text.clone()));
    }
    sec.extend(r.dns.iter().map(|(l, t)| row(l, "DNS", t.clone())));
    if let Some(list) = &r.upnp {
        let title = "Puertos abiertos hacia Internet (UPnP)";
        sec.push(if list.is_empty() {
            row("ok", title, "Ninguno.")
        } else {
            let text: Vec<String> =
                list.iter().map(|m| format!("{}→{}:{}", m.external_port, m.internal_client, m.internal_port)).collect();
            row("ojo", title, text.join(", "))
        });
    }
    if !sec.is_empty() {
        sections.push(format!("<h2>Seguridad</h2>{}", status_rows(&sec)));
    }

    let mut checks = vec![];
    checks.extend(r.router.iter().map(|m| row("manual", "Modelo", m.clone())));
    checks.extend(r.checks.iter().map(|c| {
        let fix = if c.fix.is_empty() { String::new() } else { format!(" → {}", c.fix) };
        row(c.status, &c.title, format!("{}{fix}", c.detail))
    }));
    if !checks.is_empty() {
        sections.push(format!("<h2>Revisión del router</h2>{}", status_rows(&checks)));
    }

    if let Some(v6) = &r.ipv6 {
        let n: usize = v6.neighbors.values().map(Vec::len).sum();
        let state = if v6.has_global { "con IPv6 pública" } else { "solo con IPv6 local (fe80::)" };
        sections.push(format!(
            "<h2>IPv6</h2><p>Este equipo está {state}. Se ven {n} direcciones IPv6 de {} aparatos vecinos.</p>",
            v6.neighbors.len()
        ));
    }

    let who = r.student.as_deref().map(|s| format!(" · Alumno/a: <b>{}</b>", esc(s))).unwrap_or_default();
    let note = if r.private {
        "<p class='muted'>Modo privacidad: los nombres de los aparatos, las MAC completas y el nombre del wifi se han ocultado.</p>"
    } else {
        ""
    };
    let now = chrono::Local::now().format("%d/%m/%Y %H:%M");
    format!(
        "<!DOCTYPE html>\n<html lang=\"es\"><head><meta charset=\"utf-8\">\n<title>Informe de red — WifiQuién</title>\n<style>\n\
         body {{ font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #1a2430; font-size: 10.5pt; }}\n\
         h1 {{ color: {ACCENT}; margin-bottom: 2px; font-size: 20pt; }}\n\
         h2 {{ border-bottom: 2px solid {ACCENT}; padding-bottom: 3px; margin-top: 22px; font-size: 13pt; }}\n\
         .muted {{ color: #6b7a89; }}\n\
         table.grid th {{ background: #eef3f6; text-align: left; }}\n\
         table.grid td, table.grid th {{ border-bottom: 1px solid #e3e8ee; }}\n\
         table.list td {{ border-bottom: 1px solid #eef1f4; vertical-align: top; }}\n\
         .mono {{ font-family: Consolas, monospace; }}\n\
         .foot {{ margin-top: 26px; color: #6b7a89; font-size: 8.5pt; }}\n{PRINT_CSS}</style></head><body>\n\
         <h1>Informe de red</h1>\n<p class=\"muted\">Red {} · {now}{who}</p>\n{note}{}\n\
         <p class=\"foot\">Generado por WifiQuién {}. Herramienta para mirar tu propia red, no para entrar en otras.</p>\n</body></html>",
        esc(&r.network),
        sections.concat(),
        crate::VERSION
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn escapes_everything_that_comes_from_the_network() {
        let evil = "<script>alert('x')</script>";
        let d = StoredDevice {
            alias: Some(evil.into()),
            vendor: Some(evil.into()),
            room: Some(evil.into()),
            ip: Some("192.168.50.7".into()),
            ..Default::default()
        };
        let html = build(&ReportInput {
            network: evil.into(),
            devices: vec![d],
            wifi: Some(WifiStatus { connected: true, ssid: Some(evil.into()), ..Default::default() }),
            router: Some(evil.into()),
            student: Some(evil.into()),
            security: Some(vec![SecAlert { at: evil.into(), kind: "x".into(), detail: evil.into() }]),
            dns: vec![(evil.into(), evil.into())],
            ..Default::default()
        });
        assert!(!html.contains("<script"));
        assert!(html.contains("&lt;script&gt;"));
    }

    #[test]
    fn optional_sections() {
        let html = build(&ReportInput { network: "192.168.50.0/24".into(), outages: Some(vec![]), ..Default::default() });
        assert!(html.contains("No hay cortes registrados") && !html.contains("<h2>Seguridad") && !html.contains("<h2>IPv6"));
    }
}
