//! Bloqueos, registro de operaciones, horarios y perfil de control de cada red.

use std::collections::HashMap;

use rusqlite::{OptionalExtension, Row, params};
use serde::Serialize;

use super::{Result, Store};
use crate::util::{iso_hours_ago, now_iso};

#[derive(Debug, Clone, Default, Serialize)]
pub struct AccessRule {
    pub mac: String,
    pub device_key: Option<String>,
    pub name: Option<String>,
    pub reason: Option<String>,
    pub status: String,
    pub updated_at: String,
    pub scope: Option<String>,
    pub backend: Option<String>,
    pub expires_at: Option<String>,
}

impl AccessRule {
    fn from_row(r: &Row) -> Result<Self> {
        Ok(Self {
            mac: r.get("mac")?,
            device_key: r.get("device_key")?,
            name: r.get("name")?,
            reason: r.get("reason")?,
            status: r.get("status")?,
            updated_at: r.get("updated_at")?,
            scope: r.get("scope")?,
            backend: r.get("backend")?,
            expires_at: r.get("expires_at")?,
        })
    }
    pub fn label(&self) -> &str {
        self.name.as_deref().filter(|n| !n.is_empty()).unwrap_or(&self.mac)
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct AccessLog {
    pub at: String,
    pub mac: String,
    pub name: Option<String>,
    pub operation: String,
    pub result: String,
    pub detail: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize)]
pub struct Schedule {
    pub id: i64,
    pub mac: String,
    pub name: String,
    pub kind: String,
    pub start_time: String,
    pub end_time: String,
    pub days: String,
    pub date_from: Option<String>,
    pub date_to: Option<String>,
    pub enabled: bool,
    pub last_action: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize)]
pub struct NetworkProfile {
    pub name: Option<String>,
    pub control_backend: Option<String>,
    pub gateway_url: Option<String>,
    pub notes: Option<String>,
}

impl Store {
    pub fn access_rules(&self, network: &str) -> Result<Vec<AccessRule>> {
        let mut st = self.conn.prepare("SELECT * FROM access_rules WHERE network=? ORDER BY updated_at DESC")?;
        st.query_map([network], AccessRule::from_row)?.collect()
    }

    pub fn access_rule(&self, network: &str, mac: &str) -> Result<Option<AccessRule>> {
        self.conn
            .query_row(
                "SELECT * FROM access_rules WHERE network=? AND mac=?",
                params![network, mac.to_uppercase()],
                AccessRule::from_row,
            )
            .optional()
    }

    /// Guarda (o sustituye) el bloqueo de una MAC.
    pub fn save_access_rule(&self, network: &str, r: &AccessRule) -> Result<()> {
        self.conn.execute(
            "INSERT INTO access_rules(network, mac, device_key, name, action, reason, status, created_at, updated_at, \
             scope, backend, expires_at) VALUES(?1,?2,?3,?4,'bloquear',?5,?6,?7,?7,?8,?9,?10) \
             ON CONFLICT(network, mac) DO UPDATE SET device_key=excluded.device_key, name=excluded.name, \
             reason=excluded.reason, status=excluded.status, updated_at=excluded.updated_at, scope=excluded.scope, \
             backend=excluded.backend, expires_at=excluded.expires_at",
            params![
                network,
                r.mac.to_uppercase(),
                r.device_key,
                r.name,
                r.reason,
                r.status,
                now_iso(),
                r.scope,
                r.backend,
                r.expires_at
            ],
        )?;
        Ok(())
    }

    pub fn set_access_status(&self, network: &str, mac: &str, status: &str) -> Result<()> {
        self.conn.execute(
            "UPDATE access_rules SET status=?, updated_at=? WHERE network=? AND mac=?",
            params![status, now_iso(), network, mac.to_uppercase()],
        )?;
        Ok(())
    }

    pub fn delete_access_rule(&self, network: &str, mac: &str) -> Result<()> {
        self.conn.execute("DELETE FROM access_rules WHERE network=? AND mac=?", params![network, mac.to_uppercase()])?;
        Ok(())
    }

    pub fn log_access(&self, network: &str, mac: &str, name: &str, operation: &str, result: &str, detail: &str) -> Result<()> {
        self.conn.execute(
            "INSERT INTO access_log(network, at, mac, name, operation, result, detail) VALUES(?,?,?,?,?,?,?)",
            params![network, now_iso(), mac.to_uppercase(), name, operation, result, detail],
        )?;
        Ok(())
    }

    pub fn access_log(&self, network: &str, limit: i64) -> Result<Vec<AccessLog>> {
        let mut st = self.conn.prepare(
            "SELECT at, mac, name, operation, result, detail FROM access_log WHERE network=? ORDER BY id DESC LIMIT ?",
        )?;
        st.query_map(params![network, limit], |r| {
            Ok(AccessLog {
                at: r.get(0)?,
                mac: r.get(1)?,
                name: r.get(2)?,
                operation: r.get(3)?,
                result: r.get(4)?,
                detail: r.get(5)?,
            })
        })?
        .collect()
    }

    /// ¿Ha aparecido el aparato en algún escaneo posterior a `since`?
    pub fn seen_since(&self, network: &str, key: &str, since: &str) -> Result<bool> {
        self.conn.query_row(
            "SELECT EXISTS(SELECT 1 FROM scan_devices sd JOIN scans s ON s.id=sd.scan_id \
             WHERE s.network=? AND sd.key=? AND s.at>?)",
            params![network, key, since],
            |r| r.get(0),
        )
    }

    pub fn scans_since(&self, network: &str, since: &str) -> Result<i64> {
        self.conn.query_row(
            "SELECT COUNT(*) FROM scans WHERE network=? AND at>? \
             AND EXISTS (SELECT 1 FROM scan_devices sd WHERE sd.scan_id=scans.id)",
            params![network, since],
            |r| r.get(0),
        )
    }

    // ------------------------------------------------------------ horarios
    pub fn schedules(&self, network: &str) -> Result<Vec<Schedule>> {
        let mut st = self.conn.prepare("SELECT * FROM schedules WHERE network=? ORDER BY id")?;
        st.query_map([network], |r| {
            let text = |c: &str| r.get::<_, Option<String>>(c).map(Option::unwrap_or_default);
            Ok(Schedule {
                id: r.get("id")?,
                mac: r.get("mac")?,
                name: r.get("name")?,
                kind: r.get("kind")?,
                start_time: text("start_time")?,
                end_time: text("end_time")?,
                days: text("days")?,
                date_from: r.get("date_from")?,
                date_to: r.get("date_to")?,
                enabled: r.get::<_, i64>("enabled")? != 0,
                last_action: r.get("last_action")?,
            })
        })?
        .collect()
    }

    pub fn add_schedule(&self, network: &str, s: &Schedule) -> Result<i64> {
        let name: String = s.name.chars().take(80).collect();
        self.conn.execute(
            "INSERT INTO schedules(network, mac, name, kind, start_time, end_time, days, date_from, date_to, created) \
             VALUES(?,?,?,?,?,?,?,?,?,?)",
            params![network, s.mac, name, s.kind, s.start_time, s.end_time, s.days, s.date_from, s.date_to, now_iso()],
        )?;
        Ok(self.conn.last_insert_rowid())
    }

    pub fn set_schedule_enabled(&self, id: i64, enabled: bool) -> Result<()> {
        self.conn.execute("UPDATE schedules SET enabled=? WHERE id=?", params![enabled as i64, id])?;
        Ok(())
    }

    pub fn set_schedule_action(&self, id: i64, action: &str) -> Result<()> {
        self.conn.execute("UPDATE schedules SET last_action=? WHERE id=?", params![action, id])?;
        Ok(())
    }

    pub fn delete_schedule(&self, id: i64) -> Result<()> {
        self.conn.execute("DELETE FROM schedules WHERE id=?", [id])?;
        Ok(())
    }

    // ------------------------------------------------------------ perfil de la red
    pub fn ensure_network(&self, network: &str) -> Result<()> {
        self.conn.execute("INSERT OR IGNORE INTO networks(network, created) VALUES(?,?)", params![network, now_iso()])?;
        Ok(())
    }

    pub fn network_profile(&self, network: &str) -> Result<NetworkProfile> {
        let found = self
            .conn
            .query_row("SELECT name, control_backend, gateway_url, notes FROM networks WHERE network=?", [network], |r| {
                Ok(NetworkProfile { name: r.get(0)?, control_backend: r.get(1)?, gateway_url: r.get(2)?, notes: r.get(3)? })
            })
            .optional()?;
        Ok(found.unwrap_or_default())
    }

    pub fn set_control_backend(&self, network: &str, backend: &str) -> Result<()> {
        self.ensure_network(network)?;
        self.conn.execute("UPDATE networks SET control_backend=? WHERE network=?", params![backend, network])?;
        Ok(())
    }

    pub fn set_gateway_url(&self, network: &str, url: &str) -> Result<()> {
        self.ensure_network(network)?;
        self.conn.execute("UPDATE networks SET gateway_url=? WHERE network=?", params![url, network])?;
        Ok(())
    }

    /// {MAC: (bytes de bajada, bytes de subida)} del periodo, sumando lo que ha medido el gateway.
    pub fn device_totals(&self, network: &str, hours: f64) -> Result<HashMap<String, (i64, i64)>> {
        let mut st = self.conn.prepare(
            "SELECT device_key, TOTAL(CASE WHEN metric='bytes_bajada_aparato' THEN value END), \
             TOTAL(CASE WHEN metric='bytes_subida_aparato' THEN value END) FROM metrics WHERE network=? AND at>=? \
             AND metric IN ('bytes_bajada_aparato','bytes_subida_aparato') GROUP BY device_key",
        )?;
        st.query_map(params![network, iso_hours_ago(hours)], |r| {
            Ok((r.get(0)?, (r.get::<_, f64>(1)? as i64, r.get::<_, f64>(2)? as i64)))
        })?
        .collect()
    }
}
