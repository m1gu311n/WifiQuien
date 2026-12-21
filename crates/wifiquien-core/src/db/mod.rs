//! Guarda dispositivos conocidos e historial en SQLite, en el propio equipo.
//!
//! Usa el mismo archivo y el mismo esquema que la versión en Python (0.9.1), así que
//! quien actualice conserva sus nombres, su historial y su progreso sin convertir nada.
//! Nada sale del ordenador: no hay servidor ni telemetría.

use std::collections::HashSet;
use std::path::{Path, PathBuf};

use rusqlite::{Connection, OptionalExtension, Row, params};
use serde::Serialize;

use crate::classify::classify;
use crate::oui;
use crate::paths::data_dir;
use crate::scanner::Device;
use crate::util::now_iso;

mod connection;
mod control;
mod history;
mod metrics;
mod people;
mod reports;
pub use connection::*;
pub use control::*;
pub use history::*;
pub use metrics::*;
pub use people::*;
pub use reports::*;

pub const SCHEMA_VERSION: i32 = 7;

pub const SCHEMA: &str = r#"
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS devices (
    key TEXT NOT NULL, network TEXT NOT NULL, mac TEXT, ip TEXT, hostname TEXT, vendor TEXT, alias TEXT,
    known INTEGER NOT NULL DEFAULT 0, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
    is_gateway INTEGER NOT NULL DEFAULT 0, is_self INTEGER NOT NULL DEFAULT 0,
    auto_type TEXT, user_type TEXT, open_ports TEXT, ports_checked_at TEXT,
    PRIMARY KEY (key, network)
);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL,
    device_count INTEGER NOT NULL, new_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS scan_devices (scan_id INTEGER NOT NULL, key TEXT NOT NULL, PRIMARY KEY (scan_id, key));
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, key TEXT NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, scope TEXT NOT NULL,
    started_at TEXT NOT NULL, ended_at TEXT
);
CREATE TABLE IF NOT EXISTS sec_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS latency (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, router_ms REAL, internet_ms REAL
);
CREATE INDEX IF NOT EXISTS latency_net_at ON latency(network, at);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, category TEXT NOT NULL,
    severity TEXT NOT NULL, device_key TEXT, title TEXT NOT NULL, detail TEXT, reason TEXT, advice TEXT,
    dedup TEXT, reviewed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS alerts_net_at ON alerts(network, at);
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, score INTEGER NOT NULL, findings TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS risk_status (
    network TEXT NOT NULL, risk_id TEXT NOT NULL, status TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (network, risk_id)
);
CREATE TABLE IF NOT EXISTS traffic (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, scope TEXT NOT NULL,
    rx INTEGER NOT NULL, tx INTEGER NOT NULL, seconds REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS traffic_net_at ON traffic(network, scope, at);
CREATE TABLE IF NOT EXISTS access_rules (
    network TEXT NOT NULL, mac TEXT NOT NULL, device_key TEXT, name TEXT, action TEXT NOT NULL, reason TEXT,
    status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY (network, mac)
);
CREATE TABLE IF NOT EXISTS access_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, mac TEXT NOT NULL, name TEXT,
    operation TEXT NOT NULL, result TEXT NOT NULL, detail TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, mac TEXT NOT NULL, name TEXT,
    msg_id TEXT NOT NULL, kind TEXT NOT NULL, title TEXT, text TEXT, due TEXT, status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ip_claims (network TEXT NOT NULL, at TEXT NOT NULL, ip TEXT NOT NULL, mac TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ip_claims_net_ip ON ip_claims(network, ip, at);
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, metric TEXT NOT NULL, value REAL,
    unit TEXT NOT NULL, device_key TEXT NOT NULL DEFAULT '', source TEXT NOT NULL, method TEXT NOT NULL,
    kind TEXT NOT NULL, reliability REAL NOT NULL DEFAULT 1.0
);
CREATE INDEX IF NOT EXISTS metrics_q ON metrics(network, metric, at);
CREATE INDEX IF NOT EXISTS metrics_dev ON metrics(network, device_key, metric, at);
CREATE TABLE IF NOT EXISTS metrics_hourly (
    network TEXT NOT NULL, hour TEXT NOT NULL, metric TEXT NOT NULL, device_key TEXT NOT NULL DEFAULT '',
    n INTEGER NOT NULL, total REAL NOT NULL, vmin REAL, vmax REAL, unit TEXT NOT NULL,
    PRIMARY KEY (network, hour, metric, device_key)
);
CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL,
    device_key TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, evidence TEXT NOT NULL, reason TEXT NOT NULL,
    confidence REAL NOT NULL, score INTEGER NOT NULL, explanations TEXT NOT NULL, advice TEXT NOT NULL,
    dedup TEXT NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS anomalies_net ON anomalies(network, at);
CREATE TABLE IF NOT EXISTS networks (
    network TEXT PRIMARY KEY, name TEXT, control_backend TEXT, gateway_url TEXT, notes TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, mac TEXT NOT NULL, name TEXT NOT NULL,
    kind TEXT NOT NULL, start_time TEXT, end_time TEXT, days TEXT, date_from TEXT, date_to TEXT,
    enabled INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL, last_action TEXT
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL, period TEXT NOT NULL,
    since TEXT NOT NULL, until TEXT NOT NULL, path TEXT
);
CREATE TABLE IF NOT EXISTS speedtests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL,
    down_mbps REAL, up_mbps REAL, ping_ms REAL
);
"#;

/// Columnas añadidas en versiones posteriores (se crean solas en bases de datos antiguas).
pub const EXTRA_COLUMNS: &[(&str, &[(&str, &str)])] = &[
    (
        "devices",
        &[
            ("notes", "TEXT"),
            ("room", "TEXT"),
            ("watch", "INTEGER NOT NULL DEFAULT 0"),
            ("tags", "TEXT"),
            ("trust", "TEXT"),
            ("owner", "TEXT"),
            ("critical", "INTEGER NOT NULL DEFAULT 0"),
        ],
    ),
    ("events", &[("detail", "TEXT")]),
    ("latency", &[("loss_pct", "REAL"), ("jitter_ms", "REAL")]),
    ("access_rules", &[("scope", "TEXT"), ("backend", "TEXT"), ("expires_at", "TEXT")]),
];

// Tipos de evento del historial
pub const NEW: &str = "nuevo";
pub const JOINED: &str = "entra";
pub const LEFT: &str = "sale";
pub const PORTS: &str = "puertos";
pub const IP_CHANGE: &str = "cambio_ip";
pub const MAC_CHANGE: &str = "cambio_mac";

// Nivel de confianza de un aparato (lo decide siempre el usuario)
pub const TRUST_OWN: &str = "propio";
pub const TRUST_TRUSTED: &str = "confianza";

pub fn default_path() -> PathBuf {
    data_dir().join("wifiquien.db")
}

pub type Result<T> = std::result::Result<T, rusqlite::Error>;

/// Fila de un aparato de la 0.0.1: clave, red, fabricante, nombre, MAC, ¿router?, ¿este equipo?
type OldDeviceRow = (String, String, Option<String>, Option<String>, Option<String>, bool, bool);

#[derive(Debug, Clone, Serialize, Default)]
pub struct StoredDevice {
    pub key: String,
    pub network: String,
    pub mac: Option<String>,
    pub ip: Option<String>,
    pub hostname: Option<String>,
    pub vendor: Option<String>,
    pub alias: Option<String>,
    pub known: bool,
    pub first_seen: String,
    pub last_seen: String,
    pub is_gateway: bool,
    pub is_self: bool,
    pub auto_type: Option<String>,
    pub user_type: Option<String>,
    pub open_ports: Option<Vec<u16>>,
    pub ports_checked_at: Option<String>,
    pub notes: Option<String>,
    pub room: Option<String>,
    pub watch: bool,
    pub tags: Vec<String>,
    pub trust: Option<String>,
    pub owner: Option<String>,
    pub critical: bool,
    pub is_new: bool,
    pub online: bool,
}

impl StoredDevice {
    pub fn display_name(&self) -> String {
        self.alias.clone().or_else(|| self.hostname.clone()).unwrap_or_else(|| "Sin nombre".into())
    }

    pub fn device_type(&self) -> String {
        self.user_type.clone().or_else(|| self.auto_type.clone()).unwrap_or_else(|| "desconocido".into())
    }

    pub fn private_mac(&self) -> bool {
        oui::is_private_mac(self.mac.as_deref())
    }

    pub fn trusted(&self) -> bool {
        matches!(self.trust.as_deref(), Some(TRUST_OWN | TRUST_TRUSTED)) || self.is_self || self.is_gateway
    }

    /// ¿Sabemos qué es? (nombre puesto, nombre de red o fabricante real).
    pub fn identified(&self) -> bool {
        self.alias.is_some()
            || self.hostname.is_some()
            || self.vendor.as_deref().is_some_and(|v| v != oui::UNKNOWN_LABEL)
    }

    fn from_row(r: &Row) -> Result<Self> {
        let ports: Option<String> = r.get("open_ports")?;
        let tags: Option<String> = r.get("tags")?;
        Ok(Self {
            key: r.get("key")?,
            network: r.get("network")?,
            mac: r.get("mac")?,
            ip: r.get("ip")?,
            hostname: r.get("hostname")?,
            vendor: r.get("vendor")?,
            alias: r.get("alias")?,
            known: r.get::<_, i64>("known")? != 0,
            first_seen: r.get("first_seen")?,
            last_seen: r.get("last_seen")?,
            is_gateway: r.get::<_, i64>("is_gateway")? != 0,
            is_self: r.get::<_, i64>("is_self")? != 0,
            auto_type: r.get("auto_type")?,
            user_type: r.get("user_type")?,
            open_ports: ports.and_then(|p| serde_json::from_str(&p).ok()),
            ports_checked_at: r.get("ports_checked_at")?,
            notes: r.get("notes")?,
            room: r.get("room")?,
            watch: r.get::<_, i64>("watch")? != 0,
            tags: tags.unwrap_or_default().split(',').filter(|x| !x.is_empty()).map(String::from).collect(),
            trust: r.get("trust")?,
            owner: r.get("owner")?,
            critical: r.get::<_, i64>("critical")? != 0,
            is_new: false,
            online: false,
        })
    }
}

#[derive(Debug, Clone, Serialize, serde::Deserialize)]
pub struct Event {
    pub at: String,
    pub kind: String,
    pub key: String,
    pub name: String,
    pub ip: Option<String>,
    pub device_type: String,
    pub detail: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ScanInfo {
    pub id: i64,
    pub at: String,
    pub device_count: i64,
    pub new_count: i64,
}

pub struct Store {
    pub path: PathBuf,
    pub conn: Connection,
}

impl Store {
    pub fn open(path: Option<&Path>) -> Result<Self> {
        let path = path.map(Path::to_path_buf).unwrap_or_else(default_path);
        let conn = Connection::open(&path)?;
        let mut s = Self { path, conn };
        s.migrate()?;
        Ok(s)
    }

    pub fn in_memory() -> Result<Self> {
        let mut s = Self { path: PathBuf::from(":memory:"), conn: Connection::open_in_memory()? };
        s.migrate()?;
        Ok(s)
    }

    fn columns(&self, table: &str) -> Result<HashSet<String>> {
        let mut st = self.conn.prepare(&format!("PRAGMA table_info({table})"))?;
        let names = st.query_map([], |r| r.get::<_, String>("name"))?.collect::<Result<_>>()?;
        Ok(names)
    }

    fn migrate(&mut self) -> Result<()> {
        let cols = self.columns("devices")?;
        if !cols.is_empty() && !cols.contains("auto_type") {
            // Versión 0.0.1: la clave primaria era solo la MAC. La pasamos a (MAC, red).
            let tx = self.conn.transaction()?;
            tx.execute("ALTER TABLE devices RENAME TO devices_v1", [])?;
            tx.execute_batch(SCHEMA)?;
            tx.execute(
                "INSERT OR IGNORE INTO devices(key, network, mac, ip, hostname, vendor, alias, known, \
                 first_seen, last_seen, is_self, is_gateway) \
                 SELECT key, network, mac, ip, hostname, vendor, alias, known, first_seen, last_seen, \
                 alias='Este equipo', alias='Router' FROM devices_v1",
                [],
            )?;
            tx.execute("DROP TABLE devices_v1", [])?;
            let rows: Vec<OldDeviceRow> = {
                let mut st = tx.prepare(
                    "SELECT key, network, vendor, hostname, mac, is_gateway, is_self FROM devices",
                )?;
                st.query_map([], |r| {
                    Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?, r.get::<_, i64>(5)? != 0, r.get::<_, i64>(6)? != 0))
                })?
                .collect::<Result<_>>()?
            };
            for (key, net, vendor, host, mac, gw, me) in rows {
                let auto = classify(vendor.as_deref(), host.as_deref(), mac.as_deref(), None, gw, me);
                tx.execute("UPDATE devices SET auto_type=? WHERE key=? AND network=?", params![auto, key, net])?;
            }
            tx.commit()?;
        } else {
            self.conn.execute_batch(SCHEMA)?;
        }
        for (table, columns) in EXTRA_COLUMNS {
            let have = self.columns(table)?;
            for (name, decl) in *columns {
                if !have.contains(*name) {
                    self.conn.execute(&format!("ALTER TABLE {table} ADD COLUMN {name} {decl}"), [])?;
                }
            }
        }
        self.set_setting("schema_version", &SCHEMA_VERSION.to_string())
    }

    // --- ajustes -------------------------------------------------------------
    pub fn get_setting(&self, key: &str) -> Result<Option<String>> {
        self.conn
            .query_row("SELECT value FROM settings WHERE key=?", [key], |r| r.get(0))
            .optional()
            .map(Option::flatten)
    }

    pub fn set_setting(&self, key: &str, value: &str) -> Result<()> {
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            params![key, value],
        )?;
        Ok(())
    }

    // --- escaneos ------------------------------------------------------------
    /// Un móvil puede cambiar de MAC privada. Si ya conocemos uno con el mismo nombre
    /// y también con MAC privada, es el mismo aparato: actualizamos su MAC en lugar de
    /// darlo por nuevo.
    fn merge_private(conn: &Connection, network: &str, d: &Device, now: &str) -> Result<bool> {
        let Some(host) = d.hostname.as_deref() else { return Ok(false) };
        if !d.private_mac() {
            return Ok(false);
        }
        let row: Option<(String, Option<String>)> = conn
            .query_row(
                "SELECT key, mac FROM devices WHERE network=? AND LOWER(hostname)=LOWER(?) AND key<>?",
                params![network, host, d.key()],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?;
        let Some((old_key, old_mac)) = row else { return Ok(false) };
        if !oui::is_private_mac(old_mac.as_deref()) {
            return Ok(false);
        }
        conn.execute(
            "UPDATE devices SET key=?, mac=? WHERE key=? AND network=?",
            params![d.key(), d.mac, old_key, network],
        )?;
        conn.execute("UPDATE events SET key=? WHERE key=? AND network=?", params![d.key(), old_key, network])?;
        conn.execute(
            "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
            params![
                network,
                now,
                d.key(),
                MAC_CHANGE,
                format!("{} → {} ({host})", old_mac.unwrap_or_default(), d.mac.clone().unwrap_or_default())
            ],
        )?;
        Ok(true)
    }

    /// Guarda el resultado de un escaneo y devuelve los dispositivos con la marca de «nuevo».
    ///
    /// Un dispositivo es nuevo si nunca se había visto en esta red. El primer escaneo
    /// de una red no marca nada como nuevo: todo lo que hay es el punto de partida.
    pub fn record_scan(&mut self, network: &str, devices: &[Device]) -> Result<Vec<StoredDevice>> {
        let now = now_iso();
        let prev: Option<i64> = self
            .conn
            .query_row("SELECT id FROM scans WHERE network=? ORDER BY id DESC LIMIT 1", [network], |r| r.get(0))
            .optional()?;
        let first_scan = prev.is_none();
        let prev_online = match prev {
            Some(id) => self.scan_keys(id)?,
            None => HashSet::new(),
        };
        let mut new_keys = HashSet::new();
        let tx = self.conn.transaction()?;
        for d in devices {
            let key = d.key();
            let find = |c: &Connection| -> Result<Option<(Option<String>, Option<String>)>> {
                c.query_row(
                    "SELECT open_ports, ip FROM devices WHERE key=? AND network=?",
                    params![key, network],
                    |r| Ok((r.get(0)?, r.get(1)?)),
                )
                .optional()
            };
            let mut exists = find(&tx)?;
            if exists.is_none() && Self::merge_private(&tx, network, d, &now)? {
                exists = find(&tx)?;
            }
            match exists {
                Some((ports, old_ip)) => {
                    if let Some(old) = old_ip.filter(|o| !first_scan && *o != d.ip) {
                        tx.execute(
                            "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
                            params![network, now, key, IP_CHANGE, format!("{old} → {}", d.ip)],
                        )?;
                    }
                    let ports: Option<Vec<u16>> = ports.and_then(|p| serde_json::from_str(&p).ok());
                    let auto = classify(
                        Some(&d.vendor),
                        d.hostname.as_deref(),
                        d.mac.as_deref(),
                        ports.as_deref(),
                        d.is_gateway,
                        d.is_self,
                    );
                    tx.execute(
                        "UPDATE devices SET ip=?, mac=?, hostname=COALESCE(?, hostname), vendor=?, last_seen=?, \
                         is_gateway=?, is_self=?, auto_type=? WHERE key=? AND network=?",
                        params![d.ip, d.mac, d.hostname, d.vendor, now, d.is_gateway, d.is_self, auto, key, network],
                    )?;
                }
                None => {
                    let known = first_scan || d.is_self;
                    let alias = if d.is_self {
                        Some("Este equipo")
                    } else if d.is_gateway {
                        Some("Router")
                    } else {
                        None
                    };
                    tx.execute(
                        "INSERT INTO devices(key, network, mac, ip, hostname, vendor, alias, known, first_seen, \
                         last_seen, is_gateway, is_self, auto_type) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        params![
                            key, network, d.mac, d.ip, d.hostname, d.vendor, alias, known, now, now,
                            d.is_gateway, d.is_self, d.auto_type()
                        ],
                    )?;
                    if !first_scan && !d.is_self {
                        new_keys.insert(key);
                    }
                }
            }
        }
        tx.execute(
            "INSERT INTO scans(network, at, device_count, new_count) VALUES(?,?,?,?)",
            params![network, now, devices.len() as i64, new_keys.len() as i64],
        )?;
        let scan_id = tx.last_insert_rowid();
        let online: HashSet<String> = devices.iter().map(Device::key).collect();
        for k in &online {
            tx.execute("INSERT OR IGNORE INTO scan_devices(scan_id, key) VALUES(?, ?)", params![scan_id, k])?;
        }
        if !first_scan {
            let mut events: Vec<(&String, &str)> = new_keys.iter().map(|k| (k, NEW)).collect();
            if !prev_online.is_empty() {
                // los escaneos de la 0.0.1 no guardaban quién estaba
                events.extend(
                    online.iter().filter(|k| !prev_online.contains(*k) && !new_keys.contains(*k)).map(|k| (k, JOINED)),
                );
                events.extend(prev_online.iter().filter(|k| !online.contains(*k)).map(|k| (k, LEFT)));
            }
            for (k, kind) in events {
                tx.execute(
                    "INSERT INTO events(network, at, key, kind) VALUES(?,?,?,?)",
                    params![network, now, k, kind],
                )?;
            }
        }
        tx.commit()?;
        let mut result: Vec<StoredDevice> =
            self.devices(network)?.into_iter().filter(|s| online.contains(&s.key)).collect();
        for s in &mut result {
            s.online = true;
            s.is_new = new_keys.contains(&s.key);
        }
        Ok(result)
    }

    pub fn last_scan(&self, network: &str) -> Result<Option<ScanInfo>> {
        self.conn
            .query_row(
                "SELECT id, at, device_count, new_count FROM scans WHERE network=? ORDER BY id DESC LIMIT 1",
                [network],
                |r| Ok(ScanInfo { id: r.get(0)?, at: r.get(1)?, device_count: r.get(2)?, new_count: r.get(3)? }),
            )
            .optional()
    }

    pub fn scan_keys(&self, scan_id: i64) -> Result<HashSet<String>> {
        let mut st = self.conn.prepare("SELECT key FROM scan_devices WHERE scan_id=?")?;
        let keys = st.query_map([scan_id], |r| r.get(0))?.collect::<Result<_>>()?;
        Ok(keys)
    }

    pub fn events(&self, network: &str, limit: i64) -> Result<Vec<Event>> {
        let mut st = self.conn.prepare(
            "SELECT e.at, e.kind, e.key, e.detail, d.alias, d.hostname, d.ip, d.user_type, d.auto_type \
             FROM events e LEFT JOIN devices d ON d.key=e.key AND d.network=e.network \
             WHERE e.network=? ORDER BY e.id DESC LIMIT ?",
        )?;
        let rows = st
            .query_map(params![network, limit], |r| {
                let alias: Option<String> = r.get(4)?;
                let host: Option<String> = r.get(5)?;
                let user: Option<String> = r.get(7)?;
                let auto: Option<String> = r.get(8)?;
                Ok(Event {
                    at: r.get(0)?,
                    kind: r.get(1)?,
                    key: r.get(2)?,
                    detail: r.get(3)?,
                    name: alias.or(host).unwrap_or_else(|| "Sin nombre".into()),
                    ip: r.get(6)?,
                    device_type: user.or(auto).unwrap_or_else(|| "desconocido".into()),
                })
            })?
            .collect::<Result<_>>()?;
        Ok(rows)
    }

    // --- dispositivos --------------------------------------------------------
    /// Todos los aparatos de una red; marca como «en línea» los del último escaneo.
    pub fn devices(&self, network: &str) -> Result<Vec<StoredDevice>> {
        let mut st = self.conn.prepare("SELECT * FROM devices WHERE network=? ORDER BY last_seen DESC")?;
        let list = st.query_map([network], StoredDevice::from_row)?.collect::<Result<Vec<_>>>()?;
        Ok(list)
    }

    /// Como `devices`, con `online` según el último escaneo.
    pub fn devices_with_status(&self, network: &str) -> Result<Vec<StoredDevice>> {
        let online = match self.last_scan(network)? {
            Some(s) => self.scan_keys(s.id)?,
            None => HashSet::new(),
        };
        let mut list = self.devices(network)?;
        for d in &mut list {
            d.online = online.contains(&d.key);
        }
        Ok(list)
    }

    /// Busca un dispositivo por MAC, por IP o por su clave.
    pub fn find_key(&self, network: &str, ident: &str) -> Result<Option<String>> {
        let ident = ident.trim().to_uppercase().replace('-', ":");
        self.conn
            .query_row(
                "SELECT key FROM devices WHERE network=? AND (UPPER(mac)=? OR ip=? OR key=?) ORDER BY last_seen DESC",
                params![network, ident, ident.to_lowercase(), ident],
                |r| r.get(0),
            )
            .optional()
    }

    pub fn device(&self, network: &str, ident: &str) -> Result<Option<StoredDevice>> {
        let Some(key) = self.find_key(network, ident)? else { return Ok(None) };
        Ok(self.devices(network)?.into_iter().find(|d| d.key == key))
    }

    fn update(&self, network: &str, ident: &str, sql: &str, values: &[&dyn rusqlite::ToSql]) -> Result<bool> {
        let Some(key) = self.find_key(network, ident)? else { return Ok(false) };
        let mut all: Vec<&dyn rusqlite::ToSql> = values.to_vec();
        all.push(&key);
        all.push(&network);
        self.conn.execute(&format!("UPDATE devices SET {sql} WHERE key=? AND network=?"), all.as_slice())?;
        Ok(true)
    }

    fn blank_to_none(s: &str) -> Option<String> {
        let t = s.trim();
        if t.is_empty() { None } else { Some(t.to_string()) }
    }

    pub fn rename(&self, network: &str, ident: &str, alias: &str) -> Result<bool> {
        let alias = if alias.is_empty() { None } else { Some(alias.to_string()) };
        self.update(network, ident, "alias=?", &[&alias])
    }

    pub fn set_known(&self, network: &str, ident: &str, known: bool) -> Result<bool> {
        self.update(network, ident, "known=?", &[&known])
    }

    /// Tipo elegido por el usuario (None = volver al automático).
    pub fn set_type(&self, network: &str, ident: &str, type_id: Option<&str>) -> Result<bool> {
        self.update(network, ident, "user_type=?", &[&type_id])
    }

    pub fn set_notes(&self, network: &str, ident: &str, notes: &str) -> Result<bool> {
        self.update(network, ident, "notes=?", &[&Self::blank_to_none(notes)])
    }

    pub fn set_room(&self, network: &str, ident: &str, room: &str) -> Result<bool> {
        self.update(network, ident, "room=?", &[&Self::blank_to_none(room)])
    }

    pub fn set_watch(&self, network: &str, ident: &str, watch: bool) -> Result<bool> {
        self.update(network, ident, "watch=?", &[&watch])
    }

    pub fn set_tags(&self, network: &str, ident: &str, tags: &[String]) -> Result<bool> {
        let mut clean: Vec<String> = tags
            .iter()
            .map(|x| x.trim().replace(',', " ").chars().take(30).collect::<String>())
            .filter(|x| !x.is_empty())
            .collect();
        clean.sort();
        clean.dedup();
        let joined = if clean.is_empty() { None } else { Some(clean.join(",")) };
        self.update(network, ident, "tags=?", &[&joined])
    }

    /// propio / confianza / None. Un aparato de confianza cuenta también como conocido.
    pub fn set_trust(&self, network: &str, ident: &str, trust: Option<&str>) -> Result<bool> {
        match trust {
            Some(t @ (TRUST_OWN | TRUST_TRUSTED)) => self.update(network, ident, "trust=?, known=1", &[&t]),
            Some(_) => Err(rusqlite::Error::InvalidParameterName("nivel de confianza no válido".into())),
            None => self.update(network, ident, "trust=NULL", &[]),
        }
    }

    pub fn set_owner(&self, network: &str, ident: &str, owner: Option<&str>) -> Result<bool> {
        let clean: String = owner.unwrap_or("").split_whitespace().collect::<Vec<_>>().join(" ").chars().take(40).collect();
        let v = if clean.is_empty() { None } else { Some(clean) };
        self.update(network, ident, "owner=?", &[&v])
    }

    pub fn set_critical(&self, network: &str, ident: &str, critical: bool) -> Result<bool> {
        self.update(network, ident, "critical=?", &[&critical])
    }

    pub fn set_ports(&self, network: &str, ident: &str, ports: &[u16]) -> Result<bool> {
        let Some(d) = self.device(network, ident)? else { return Ok(false) };
        let auto = classify(d.vendor.as_deref(), d.hostname.as_deref(), d.mac.as_deref(), Some(ports), d.is_gateway, d.is_self);
        let mut sorted = ports.to_vec();
        sorted.sort_unstable();
        sorted.dedup();
        if let Some(old) = &d.open_ports {
            let opened: Vec<String> = sorted.iter().filter(|p| !old.contains(p)).map(u16::to_string).collect();
            let mut closed: Vec<u16> = old.iter().filter(|p| !sorted.contains(p)).copied().collect();
            closed.sort_unstable();
            let closed: Vec<String> = closed.iter().map(u16::to_string).collect();
            if !opened.is_empty() || !closed.is_empty() {
                let mut parts = vec![];
                if !opened.is_empty() {
                    parts.push(format!("abiertos {}", opened.join(", ")));
                }
                if !closed.is_empty() {
                    parts.push(format!("cerrados {}", closed.join(", ")));
                }
                self.conn.execute(
                    "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
                    params![network, now_iso(), d.key, PORTS, format!("Puertos {}", parts.join("; "))],
                )?;
            }
        }
        let json = serde_json::to_string(&sorted).unwrap_or_else(|_| "[]".into());
        self.update(network, ident, "open_ports=?, ports_checked_at=?, auto_type=?", &[&json, &now_iso(), &auto])
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const NET: &str = "192.168.1.0/24";

    fn dev(ip: &str, mac: &str, host: Option<&str>) -> Device {
        let mut d = Device::new(ip);
        d.mac = Some(mac.into());
        d.hostname = host.map(String::from);
        d
    }

    #[test]
    fn first_scan_marks_nothing_new_then_detects_new_and_left() {
        let mut s = Store::in_memory().unwrap();
        let a = dev("192.168.1.2", "00:11:22:33:44:01", Some("portatil"));
        let b = dev("192.168.1.3", "00:11:22:33:44:02", None);
        let r = s.record_scan(NET, &[a.clone(), b.clone()]).unwrap();
        assert_eq!(r.len(), 2);
        assert!(r.iter().all(|d| !d.is_new && d.known));

        let c = dev("192.168.1.4", "00:11:22:33:44:03", None);
        let r = s.record_scan(NET, &[a.clone(), c.clone()]).unwrap();
        let newc = r.iter().find(|d| d.key == c.key()).unwrap();
        assert!(newc.is_new && !newc.known);
        let kinds: Vec<String> = s.events(NET, 50).unwrap().into_iter().map(|e| e.kind).collect();
        assert!(kinds.contains(&NEW.to_string()));
        assert!(kinds.contains(&LEFT.to_string()));
    }

    #[test]
    fn ip_change_is_logged() {
        let mut s = Store::in_memory().unwrap();
        let a = dev("192.168.1.2", "00:11:22:33:44:01", None);
        s.record_scan(NET, std::slice::from_ref(&a)).unwrap();
        let mut moved = a.clone();
        moved.ip = "192.168.1.9".into();
        s.record_scan(NET, &[moved]).unwrap();
        let ev = s.events(NET, 10).unwrap();
        assert!(ev.iter().any(|e| e.kind == IP_CHANGE && e.detail.as_deref() == Some("192.168.1.2 → 192.168.1.9")));
    }

    #[test]
    fn private_mac_change_is_same_device() {
        let mut s = Store::in_memory().unwrap();
        s.record_scan(NET, &[dev("192.168.1.5", "DA:00:00:00:00:01", Some("movil-ana"))]).unwrap();
        let r = s.record_scan(NET, &[dev("192.168.1.5", "DE:00:00:00:00:02", Some("Movil-Ana"))]).unwrap();
        assert_eq!(r.len(), 1);
        assert!(!r[0].is_new);
        assert_eq!(s.devices(NET).unwrap().len(), 1);
        assert!(s.events(NET, 10).unwrap().iter().any(|e| e.kind == MAC_CHANGE));
    }

    #[test]
    fn edits_and_lookup() {
        let mut s = Store::in_memory().unwrap();
        s.record_scan(NET, &[dev("192.168.1.2", "00:11:22:33:44:01", None)]).unwrap();
        assert!(s.rename(NET, "00-11-22-33-44-01", "Tele del salón").unwrap());
        assert!(s.set_type(NET, "192.168.1.2", Some("tv")).unwrap());
        assert!(s.set_tags(NET, "192.168.1.2", &["b".into(), "a".into(), "a".into(), " ".into()]).unwrap());
        assert!(s.set_trust(NET, "192.168.1.2", Some(TRUST_OWN)).unwrap());
        assert!(s.set_trust(NET, "192.168.1.2", Some("otra")).is_err());
        assert!(s.set_owner(NET, "192.168.1.2", Some("  Ana   María ")).unwrap());
        let d = s.device(NET, "192.168.1.2").unwrap().unwrap();
        assert_eq!(d.display_name(), "Tele del salón");
        assert_eq!(d.device_type(), "tv");
        assert_eq!(d.tags, vec!["a", "b"]);
        assert_eq!(d.owner.as_deref(), Some("Ana María"));
        assert!(d.trusted());
        assert!(!s.rename(NET, "10.0.0.1", "x").unwrap());
    }

    #[test]
    fn ports_update_logs_changes() {
        let mut s = Store::in_memory().unwrap();
        s.record_scan(NET, &[dev("192.168.1.2", "00:11:22:33:44:01", None)]).unwrap();
        s.set_ports(NET, "192.168.1.2", &[80]).unwrap();
        s.set_ports(NET, "192.168.1.2", &[9100, 80]).unwrap();
        let d = s.device(NET, "192.168.1.2").unwrap().unwrap();
        assert_eq!(d.open_ports, Some(vec![80, 9100]));
        assert_eq!(d.auto_type.as_deref(), Some("impresora"));
        assert!(s.events(NET, 10).unwrap().iter().any(|e| e.detail.as_deref() == Some("Puertos abiertos 9100")));
    }

    #[test]
    fn migrates_a_v001_database() {
        let dir = std::env::temp_dir().join(format!("wq-test-{}", rand::random::<u32>()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("old.db");
        {
            let c = Connection::open(&path).unwrap();
            c.execute_batch(
                "CREATE TABLE devices (key TEXT, network TEXT, mac TEXT, ip TEXT, hostname TEXT, vendor TEXT, \
                 alias TEXT, known INTEGER, first_seen TEXT, last_seen TEXT, PRIMARY KEY(key));
                 INSERT INTO devices VALUES('00:11:22:33:44:01','192.168.1.0/24','00:11:22:33:44:01','192.168.1.1',\
                 NULL,'X','Router',1,'2025-01-01T00:00:00','2025-01-01T00:00:00');",
            )
            .unwrap();
        }
        let s = Store::open(Some(&path)).unwrap();
        let d = s.devices(NET).unwrap();
        assert_eq!(d.len(), 1);
        assert!(d[0].is_gateway);
        assert_eq!(d[0].auto_type.as_deref(), Some("router"));
        assert_eq!(s.get_setting("schema_version").unwrap().as_deref(), Some("7"));
        drop(s);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn opens_an_existing_091_database_without_losing_data() {
        // Una base creada con el esquema completo (como la de la 0.9.1) se abre tal cual.
        let dir = std::env::temp_dir().join(format!("wq-test-{}", rand::random::<u32>()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("wifiquien.db");
        {
            let mut s = Store::open(Some(&path)).unwrap();
            s.record_scan(NET, &[dev("192.168.1.2", "00:11:22:33:44:01", None)]).unwrap();
            s.rename(NET, "192.168.1.2", "Impresora").unwrap();
            s.set_setting("tema", "oscuro").unwrap();
        }
        let s = Store::open(Some(&path)).unwrap();
        assert_eq!(s.device(NET, "192.168.1.2").unwrap().unwrap().alias.as_deref(), Some("Impresora"));
        assert_eq!(s.get_setting("tema").unwrap().as_deref(), Some("oscuro"));
        drop(s);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
