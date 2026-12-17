//! Device Intelligence: perfil de actividad, tiempo conectado, sesiones, comparación con su
//! comportamiento habitual y sistema operativo estimado (solo cuando hay pruebas).
//!
//! Todo sale de los escaneos guardados: un aparato «está» en un escaneo si respondió. El tiempo
//! conectado y las sesiones son ESTIMACIONES: entre dos escaneos no se sabe qué pasó, así que se
//! supone que siguió conectado si el hueco es menor que 3 intervalos de escaneo.

use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

use chrono::{Datelike, Local, NaiveDateTime, Timelike};
use regex::Regex;
use serde::Serialize;

use crate::db::StoredDevice;
use crate::util::{median, parse_iso};

pub type Timeline = [(String, HashSet<String>)];

#[derive(Debug, Clone, Serialize)]
pub struct Session {
    pub start: String,
    pub end: String,
    pub minutes: f64,
}

#[derive(Debug, Clone, Serialize)]
pub struct OsGuess {
    pub name: String,
    pub confidence: f64,
    pub evidence: Vec<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct DeviceProfile {
    pub key: String,
    pub scans_total: usize,
    pub scans_seen: usize,
    pub hours: [u32; 24],
    pub weekdays: [u32; 7],
    pub sessions: Vec<Session>,
    pub connected_minutes: f64,
    pub first_seen: Option<String>,
    pub last_seen: Option<String>,
    pub os: Option<OsGuess>,
    pub presence_pct: f64,
    pub usual_hours: Vec<usize>,
    pub pattern_text: String,
}

fn ts(at: &str) -> Option<NaiveDateTime> {
    parse_iso(at)
}

fn minutes_between(a: NaiveDateTime, b: NaiveDateTime) -> f64 {
    (b - a).num_seconds() as f64 / 60.0
}

fn iso(t: NaiveDateTime) -> String {
    t.format("%Y-%m-%dT%H:%M:%S").to_string()
}

/// Minutos típicos entre escaneos (mediana).
pub fn typical_interval(timeline: &Timeline) -> f64 {
    let t: Vec<NaiveDateTime> = timeline.iter().filter_map(|(at, _)| ts(at)).collect();
    let gaps: Vec<f64> = t.windows(2).filter(|w| w[1] > w[0]).map(|w| minutes_between(w[0], w[1])).collect();
    median(&gaps).unwrap_or(5.0)
}

pub fn sessions_for(key: &str, timeline: &Timeline, gap_minutes: Option<f64>) -> Vec<Session> {
    let gap = gap_minutes.unwrap_or_else(|| (3.0 * typical_interval(timeline)).max(5.0));
    let mut out = vec![];
    let mut cur: Option<(NaiveDateTime, NaiveDateTime)> = None;
    let push = |out: &mut Vec<Session>, (a, b): (NaiveDateTime, NaiveDateTime)| {
        out.push(Session { start: iso(a), end: iso(b), minutes: minutes_between(a, b) })
    };
    for (at, keys) in timeline {
        if !keys.contains(key) {
            continue;
        }
        let Some(t) = ts(at) else { continue };
        match cur {
            Some((start, end)) if minutes_between(end, t) <= gap => cur = Some((start, t)),
            Some(c) => {
                push(&mut out, c);
                cur = Some((t, t));
            }
            None => cur = Some((t, t)),
        }
    }
    if let Some(c) = cur {
        push(&mut out, c);
    }
    out
}

fn usual_hours(hours: &[u32; 24]) -> Vec<usize> {
    let top = *hours.iter().max().unwrap_or(&0);
    if top == 0 {
        return vec![];
    }
    (0..24).filter(|&h| hours[h] as f64 >= top as f64 / 2.0).collect()
}

fn pattern_text(seen: usize, presence: f64, hrs: &[usize]) -> String {
    if seen < 5 {
        return "Aún no hay datos suficientes para saber su horario habitual.".into();
    }
    if presence >= 90.0 {
        return "Siempre conectado (posiblemente un aparato fijo: router, televisor, enchufe…).".into();
    }
    if hrs.is_empty() {
        return "Sin un horario claro.".into();
    }
    let list: Vec<String> = hrs.iter().take(8).map(|h| format!("{h}:00")).collect();
    format!("Suele estar conectado hacia las {}{}.", list.join(", "), if hrs.len() > 8 { "…" } else { "" })
}

pub fn profile(key: &str, timeline: &Timeline, device: Option<&StoredDevice>) -> DeviceProfile {
    let mut hours = [0u32; 24];
    let mut weekdays = [0u32; 7];
    let mut seen_at: Vec<&str> = vec![];
    for (at, keys) in timeline {
        if keys.contains(key)
            && let Some(t) = ts(at)
        {
            hours[t.hour() as usize] += 1;
            weekdays[t.weekday().num_days_from_monday() as usize] += 1;
            seen_at.push(at);
        }
    }
    let sessions = sessions_for(key, timeline, None);
    let interval = typical_interval(timeline);
    // una sesión de un solo escaneo cuenta como un intervalo de escaneo
    let minutes: f64 = sessions.iter().map(|s| s.minutes.max(interval)).sum();
    let total = timeline.len();
    let presence = if total > 0 { (1000.0 * seen_at.len() as f64 / total as f64).round() / 10.0 } else { 0.0 };
    let usual = usual_hours(&hours);
    DeviceProfile {
        key: key.into(),
        scans_total: total,
        scans_seen: seen_at.len(),
        hours,
        weekdays,
        sessions,
        connected_minutes: (minutes * 10.0).round() / 10.0,
        first_seen: seen_at.first().map(|s| s.to_string()),
        last_seen: seen_at.last().map(|s| s.to_string()),
        os: device.map(estimate_os),
        presence_pct: presence,
        pattern_text: pattern_text(seen_at.len(), presence, &usual),
        usual_hours: usual,
    }
}

// --------------------------------------------------------------------------- comparación con lo habitual
#[derive(Debug, Clone, Serialize)]
pub struct Deviation {
    pub key: String,
    pub title: String,
    pub evidence: serde_json::Value,
    pub reason: String,
    pub confidence: f64,
}

/// ¿Está conectado a una hora en la que casi nunca lo está? Solo con historial suficiente.
pub fn unusual_now(p: &DeviceProfile, now: Option<NaiveDateTime>, min_seen: usize) -> Option<Deviation> {
    let now = now.unwrap_or_else(|| Local::now().naive_local());
    if p.scans_seen < min_seen || p.presence_pct >= 90.0 {
        return None;
    }
    let h = now.hour() as usize;
    if p.hours[h] as f64 / p.scans_seen as f64 > 0.01 {
        return None;
    }
    Some(Deviation {
        key: p.key.clone(),
        title: "Conectado a una hora poco habitual".into(),
        evidence: serde_json::json!({"hora": format!("{h}:00"), "veces_vista_a_esa_hora": p.hours[h],
                                     "escaneos_en_que_se_vio": p.scans_seen}),
        reason: "En su historial casi nunca aparece a esta hora.".into(),
        confidence: ((0.4 + p.scans_seen as f64 / 400.0).min(0.9) * 100.0).round() / 100.0,
    })
}

// --------------------------------------------------------------------------- sistema operativo con pruebas
static HOST_RULES: LazyLock<Vec<(Regex, &str, f64, &str)>> = LazyLock::new(|| {
    [
        (r"^(desktop|laptop)-[a-z0-9]{6,}", "Windows", 0.7, "nombre con el formato por defecto de Windows"),
        (r"^android[-_]", "Android", 0.75, "nombre con el formato por defecto de Android"),
        (r"(iphone|ipad)", "iOS / iPadOS", 0.75, "el nombre contiene iPhone/iPad"),
        (r"(macbook|imac|mac-?mini|-mbp)", "macOS", 0.7, "el nombre indica un Mac"),
        (r"(raspberrypi|ubuntu|debian|fedora)", "Linux", 0.6, "el nombre indica una distribución Linux"),
        (r"(galaxy|redmi|xiaomi|pixel|oneplus|huawei)", "Android", 0.55, "el nombre indica un móvil Android"),
    ]
    .into_iter()
    .map(|(p, n, c, w)| (Regex::new(p).unwrap(), n, c, w))
    .collect()
});

const PORT_RULES: &[(&[u16], &str, f64, &str)] = &[
    (&[135, 445, 3389], "Windows", 0.55, "puertos típicos de Windows abiertos"),
    (&[62078], "iOS / iPadOS", 0.6, "puerto de sincronización de Apple (62078) abierto"),
    (&[548], "macOS", 0.45, "puerto AFP (548) abierto"),
    (&[22], "Linux / Unix", 0.3, "SSH (22) abierto"),
];

/// Solo afirma algo si hay pruebas; si no, «Desconocido». Las pruebas se suman por sistema.
pub fn estimate_os(d: &StoredDevice) -> OsGuess {
    // (sistema, confianza, motivo) en el orden en que aparecen las pruebas
    let mut votes: Vec<(String, f64, String)> = vec![];
    let host = d.hostname.clone().unwrap_or_default().to_lowercase();
    if !host.is_empty() {
        for (re, name, conf, why) in HOST_RULES.iter() {
            if re.is_match(&host) {
                votes.push((name.to_string(), *conf, format!("{why} («{}»)", d.hostname.as_deref().unwrap_or(""))));
            }
        }
    }
    let ports: HashSet<u16> = d.open_ports.clone().unwrap_or_default().into_iter().collect();
    for (needed, name, conf, why) in PORT_RULES {
        if needed.iter().any(|p| ports.contains(p)) {
            votes.push((name.to_string(), *conf, why.to_string()));
        }
    }
    if d.vendor.clone().unwrap_or_default().to_lowercase().contains("apple") {
        let mut apple: Vec<String> = vec![];
        for (n, _, _) in &votes {
            if matches!(n.as_str(), "iOS / iPadOS" | "macOS") && !apple.contains(n) {
                apple.push(n.clone());
            }
        }
        if apple.is_empty() {
            votes.push(("Apple (iOS o macOS)".into(), 0.5, "fabricante de la tarjeta: Apple".into()));
        }
        for n in apple {
            votes.push((n, 0.3, "fabricante de la tarjeta: Apple".into()));
        }
    }
    if votes.is_empty() {
        let mut why = vec!["No hay nombre, puertos ni fabricante que lo indiquen.".to_string()];
        if d.private_mac() {
            why.push("Usa una dirección MAC aleatoria (privada), habitual en móviles modernos.".into());
        }
        return OsGuess { name: "Desconocido".into(), confidence: 0.0, evidence: why };
    }
    // las pruebas de un mismo sistema se combinan: 1 - (1-a)(1-b)…
    let mut order: Vec<String> = vec![];
    let mut total: HashMap<String, f64> = HashMap::new();
    for (n, c, _) in &votes {
        if !total.contains_key(n) {
            order.push(n.clone());
        }
        let v = total.entry(n.clone()).or_insert(0.0);
        *v = 1.0 - (1.0 - *v) * (1.0 - c);
    }
    // como max() de Python: el primero que llegó al valor más alto
    let mut best = order[0].clone();
    for n in &order {
        if total[n] > total[&best] {
            best = n.clone();
        }
    }
    let evidence = votes.iter().filter(|(n, _, _)| *n == best).map(|(_, _, w)| w.clone()).collect();
    OsGuess { confidence: (total[&best] * 100.0).round() / 100.0, evidence, name: best }
}

pub fn connected_text(minutes: f64) -> String {
    if minutes < 60.0 {
        return format!("≈{} min", minutes as i64);
    }
    let h = minutes / 60.0;
    if h < 48.0 { format!("≈{h:.1} h") } else { format!("≈{:.1} días", h / 24.0) }
}

/// Aparatos con más tiempo conectado (estimado) en el periodo.
pub fn top_devices(timeline: &Timeline, limit: usize) -> Vec<(String, f64)> {
    let mut counts: HashMap<&String, usize> = HashMap::new();
    for (_, ks) in timeline {
        for k in ks {
            *counts.entry(k).or_default() += 1;
        }
    }
    let mut keys: Vec<(&String, usize)> = counts.into_iter().collect();
    keys.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(b.0)));
    let mut out: Vec<(String, f64)> =
        keys.into_iter().take(60).map(|(k, _)| (k.clone(), profile(k, timeline, None).connected_minutes)).collect();
    out.sort_by(|a, b| b.1.total_cmp(&a.1));
    out.truncate(limit);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tl(points: &[(&str, &[&str])]) -> Vec<(String, HashSet<String>)> {
        points.iter().map(|(at, ks)| (at.to_string(), ks.iter().map(|k| k.to_string()).collect())).collect()
    }

    #[test]
    fn sesiones_y_tiempo() {
        let t = tl(&[
            ("2026-01-05T10:00:00", &["a"]),
            ("2026-01-05T10:05:00", &["a"]),
            ("2026-01-05T10:10:00", &[]),
            ("2026-01-05T10:15:00", &[]),
            ("2026-01-05T10:20:00", &[]),
            ("2026-01-05T10:25:00", &["a"]),
        ]);
        assert_eq!(typical_interval(&t), 5.0);
        let s = sessions_for("a", &t, None);
        assert_eq!(s.len(), 2);
        let p = profile("a", &t, None);
        assert_eq!(p.scans_seen, 3);
        assert_eq!(p.connected_minutes, 10.0); // 5 min + una sesión suelta de 5
        assert_eq!(p.presence_pct, 50.0);
        assert_eq!(p.hours[10], 3);
        assert_eq!(p.weekdays[0], 3); // lunes
        assert_eq!(connected_text(90.0), "≈1.5 h");
        assert_eq!(top_devices(&t, 5)[0].0, "a");
    }

    #[test]
    fn sistema_con_pruebas() {
        let d = StoredDevice {
            hostname: Some("DESKTOP-ABC1234".into()),
            open_ports: Some(vec![445]),
            ..Default::default()
        };
        let g = estimate_os(&d);
        assert_eq!(g.name, "Windows");
        assert_eq!(g.confidence, 0.87);
        assert_eq!(g.evidence.len(), 2);
        let apple = StoredDevice { vendor: Some("Apple, Inc.".into()), ..Default::default() };
        assert_eq!(estimate_os(&apple).name, "Apple (iOS o macOS)");
        assert_eq!(estimate_os(&StoredDevice::default()).name, "Desconocido");
    }
}
