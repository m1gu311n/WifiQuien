//! Conexión: latencia, cortes, test de velocidad y tráfico.

use rusqlite::{OptionalExtension, params};
use serde::Serialize;

use super::{Result, Store};
use crate::util::{iso_hours_ago, now_iso, parse_iso};

#[derive(Debug, Clone, Serialize)]
pub struct LatencySample {
    pub at: String,
    pub router_ms: Option<f64>,
    pub internet_ms: Option<f64>,
    pub loss_pct: Option<f64>,
    pub jitter_ms: Option<f64>,
}

#[derive(Debug, Clone, Serialize)]
pub struct SpeedResult {
    pub at: String,
    pub down_mbps: Option<f64>,
    pub up_mbps: Option<f64>,
    pub ping_ms: Option<f64>,
}

#[derive(Debug, Clone, Serialize)]
pub struct Outage {
    /// «internet» o «red»
    pub scope: String,
    pub started_at: String,
    pub ended_at: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct SecAlert {
    pub at: String,
    pub kind: String,
    pub detail: String,
}

/// «5 minutos», «1 h 20 min»… entre dos fechas ISO.
pub fn minutes_between(start: &str, end: &str) -> String {
    let (Some(a), Some(b)) = (parse_iso(start), parse_iso(end)) else { return "un rato".into() };
    let secs = (b - a).num_seconds();
    if secs < 60 {
        format!("{secs} segundos")
    } else if secs < 3600 {
        format!("{} minutos", secs / 60)
    } else {
        format!("{} h {} min", secs / 3600, secs % 3600 / 60)
    }
}

impl Store {
    pub fn record_latency(
        &self,
        network: &str,
        router_ms: Option<f64>,
        internet_ms: Option<f64>,
        loss_pct: Option<f64>,
        jitter_ms: Option<f64>,
    ) -> Result<()> {
        self.conn.execute(
            "INSERT INTO latency(network, at, router_ms, internet_ms, loss_pct, jitter_ms) VALUES(?,?,?,?,?,?)",
            params![network, now_iso(), router_ms, internet_ms, loss_pct, jitter_ms],
        )?;
        self.conn.execute("DELETE FROM latency WHERE at<?", [iso_hours_ago(31.0 * 24.0)])?;
        Ok(())
    }

    pub fn latency(&self, network: &str, hours: f64) -> Result<Vec<LatencySample>> {
        let mut st = self.conn.prepare(
            "SELECT at, router_ms, internet_ms, loss_pct, jitter_ms FROM latency WHERE network=? AND at>=? ORDER BY at",
        )?;
        let rows = st
            .query_map(params![network, iso_hours_ago(hours)], |r| {
                Ok(LatencySample {
                    at: r.get(0)?,
                    router_ms: r.get(1)?,
                    internet_ms: r.get(2)?,
                    loss_pct: r.get(3)?,
                    jitter_ms: r.get(4)?,
                })
            })?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    pub fn record_speed(&self, network: &str, down: Option<f64>, up: Option<f64>, ping: Option<f64>) -> Result<()> {
        self.conn.execute(
            "INSERT INTO speedtests(network, at, down_mbps, up_mbps, ping_ms) VALUES(?,?,?,?,?)",
            params![network, now_iso(), down, up, ping],
        )?;
        Ok(())
    }

    pub fn speeds(&self, network: &str, limit: i64) -> Result<Vec<SpeedResult>> {
        let mut st = self.conn.prepare(
            "SELECT at, down_mbps, up_mbps, ping_ms FROM speedtests WHERE network=? ORDER BY id DESC LIMIT ?",
        )?;
        let rows = st
            .query_map(params![network, limit], |r| {
                Ok(SpeedResult { at: r.get(0)?, down_mbps: r.get(1)?, up_mbps: r.get(2)?, ping_ms: r.get(3)? })
            })?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    /// Guarda un corte cuando empieza y lo cierra cuando vuelve.
    ///
    /// Devuelve un aviso de texto si acaba de empezar o terminar un corte, o None si nada cambió.
    pub fn record_connectivity(&self, network: &str, status: &str) -> Result<Option<String>> {
        let now = now_iso();
        let scope = match status {
            "sin_internet" => Some("internet"),
            "sin_red" => Some("red"),
            _ => None,
        };
        let open: Option<(i64, String, String)> = self
            .conn
            .query_row(
                "SELECT id, scope, started_at FROM outages WHERE network=? AND ended_at IS NULL ORDER BY id DESC LIMIT 1",
                [network],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
            )
            .optional()?;
        let Some(scope) = scope else {
            // todo va bien
            let Some((id, old_scope, started)) = open else { return Ok(None) };
            self.conn.execute("UPDATE outages SET ended_at=? WHERE id=?", params![now, id])?;
            let which = if old_scope == "internet" { "Internet" } else { "la red" };
            return Ok(Some(format!("{which} ha vuelto (estuvo caído {}).", minutes_between(&started, &now))));
        };
        if let Some((id, old_scope, _)) = &open {
            if old_scope == scope {
                return Ok(None); // el mismo corte sigue
            }
            self.conn.execute("UPDATE outages SET ended_at=? WHERE id=?", params![now, id])?;
        }
        self.conn.execute(
            "INSERT INTO outages(network, scope, started_at) VALUES(?,?,?)",
            params![network, scope, now],
        )?;
        Ok(Some(if scope == "internet" {
            "Se ha cortado Internet (tu red funciona; suele ser la operadora).".into()
        } else {
            "Se ha cortado la red (no se llega al router).".into()
        }))
    }

    pub fn outages(&self, network: &str, limit: i64) -> Result<Vec<Outage>> {
        let mut st = self
            .conn
            .prepare("SELECT scope, started_at, ended_at FROM outages WHERE network=? ORDER BY id DESC LIMIT ?")?;
        let rows = st
            .query_map(params![network, limit], |r| {
                Ok(Outage { scope: r.get(0)?, started_at: r.get(1)?, ended_at: r.get(2)? })
            })?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    /// Guarda bytes medidos en un intervalo. `scope`: «internet» (router) o «equipo».
    pub fn record_traffic(&self, network: &str, scope: &str, rx: u64, tx: u64, seconds: f64) -> Result<()> {
        if seconds <= 0.0 {
            return Err(rusqlite::Error::InvalidParameterName("tráfico no válido".into()));
        }
        self.conn.execute(
            "INSERT INTO traffic(network, at, scope, rx, tx, seconds) VALUES(?,?,?,?,?,?)",
            params![network, now_iso(), scope, rx as i64, tx as i64, seconds],
        )?;
        self.conn.execute("DELETE FROM traffic WHERE at<?", [iso_hours_ago(400.0 * 24.0)])?;
        Ok(())
    }

    /// Suma por minuto, hora o día: [(inicio, bytes recibidos, bytes enviados)].
    pub fn traffic_series(&self, network: &str, scope: &str, hours: f64, bucket: &str) -> Result<Vec<(String, i64, i64)>> {
        let width = match bucket {
            "minute" => 16,
            "day" => 10,
            _ => 13,
        };
        let mut st = self.conn.prepare(&format!(
            "SELECT substr(at, 1, {width}) AS b, SUM(rx), SUM(tx) FROM traffic \
             WHERE network=? AND scope=? AND at>=? GROUP BY b ORDER BY b"
        ))?;
        let rows = st
            .query_map(params![network, scope, iso_hours_ago(hours)], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    /// Bytes recibidos, enviados y segundos realmente medidos en las últimas `hours` horas.
    pub fn traffic_total(&self, network: &str, scope: &str, hours: f64) -> Result<(i64, i64, f64)> {
        self.conn.query_row(
            "SELECT COALESCE(SUM(rx),0), COALESCE(SUM(tx),0), COALESCE(SUM(seconds),0) FROM traffic \
             WHERE network=? AND scope=? AND at>=?",
            params![network, scope, iso_hours_ago(hours)],
            |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
        )
    }

    pub fn record_sec_alert(&self, network: &str, kind: &str, detail: &str) -> Result<()> {
        self.conn.execute(
            "INSERT INTO sec_alerts(network, at, kind, detail) VALUES(?,?,?,?)",
            params![network, now_iso(), kind, detail],
        )?;
        Ok(())
    }

    pub fn sec_alerts(&self, network: &str, limit: i64) -> Result<Vec<SecAlert>> {
        let mut st =
            self.conn.prepare("SELECT at, kind, detail FROM sec_alerts WHERE network=? ORDER BY id DESC LIMIT ?")?;
        let rows = st
            .query_map(params![network, limit], |r| Ok(SecAlert { at: r.get(0)?, kind: r.get(1)?, detail: r.get(2)? }))?
            .collect::<Result<_>>()?;
        Ok(rows)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const NET: &str = "192.168.1.0/24";

    #[test]
    fn outages_open_and_close() {
        let s = Store::in_memory().unwrap();
        assert_eq!(s.record_connectivity(NET, "ok").unwrap(), None);
        assert!(s.record_connectivity(NET, "sin_internet").unwrap().unwrap().contains("Internet"));
        assert_eq!(s.record_connectivity(NET, "sin_internet").unwrap(), None);
        assert!(s.record_connectivity(NET, "sin_red").unwrap().unwrap().contains("la red"));
        assert!(s.record_connectivity(NET, "ok").unwrap().unwrap().contains("ha vuelto"));
        let o = s.outages(NET, 10).unwrap();
        assert_eq!(o.len(), 2);
        assert!(o.iter().all(|x| x.ended_at.is_some()));
    }

    #[test]
    fn latency_speed_and_traffic() {
        let s = Store::in_memory().unwrap();
        s.record_latency(NET, Some(2.0), Some(15.0), Some(0.0), Some(1.5)).unwrap();
        assert_eq!(s.latency(NET, 1.0).unwrap().len(), 1);
        s.record_speed(NET, Some(300.0), Some(50.0), Some(9.0)).unwrap();
        assert_eq!(s.speeds(NET, 5).unwrap()[0].down_mbps, Some(300.0));
        s.record_traffic(NET, "equipo", 1000, 500, 10.0).unwrap();
        s.record_traffic(NET, "equipo", 1000, 500, 10.0).unwrap();
        assert_eq!(s.traffic_total(NET, "equipo", 1.0).unwrap(), (2000, 1000, 20.0));
        assert_eq!(s.traffic_series(NET, "equipo", 1.0, "hour").unwrap().len(), 1);
        assert!(s.record_traffic(NET, "equipo", 1, 1, 0.0).is_err());
    }

    #[test]
    fn durations() {
        assert_eq!(minutes_between("2026-01-01T10:00:00", "2026-01-01T10:00:30"), "30 segundos");
        assert_eq!(minutes_between("2026-01-01T10:00:00", "2026-01-01T10:05:00"), "5 minutos");
        assert_eq!(minutes_between("2026-01-01T10:00:00", "2026-01-01T11:20:00"), "1 h 20 min");
        assert_eq!(minutes_between("x", "y"), "un rato");
    }
}
