//! Informes guardados, redes conocidas, avisos enviados y datos para la página de privacidad.

use std::collections::BTreeMap;

use rusqlite::types::ValueRef;
use rusqlite::{OptionalExtension, params};
use serde::Serialize;

use super::{Result, Store};
use crate::util::now_iso;

#[derive(Debug, Clone, Serialize)]
pub struct ReportRow {
    pub at: String,
    pub period: String,
    pub since: String,
    pub until: String,
    pub path: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct KnownNetwork {
    pub network: String,
    pub name: Option<String>,
    pub backend: Option<String>,
    pub devices: i64,
    pub last_scan: Option<String>,
    pub scans: i64,
    pub open_alerts: i64,
}

/// Aviso enviado a un aparato con el agente WifiQuién.
#[derive(Debug, Clone, Serialize)]
pub struct SentMessage {
    pub at: String,
    pub mac: String,
    pub name: Option<String>,
    pub msg_id: String,
    pub kind: String,
    pub title: String,
    pub text: String,
    pub due: Option<String>,
    pub status: String,
}

/// Todas las tablas con datos de una red.
const NETWORK_TABLES: [&str; 21] = [
    "devices", "scans", "events", "outages", "sec_alerts", "latency", "alerts", "audits", "risk_status", "traffic",
    "access_rules", "access_log", "ip_claims", "metrics", "metrics_hourly", "anomalies", "networks", "schedules",
    "reports", "speedtests", "messages",
];

/// Ajustes «clave:red» que también se van al borrar una red (credenciales incluidas).
const NETWORK_SETTINGS: [&str; 2] = ["gateway_token", "router_serial"];

/// Ajustes que guardan contraseñas, tokens, claves o el hash del PIN: no se exportan nunca.
pub fn is_secret_key(key: &str) -> bool {
    let k = key.split(':').next().unwrap_or(key);
    ["_pass", "_password", "_token", "_key", "_hash"].iter().any(|s| k.ends_with(s))
}

impl Store {
    // ------------------------------------------------------------ informes
    pub fn record_report(&self, network: &str, period: &str, since: &str, until: &str, path: Option<&str>) -> Result<()> {
        self.conn.execute(
            "INSERT INTO reports(network, at, period, since, until, path) VALUES(?,?,?,?,?,?)",
            params![network, now_iso(), period, since, until, path],
        )?;
        Ok(())
    }

    pub fn reports(&self, network: &str, limit: i64) -> Result<Vec<ReportRow>> {
        let mut st = self
            .conn
            .prepare("SELECT at, period, since, until, path FROM reports WHERE network=? ORDER BY id DESC LIMIT ?")?;
        st.query_map(params![network, limit], |r| {
            Ok(ReportRow { at: r.get(0)?, period: r.get(1)?, since: r.get(2)?, until: r.get(3)?, path: r.get(4)? })
        })?
        .collect()
    }

    pub fn last_report_at(&self, network: &str, period: &str) -> Result<Option<String>> {
        self.conn
            .query_row("SELECT at FROM reports WHERE network=? AND period=? ORDER BY id DESC LIMIT 1", [network, period], |r| r.get(0))
            .optional()
    }

    // ------------------------------------------------------------ redes guardadas
    pub fn known_networks(&self) -> Result<Vec<KnownNetwork>> {
        let mut st = self.conn.prepare(
            "SELECT n.network, p.name, p.control_backend, \
             (SELECT COUNT(*) FROM devices d WHERE d.network=n.network), \
             (SELECT at FROM scans s WHERE s.network=n.network ORDER BY id DESC LIMIT 1), \
             (SELECT COUNT(*) FROM scans s WHERE s.network=n.network), \
             (SELECT COUNT(*) FROM alerts a WHERE a.network=n.network AND a.reviewed=0) \
             FROM (SELECT network FROM devices UNION SELECT network FROM networks) n \
             LEFT JOIN networks p ON p.network=n.network ORDER BY n.network",
        )?;
        st.query_map([], |r| {
            Ok(KnownNetwork {
                network: r.get(0)?,
                name: r.get(1)?,
                backend: r.get(2)?,
                devices: r.get(3)?,
                last_scan: r.get(4)?,
                scans: r.get(5)?,
                open_alerts: r.get(6)?,
            })
        })?
        .collect()
    }

    pub fn rename_network(&self, network: &str, name: &str) -> Result<()> {
        self.ensure_network(network)?;
        let name = Some(name.trim()).filter(|n| !n.is_empty());
        self.conn.execute("UPDATE networks SET name=? WHERE network=?", params![name, network])?;
        Ok(())
    }

    /// Borra todo lo guardado de una red, también sus contraseñas. Los ajustes generales no se tocan.
    pub fn delete_network_data(&self, network: &str) -> Result<()> {
        let tx = self.conn.unchecked_transaction()?;
        tx.execute("DELETE FROM scan_devices WHERE scan_id IN (SELECT id FROM scans WHERE network=?)", [network])?;
        tx.execute(
            "DELETE FROM settings WHERE key IN (SELECT 'agent_token:' || UPPER(COALESCE(mac, key)) FROM devices WHERE network=?)",
            [network],
        )?;
        for table in NETWORK_TABLES {
            tx.execute(&format!("DELETE FROM {table} WHERE network=?"), [network])?;
        }
        let keys: Vec<String> = {
            let mut st = tx.prepare("SELECT key FROM settings")?;
            st.query_map([], |r| r.get(0))?.collect::<Result<_>>()?
        };
        for k in keys {
            let Some((base, rest)) = k.split_once(':') else { continue };
            let ours = NETWORK_SETTINGS.contains(&base) || ["_user", "_pass", "_opts"].iter().any(|s| base.ends_with(s));
            if ours && rest == network {
                tx.execute("DELETE FROM settings WHERE key=?", [&k])?;
            }
        }
        tx.commit()
    }

    // ------------------------------------------------------------ avisos enviados
    pub fn add_message(&self, network: &str, m: &SentMessage) -> Result<()> {
        self.conn.execute(
            "INSERT INTO messages(network, at, mac, name, msg_id, kind, title, text, due, status) VALUES(?,?,?,?,?,?,?,?,?,?)",
            params![network, m.at, m.mac.to_uppercase(), m.name, m.msg_id, m.kind, m.title, m.text, m.due, m.status],
        )?;
        Ok(())
    }

    pub fn messages(&self, network: &str, mac: &str, limit: i64) -> Result<Vec<SentMessage>> {
        let mut st = self.conn.prepare(
            "SELECT at, mac, name, msg_id, kind, COALESCE(title,''), COALESCE(text,''), due, status FROM messages \
             WHERE network=? AND mac=? ORDER BY id DESC LIMIT ?",
        )?;
        st.query_map(params![network, mac.to_uppercase(), limit], |r| {
            Ok(SentMessage {
                at: r.get(0)?,
                mac: r.get(1)?,
                name: r.get(2)?,
                msg_id: r.get(3)?,
                kind: r.get(4)?,
                title: r.get(5)?,
                text: r.get(6)?,
                due: r.get(7)?,
                status: r.get(8)?,
            })
        })?
        .collect()
    }

    pub fn set_message_status(&self, network: &str, msg_id: &str, status: &str) -> Result<()> {
        self.conn.execute("UPDATE messages SET status=? WHERE network=? AND msg_id=?", [status, network, msg_id])?;
        Ok(())
    }

    // ------------------------------------------------------------ privacidad y diagnóstico
    pub fn integrity(&self) -> Result<String> {
        self.conn.query_row("PRAGMA integrity_check", [], |r| r.get(0))
    }

    /// Filas de cada tabla.
    pub fn table_counts(&self) -> Result<BTreeMap<String, i64>> {
        let names: Vec<String> = {
            let mut st = self.conn.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")?;
            st.query_map([], |r| r.get(0))?.collect::<Result<_>>()?
        };
        names
            .into_iter()
            .map(|t| {
                let n = self.conn.query_row(&format!("SELECT COUNT(*) FROM \"{t}\""), [], |r| r.get(0))?;
                Ok((t, n))
            })
            .collect()
    }

    /// Todo lo guardado, en JSON y sin contraseñas, tokens ni claves.
    pub fn export_all(&self) -> Result<serde_json::Value> {
        let mut tables = serde_json::Map::new();
        for table in self.table_counts()?.into_keys() {
            let mut st = self.conn.prepare(&format!("SELECT * FROM \"{table}\""))?;
            let cols: Vec<String> = st.column_names().iter().map(|c| c.to_string()).collect();
            let mut rows = st.query([])?;
            let mut out = vec![];
            while let Some(r) = rows.next()? {
                let mut obj = serde_json::Map::new();
                for (i, c) in cols.iter().enumerate() {
                    let v = match r.get_ref(i)? {
                        ValueRef::Null => serde_json::Value::Null,
                        ValueRef::Integer(n) => n.into(),
                        ValueRef::Real(f) => f.into(),
                        ValueRef::Text(t) => String::from_utf8_lossy(t).into(),
                        ValueRef::Blob(_) => "(binario)".into(),
                    };
                    obj.insert(c.clone(), v);
                }
                if table == "settings" && obj["key"].as_str().is_none_or(is_secret_key) {
                    continue;
                }
                out.push(serde_json::Value::Object(obj));
            }
            tables.insert(table, out.into());
        }
        Ok(serde_json::json!({
            "app": "WifiQuién", "version": crate::VERSION, "exported": now_iso(), "tables": tables,
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const NET: &str = "192.168.50.0/24";

    #[test]
    fn export_hides_secrets_and_delete_is_per_network() {
        let s = Store::in_memory().unwrap();
        for k in ["assistant_key", "mqtt_password", "admin_pin_hash", "gateway_token:192.168.50.0/24", "openwrt_pass:192.168.50.0/24"] {
            s.set_setting(k, "SECRETO").unwrap();
        }
        s.set_setting("openwrt_user:192.168.50.0/24", "ana").unwrap();
        s.set_setting("gateway_token:192.168.60.0/24", "OTRA").unwrap();
        s.set_setting("theme", "claro").unwrap();
        let out = s.export_all().unwrap().to_string();
        assert!(!out.contains("SECRETO") && !out.contains("OTRA"));
        assert!(out.contains("claro"));

        s.ensure_network(NET).unwrap();
        s.ensure_network("192.168.60.0/24").unwrap();
        s.rename_network(NET, " Casa ").unwrap();
        assert_eq!(s.known_networks().unwrap()[0].name.as_deref(), Some("Casa"));
        s.record_report(NET, "diario", "a", "b", None).unwrap();
        s.delete_network_data(NET).unwrap();
        assert_eq!(s.known_networks().unwrap().len(), 1);
        assert!(s.reports(NET, 5).unwrap().is_empty());
        assert_eq!(s.get_setting("openwrt_pass:192.168.50.0/24").unwrap(), None);
        assert_eq!(s.get_setting("openwrt_user:192.168.50.0/24").unwrap(), None);
        assert!(s.get_setting("gateway_token:192.168.60.0/24").unwrap().is_some());
        assert_eq!(s.get_setting("theme").unwrap().as_deref(), Some("claro"));
        assert_eq!(s.integrity().unwrap(), "ok");
    }

    #[test]
    fn messages_by_device() {
        let s = Store::in_memory().unwrap();
        let m = SentMessage {
            at: now_iso(),
            mac: "aa:bb:cc:00:00:01".into(),
            name: Some("Portátil".into()),
            msg_id: "m1".into(),
            kind: "autorizacion".into(),
            title: "¿Puedo?".into(),
            text: String::new(),
            due: None,
            status: "entregado".into(),
        };
        s.add_message(NET, &m).unwrap();
        s.set_message_status(NET, "m1", "aceptada").unwrap();
        let m = s.messages(NET, "AA:BB:CC:00:00:01", 10).unwrap();
        assert_eq!((m.len(), m[0].status.as_str()), (1, "aceptada"));
        assert!(s.messages(NET, "AA:BB:CC:00:00:02", 10).unwrap().is_empty());
    }
}
