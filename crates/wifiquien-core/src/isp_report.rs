//! Expediente para reclamar a la operadora: velocidad medida frente a la contratada, cortes y latencia.
//!
//! Todo sale de las medidas guardadas en este equipo. El documento explica cómo se ha medido y sus límites,
//! para que sea un apoyo honesto en la reclamación y no una prueba pericial.

use chrono::NaiveDateTime;
use serde::Serialize;

use crate::analytics::p95;
use crate::db::{LatencySample, Outage, SpeedResult};
use crate::report::{ACCENT, PRINT_CSS, esc, val};
use crate::util::{mean, parse_iso, round_to};

#[derive(Debug, Clone, Default, Serialize)]
pub struct IspSummary {
    pub days: i64,
    pub tests: usize,
    pub down_avg: Option<f64>,
    pub down_min: Option<f64>,
    pub up_avg: Option<f64>,
    /// Media de bajada respecto a lo contratado (%).
    pub pct_down: Option<f64>,
    pub below_half: usize,
    pub below_80: usize,
    pub outages: usize,
    pub internet_outages: usize,
    pub outage_minutes: f64,
    pub latency_avg: Option<f64>,
    pub latency_p95: Option<f64>,
    pub loss_avg: Option<f64>,
    pub samples: usize,
}

/// Medidas ya recortadas al periodo.
pub struct Measures {
    speeds: Vec<SpeedResult>,
    outages: Vec<Outage>,
    latency: Vec<LatencySample>,
    now: NaiveDateTime,
    days: i64,
}

fn minutes(o: &Outage, now: NaiveDateTime) -> f64 {
    let Some(a) = parse_iso(&o.started_at) else { return 0.0 };
    let b = match &o.ended_at {
        Some(e) => match parse_iso(e) {
            Some(b) => b,
            None => return 0.0,
        },
        None => now,
    };
    ((b - a).num_seconds() as f64 / 60.0).max(0.0)
}

impl Measures {
    pub fn new(mut speeds: Vec<SpeedResult>, mut outages: Vec<Outage>, mut latency: Vec<LatencySample>, days: i64, now: NaiveDateTime) -> Self {
        let since = (now - chrono::Duration::days(days)).format("%Y-%m-%dT%H:%M:%S").to_string();
        speeds.retain(|s| s.at >= since);
        speeds.sort_by(|a, b| a.at.cmp(&b.at));
        outages.retain(|o| o.ended_at.as_ref().is_none_or(|e| *e >= since));
        outages.sort_by(|a, b| a.started_at.cmp(&b.started_at));
        latency.retain(|x| x.at >= since);
        Self { speeds, outages, latency, now, days }
    }

    pub fn summary(&self, contracted_down: Option<f64>) -> IspSummary {
        let downs: Vec<f64> = self.speeds.iter().filter_map(|s| s.down_mbps).collect();
        let ups: Vec<f64> = self.speeds.iter().filter_map(|s| s.up_mbps).collect();
        let ms: Vec<f64> = self.latency.iter().filter_map(|x| x.internet_ms).collect();
        let loss: Vec<f64> = self.latency.iter().filter_map(|x| x.loss_pct).collect();
        let below = |f: f64| contracted_down.map_or(0, |c| downs.iter().filter(|d| **d < c * f).count());
        let avg = |v: &[f64], d| mean(v).map(|x| round_to(x, d));
        let down_avg = avg(&downs, 1);
        IspSummary {
            days: self.days,
            tests: downs.len(),
            down_avg,
            down_min: downs.iter().copied().reduce(f64::min).map(|v| round_to(v, 1)),
            up_avg: avg(&ups, 1),
            pct_down: down_avg.zip(contracted_down).map(|(d, c)| (100.0 * d / c).round()),
            below_half: below(0.5),
            below_80: below(0.8),
            outages: self.outages.len(),
            internet_outages: self.outages.iter().filter(|o| o.scope == "internet").count(),
            outage_minutes: self.outages.iter().map(|o| minutes(o, self.now)).fold(0.0, |a, m| a + m).round(),
            latency_avg: avg(&ms, 1),
            latency_p95: p95(&ms).map(|v| round_to(v, 1)),
            loss_avg: avg(&loss, 2),
            samples: self.latency.len(),
        }
    }
}

/// Datos que escribe el usuario. El titular no se guarda.
#[derive(Debug, Default, Clone)]
pub struct Contract {
    pub down: Option<f64>,
    pub up: Option<f64>,
    pub isp: String,
    pub holder: String,
    /// Cómo se hicieron los test: por cable, por wifi…
    pub connection: String,
}

pub fn build(m: &Measures, c: &Contract) -> String {
    let s = m.summary(c.down);
    let of = |n: usize| if c.down.is_some() { format!("{n} de {}", s.tests) } else { "—".into() };
    let pct = s.pct_down.map(|p| format!(" ({p:.0} % de lo contratado)")).unwrap_or_default();
    let rows = [
        ("Velocidad contratada", format!("{} de bajada · {} de subida", val(c.down, " Mbps"), val(c.up, " Mbps"))),
        ("Test de velocidad realizados", s.tests.to_string()),
        ("Bajada media medida", format!("{}{pct}", val(s.down_avg, " Mbps"))),
        ("Bajada más baja medida", val(s.down_min, " Mbps")),
        ("Subida media medida", val(s.up_avg, " Mbps")),
        ("Test por debajo del 80 % de lo contratado", of(s.below_80)),
        ("Test por debajo del 50 % de lo contratado", of(s.below_half)),
        (
            "Cortes registrados",
            format!(
                "{} ({} de Internet con el router funcionando), {:.0} minutos en total",
                s.outages, s.internet_outages, s.outage_minutes
            ),
        ),
        (
            "Latencia media a Internet",
            format!("{} (el 95 % de las medidas por debajo de {})", val(s.latency_avg, " ms"), val(s.latency_p95, " ms")),
        ),
        ("Pérdida media de paquetes", val(s.loss_avg, " %")),
        ("Medidas de latencia", s.samples.to_string()),
    ];
    let summary: String = rows.iter().map(|(a, b)| format!("<tr><td width='42%'><b>{}</b></td><td>{}</td></tr>", esc(a), esc(b))).collect();

    let table = |head: &[&str], body: String, empty: &str| {
        if body.is_empty() {
            return format!("<p>{empty}</p>");
        }
        let h: String = head.iter().map(|h| format!("<th>{h}</th>")).collect();
        format!("<table width=\"100%\" cellspacing=\"0\" cellpadding=\"5\"><tr>{h}</tr>{body}</table>")
    };
    let speeds: String = m
        .speeds
        .iter()
        .map(|t| {
            let pct = t.down_mbps.zip(c.down).map_or("—".into(), |(d, c)| format!("{:.0} %", 100.0 * d / c));
            format!(
                "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{pct}</td></tr>",
                esc(&t.at.replace('T', " ")),
                val(t.down_mbps, ""),
                val(t.up_mbps, ""),
                val(t.ping_ms, "")
            )
        })
        .collect();
    let outages: String = m
        .outages
        .iter()
        .map(|o| {
            let what = if o.scope == "internet" { "Sin Internet (el router respondía)" } else { "Sin red local (router o wifi)" };
            format!(
                "<tr><td>{}</td><td>{}</td><td>{:.0} min</td><td>{what}</td></tr>",
                esc(&o.started_at.replace('T', " ")),
                esc(&o.ended_at.as_deref().unwrap_or("sigue").replace('T', " ")),
                minutes(o, m.now)
            )
        })
        .collect();
    let who: String = [("Titular", &c.holder), ("Operadora", &c.isp), ("Cómo se midió", &c.connection)]
        .iter()
        .filter(|(_, v)| !v.trim().is_empty())
        .map(|(k, v)| format!(" · {k}: <b>{}</b>", esc(v.trim())))
        .collect();
    let speeds = table(
        &["Fecha", "Bajada (Mbps)", "Subida (Mbps)", "Latencia (ms)", "% contratado"],
        speeds,
        "No hay test de velocidad en este periodo.",
    );
    let outages = table(&["Empezó", "Terminó", "Duración", "Tipo"], outages, "No hay cortes registrados en este periodo.");
    format!(
        r#"<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Expediente de calidad de conexión</title>
<style>
  body {{ font-family: 'Segoe UI', Roboto, Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #1a2430; font-size: 10.5pt; }}
  h1 {{ color: {ACCENT}; font-size: 19pt; margin-bottom: 2px; }}
  h2 {{ border-bottom: 2px solid {ACCENT}; padding-bottom: 3px; margin-top: 20px; font-size: 13pt; }}
  table td, table th {{ border-bottom: 1px solid #e3e8ee; text-align: left; }}
  th {{ background: #eef3f6; }}
  .muted {{ color: #6b7a89; }}
{PRINT_CSS}</style></head><body>
<h1>Expediente de calidad de la conexión</h1>
<p class="muted">Periodo: últimos {} días (hasta el {}){who}</p>
<h2>Resumen</h2>
<table width="100%" cellspacing="0" cellpadding="6">{summary}</table>
<h2>Test de velocidad</h2>
{speeds}
<h2>Cortes</h2>
{outages}
<h2>Cómo se ha medido</h2>
<ul>
<li>Velocidad: descarga y subida con varias conexiones a la vez contra speed.cloudflare.com, unos segundos cada una.</li>
<li>Cortes y latencia: un ping al router y varios a 1.1.1.1 cada minuto mientras la vigilancia estaba activada. Un
«corte de Internet» significa que el router respondía pero Internet no.</li>
<li>Solo hay datos de los momentos en que WifiQuién estaba abierto en este equipo.</li>
<li>Si los test se hicieron por wifi, el wifi también influye. Para reclamar, lo más sólido son test por cable,
con el resto de aparatos sin descargar.</li>
</ul>
<h2>Cómo reclamar</h2>
<ol>
<li>Llama o escribe primero a tu operadora y guarda el número de incidencia o de reclamación.</li>
<li>Adjunta este documento y, si puedes, repite algunos test por cable en distintas horas.</li>
<li>En España, si la operadora no responde en un mes o la respuesta no te convence, puedes acudir a la
Oficina de Atención al Usuario de Telecomunicaciones (OAUT) del Ministerio, o a consumo de tu comunidad.</li>
</ol>
<p class="muted">Generado por WifiQuién {} con medidas guardadas en este equipo. Documento de apoyo, no es un certificado oficial.</p>
</body></html>"#,
        m.days,
        m.now.format("%d/%m/%Y %H:%M"),
        crate::VERSION
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compares_with_the_contract() {
        let now = parse_iso("2026-05-10T12:00:00").unwrap();
        let sp = |at: &str, d: f64| SpeedResult { at: at.into(), down_mbps: Some(d), up_mbps: Some(50.0), ping_ms: Some(10.0) };
        let out = |a: &str, b: Option<&str>, s: &str| Outage { scope: s.into(), started_at: a.into(), ended_at: b.map(Into::into) };
        let m = Measures::new(
            vec![sp("2026-05-09T10:00:00", 120.0), sp("2026-05-08T10:00:00", 240.0), sp("2026-01-01T10:00:00", 1.0)],
            vec![
                out("2026-05-09T10:00:00", Some("2026-05-09T10:30:00"), "internet"),
                out("2026-05-10T11:50:00", None, "red"),
                out("2026-01-01T10:00:00", Some("2026-01-01T12:00:00"), "internet"),
            ],
            vec![],
            30,
            now,
        );
        let s = m.summary(Some(300.0));
        assert_eq!((s.tests, s.down_avg, s.pct_down), (2, Some(180.0), Some(60.0)));
        assert_eq!((s.below_half, s.below_80), (1, 1));
        assert_eq!((s.outages, s.internet_outages, s.outage_minutes), (2, 1, 40.0));
        let html = build(&m, &Contract { down: Some(300.0), holder: "<b>Ana</b>".into(), ..Default::default() });
        assert!(html.contains("60 % de lo contratado") && html.contains("&lt;b&gt;Ana") && html.contains("sigue"));
        let html = build(&Measures::new(vec![], vec![], vec![], 7, now), &Contract::default());
        assert!(html.contains("No hay test de velocidad") && html.contains("No hay cortes registrados"));
    }
}
