//! Informes diarios, semanales, mensuales o de un periodo elegido, en HTML y CSV (el PDF lo hace la aplicación).
//!
//! Solo incluye lo que hay guardado en el periodo: si una sección no tiene datos lo dice, nunca la rellena.

use std::path::PathBuf;

use chrono::NaiveDateTime;

use crate::alerts::{self, AlertCenter};
use crate::db::Store;
use crate::report::{PRINT_CSS, esc};
use crate::util::{csv_safe, mean, parse_iso, round_to};

pub const CUSTOM: &str = "personalizado";
/// (periodo, días)
pub const PERIODS: [(&str, i64); 3] = [("diario", 1), ("semanal", 7), ("mensual", 30)];

pub fn period_label(p: &str) -> &'static str {
    match p {
        "diario" => "Informe diario",
        "semanal" => "Informe semanal",
        "mensual" => "Informe mensual",
        _ => "Informe del periodo",
    }
}

fn days(period: &str) -> Option<i64> {
    PERIODS.iter().find(|(p, _)| *p == period).map(|(_, d)| *d)
}

fn iso(d: NaiveDateTime) -> String {
    d.format("%Y-%m-%dT%H:%M:%S").to_string()
}

/// Inicio y fin del periodo. Para el personalizado, las fechas que haya elegido el usuario.
pub fn period_range(
    period: &str,
    now: NaiveDateTime,
    custom: Option<(NaiveDateTime, NaiveDateTime)>,
) -> Result<(String, String), String> {
    if period == CUSTOM {
        return match custom {
            Some((a, b)) if b > a => Ok((iso(a), iso(b))),
            _ => Err("Indica un inicio y un final válidos.".into()),
        };
    }
    let d = days(period).ok_or_else(|| format!("Periodo no válido: {period}"))?;
    Ok((iso(now - chrono::Duration::days(d)), iso(now)))
}

/// Una fila de tabla, ya en texto.
type Cells = Vec<String>;

#[derive(Debug, Default)]
pub struct ReportData {
    pub network: String,
    pub period: String,
    pub since: String,
    pub until: String,
    pub devices_total: usize,
    pub availability: Option<f64>,
    pub latency_avg: Option<f64>,
    pub loss_avg: Option<f64>,
    pub samples: usize,
    /// nombre, IP, MAC, primera vez
    pub devices_new: Vec<Cells>,
    /// ámbito, inicio, fin, minutos
    pub outages: Vec<Cells>,
    /// fecha, bajada, subida, ping
    pub speeds: Vec<Cells>,
    /// fecha, qué, confianza
    pub anomalies: Vec<Cells>,
    /// fecha, gravedad, qué
    pub alerts: Vec<Cells>,
    /// fecha, aparato, acción, resultado
    pub blocks: Vec<Cells>,
    /// («bajada»/«subida», GB), calculado a partir de medidas periódicas
    pub traffic_gb: Vec<(&'static str, f64)>,
}

fn num(v: Option<f64>) -> String {
    v.map(|v| v.to_string()).unwrap_or_default()
}

pub fn collect(store: &Store, network: &str, since: &str, until: &str, period: &str) -> rusqlite::Result<ReportData> {
    let inside = |at: &str| since <= at && at <= until;
    let hours = parse_iso(since).map_or(24.0, |s| (chrono::Local::now().naive_local() - s).num_minutes() as f64 / 60.0 + 1.0);
    let mut rd = ReportData { network: network.into(), period: period.into(), since: since.into(), until: until.into(), ..Default::default() };

    let devs = store.devices(network)?;
    rd.devices_total = devs.len();
    rd.devices_new = devs
        .iter()
        .filter(|d| inside(&d.first_seen))
        .map(|d| vec![d.display_name(), d.ip.clone().unwrap_or_default(), d.mac.clone().unwrap_or_default(), d.first_seen.clone()])
        .collect();

    let lat: Vec<_> = store.latency(network, hours)?.into_iter().filter(|s| inside(&s.at)).collect();
    rd.samples = lat.len();
    let ms: Vec<f64> = lat.iter().filter_map(|s| s.internet_ms).collect();
    let loss: Vec<f64> = lat.iter().filter_map(|s| s.loss_pct).collect();
    if !lat.is_empty() {
        rd.availability = Some(round_to(100.0 * ms.len() as f64 / lat.len() as f64, 2));
    }
    rd.latency_avg = mean(&ms).map(|v| round_to(v, 1));
    rd.loss_avg = mean(&loss).map(|v| round_to(v, 2));

    rd.outages = store
        .outages(network, 500)?
        .into_iter()
        .filter(|o| inside(&o.started_at))
        .map(|o| {
            let ends = o.ended_at.as_deref().and_then(parse_iso).zip(parse_iso(&o.started_at));
            let mins = ends.map(|(b, a)| round_to((b - a).num_seconds() as f64 / 60.0, 1));
            let scope = if o.scope == "internet" { "Internet" } else { "Red local" };
            vec![scope.into(), o.started_at, o.ended_at.unwrap_or_else(|| "sigue".into()), num(mins)]
        })
        .collect();
    rd.speeds = store
        .speeds(network, 500)?
        .into_iter()
        .filter(|s| inside(&s.at))
        .map(|s| vec![s.at, num(s.down_mbps), num(s.up_mbps), num(s.ping_ms)])
        .collect();
    rd.anomalies = store
        .anomalies(network, hours / 24.0 + 1.0, false)?
        .into_iter()
        .filter(|a| inside(&a.at))
        .map(|a| vec![a.at, a.title, format!("{:.0} %", a.confidence * 100.0)])
        .collect();
    rd.alerts = AlertCenter::new(store)
        .list(network, false, None, None, 2000)?
        .into_iter()
        .filter(|a| inside(&a.at))
        .map(|a| vec![a.at, alerts::severity_label(&a.severity).into(), a.title])
        .collect();
    rd.blocks = store
        .access_log(network, 5000)?
        .into_iter()
        .filter(|l| inside(&l.at))
        .map(|l| vec![l.at, l.name.filter(|n| !n.is_empty()).unwrap_or(l.mac), l.operation, l.result])
        .collect();

    for dir in ["bajada", "subida"] {
        let rows: Vec<(NaiveDateTime, f64)> = store
            .metric_rows(network, &format!("{dir}_internet"), since, None)?
            .into_iter()
            .filter(|r| inside(&r.at))
            .filter_map(|r| Some((parse_iso(&r.at)?, r.value?)))
            .collect();
        if rows.len() >= 2 {
            // velocidad × tiempo hasta la siguiente medida, con un máximo de 10 minutos por hueco
            let total: f64 =
                rows.windows(2).map(|w| w[0].1 * ((w[1].0 - w[0].0).num_seconds() as f64).min(600.0) / 8.0).sum();
            rd.traffic_gb.push((dir, round_to(total / 1e9, 2)));
        }
    }
    Ok(rd)
}

/// `dates`: columnas con fecha ISO, que se enseñan sin la «T».
fn table(headers: &[&str], rows: &[Cells], dates: &[usize]) -> String {
    if rows.is_empty() {
        return "<p class='muted'>Sin datos en este periodo.</p>".into();
    }
    let head: String = headers.iter().map(|h| format!("<th align='left'>{}</th>", esc(h))).collect();
    let cell = |(i, c): (usize, &String)| {
        let text = if dates.contains(&i) { c.replace('T', " ") } else { c.clone() };
        format!("<td>{}</td>", if text.is_empty() { "—".into() } else { esc(&text) })
    };
    let body: String = rows.iter().map(|r| format!("<tr>{}</tr>", r.iter().enumerate().map(cell).collect::<String>())).collect();
    format!("<table width='100%' cellspacing='0' cellpadding='5' class='list'><tr>{head}</tr>{body}</table>")
}

pub fn to_html(rd: &ReportData) -> String {
    let data = |v: Option<f64>, unit: &str| v.map_or_else(|| "sin datos".into(), |v| format!("{v} {unit}"));
    let mut kpis = vec![
        ("Aparatos registrados", rd.devices_total.to_string()),
        ("Aparatos nuevos", rd.devices_new.len().to_string()),
        ("Disponibilidad de Internet", data(rd.availability, "%")),
        ("Latencia media", data(rd.latency_avg, "ms")),
        ("Pérdida media", data(rd.loss_avg, "%")),
        ("Cortes", rd.outages.len().to_string()),
        ("Anomalías", rd.anomalies.len().to_string()),
        ("Alertas", rd.alerts.len().to_string()),
    ];
    if !rd.traffic_gb.is_empty() {
        let t: Vec<String> = rd.traffic_gb.iter().map(|(k, v)| format!("{k} {v} GB")).collect();
        kpis.push(("Tráfico de Internet (estimado)", t.join(" / ")));
    }
    let kpi: String = kpis.iter().map(|(k, v)| format!("<tr><td>{}</td><td><b>{}</b></td></tr>", esc(k), esc(v))).collect();
    let alerts = &rd.alerts[..rd.alerts.len().min(200)];
    let sections = [
        (
            "Resumen",
            format!(
                "<table cellpadding='5' class='list'>{kpi}</table><p class='muted'>{} comprobaciones de conexión en el periodo.</p>",
                rd.samples
            ),
        ),
        ("Aparatos nuevos", table(&["Nombre", "IP", "MAC", "Primera vez"], &rd.devices_new, &[3])),
        ("Cortes", table(&["Ámbito", "Inicio", "Fin", "Minutos"], &rd.outages, &[1, 2])),
        ("Tests de velocidad", table(&["Fecha", "Bajada (Mbit/s)", "Subida (Mbit/s)", "Ping (ms)"], &rd.speeds, &[0])),
        ("Anomalías", table(&["Fecha", "Qué", "Confianza"], &rd.anomalies, &[0])),
        ("Alertas", table(&["Fecha", "Gravedad", "Qué"], alerts, &[0])),
        ("Bloqueos y accesos", table(&["Fecha", "Aparato", "Acción", "Resultado"], &rd.blocks, &[0])),
    ];
    let body: String = sections.iter().map(|(t, c)| format!("<h2>{t}</h2>{c}")).collect();
    let title = period_label(&rd.period);
    format!(
        "<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\"><title>{title}</title>\n\
         <style>body{{font-family:Segoe UI,Arial,sans-serif;color:#1d2733;margin:24px}}h1{{color:#0f8f87}}\n\
         h2{{border-bottom:1px solid #dde3ea;padding-bottom:4px;margin-top:22px}}.muted{{color:#6b7785}}\n\
         table.list td,table.list th{{border-bottom:1px solid #eef1f4;font-size:13px}}.foot{{color:#8a95a3;font-size:12px;margin-top:30px}}\n{PRINT_CSS}</style>\n\
         </head><body><h1>{title}</h1>\n<p class=\"muted\">Red {} · del {} al {}</p>\n{body}<p class=\"foot\">Generado por WifiQuién {} con \
         datos guardados en este equipo. Los valores «estimado» se calculan a partir de medidas periódicas y pueden no ser exactos.</p></body></html>",
        esc(&rd.network),
        esc(&rd.since.replace('T', " ")),
        esc(&rd.until.replace('T', " ")),
        crate::VERSION
    )
}

/// CSV con «;» y BOM, para que Excel lo abra bien.
pub fn to_csv(rd: &ReportData) -> String {
    let mut w = csv::WriterBuilder::new().delimiter(b';').from_writer(vec![]);
    let mut put = |r: &[&str]| {
        let mut row: Vec<String> = r.iter().map(|c| csv_safe(c)).collect();
        row.resize(5, String::new());
        let _ = w.write_record(&row);
    };
    put(&["seccion", "fecha", "campo1", "campo2", "campo3"]);
    for (k, v) in [("disponibilidad_%", rd.availability), ("latencia_media_ms", rd.latency_avg), ("perdida_media_%", rd.loss_avg)] {
        put(&["resumen", &rd.until, k, &num(v)]);
    }
    for (k, v) in &rd.traffic_gb {
        put(&["resumen", &rd.until, &format!("trafico_{k}_gb_estimado"), &v.to_string()]);
    }
    for r in &rd.devices_new {
        put(&["aparato_nuevo", &r[3], &r[0], &r[1], &r[2]]);
    }
    for r in &rd.outages {
        put(&["corte", &r[1], &r[0], &r[2], &r[3]]);
    }
    for (name, rows) in [("velocidad", &rd.speeds), ("anomalia", &rd.anomalies), ("alerta", &rd.alerts), ("bloqueo", &rd.blocks)] {
        for r in rows {
            let mut line = vec![name];
            line.extend(r.iter().map(String::as_str));
            put(&line);
        }
    }
    format!("\u{feff}{}", String::from_utf8(w.into_inner().unwrap_or_default()).unwrap_or_default())
}

pub fn reports_dir() -> PathBuf {
    let p = crate::paths::data_dir().join("informes");
    let _ = std::fs::create_dir_all(&p);
    p
}

/// Nombre (sin extensión) de un informe programado.
pub fn stem(rd: &ReportData) -> String {
    let day: String = rd.until.chars().take(10).collect();
    format!("{}_{day}_{}", rd.period, rd.network.replace(['/', ':'], "-"))
}

/// ¿Toca generar el informe programado de este periodo?
pub fn due(last: Option<&str>, period: &str, now: NaiveDateTime) -> bool {
    let Some(d) = days(period) else { return false };
    last.and_then(parse_iso).is_none_or(|l| now - l >= chrono::Duration::days(d))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::now_iso;

    const NET: &str = "192.168.50.0/24";

    #[test]
    fn ranges_and_due() {
        let now = parse_iso("2026-05-10T12:00:00").unwrap();
        assert_eq!(period_range("semanal", now, None).unwrap(), ("2026-05-03T12:00:00".into(), "2026-05-10T12:00:00".into()));
        assert!(period_range(CUSTOM, now, None).is_err() && period_range(CUSTOM, now, Some((now, now))).is_err());
        assert!(period_range("anual", now, None).is_err());
        assert!(due(None, "diario", now) && due(Some("2026-05-09T11:00:00"), "diario", now));
        assert!(!due(Some("2026-05-09T13:00:00"), "diario", now) && !due(None, "raro", now));
    }

    #[test]
    fn collects_and_renders() {
        let s = Store::in_memory().unwrap();
        s.record_latency(NET, Some(2.0), Some(20.0), Some(0.0), Some(1.0)).unwrap();
        s.record_latency(NET, Some(2.0), None, Some(100.0), None).unwrap();
        s.record_speed(NET, Some(300.5), Some(100.0), Some(9.0)).unwrap();
        s.log_access(NET, "AA:BB:CC:00:00:01", "=HYPERLINK(\"x\")", "bloquear", "ok", "").unwrap();
        let since = crate::util::iso_hours_ago(24.0);
        let rd = collect(&s, NET, &since, &now_iso(), "diario").unwrap();
        assert_eq!((rd.availability, rd.latency_avg, rd.samples), (Some(50.0), Some(20.0), 2));
        let html = to_html(&rd);
        assert!(html.contains("Informe diario") && html.contains("300.5") && html.contains("Sin datos en este periodo"));
        let csv = to_csv(&rd);
        assert!(csv.starts_with('\u{feff}') && csv.contains("velocidad;"));
        assert!(csv.contains("'=HYPERLINK"), "no puede quedar como fórmula");
        assert!(stem(&rd).starts_with("diario_20") && !stem(&rd).contains('/'));
    }
}
