//! Métricas con procedencia, anomalías y limpieza automática.

use std::collections::BTreeMap;

use rusqlite::params;
use serde::Serialize;

use super::{Result, Store};
use crate::util::iso_hours_ago;

/// Una fila de la tabla `metrics`.
#[derive(Debug, Clone, Serialize)]
pub struct MetricRow {
    pub at: String,
    pub metric: String,
    pub value: Option<f64>,
    pub unit: String,
    pub device_key: String,
    pub source: String,
    pub method: String,
    pub kind: String,
    pub reliability: f64,
}

#[derive(Debug, Clone, Serialize)]
pub struct AnomalyRow {
    pub id: i64,
    pub at: String,
    pub kind: String,
    pub device_key: String,
    pub title: String,
    pub evidence: serde_json::Value,
    pub reason: String,
    pub confidence: f64,
    pub score: f64,
    pub explanations: Vec<String>,
    pub advice: String,
    pub reviewed: bool,
}

impl Store {
    /// Guarda mediciones. Cada una: (fecha, métrica, valor, unidad, aparato, fuente, método, tipo, fiabilidad).
    pub fn add_metrics(&self, network: &str, rows: &[MetricRow]) -> Result<usize> {
        let mut st = self.conn.prepare(
            "INSERT INTO metrics(network, at, metric, value, unit, device_key, source, method, kind, reliability) \
             VALUES(?,?,?,?,?,?,?,?,?,?)",
        )?;
        for m in rows {
            st.execute(params![
                network, m.at, m.metric, m.value, m.unit, m.device_key, m.source, m.method, m.kind, m.reliability
            ])?;
        }
        Ok(rows.len())
    }

    pub fn metric_rows(&self, network: &str, metric: &str, since: &str, device_key: Option<&str>) -> Result<Vec<MetricRow>> {
        let mut sql = "SELECT at, metric, value, unit, device_key, source, method, kind, reliability FROM metrics \
                       WHERE network=? AND metric=? AND at>=?"
            .to_string();
        let mut args: Vec<&dyn rusqlite::ToSql> = vec![&network, &metric, &since];
        if let Some(k) = device_key.as_ref() {
            sql.push_str(" AND device_key=?");
            args.push(k);
        }
        sql.push_str(" ORDER BY at");
        let mut st = self.conn.prepare(&sql)?;
        let rows = st
            .query_map(args.as_slice(), |r| {
                Ok(MetricRow {
                    at: r.get(0)?,
                    metric: r.get(1)?,
                    value: r.get(2)?,
                    unit: r.get(3)?,
                    device_key: r.get(4)?,
                    source: r.get(5)?,
                    method: r.get(6)?,
                    kind: r.get(7)?,
                    reliability: r.get(8)?,
                })
            })?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    /// Agrega por hora las métricas anteriores a `older_than` y borra las filas en bruto.
    pub fn rollup_metrics(&self, older_than: &str) -> Result<usize> {
        self.conn.execute(
            "INSERT INTO metrics_hourly(network, hour, metric, device_key, n, total, vmin, vmax, unit) \
             SELECT network, substr(at,1,13), metric, device_key, COUNT(value), COALESCE(SUM(value),0), \
             MIN(value), MAX(value), MAX(unit) FROM metrics WHERE at<? AND value IS NOT NULL \
             GROUP BY network, substr(at,1,13), metric, device_key \
             ON CONFLICT(network, hour, metric, device_key) DO UPDATE SET n=n+excluded.n, \
             total=total+excluded.total, vmin=MIN(vmin, excluded.vmin), vmax=MAX(vmax, excluded.vmax)",
            [older_than],
        )?;
        self.conn.execute("DELETE FROM metrics WHERE at<?", [older_than])
    }

    /// Limpieza automática: detalle a horas pasados `raw_days`; lo demás se borra pasados `history_days`.
    pub fn apply_retention(&self, raw_days: f64, history_days: f64) -> Result<BTreeMap<String, usize>> {
        let mut out = BTreeMap::new();
        out.insert("agregadas".to_string(), self.rollup_metrics(&iso_hours_ago(raw_days * 24.0))?);
        let old = iso_hours_ago(history_days * 24.0);
        for (table, col) in [
            ("metrics_hourly", "hour"),
            ("anomalies", "at"),
            ("events", "at"),
            ("alerts", "at"),
            ("scans", "at"),
            ("speedtests", "at"),
            ("traffic", "at"),
            ("access_log", "at"),
            ("reports", "at"),
            ("messages", "at"),
        ] {
            if let Ok(n) = self.conn.execute(&format!("DELETE FROM {table} WHERE {col}<?"), [&old]) {
                out.insert(table.to_string(), n);
            }
        }
        self.conn.execute("DELETE FROM scan_devices WHERE scan_id NOT IN (SELECT id FROM scans)", [])?;
        Ok(out)
    }

    /// Guarda una anomalía si no hay otra igual sin revisar o de las últimas 24 h.
    #[allow(clippy::too_many_arguments)]
    pub fn add_anomaly(
        &self,
        network: &str,
        at: &str,
        kind: &str,
        device_key: &str,
        title: &str,
        evidence: &serde_json::Value,
        reason: &str,
        confidence: f64,
        score: f64,
        explanations: &[String],
        advice: &str,
        dedup: &str,
    ) -> Result<bool> {
        let dup: bool = self.conn.query_row(
            "SELECT EXISTS(SELECT 1 FROM anomalies WHERE network=? AND dedup=? AND (reviewed=0 OR at>=?))",
            params![network, dedup, iso_hours_ago(24.0)],
            |r| r.get(0),
        )?;
        if dup {
            return Ok(false);
        }
        self.conn.execute(
            "INSERT INTO anomalies(network, at, kind, device_key, title, evidence, reason, confidence, score, \
             explanations, advice, dedup) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            params![
                network,
                at,
                kind,
                device_key,
                title,
                evidence.to_string(),
                reason,
                confidence,
                score,
                serde_json::to_string(explanations).unwrap_or_default(),
                advice,
                dedup
            ],
        )?;
        Ok(true)
    }

    pub fn anomalies(&self, network: &str, days: f64, only_open: bool) -> Result<Vec<AnomalyRow>> {
        let extra = if only_open { " AND reviewed=0" } else { "" };
        let mut st = self.conn.prepare(&format!(
            "SELECT id, at, kind, device_key, title, evidence, reason, confidence, score, explanations, advice, reviewed \
             FROM anomalies WHERE network=? AND at>=?{extra} ORDER BY at DESC"
        ))?;
        let rows = st
            .query_map(params![network, iso_hours_ago(days * 24.0)], |r| {
                let ev: String = r.get(5)?;
                let ex: String = r.get(9)?;
                Ok(AnomalyRow {
                    id: r.get(0)?,
                    at: r.get(1)?,
                    kind: r.get(2)?,
                    device_key: r.get(3)?,
                    title: r.get(4)?,
                    evidence: serde_json::from_str(&ev).unwrap_or_default(),
                    reason: r.get(6)?,
                    confidence: r.get(7)?,
                    score: r.get(8)?,
                    explanations: serde_json::from_str(&ex).unwrap_or_default(),
                    advice: r.get(10)?,
                    reviewed: r.get::<_, i64>(11)? != 0,
                })
            })?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    pub fn review_anomaly(&self, id: i64) -> Result<()> {
        self.conn.execute("UPDATE anomalies SET reviewed=1 WHERE id=?", [id])?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::now_iso;

    const NET: &str = "192.168.1.0/24";

    fn row(metric: &str, value: f64, at: &str) -> MetricRow {
        MetricRow {
            at: at.into(),
            metric: metric.into(),
            value: Some(value),
            unit: "ms".into(),
            device_key: String::new(),
            source: "ping".into(),
            method: "prueba".into(),
            kind: "medido".into(),
            reliability: 1.0,
        }
    }

    #[test]
    fn metrics_and_rollup() {
        let s = Store::in_memory().unwrap();
        s.add_metrics(NET, &[row("latencia_router", 2.0, "2020-01-01T10:00:00"), row("latencia_router", 4.0, "2020-01-01T10:30:00")])
            .unwrap();
        s.add_metrics(NET, &[row("latencia_router", 3.0, &now_iso())]).unwrap();
        assert_eq!(s.metric_rows(NET, "latencia_router", "2000-01-01", None).unwrap().len(), 3);
        assert_eq!(s.rollup_metrics("2021-01-01").unwrap(), 2);
        let (n, total): (i64, f64) = s
            .conn
            .query_row("SELECT n, total FROM metrics_hourly WHERE hour='2020-01-01T10'", [], |r| Ok((r.get(0)?, r.get(1)?)))
            .unwrap();
        assert_eq!((n, total), (2, 6.0));
    }

    #[test]
    fn anomalies_dedup() {
        let s = Store::in_memory().unwrap();
        let ev = serde_json::json!({"valor": 1});
        let add = || s.add_anomaly(NET, &now_iso(), "latencia", "", "Latencia alta", &ev, "r", 0.5, 5.0, &["a".into()], "c", "latencia:");
        assert!(add().unwrap());
        assert!(!add().unwrap());
        let list = s.anomalies(NET, 1.0, true).unwrap();
        assert_eq!(list.len(), 1);
        s.review_anomaly(list[0].id).unwrap();
        assert!(s.anomalies(NET, 1.0, true).unwrap().is_empty());
    }
}
