//! Rendimiento de la red: latencia, jitter, pérdida, disponibilidad, estabilidad y DNS.
//!
//! - `probe` hace una prueba activa: router, servidores DNS y destinos externos que elija el usuario.
//! - `analyze` recorre las medidas guardadas y detecta microcortes, caídas, latencia elevada, pérdida
//!   recurrente y problemas DNS, separando los problemas de la red local de los del proveedor.

use std::net::IpAddr;

use serde::Serialize;

use crate::analytics::{CALCULATED, MEASURED, SRC_ACTIVE, UNAVAILABLE, measurement};
use crate::db::{LatencySample, MetricRow};
use crate::linequality::summarize;
use crate::util::{mean, median, round_to};

pub const DEFAULT_TARGETS: &[&str] = &["1.1.1.1"];
pub const HIGH_LATENCY_MS: f64 = 100.0;
pub const HIGH_LOCAL_MS: f64 = 20.0;

/// Destinos externos escritos por el usuario (IP o nombre), separados por comas.
pub fn parse_targets(text: &str) -> Result<Vec<String>, String> {
    let mut out = vec![];
    for raw in text.replace(';', ",").split(',') {
        let t = raw.trim();
        if t.is_empty() {
            continue;
        }
        if t.parse::<IpAddr>().is_err() {
            let ok = t.len() <= 253 && t.split('.').all(|p| !p.is_empty() && p.chars().all(|c| c.is_alphanumeric() || c == '-'));
            if !ok {
                return Err(format!("destino no válido: {t}"));
            }
        }
        out.push(t.to_string());
    }
    out.truncate(8);
    Ok(out)
}

#[derive(Debug, Clone, Serialize)]
pub struct ProbeResult {
    pub measurements: Vec<MetricRow>,
    pub lines: Vec<String>,
}

/// Prueba activa: N pings al router y a cada destino, y una consulta DNS a cada servidor.
pub fn probe(
    gateway: Option<&str>,
    dns_servers: &[String],
    targets: &[String],
    samples: usize,
    ping: &dyn Fn(&str, u64) -> Option<f64>,
    dns_query: &dyn Fn(&str, &str) -> Option<f64>,
) -> ProbeResult {
    let mut ms = vec![];
    let mut lines = vec![];
    let mut hosts: Vec<(String, String, String)> = vec![];
    if let Some(g) = gateway {
        hosts.push(("Router".into(), g.into(), "router".into()));
    }
    hosts.extend(targets.iter().map(|t| (t.clone(), t.clone(), format!("destino:{t}"))));
    for (label, host, metric) in hosts {
        let pings: Vec<Option<f64>> = (0..samples).map(|_| ping(&host, 1000)).collect();
        let q = summarize(&pings);
        let kind = if q.avg_ms.is_some() { CALCULATED } else { UNAVAILABLE };
        ms.push(measurement(&format!("latencia_{metric}"), q.avg_ms, "ms", SRC_ACTIVE, &format!("media de {samples} pings"), kind, 1.0));
        ms.push(measurement(&format!("perdida_{metric}"), Some(q.loss_pct), "%", SRC_ACTIVE, &format!("pings perdidos de {samples}"), CALCULATED, 0.7));
        if q.jitter_ms.is_some() {
            ms.push(measurement(&format!("jitter_{metric}"), q.jitter_ms, "ms", SRC_ACTIVE, "diferencias entre pings", CALCULATED, 0.7));
        }
        let avg = q.avg_ms.map(|v| v.to_string()).unwrap_or_else(|| "sin respuesta".into());
        let jit = q.jitter_ms.map(|j| format!(", jitter {j} ms")).unwrap_or_default();
        lines.push(format!("{label}: {avg} ms, pérdida {} %{jit}", q.loss_pct));
    }
    for server in dns_servers {
        let t = dns_query(server, "www.google.com");
        let mut m = measurement("dns_ms", t, "ms", SRC_ACTIVE, &format!("consulta A a {server}"), if t.is_some() { MEASURED } else { UNAVAILABLE }, 1.0);
        m.device_key = format!("dns:{server}");
        ms.push(m);
        let shown = t.map(|v| v.to_string()).unwrap_or_else(|| "no contesta".into());
        lines.push(format!("DNS {server}: {shown} ms"));
    }
    ProbeResult { measurements: ms, lines }
}

#[derive(Debug, Clone, Serialize)]
pub struct PerfEvent {
    /// microcorte | caida | latencia_alta | perdida | dns
    pub kind: String,
    pub label: &'static str,
    pub start: String,
    pub end: Option<String>,
    /// local | proveedor | dns
    pub scope: String,
    pub scope_label: &'static str,
    pub detail: String,
}

pub fn event_label(kind: &str) -> &'static str {
    match kind {
        "microcorte" => "Microcorte",
        "caida" => "Caída",
        "latencia_alta" => "Latencia elevada",
        "perdida" => "Pérdida de paquetes recurrente",
        "dns" => "Problemas de DNS",
        _ => "Inestable",
    }
}

pub fn scope_label(scope: &str) -> &'static str {
    match scope {
        "local" => "Red local (wifi/router)",
        "proveedor" => "Proveedor de Internet",
        _ => "DNS",
    }
}

fn event(kind: &str, start: &str, end: Option<&str>, scope: &str, detail: String) -> PerfEvent {
    PerfEvent {
        kind: kind.into(),
        label: event_label(kind),
        start: start.into(),
        end: end.map(String::from),
        scope: scope.into(),
        scope_label: scope_label(scope),
        detail,
    }
}

#[derive(Debug, Clone, Serialize, Default)]
pub struct PerfReport {
    pub samples: usize,
    pub availability_internet: Option<f64>,
    pub availability_local: Option<f64>,
    pub latency_avg: Option<f64>,
    pub latency_p95: Option<f64>,
    pub router_avg: Option<f64>,
    pub jitter_avg: Option<f64>,
    pub loss_avg: Option<f64>,
    pub stability: Option<i64>,
    pub events: Vec<PerfEvent>,
    pub dns_avg: Option<f64>,
    pub dns_fail_pct: Option<f64>,
    pub verdict: (String, String),
}

fn verdict(r: &PerfReport) -> (String, String) {
    let pair = |a: &str, b: &str| (a.to_string(), b.to_string());
    if r.samples == 0 {
        return pair("info", "Aún no hay medidas: activa la vigilancia de la conexión.");
    }
    let local = r.events.iter().filter(|e| e.scope == "local").count();
    let isp = r.events.iter().filter(|e| e.scope == "proveedor").count();
    if local > 0 && local >= isp {
        return pair("ojo", "La mayoría de problemas están en tu red local (wifi o router).");
    }
    if isp > 0 {
        return pair("ojo", "La mayoría de problemas parecen del proveedor de Internet (el router respondía).");
    }
    if r.stability.is_some_and(|s| s >= 90) {
        return pair("ok", "Conexión estable en el periodo medido.");
    }
    pair("info", "Sin incidencias destacadas.")
}

/// `samples`: medidas guardadas en orden (una por minuto aprox.). `dns_rows`: filas de la métrica dns_ms.
pub fn analyze(samples: &[LatencySample], dns_rows: &[MetricRow]) -> PerfReport {
    let n = samples.len();
    if n == 0 {
        let mut r = PerfReport::default();
        r.verdict = verdict(&r);
        return r;
    }
    let local_ok: Vec<bool> = samples.iter().map(|s| s.router_ms.is_some()).collect();
    let inet_ok: Vec<bool> = samples.iter().map(|s| s.internet_ms.is_some()).collect();
    let i_ms: Vec<f64> = samples.iter().filter_map(|s| s.internet_ms).collect();
    let r_ms: Vec<f64> = samples.iter().filter_map(|s| s.router_ms).collect();
    let jit: Vec<f64> = samples.iter().filter_map(|s| s.jitter_ms).collect();
    let loss: Vec<f64> = samples.iter().filter_map(|s| s.loss_pct).collect();
    let mut events = vec![];

    // Caídas y microcortes: tramos seguidos sin respuesta. 1 muestra (≈1 min) = microcorte.
    let mut runs = |flags: &[bool], scope: &str| {
        let mut i = 0;
        while i < n {
            if flags[i] {
                i += 1;
                continue;
            }
            let mut j = i;
            while j < n && !flags[j] {
                j += 1;
            }
            let len = j - i;
            let kind = if len == 1 { "microcorte" } else { "caida" };
            events.push(event(kind, &samples[i].at, samples.get(j).map(|s| s.at.as_str()), scope, format!("{len} comprobación(es) seguidas sin respuesta")));
            i = j;
        }
    };
    runs(&local_ok, "local");
    let isp_flags: Vec<bool> = (0..n).map(|k| inet_ok[k] || !local_ok[k]).collect();
    runs(&isp_flags, "proveedor");

    // Latencia elevada sostenida (3 o más medidas seguidas por encima del umbral).
    let mut streak: Vec<&LatencySample> = vec![];
    for s in samples.iter().map(Some).chain(std::iter::once(None)) {
        if let Some(s) = s.filter(|s| s.internet_ms.is_some_and(|v| v > HIGH_LATENCY_MS)) {
            streak.push(s);
            continue;
        }
        if streak.len() >= 3 {
            let routers: Vec<f64> = streak.iter().filter_map(|x| x.router_ms).collect();
            let local_high = median(&routers).unwrap_or(0.0) > HIGH_LOCAL_MS;
            let detail = format!(
                "{} medidas por encima de {HIGH_LATENCY_MS} ms{}",
                streak.len(),
                if local_high { " (el router también tardaba)" } else { "" }
            );
            let last = streak.last().map(|s| s.at.as_str());
            events.push(event("latencia_alta", &streak[0].at, last, if local_high { "local" } else { "proveedor" }, detail));
        }
        streak.clear();
    }

    // Pérdida recurrente: más del 20 % de las comprobaciones con pérdida.
    let lossy: Vec<&LatencySample> = samples.iter().filter(|s| s.loss_pct.is_some_and(|l| l > 0.0)).collect();
    if !loss.is_empty() && lossy.len() as f64 / loss.len() as f64 > 0.2 {
        events.push(event(
            "perdida",
            &lossy[0].at,
            lossy.last().map(|s| s.at.as_str()),
            "proveedor",
            format!("{} de {} comprobaciones con paquetes perdidos", lossy.len(), loss.len()),
        ));
    }

    let (mut dns_avg, mut dns_fail) = (None, None);
    if !dns_rows.is_empty() {
        let vals: Vec<f64> = dns_rows.iter().filter_map(|r| r.value).collect();
        dns_avg = mean(&vals).map(|v| round_to(v, 1));
        let fail = round_to(100.0 * (dns_rows.len() - vals.len()) as f64 / dns_rows.len() as f64, 1);
        dns_fail = Some(fail);
        if fail > 10.0 || dns_avg.unwrap_or(0.0) > 200.0 {
            let avg = dns_avg.map(|v| v.to_string()).unwrap_or_else(|| "—".into());
            events.push(event("dns", &dns_rows[0].at, dns_rows.last().map(|r| r.at.as_str()), "dns", format!("DNS: {fail} % sin respuesta, media {avg} ms")));
        }
    }

    let pct = |flags: &[bool]| round_to(100.0 * flags.iter().filter(|f| **f).count() as f64 / n as f64, 2);
    let avail_i = pct(&inet_ok);
    let jitter_avg = mean(&jit).map(|v| round_to(v, 1));
    let loss_avg = mean(&loss).map(|v| round_to(v, 2));
    let micro = events.iter().filter(|e| e.kind == "microcorte").count() as f64;
    let stability = (avail_i - jitter_avg.unwrap_or(0.0) * 0.5 - loss_avg.unwrap_or(0.0) * 2.0 - 5.0 * micro).clamp(0.0, 100.0).round() as i64;
    let mut r = PerfReport {
        samples: n,
        availability_internet: Some(avail_i),
        availability_local: Some(pct(&local_ok)),
        latency_avg: mean(&i_ms).map(|v| round_to(v, 1)),
        latency_p95: crate::analytics::p95(&i_ms).map(|v| round_to(v, 1)),
        router_avg: mean(&r_ms).map(|v| round_to(v, 1)),
        jitter_avg,
        loss_avg,
        stability: Some(stability),
        events,
        dns_avg,
        dns_fail_pct: dns_fail,
        verdict: (String::new(), String::new()),
    };
    r.verdict = verdict(&r);
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    fn s(at: u32, router: Option<f64>, inet: Option<f64>) -> LatencySample {
        LatencySample { at: format!("2026-01-01T10:{at:02}:00"), router_ms: router, internet_ms: inet, loss_pct: Some(0.0), jitter_ms: Some(1.0) }
    }

    #[test]
    fn targets() {
        assert_eq!(parse_targets("1.1.1.1; example.com, ").unwrap(), vec!["1.1.1.1", "example.com"]);
        assert!(parse_targets("mal nombre").is_err());
    }

    #[test]
    fn detects_cuts_by_scope() {
        let samples = vec![
            s(0, Some(2.0), Some(10.0)),
            s(1, None, None),          // microcorte local
            s(2, Some(2.0), Some(10.0)),
            s(3, Some(2.0), None),     // caída del proveedor (2 seguidas)
            s(4, Some(2.0), None),
            s(5, Some(2.0), Some(10.0)),
        ];
        let r = analyze(&samples, &[]);
        assert_eq!(r.samples, 6);
        assert!(r.events.iter().any(|e| e.kind == "microcorte" && e.scope == "local"));
        assert!(r.events.iter().any(|e| e.kind == "caida" && e.scope == "proveedor"));
        assert_eq!(r.availability_local, Some(83.33));
        assert_eq!(r.verdict.0, "ojo");
    }

    #[test]
    fn high_latency_streak() {
        let samples: Vec<_> = (0..5).map(|i| s(i, Some(2.0), Some(150.0))).collect();
        let r = analyze(&samples, &[]);
        let e = r.events.iter().find(|e| e.kind == "latencia_alta").unwrap();
        assert_eq!(e.scope, "proveedor");
        assert!(analyze(&[], &[]).verdict.1.contains("Aún no hay medidas"));
    }

    #[test]
    fn probe_with_fakes() {
        let ping = |h: &str, _: u64| if h == "1.1.1.1" { Some(10.0) } else { None };
        let dns = |_: &str, _: &str| Some(20.0);
        let r = probe(Some("192.168.1.1"), &["192.168.1.1".into()], &["1.1.1.1".into()], 3, &ping, &dns);
        assert_eq!(r.lines.len(), 3);
        assert!(r.lines[0].contains("sin respuesta"));
        assert!(r.measurements.iter().any(|m| m.metric == "dns_ms" && m.device_key == "dns:192.168.1.1"));
    }
}
