//! Motor de métricas: un único sitio por donde pasan todas las mediciones, con su procedencia.
//!
//! Cada medición lleva valor, fecha, aparato (si aplica), fuente, método, fiabilidad (0-1), unidad
//! y tipo de dato: medido, calculado, estimado o no disponible (que nunca se rellena).

use std::collections::BTreeMap;

use serde::Serialize;

use crate::db::{MetricRow, Result, Store};
use crate::monitor::ConnState;
use crate::util::{iso_hours_ago, mean, now_iso, parse_iso, round_to};

pub const MEASURED: &str = "medido";
pub const CALCULATED: &str = "calculado";
pub const ESTIMATED: &str = "estimado";
pub const UNAVAILABLE: &str = "no_disponible";

pub const SRC_SCAN: &str = "escaneo";
pub const SRC_PING: &str = "ping";
pub const SRC_ROUTER: &str = "router";
pub const SRC_GATEWAY: &str = "gateway";
pub const SRC_LOCAL: &str = "este_equipo";
pub const SRC_ACTIVE: &str = "prueba_activa";

pub fn kind_label(kind: &str) -> &'static str {
    match kind {
        MEASURED => "Medido",
        CALCULATED => "Calculado",
        ESTIMATED => "Estimado",
        _ => "No disponible",
    }
}

pub fn source_label(src: &str) -> &'static str {
    match src {
        SRC_SCAN => "Escaneo ARP/ping",
        SRC_PING => "Ping periódico",
        SRC_ROUTER => "Router (UPnP)",
        SRC_GATEWAY => "WifiQuién Gateway",
        SRC_LOCAL => "Tarjeta de red de este equipo",
        SRC_ACTIVE => "Prueba activa",
        _ => "Otra fuente",
    }
}

/// Crea una medición con fecha de ahora.
pub fn measurement(metric: &str, value: Option<f64>, unit: &str, source: &str, method: &str, kind: &str, reliability: f64) -> MetricRow {
    MetricRow {
        at: now_iso(),
        metric: metric.into(),
        value: if kind == UNAVAILABLE { None } else { value },
        unit: unit.into(),
        device_key: String::new(),
        source: source.into(),
        method: method.into(),
        kind: kind.into(),
        reliability: reliability.clamp(0.0, 1.0),
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct Summary {
    pub metric: String,
    pub unit: String,
    pub n: usize,
    pub avg: Option<f64>,
    pub vmin: Option<f64>,
    pub vmax: Option<f64>,
    pub p95: Option<f64>,
    pub kind: String,
    pub sources: Vec<String>,
}

pub fn p95(values: &[f64]) -> Option<f64> {
    if values.is_empty() {
        return None;
    }
    let mut v = values.to_vec();
    v.sort_by(|a, b| a.total_cmp(b));
    let idx = (0.95 * (v.len() - 1) as f64).round() as usize;
    Some(v[idx.min(v.len() - 1)])
}

pub fn summarize(rows: &[MetricRow]) -> Option<Summary> {
    let first = rows.first()?;
    let vals: Vec<f64> = rows.iter().filter_map(|r| r.value).collect();
    let kinds: std::collections::BTreeSet<&str> = rows.iter().map(|r| r.kind.as_str()).collect();
    let kind = if kinds.len() == 1 && kinds.contains(MEASURED) {
        MEASURED
    } else if kinds.contains(ESTIMATED) {
        ESTIMATED
    } else {
        CALCULATED
    };
    let sources: std::collections::BTreeSet<String> = rows.iter().map(|r| r.source.clone()).collect();
    Some(Summary {
        metric: first.metric.clone(),
        unit: first.unit.clone(),
        n: vals.len(),
        avg: mean(&vals).map(|v| round_to(v, 2)),
        vmin: vals.iter().copied().reduce(f64::min),
        vmax: vals.iter().copied().reduce(f64::max),
        p95: p95(&vals),
        kind: kind.into(),
        sources: sources.into_iter().collect(),
    })
}

/// Acceso a las métricas de una red.
pub struct Engine<'a> {
    pub store: &'a Store,
    pub network: &'a str,
}

impl<'a> Engine<'a> {
    pub fn new(store: &'a Store, network: &'a str) -> Self {
        Self { store, network }
    }

    pub fn record(&self, items: &[MetricRow]) -> Result<usize> {
        let keep: Vec<MetricRow> = items.iter().filter(|m| m.kind != UNAVAILABLE).cloned().collect();
        self.store.add_metrics(self.network, &keep)
    }

    pub fn series(&self, metric: &str, hours: f64, device_key: Option<&str>) -> Result<Vec<MetricRow>> {
        self.store.metric_rows(self.network, metric, &iso_hours_ago(hours), device_key)
    }

    pub fn summary(&self, metric: &str, hours: f64) -> Result<Option<Summary>> {
        Ok(summarize(&self.series(metric, hours, None)?))
    }

    /// Agrupa por intervalos (para gráficas). Solo con datos reales: los huecos quedan vacíos.
    pub fn bucketed(&self, metric: &str, hours: f64, bucket_minutes: u32, agg: &str) -> Result<Vec<(String, f64)>> {
        let mut groups: BTreeMap<String, Vec<f64>> = BTreeMap::new();
        for r in self.series(metric, hours, None)? {
            let (Some(v), Some(dt)) = (r.value, parse_iso(&r.at)) else { continue };
            let minute = (chrono::Timelike::hour(&dt) * 60 + chrono::Timelike::minute(&dt)) / bucket_minutes * bucket_minutes;
            let key = format!("{}T{:02}:{:02}", dt.format("%Y-%m-%d"), minute / 60, minute % 60);
            groups.entry(key).or_default().push(v);
        }
        Ok(groups
            .into_iter()
            .map(|(k, v)| {
                let x = match agg {
                    "sum" => v.iter().sum(),
                    "max" => v.iter().copied().fold(f64::MIN, f64::max),
                    _ => mean(&v).unwrap_or(0.0),
                };
                (k, round_to(x, 2))
            })
            .collect())
    }
}

/// Convierte la última comprobación de conexión en mediciones.
pub fn latency_measurements(s: &ConnState) -> Vec<MetricRow> {
    let b = |ok: bool| Some(if ok { 1.0 } else { 0.0 });
    let mut out = vec![
        measurement("disponible_red", b(s.router_ok), "bool", SRC_PING, "ping al router", MEASURED, 1.0),
        measurement("disponible_internet", b(s.internet_ok), "bool", SRC_PING, "ping a 1.1.1.1", MEASURED, 1.0),
    ];
    if s.router_ms.is_some() {
        out.push(measurement("latencia_router", s.router_ms, "ms", SRC_PING, "ping ICMP al router", MEASURED, 1.0));
    }
    if s.internet_ms.is_some() {
        out.push(measurement("latencia_internet", s.internet_ms, "ms", SRC_PING, "media de 4 pings a 1.1.1.1", CALCULATED, 1.0));
    }
    if s.loss_pct.is_some() {
        out.push(measurement("perdida", s.loss_pct, "%", SRC_PING, "pings perdidos de 4", CALCULATED, 0.6));
    }
    if s.jitter_ms.is_some() {
        out.push(measurement("jitter", s.jitter_ms, "ms", SRC_PING, "media de diferencias entre pings", CALCULATED, 0.6));
    }
    out
}

/// Aparatos conectados en un escaneo (total y desconocidos) y presencia de cada uno.
pub fn scan_measurements(devices: &[crate::db::StoredDevice]) -> Vec<MetricRow> {
    let unknown = devices.iter().filter(|d| !d.known && !d.trusted()).count();
    let mut out = vec![
        measurement("aparatos", Some(devices.len() as f64), "aparatos", SRC_SCAN, "barrido ping + tabla ARP", MEASURED, 1.0),
        measurement("desconocidos", Some(unknown as f64), "aparatos", SRC_SCAN, "sin marcar como conocidos", MEASURED, 1.0),
    ];
    for d in devices {
        let mut m = measurement("presente", Some(1.0), "bool", SRC_SCAN, "respondió al escaneo", MEASURED, 1.0);
        m.device_key = d.key.clone();
        out.push(m);
    }
    out
}

/// Velocidad de un intervalo de tráfico como medición.
pub fn traffic_measurements(scope: &str, down_bps: f64, up_bps: f64, source: &str) -> Vec<MetricRow> {
    let method = match scope {
        "internet" => "contadores WAN del router (UPnP)",
        "equipo" => "contadores de la tarjeta de red",
        _ => "contadores del gateway",
    };
    vec![
        measurement(&format!("bajada_{scope}"), Some(down_bps), "bit/s", source, method, CALCULATED, 1.0),
        measurement(&format!("subida_{scope}"), Some(up_bps), "bit/s", source, method, CALCULATED, 1.0),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn percentiles_and_summary() {
        assert_eq!(p95(&[1.0, 2.0, 3.0, 4.0, 100.0]), Some(100.0));
        assert_eq!(p95(&[]), None);
        let rows = vec![
            measurement("x", Some(1.0), "ms", SRC_PING, "m", MEASURED, 1.0),
            measurement("x", Some(3.0), "ms", SRC_PING, "m", CALCULATED, 1.0),
        ];
        let s = summarize(&rows).unwrap();
        assert_eq!((s.n, s.avg, s.kind.as_str()), (2, Some(2.0), CALCULATED));
        let gone = measurement("x", Some(5.0), "ms", "ninguna", "m", UNAVAILABLE, 2.0);
        assert_eq!((gone.value, gone.reliability), (None, 1.0));
    }

    #[test]
    fn engine_records_and_buckets() {
        let store = Store::in_memory().unwrap();
        let e = Engine::new(&store, "192.168.1.0/24");
        let s = ConnState::new(Some(2.0), &[Some(10.0), Some(12.0)]);
        assert_eq!(e.record(&latency_measurements(&s)).unwrap(), 6);
        assert_eq!(e.bucketed("latencia_router", 1.0, 60, "avg").unwrap().len(), 1);
        assert_eq!(e.summary("latencia_internet", 1.0).unwrap().unwrap().avg, Some(11.0));
    }
}
