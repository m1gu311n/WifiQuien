//! Detección de anomalías: lo que se sale de lo normal, SIN llamarlo ataque.
//!
//! Cada anomalía lleva qué se observó (con valores), por qué se considera anómalo, confianza (0-1),
//! una puntuación (desviaciones robustas respecto a la mediana), posibles explicaciones (empezando
//! por las inocentes) y una recomendación. Se usa mediana y MAD para que un pico aislado no
//! estropee la referencia.

use chrono::{Local, NaiveDateTime, Timelike};
use serde::Serialize;
use serde_json::{Value, json};

use crate::analytics::Engine;
use crate::db::{Result, StoredDevice, Store};
use crate::util::{median, now_iso, round_to};

/// Medidas mínimas para tener referencia.
pub const MIN_BASELINE: usize = 30;
/// Desviaciones robustas para considerarlo anómalo.
pub const Z_ALERT: f64 = 4.0;

#[derive(Debug, Clone, Serialize)]
pub struct Anomaly {
    pub kind: String,
    pub title: String,
    pub evidence: Value,
    pub reason: String,
    pub confidence: f64,
    pub score: f64,
    pub explanations: Vec<String>,
    pub advice: String,
    pub device_key: String,
    pub at: String,
}

impl Anomaly {
    pub fn dedup(&self) -> String {
        format!("{}:{}", self.kind, self.device_key)
    }

    pub fn save(&self, store: &Store, network: &str) -> Result<bool> {
        store.add_anomaly(
            network, &self.at, &self.kind, &self.device_key, &self.title, &self.evidence, &self.reason,
            self.confidence, self.score, &self.explanations, &self.advice, &self.dedup(),
        )
    }
}

/// (z, mediana, mad) o None si no hay referencia suficiente. MAD escalada (×1,4826).
pub fn robust_z(value: f64, baseline: &[f64]) -> Option<(f64, f64, f64)> {
    if baseline.len() < MIN_BASELINE {
        return None;
    }
    let med = median(baseline)?;
    let devs: Vec<f64> = baseline.iter().map(|v| (v - med).abs()).collect();
    let mut mad = median(&devs)? * 1.4826;
    if mad == 0.0 {
        mad = (med.abs() * 0.05).max(1e-9);
    }
    Some(((value - med) / mad, med, mad))
}

fn confidence(z: f64, n: usize) -> f64 {
    round_to((0.35 + z.min(12.0) / 24.0 + n.min(500) as f64 / 2000.0).min(0.95), 2)
}

fn strings(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

/// Valor actual muy por encima de lo habitual (solo hacia arriba).
#[allow(clippy::too_many_arguments)]
pub fn metric_spike(kind: &str, title: &str, value: f64, baseline: &[f64], unit: &str, explanations: &[&str], advice: &str, min_abs: f64) -> Option<Anomaly> {
    let (z, med, _) = robust_z(value, baseline)?;
    if z < Z_ALERT || value - med < min_abs {
        return None;
    }
    Some(Anomaly {
        kind: kind.into(),
        title: title.into(),
        evidence: json!({
            "valor_actual": format!("{} {unit}", round_to(value, 1)),
            "habitual_mediana": format!("{} {unit}", round_to(med, 1)),
            "medidas_de_referencia": baseline.len(),
            "desviaciones": round_to(z, 1),
        }),
        reason: format!("El valor actual está {} desviaciones por encima de lo habitual.", round_to(z, 1)),
        confidence: confidence(z, baseline.len()),
        score: round_to(z, 2),
        explanations: strings(explanations),
        advice: advice.into(),
        device_key: String::new(),
        at: now_iso(),
    })
}

/// Últimos 3 valores y el resto como referencia.
fn split_recent(engine: &Engine, metric: &str, hours: f64) -> Result<Option<(Vec<f64>, Vec<f64>)>> {
    let rows = engine.series(metric, hours, None)?;
    if rows.len() <= MIN_BASELINE {
        return Ok(None);
    }
    let cut = rows.len() - 3;
    let recent: Vec<f64> = rows[cut..].iter().filter_map(|r| r.value).collect();
    let base: Vec<f64> = rows[..cut].iter().filter_map(|r| r.value).collect();
    Ok((recent.len() == 3).then_some((recent, base)))
}

pub fn check_latency(engine: &Engine, hours: f64) -> Result<Vec<Anomaly>> {
    let mut out = vec![];
    if let Some((recent, base)) = split_recent(engine, "latencia_internet", hours)? {
        out.extend(metric_spike(
            "latencia",
            "Latencia a Internet mucho más alta de lo normal",
            median(&recent).unwrap_or(0.0),
            &base,
            "ms",
            &[
                "Alguien está descargando o subiendo mucho (copias en la nube, juegos, vídeos).",
                "El wifi de este equipo tiene mala señal o interferencias.",
                "Problema puntual del proveedor de Internet.",
            ],
            "Mira en Conexión → Tráfico si hay mucho tráfico y en Conexión → Rendimiento si el router también tarda (red local) o solo Internet (proveedor).",
            30.0,
        ));
    }
    if let Some((recent, base)) = split_recent(engine, "perdida", hours)?
        && recent.iter().all(|v| *v > 0.0) {
            out.extend(metric_spike(
                "perdida",
                "Pérdida de paquetes por encima de lo normal",
                median(&recent).unwrap_or(0.0),
                &base,
                "%",
                &["Mala señal wifi o interferencias.", "Router o cable en mal estado.", "Saturación de la línea."],
                "Prueba por cable: si se arregla, es el wifi. Si sigue, reinicia el router y avisa al proveedor si persiste.",
                10.0,
            ));
        }
    Ok(out)
}

pub fn check_device_count(engine: &Engine, current: usize, hours: f64) -> Result<Option<Anomaly>> {
    let rows = engine.series("aparatos", hours, None)?;
    let base: Vec<f64> = rows.iter().filter_map(|r| r.value).collect();
    let base = &base[..base.len().saturating_sub(1)];
    Ok(metric_spike(
        "aparatos",
        "Más aparatos conectados de lo habitual",
        current as f64,
        base,
        "aparatos",
        &[
            "Tienes visitas o has conectado aparatos nuevos.",
            "Aparatos que normalmente duermen se han despertado (actualizaciones nocturnas).",
            "Alguien que no conoces está usando tu wifi.",
        ],
        "Revisa la lista de aparatos: marca los conocidos y, si hay alguno que no reconoces, cambia la contraseña del wifi.",
        3.0,
    ))
}

pub fn check_traffic(engine: &Engine, scope: &str, hours: f64) -> Result<Vec<Anomaly>> {
    let mut out = vec![];
    for (direction, label) in [("bajada", "Descarga"), ("subida", "Subida")] {
        let Some((recent, base)) = split_recent(engine, &format!("{direction}_{scope}"), hours)? else { continue };
        let mbit: Vec<f64> = base.iter().map(|v| v / 1e6).collect();
        let middle = if direction == "subida" {
            "Copia de seguridad o sincronización en la nube."
        } else {
            "Alguien viendo vídeo en alta calidad o descargando."
        };
        out.extend(metric_spike(
            &format!("trafico_{direction}"),
            &format!("{label} mucho mayor de lo habitual"),
            median(&recent).unwrap_or(0.0) / 1e6,
            &mbit,
            "Mbit/s",
            &["Una actualización grande (sistema, consola, juegos).", middle, "Un aparato haciendo algo que no esperas."],
            "Si te molesta, mira qué aparatos están conectados ahora. No hay datos de qué aplicación es: los contadores del router solo dan el total.",
            2.0,
        ));
    }
    Ok(out)
}

/// Aparatos nuevos y sin marcar: de madrugada o muchos a la vez se avisa (sin llamarlo ataque).
pub fn check_new_devices(new_devices: &[StoredDevice], now: Option<NaiveDateTime>) -> Vec<Anomaly> {
    let now = now.unwrap_or_else(|| Local::now().naive_local());
    let unknown: Vec<&StoredDevice> = new_devices.iter().filter(|d| !d.known && !d.trusted()).collect();
    let mut out = vec![];
    if (1..6).contains(&now.hour()) {
        for d in &unknown {
            out.push(Anomaly {
                kind: "nuevo_madrugada".into(),
                title: "Aparato nuevo conectado de madrugada".into(),
                evidence: json!({"aparato": d.display_name(), "ip": d.ip, "mac": d.mac, "hora": now.format("%H:%M").to_string()}),
                reason: "Es la primera vez que se ve y ha aparecido a una hora con poca actividad.".into(),
                confidence: 0.5,
                score: 1.0,
                explanations: strings(&[
                    "Un aparato tuyo que se ha actualizado o reiniciado y ha cambiado de MAC.",
                    "Un móvil con MAC aleatoria que se ha vuelto a conectar.",
                    "Alguien que no conoces se ha conectado a tu wifi.",
                ]),
                advice: "Si no lo reconoces por la mañana, cambia la contraseña del wifi.".into(),
                device_key: d.key.clone(),
                at: now_iso(),
            });
        }
    }
    if unknown.len() >= 5 {
        let examples: Vec<String> = unknown.iter().take(5).map(|d| d.display_name()).collect();
        out.push(Anomaly {
            kind: "muchos_nuevos".into(),
            title: "Muchos aparatos nuevos a la vez".into(),
            evidence: json!({"nuevos": unknown.len(), "ejemplos": examples.join(", ")}),
            reason: "Han aparecido 5 o más aparatos desconocidos en un mismo escaneo.".into(),
            confidence: 0.55,
            score: unknown.len() as f64,
            explanations: strings(&[
                "Primer escaneo de una red nueva.",
                "Reinicio del router con aparatos que cambian de MAC.",
                "Visitas con varios aparatos.",
                "Acceso no autorizado al wifi.",
            ]),
            advice: "Revisa la lista y marca los conocidos. Si sobran, cambia la contraseña del wifi.".into(),
            device_key: String::new(),
            at: now_iso(),
        });
    }
    out
}

pub fn run_all(engine: &Engine, current: Option<&[StoredDevice]>, new_devices: &[StoredDevice]) -> Result<Vec<Anomaly>> {
    let mut out = check_latency(engine, 168.0)?;
    out.extend(check_traffic(engine, "internet", 168.0)?);
    if let Some(devs) = current {
        out.extend(check_device_count(engine, devs.len(), 336.0)?);
    }
    out.extend(check_new_devices(new_devices, None));
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::parse_iso;

    #[test]
    fn robust_statistics() {
        let base: Vec<f64> = (0..40).map(|i| 20.0 + (i % 5) as f64).collect();
        assert!(robust_z(30.0, &base[..10]).is_none());
        let (z, med, _) = robust_z(80.0, &base).unwrap();
        assert_eq!(med, 22.0);
        assert!(z > Z_ALERT);
        let a = metric_spike("latencia", "t", 80.0, &base, "ms", &["x"], "y", 30.0).unwrap();
        assert_eq!(a.evidence["valor_actual"], "80 ms");
        assert!(a.confidence > 0.35 && a.confidence <= 0.95);
        assert!(metric_spike("latencia", "t", 40.0, &base, "ms", &["x"], "y", 30.0).is_none()); // poco absoluto
    }

    #[test]
    fn night_and_bursts() {
        let d = StoredDevice { key: "k".into(), ip: Some("192.168.1.9".into()), ..Default::default() };
        let night = parse_iso("2026-01-01T03:10:00");
        assert_eq!(check_new_devices(std::slice::from_ref(&d), night)[0].kind, "nuevo_madrugada");
        assert!(check_new_devices(std::slice::from_ref(&d), parse_iso("2026-01-01T12:00:00")).is_empty());
        let many: Vec<StoredDevice> = (0..5).map(|i| StoredDevice { key: format!("k{i}"), ..Default::default() }).collect();
        assert!(check_new_devices(&many, parse_iso("2026-01-01T12:00:00")).iter().any(|a| a.kind == "muchos_nuevos"));
    }

    #[test]
    fn saves_with_dedup() {
        let s = Store::in_memory().unwrap();
        let many: Vec<StoredDevice> = (0..5).map(|i| StoredDevice { key: format!("k{i}"), ..Default::default() }).collect();
        let a = &check_new_devices(&many, parse_iso("2026-01-01T12:00:00"))[0];
        assert!(a.save(&s, "n").unwrap());
        assert!(!a.save(&s, "n").unwrap());
    }
}
