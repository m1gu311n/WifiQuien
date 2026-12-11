//! Monitor de tráfico: cuánto se descarga y se sube, medido de verdad.
//!
//! Dos fuentes, cada una con su significado (la interfaz nunca las mezcla):
//! - «internet»: tráfico total de Internet de toda la casa, leído del router por UPnP
//!   (WANCommonInterfaceConfig). Si el router no tiene UPnP, no hay dato y se dice.
//! - «equipo»: tráfico de ESTE ordenador por su tarjeta de red.
//!
//! Lo que NO se mide: el consumo individual de otros aparatos. Haría falta que el router lo
//! ofreciera o capturar tráfico ajeno, que WifiQuién no hace.

use std::time::{Duration, Instant};

use serde::Serialize;

use crate::upnp;

pub const INTERNET: &str = "internet";
pub const LOCAL: &str = "equipo";
const WRAP32: u64 = 1 << 32;

#[derive(Debug, Clone, Copy)]
pub struct Sample {
    pub rx: u64,
    pub tx: u64,
    pub at: Instant,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct Delta {
    pub rx: u64,
    pub tx: u64,
    pub seconds: f64,
    pub down_bps: f64,
    pub up_bps: f64,
}

fn diff(prev: u64, cur: u64) -> Option<u64> {
    if cur >= prev {
        Some(cur - prev)
    } else if prev < WRAP32 {
        Some(cur + WRAP32 - prev) // contador de 32 bits que ha dado la vuelta
    } else {
        None // contador reiniciado (router reiniciado): no se puede saber
    }
}

pub fn delta(prev: Option<Sample>, cur: Option<Sample>) -> Option<Delta> {
    let (p, c) = (prev?, cur?);
    if c.at <= p.at {
        return None;
    }
    let (rx, tx) = (diff(p.rx, c.rx)?, diff(p.tx, c.tx)?);
    let seconds = (c.at - p.at).as_secs_f64();
    Some(Delta { rx, tx, seconds, down_bps: rx as f64 * 8.0 / seconds, up_bps: tx as f64 * 8.0 / seconds })
}

fn comma(s: String) -> String {
    s.replace('.', ",")
}

pub fn human_bytes(n: Option<f64>) -> String {
    let Some(mut n) = n else { return "—".into() };
    for unit in ["B", "KB", "MB", "GB", "TB"] {
        if n.abs() < 1000.0 || unit == "TB" {
            return if unit == "B" { format!("{n:.0} B") } else { comma(format!("{n:.1} {unit}")) };
        }
        n /= 1000.0;
    }
    unreachable!()
}

pub fn human_rate(bps: Option<f64>) -> String {
    match bps {
        None => "—".into(),
        Some(b) if b < 1_000_000.0 => format!("{:.0} kbit/s", b / 1000.0),
        Some(b) => comma(format!("{:.1} Mbit/s", b / 1_000_000.0)),
    }
}

/// Contadores de este equipo. Si se da la MAC, solo esa tarjeta; si no, todas menos las virtuales.
pub fn read_local(mac: Option<&str>) -> Option<Sample> {
    let nets = sysinfo::Networks::new_with_refreshed_list();
    let want = mac.map(|m| m.to_uppercase().replace('-', ":"));
    let mut picked: Vec<(u64, u64)> = vec![];
    for (name, data) in nets.iter() {
        let own = data.mac_address().to_string().to_uppercase();
        let selected = match &want {
            Some(w) => &own == w,
            None => own != "00:00:00:00:00:00" && !name.to_lowercase().contains("loopback") && name != "lo",
        };
        if selected {
            picked.push((data.total_received(), data.total_transmitted()));
        }
    }
    if picked.is_empty() && want.is_some() {
        return read_local(None);
    }
    (!picked.is_empty()).then(|| Sample {
        rx: picked.iter().map(|p| p.0).sum(),
        tx: picked.iter().map(|p| p.1).sum(),
        at: Instant::now(),
    })
}

/// Lee los contadores WAN del router. Descubre el servicio una vez y lo reutiliza.
#[derive(Default)]
pub struct RouterCounters {
    pub local_ip: Option<String>,
    service: Option<(String, String)>,
    pub error: Option<String>,
}

impl RouterCounters {
    pub fn new(local_ip: Option<String>) -> Self {
        Self { local_ip, ..Default::default() }
    }

    fn discover(&mut self) -> Result<(), String> {
        let loc = upnp::discover_igd(self.local_ip.as_deref(), Duration::from_secs(2))
            .ok_or("El router no responde por UPnP: no da el consumo total de Internet.")?;
        let desc = upnp::fetch(&loc)?;
        self.service = Some(
            upnp::find_service(&desc, &loc, &[upnp::WAN_COMMON])
                .ok_or("El router tiene UPnP pero no ofrece contadores de tráfico.")?,
        );
        Ok(())
    }

    pub fn read(&mut self) -> Option<Sample> {
        let result = (|| {
            if self.service.is_none() {
                self.discover()?;
            }
            let (st, url) = self.service.clone().unwrap();
            let fail = |_| "El router no ha respondido a la consulta de tráfico. Se reintentará en unos segundos.".to_string();
            let rx = upnp::soap(&url, &st, "GetTotalBytesReceived", "").map_err(fail)?;
            let tx = upnp::soap(&url, &st, "GetTotalBytesSent", "").map_err(fail)?;
            match (upnp::parse_counter(&rx, "NewTotalBytesReceived"), upnp::parse_counter(&tx, "NewTotalBytesSent")) {
                (Some(rx), Some(tx)) => Ok(Sample { rx, tx, at: Instant::now() }),
                _ => Err("El router respondió sin contadores.".to_string()),
            }
        })();
        match result {
            Ok(s) => {
                self.error = None;
                Some(s)
            }
            Err(e) => {
                self.error = Some(e);
                self.service = None;
                None
            }
        }
    }
}

/// Los `top` momentos de más actividad de una serie (etiqueta, valor).
pub fn peaks(series: &[(String, f64)], top: usize) -> Vec<(String, f64)> {
    let mut v: Vec<(String, f64)> = series.iter().filter(|p| p.1 > 0.0).cloned().collect();
    v.sort_by(|a, b| b.1.total_cmp(&a.1));
    v.truncate(top);
    v
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn deltas_and_wraps() {
        let t0 = Instant::now();
        let t1 = t0 + Duration::from_secs(2);
        let d = delta(Some(Sample { rx: 1000, tx: 0, at: t0 }), Some(Sample { rx: 3000, tx: 500, at: t1 })).unwrap();
        assert_eq!((d.rx, d.tx), (2000, 500));
        assert_eq!(d.down_bps, 8000.0);
        // contador de 32 bits que da la vuelta
        let d = delta(Some(Sample { rx: WRAP32 - 10, tx: 0, at: t0 }), Some(Sample { rx: 5, tx: 0, at: t1 })).unwrap();
        assert_eq!(d.rx, 15);
        // contador de 64 bits reiniciado
        assert!(delta(Some(Sample { rx: WRAP32 * 4, tx: 0, at: t0 }), Some(Sample { rx: 5, tx: 0, at: t1 })).is_none());
        assert!(delta(None, Some(Sample { rx: 0, tx: 0, at: t1 })).is_none());
    }

    #[test]
    fn human_units() {
        assert_eq!(human_bytes(Some(512.0)), "512 B");
        assert_eq!(human_bytes(Some(1_500_000.0)), "1,5 MB");
        assert_eq!(human_bytes(None), "—");
        assert_eq!(human_rate(Some(500_000.0)), "500 kbit/s");
        assert_eq!(human_rate(Some(12_300_000.0)), "12,3 Mbit/s");
    }

    #[test]
    fn top_peaks() {
        let s = vec![("a".to_string(), 1.0), ("b".to_string(), 5.0), ("c".to_string(), 0.0), ("d".to_string(), 3.0)];
        assert_eq!(peaks(&s, 2), vec![("b".to_string(), 5.0), ("d".to_string(), 3.0)]);
    }

    #[test]
    fn local_counters_exist() {
        // En cualquier equipo con red debería haber al menos una tarjeta con contadores.
        assert!(read_local(None).is_some());
    }
}
