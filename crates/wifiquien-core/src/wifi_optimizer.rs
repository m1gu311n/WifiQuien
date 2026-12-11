//! Optimizador del wifi y mapa de cobertura por habitaciones.
//!
//! Optimizador: puntúa la ocupación de cada canal con las redes vecinas que ve este equipo (pesa
//! más cuanto más fuerte se oye y, en 2,4 GHz, también estorba a los canales solapados ±4).
//! Recomienda el canal más libre de cada banda. WifiQuién NO cambia el canal del router: te dice
//! cuál poner y, después de que lo cambies, compara una medición «antes» con otra «después».
//!
//! Mapa de cobertura: vas por la casa con el portátil y en cada sitio pulsas «Medir aquí».

use std::collections::{BTreeMap, HashSet};

use serde::{Deserialize, Serialize};

use crate::util::{mean, now_iso, round_to};
use crate::wifi::{Neighbor, WifiStatus};

pub const CHANNELS_24: [u32; 3] = [1, 6, 11];
pub const CHANNELS_5: [u32; 24] =
    [36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 149, 153, 157, 161, 165];

/// Canales con radar (DFS): pueden tardar en arrancar o cambiar solos.
fn is_dfs(ch: u32) -> bool {
    (52..145).contains(&ch)
}

fn weight(signal: Option<u32>) -> f64 {
    0.2 + signal.unwrap_or(50).min(100) as f64 / 100.0 // una red que se oye fuerte estorba más
}

/// Ocupación estimada de cada canal (sin contar tus propios puntos de acceso).
pub fn channel_load(neighbors: &[Neighbor], own_bssids: &HashSet<String>) -> BTreeMap<u32, f64> {
    let own: HashSet<String> = own_bssids.iter().map(|b| b.to_lowercase()).collect();
    let mut load: BTreeMap<u32, f64> = BTreeMap::new();
    for n in neighbors {
        let Some(ch) = n.channel.filter(|c| *c > 0) else { continue };
        if n.bssid.as_ref().is_some_and(|b| own.contains(&b.to_lowercase())) {
            continue;
        }
        let w = weight(n.signal);
        if ch <= 14 {
            for c in 1..14u32 {
                let overlap = (5.0 - (c as f64 - ch as f64).abs()).max(0.0) / 5.0; // solape de 20 MHz
                if overlap > 0.0 {
                    *load.entry(c).or_default() += w * overlap;
                }
            }
        } else {
            *load.entry(ch).or_default() += w;
        }
    }
    load.into_iter().map(|(k, v)| (k, round_to(v, 2))).collect()
}

#[derive(Debug, Clone, Serialize)]
pub struct Recommendation {
    pub band: String,
    pub current: Option<u32>,
    pub best: u32,
    pub current_load: Option<f64>,
    pub best_load: f64,
    pub worth_it: bool,
    pub reason: String,
}

pub fn recommend(st: &WifiStatus, own_bssids: &HashSet<String>, allow_dfs: bool) -> Vec<Recommendation> {
    let load = channel_load(&st.neighbors, own_bssids);
    let at = |c: u32| load.get(&c).copied().unwrap_or(0.0);
    let five: Vec<u32> = CHANNELS_5.iter().copied().filter(|c| allow_dfs || !is_dfs(*c)).collect();
    [("2,4 GHz", CHANNELS_24.to_vec()), ("5 GHz", five)]
        .into_iter()
        .map(|(band, chans)| {
            let best = *chans.iter().min_by(|a, b| at(**a).total_cmp(&at(**b)).then(a.cmp(b))).unwrap();
            let current = st.channel.filter(|c| (*c <= 14) == (band == "2,4 GHz"));
            let current_load = current.map(at);
            let worth = current.is_some_and(|c| c != best && current_load.unwrap_or(0.0) - at(best) >= 0.5);
            let reason = match current {
                None => "No estás conectado en esta banda: es el canal más libre por si la configuras.".to_string(),
                Some(_) if !worth => "Tu canal actual ya está entre los más libres: no merece la pena cambiarlo.".to_string(),
                Some(c) => format!(
                    "El canal {best} está bastante más libre que el {c} (ocupación {} frente a {}).",
                    at(best),
                    current_load.unwrap_or(0.0)
                ),
            };
            Recommendation { band: band.into(), current, best, current_load, best_load: at(best), worth_it: worth, reason }
        })
        .collect()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Snapshot {
    pub at: String,
    pub channel: Option<u32>,
    pub signal: Option<u32>,
    pub rx_mbps: Option<u32>,
    pub router_ms: Option<f64>,
    pub load: Option<f64>,
}

pub fn snapshot(st: &WifiStatus, router_ms: Option<f64>, own_bssids: &HashSet<String>) -> Snapshot {
    let load = st.channel.map(|c| channel_load(&st.neighbors, own_bssids).get(&c).copied().unwrap_or(0.0));
    Snapshot { at: now_iso(), channel: st.channel, signal: st.signal, rx_mbps: st.rx_mbps, router_ms, load }
}

/// [(qué, veredicto)] comparando dos mediciones reales.
pub fn compare(before: &Snapshot, after: &Snapshot) -> Vec<(String, String)> {
    fn diff(out: &mut Vec<(String, String)>, name: &str, a: Option<f64>, b: Option<f64>, better_high: bool, unit: &str) {
        let (Some(a), Some(b)) = (a, b) else {
            out.push((name.into(), "sin datos para comparar".into()));
            return;
        };
        let d = b - a;
        let good = if better_high { d > 0.0 } else { d < 0.0 };
        let word = if good { "mejor" } else if d == 0.0 { "igual" } else { "peor" };
        let fmt = |x: f64| if x.fract() == 0.0 { format!("{x:.0}") } else { format!("{x}") };
        out.push((name.into(), format!("{}{unit} → {}{unit} ({word})", fmt(a), fmt(b))));
    }
    let show = |c: Option<u32>| c.map(|v| v.to_string()).unwrap_or_else(|| "None".into());
    let mut out = vec![("Canal".to_string(), format!("{} → {}", show(before.channel), show(after.channel)))];
    let f = |x: Option<u32>| x.map(f64::from);
    diff(&mut out, "Señal", f(before.signal), f(after.signal), true, " %");
    diff(&mut out, "Velocidad de enlace", f(before.rx_mbps), f(after.rx_mbps), true, " Mbit/s");
    diff(&mut out, "Latencia al router", before.router_ms, after.router_ms, false, " ms");
    diff(&mut out, "Ocupación del canal", before.load, after.load, false, "");
    out
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SurveyPoint {
    pub place: String,
    pub at: String,
    pub signal: Option<u32>,
    pub rx_mbps: Option<u32>,
    pub router_ms: Option<f64>,
    pub band: Option<String>,
    pub bssid: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct PlaceSummary {
    pub place: String,
    pub signal: Option<i64>,
    pub router_ms: Option<f64>,
    pub count: usize,
    pub level: &'static str,
}

#[derive(Debug, Clone, Default, Serialize)]
pub struct Survey {
    pub points: Vec<SurveyPoint>,
}

impl Survey {
    pub fn add(&mut self, place: &str, st: &WifiStatus, router_ms: Option<f64>) -> Result<SurveyPoint, String> {
        let place: String = place.trim().chars().take(40).collect();
        if place.is_empty() {
            return Err("Escribe el nombre del sitio (por ejemplo «Salón»).".into());
        }
        let p = SurveyPoint {
            place,
            at: now_iso(),
            signal: st.signal,
            rx_mbps: st.rx_mbps,
            router_ms,
            band: st.band.clone(),
            bssid: st.bssid.clone(),
        };
        self.points.push(p.clone());
        Ok(p)
    }

    /// Por sitio: señal media, latencia media y medidas, de peor a mejor señal.
    pub fn by_place(&self) -> Vec<PlaceSummary> {
        let mut groups: BTreeMap<&str, Vec<&SurveyPoint>> = BTreeMap::new();
        for p in &self.points {
            groups.entry(&p.place).or_default().push(p);
        }
        let mut rows: Vec<PlaceSummary> = groups
            .into_iter()
            .map(|(place, pts)| {
                let sig: Vec<f64> = pts.iter().filter_map(|p| p.signal.map(f64::from)).collect();
                let lat: Vec<f64> = pts.iter().filter_map(|p| p.router_ms).collect();
                let signal = mean(&sig).map(|v| v.round() as i64);
                PlaceSummary {
                    place: place.into(),
                    signal,
                    router_ms: mean(&lat).map(|v| round_to(v, 1)),
                    count: pts.len(),
                    level: coverage_level(signal),
                }
            })
            .collect();
        rows.sort_by_key(|r| (r.signal.is_none(), r.signal.unwrap_or(0)));
        rows
    }

    pub fn to_json(&self) -> String {
        let start = self.points.len().saturating_sub(500);
        serde_json::to_string(&self.points[start..]).unwrap_or_else(|_| "[]".into())
    }

    pub fn from_json(text: &str) -> Self {
        Self { points: serde_json::from_str(if text.is_empty() { "[]" } else { text }).unwrap_or_default() }
    }
}

pub fn coverage_level(signal: Option<i64>) -> &'static str {
    match signal {
        None => "info",
        Some(s) if s >= 70 => "ok",
        Some(s) if s >= 45 => "ojo",
        Some(_) => "riesgo",
    }
}

pub fn coverage_advice(rows: &[PlaceSummary]) -> Vec<String> {
    let weak: Vec<&str> = rows.iter().filter(|r| r.signal.is_some_and(|s| s < 45)).map(|r| r.place.as_str()).collect();
    if !weak.is_empty() {
        return vec![format!(
            "Cobertura débil en: {}. Acerca el router, quítale obstáculos (paredes, muebles metálicos, peceras) o pon un repetidor o un sistema mesh a medio camino.",
            weak.join(", ")
        )];
    }
    if rows.is_empty() { vec![] } else { vec!["Buena cobertura en todos los sitios medidos.".into()] }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn n(ch: u32, signal: u32, bssid: &str) -> Neighbor {
        Neighbor { ssid: "x".into(), channel: Some(ch), band: None, signal: Some(signal), bssid: Some(bssid.into()), auth: None }
    }

    #[test]
    fn load_and_recommendation() {
        let st = WifiStatus { connected: true, channel: Some(6), neighbors: vec![n(6, 80, "A"), n(5, 60, "B"), n(36, 50, "C")], ..Default::default() };
        let load = channel_load(&st.neighbors, &HashSet::new());
        assert!(load[&6] > load[&1]);
        assert_eq!(load.get(&11).copied().unwrap_or(0.0), 0.0);
        let rec = recommend(&st, &HashSet::new(), false);
        assert_eq!(rec[0].best, 11);
        assert!(rec[0].worth_it);
        assert_eq!(rec[1].current, None);
        assert_ne!(rec[1].best, 36);
        // los puntos de acceso propios no cuentan
        let own: HashSet<String> = ["a".to_string(), "b".to_string()].into();
        assert_eq!(channel_load(&st.neighbors, &own).get(&6).copied().unwrap_or(0.0), 0.0);
    }

    #[test]
    fn before_after() {
        let a = Snapshot { at: "t".into(), channel: Some(6), signal: Some(50), rx_mbps: Some(100), router_ms: Some(5.0), load: Some(1.5) };
        let b = Snapshot { channel: Some(11), signal: Some(60), router_ms: Some(3.0), load: None, ..a.clone() };
        let c = compare(&a, &b);
        assert_eq!(c[0].1, "6 → 11");
        assert_eq!(c[1].1, "50 % → 60 % (mejor)");
        assert_eq!(c[2].1, "100 Mbit/s → 100 Mbit/s (igual)");
        assert_eq!(c[3].1, "5 ms → 3 ms (mejor)");
        assert_eq!(c[4].1, "sin datos para comparar");
    }

    #[test]
    fn survey() {
        let mut s = Survey::default();
        let good = WifiStatus { signal: Some(80), ..Default::default() };
        let bad = WifiStatus { signal: Some(30), ..Default::default() };
        s.add("Salón", &good, Some(2.0)).unwrap();
        s.add("Terraza", &bad, None).unwrap();
        assert!(s.add("  ", &bad, None).is_err());
        let rows = s.by_place();
        assert_eq!(rows[0].place, "Terraza");
        assert_eq!(rows[0].level, "riesgo");
        assert!(coverage_advice(&rows)[0].contains("Terraza"));
        let back = Survey::from_json(&s.to_json());
        assert_eq!(back.points.len(), 2);
        assert!(Survey::from_json("basura").points.is_empty());
    }
}
