//! Historial genérico, presencia en escaneos, conflictos de IP y auditorías.

use std::collections::BTreeMap;

use rusqlite::params;
use serde::Serialize;

use super::{Event, Result, Store};
use crate::util::{iso_hours_ago, now_iso};

/// Escaneos que guardan quién estaba (los de la 0.0.1 no lo guardaban).
const HAS_MEMBERS: &str = "EXISTS (SELECT 1 FROM scan_devices sd WHERE sd.scan_id=scans.id)";

#[derive(Debug, Clone, Serialize)]
pub struct AuditRecord {
    pub at: String,
    pub score: i64,
    pub findings: serde_json::Value,
}

impl Store {
    /// Eventos que no salen de un escaneo: cambios de ajustes, auditorías, bloqueos…
    pub fn add_event(&self, network: &str, kind: &str, detail: &str, key: &str) -> Result<()> {
        self.conn.execute(
            "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
            params![network, now_iso(), key, kind, detail],
        )?;
        Ok(())
    }

    pub fn events_between(
        &self,
        network: &str,
        since: Option<&str>,
        until: Option<&str>,
        kinds: &[&str],
        text: &str,
        limit: usize,
    ) -> Result<Vec<Event>> {
        let needle = text.trim().to_lowercase();
        Ok(self
            .events(network, 20000)?
            .into_iter()
            .filter(|e| since.is_none_or(|s| e.at.as_str() >= s))
            .filter(|e| until.is_none_or(|u| e.at.as_str() <= u))
            .filter(|e| kinds.is_empty() || kinds.contains(&e.kind.as_str()))
            .filter(|e| {
                needle.is_empty()
                    || format!("{} {} {} {}", e.name, e.ip.as_deref().unwrap_or(""), e.detail.as_deref().unwrap_or(""), e.key)
                        .to_lowercase()
                        .contains(&needle)
            })
            .take(limit)
            .collect())
    }

    fn last_scan_ids(&self, network: &str, n: i64, with_members: bool) -> Result<Vec<i64>> {
        let filter = if with_members { format!(" AND {HAS_MEMBERS}") } else { String::new() };
        let mut st = self.conn.prepare(&format!("SELECT id FROM scans WHERE network=?{filter} ORDER BY id DESC LIMIT ?"))?;
        let ids = st.query_map(params![network, n], |r| r.get(0))?.collect::<Result<_>>()?;
        Ok(ids)
    }

    fn seen_in(&self, key: &str, ids: &[i64]) -> Result<i64> {
        if ids.is_empty() {
            return Ok(0);
        }
        let marks = vec!["?"; ids.len()].join(",");
        let mut args: Vec<&dyn rusqlite::ToSql> = vec![&key];
        args.extend(ids.iter().map(|i| i as &dyn rusqlite::ToSql));
        self.conn.query_row(
            &format!("SELECT COUNT(*) FROM scan_devices WHERE key=? AND scan_id IN ({marks})"),
            args.as_slice(),
            |r| r.get(0),
        )
    }

    /// En cuántos de los últimos `last` escaneos apareció el aparato: (vistos, total).
    pub fn scan_history(&self, network: &str, key: &str, last: i64) -> Result<(i64, i64)> {
        let ids = self.last_scan_ids(network, last, true)?;
        Ok((self.seen_in(key, &ids)?, ids.len() as i64))
    }

    /// ¿Faltó el aparato en los `n` últimos escaneos (y había al menos `n`)?
    pub fn missed_last_scans(&self, network: &str, key: &str, n: i64) -> Result<bool> {
        let ids = self.last_scan_ids(network, n, false)?;
        Ok(ids.len() as i64 >= n && self.seen_in(key, &ids)? == 0)
    }

    pub fn record_ip_claims(&self, network: &str, pairs: &[(String, String)]) -> Result<()> {
        let now = now_iso();
        for (ip, mac) in pairs.iter().filter(|(i, m)| !i.is_empty() && !m.is_empty()) {
            self.conn.execute(
                "INSERT INTO ip_claims(network, at, ip, mac) VALUES(?,?,?,?)",
                params![network, now, ip, mac],
            )?;
        }
        self.conn.execute("DELETE FROM ip_claims WHERE at<?", [iso_hours_ago(48.0)])?;
        Ok(())
    }

    /// IP → [(fecha, MAC), …] ordenado por fecha.
    pub fn ip_claims(&self, network: &str, hours: f64) -> Result<BTreeMap<String, Vec<(String, String)>>> {
        let mut st = self
            .conn
            .prepare("SELECT at, ip, mac FROM ip_claims WHERE network=? AND at>=? ORDER BY at, rowid")?;
        let mut out: BTreeMap<String, Vec<(String, String)>> = BTreeMap::new();
        let rows = st.query_map(params![network, iso_hours_ago(hours)], |r| {
            Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?))
        })?;
        for row in rows {
            let (at, ip, mac) = row?;
            out.entry(ip).or_default().push((at, mac));
        }
        Ok(out)
    }

    pub fn record_audit(&self, network: &str, score: i64, findings: &serde_json::Value) -> Result<()> {
        self.conn.execute(
            "INSERT INTO audits(network, at, score, findings) VALUES(?,?,?,?)",
            params![network, now_iso(), score, findings.to_string()],
        )?;
        Ok(())
    }

    pub fn audits(&self, network: &str, limit: i64) -> Result<Vec<AuditRecord>> {
        let mut st =
            self.conn.prepare("SELECT at, score, findings FROM audits WHERE network=? ORDER BY id DESC LIMIT ?")?;
        let rows = st
            .query_map(params![network, limit], |r| {
                let raw: String = r.get(2)?;
                Ok(AuditRecord { at: r.get(0)?, score: r.get(1)?, findings: serde_json::from_str(&raw).unwrap_or_default() })
            })?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    pub fn risk_statuses(&self, network: &str) -> Result<BTreeMap<String, String>> {
        let mut st = self.conn.prepare("SELECT risk_id, status FROM risk_status WHERE network=?")?;
        let rows = st.query_map([network], |r| Ok((r.get(0)?, r.get(1)?)))?.collect::<Result<_>>()?;
        Ok(rows)
    }

    /// pendiente (None), resuelto o aceptado (el usuario asume el riesgo).
    pub fn set_risk_status(&self, network: &str, risk_id: &str, status: Option<&str>) -> Result<()> {
        match status {
            None => {
                self.conn
                    .execute("DELETE FROM risk_status WHERE network=? AND risk_id=?", params![network, risk_id])?;
            }
            Some(s @ ("resuelto" | "aceptado")) => {
                self.conn.execute(
                    "INSERT INTO risk_status(network, risk_id, status, at) VALUES(?,?,?,?) \
                     ON CONFLICT(network, risk_id) DO UPDATE SET status=excluded.status, at=excluded.at",
                    params![network, risk_id, s, now_iso()],
                )?;
            }
            Some(_) => return Err(rusqlite::Error::InvalidParameterName("estado no válido".into())),
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::scanner::Device;

    const NET: &str = "192.168.1.0/24";

    fn dev(ip: &str, mac: &str) -> Device {
        let mut d = Device::new(ip);
        d.mac = Some(mac.into());
        d
    }

    #[test]
    fn scan_presence() {
        let mut s = Store::in_memory().unwrap();
        let a = dev("192.168.1.2", "00:11:22:33:44:01");
        let b = dev("192.168.1.3", "00:11:22:33:44:02");
        s.record_scan(NET, &[a.clone(), b.clone()]).unwrap();
        s.record_scan(NET, std::slice::from_ref(&a)).unwrap();
        s.record_scan(NET, std::slice::from_ref(&a)).unwrap();
        assert_eq!(s.scan_history(NET, &b.key(), 30).unwrap(), (1, 3));
        assert!(s.missed_last_scans(NET, &b.key(), 2).unwrap());
        assert!(!s.missed_last_scans(NET, &a.key(), 2).unwrap());
    }

    #[test]
    fn claims_audits_and_risks() {
        let s = Store::in_memory().unwrap();
        s.record_ip_claims(NET, &[("192.168.1.5".into(), "AA".into()), ("192.168.1.5".into(), "BB".into())]).unwrap();
        assert_eq!(s.ip_claims(NET, 1.0).unwrap()["192.168.1.5"].len(), 2);
        s.record_audit(NET, 80, &serde_json::json!([{"id": "telnet"}])).unwrap();
        assert_eq!(s.audits(NET, 5).unwrap()[0].score, 80);
        s.set_risk_status(NET, "telnet", Some("aceptado")).unwrap();
        assert_eq!(s.risk_statuses(NET).unwrap()["telnet"], "aceptado");
        s.set_risk_status(NET, "telnet", None).unwrap();
        assert!(s.risk_statuses(NET).unwrap().is_empty());
        assert!(s.set_risk_status(NET, "x", Some("raro")).is_err());
    }

    #[test]
    fn filtered_events() {
        let s = Store::in_memory().unwrap();
        s.add_event(NET, "config", "Tema oscuro", "").unwrap();
        s.add_event(NET, "auditoria", "Nota 80", "").unwrap();
        assert_eq!(s.events_between(NET, None, None, &["config"], "", 10).unwrap().len(), 1);
        assert_eq!(s.events_between(NET, None, None, &[], "nota", 10).unwrap().len(), 1);
    }
}
