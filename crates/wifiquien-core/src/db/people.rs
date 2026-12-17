//! Habitaciones, personas, presencia, comparación de escaneos y línea de tiempo (igual que la 0.9.1).

use std::collections::{HashMap, HashSet};

use rusqlite::{OptionalExtension, params};
use serde::Serialize;

use super::{Event, JOINED, LEFT, NEW, Result, ScanInfo, Store, StoredDevice};
use crate::util::iso_hours_ago;

/// Los escaneos de la 0.0.1 no guardaban quién estaba: no sirven para comparar.
const HAS_MEMBERS: &str = "EXISTS (SELECT 1 FROM scan_devices sd WHERE sd.scan_id=scans.id)";

#[derive(Debug, Clone, Serialize)]
pub struct Presence {
    pub device: StoredDevice,
    pub at_home: bool,
    pub since: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct Person {
    pub name: String,
    pub at_home: bool,
    pub devices: Vec<StoredDevice>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ScanDiff {
    pub added: Vec<StoredDevice>,
    pub removed: Vec<StoredDevice>,
    pub stayed: usize,
}

fn scan_info(r: &rusqlite::Row) -> rusqlite::Result<ScanInfo> {
    Ok(ScanInfo { id: r.get(0)?, at: r.get(1)?, device_count: r.get(2)?, new_count: r.get(3)? })
}

impl Store {
    fn distinct(&self, network: &str, column: &str) -> Result<Vec<String>> {
        let mut st = self.conn.prepare(&format!(
            "SELECT DISTINCT {column} FROM devices WHERE network=? AND {column} IS NOT NULL AND {column}<>'' ORDER BY {column}"
        ))?;
        st.query_map([network], |r| r.get(0))?.collect()
    }

    pub fn rooms(&self, network: &str) -> Result<Vec<String>> {
        self.distinct(network, "room")
    }

    pub fn owners(&self, network: &str) -> Result<Vec<String>> {
        self.distinct(network, "owner")
    }

    fn online_keys(&self, network: &str) -> Result<HashSet<String>> {
        match self.last_scan(network)? {
            Some(s) => self.scan_keys(s.id),
            None => Ok(HashSet::new()),
        }
    }

    /// Personas (dueños) con sus aparatos y si alguno estaba en el último escaneo.
    pub fn people(&self, network: &str) -> Result<Vec<Person>> {
        let online = self.online_keys(network)?;
        let mut groups: std::collections::BTreeMap<String, Vec<StoredDevice>> = Default::default();
        for mut d in self.devices(network)? {
            if let Some(owner) = d.owner.clone() {
                d.online = online.contains(&d.key);
                groups.entry(owner).or_default().push(d);
            }
        }
        Ok(groups
            .into_iter()
            .map(|(name, devices)| Person { at_home: devices.iter().any(|d| d.online), name, devices })
            .collect())
    }

    /// Aparatos vigilados (normalmente móviles): si están ahora y desde cuándo.
    pub fn presence(&self, network: &str) -> Result<Vec<Presence>> {
        let online = self.online_keys(network)?;
        let mut out = vec![];
        for mut d in self.devices(network)? {
            if !d.watch {
                continue;
            }
            let here = online.contains(&d.key);
            d.online = here;
            let sql = if here {
                format!("SELECT at FROM events WHERE network=? AND key=? AND kind IN ('{JOINED}','{NEW}') ORDER BY id DESC LIMIT 1")
            } else {
                format!("SELECT at FROM events WHERE network=? AND key=? AND kind='{LEFT}' ORDER BY id DESC LIMIT 1")
            };
            let at: Option<String> = self.conn.query_row(&sql, params![network, d.key], |r| r.get(0)).optional()?;
            let since = at.unwrap_or_else(|| if here { d.first_seen.clone() } else { d.last_seen.clone() });
            out.push(Presence { device: d, at_home: here, since });
        }
        out.sort_by_key(|p| (!p.at_home, p.device.display_name().to_lowercase()));
        Ok(out)
    }

    pub fn device_events(&self, network: &str, key: &str, limit: usize) -> Result<Vec<Event>> {
        Ok(self.events(network, 5000)?.into_iter().filter(|e| e.key == key).take(limit).collect())
    }

    pub fn scans(&self, network: &str, limit: i64) -> Result<Vec<ScanInfo>> {
        let mut st = self.conn.prepare(&format!(
            "SELECT id, at, device_count, new_count FROM scans WHERE network=? AND {HAS_MEMBERS} ORDER BY id DESC LIMIT ?"
        ))?;
        st.query_map(params![network, limit], scan_info)?.collect()
    }

    /// El escaneo más cercano a hace `hours_ago` horas (para «qué ha cambiado desde ayer»).
    pub fn scan_near(&self, network: &str, hours_ago: f64) -> Result<Option<ScanInfo>> {
        let target = iso_hours_ago(hours_ago);
        let first = self
            .conn
            .query_row(
                &format!(
                    "SELECT id, at, device_count, new_count FROM scans WHERE network=? AND at<=? AND {HAS_MEMBERS} \
                     ORDER BY at DESC LIMIT 1"
                ),
                params![network, target],
                scan_info,
            )
            .optional()?;
        if first.is_some() {
            return Ok(first);
        }
        self.conn
            .query_row(
                &format!("SELECT id, at, device_count, new_count FROM scans WHERE network=? AND {HAS_MEMBERS} ORDER BY id ASC LIMIT 1"),
                [network],
                scan_info,
            )
            .optional()
    }

    pub fn diff(&self, network: &str, old_scan: i64, new_scan: i64) -> Result<ScanDiff> {
        let old = self.scan_keys(old_scan)?;
        let new = self.scan_keys(new_scan)?;
        let by_key: HashMap<String, StoredDevice> = self.devices(network)?.into_iter().map(|d| (d.key.clone(), d)).collect();
        let pick = |keys: Vec<&String>| -> Vec<StoredDevice> {
            let mut v: Vec<StoredDevice> = keys.into_iter().filter_map(|k| by_key.get(k).cloned()).collect();
            v.sort_by_key(|d| d.display_name().to_lowercase());
            v
        };
        Ok(ScanDiff {
            added: pick(new.difference(&old).collect()),
            removed: pick(old.difference(&new).collect()),
            stayed: old.intersection(&new).count(),
        })
    }

    /// [(fecha, {claves vistas})] de los escaneos de los últimos `days` días, en orden.
    pub fn scan_timeline(&self, network: &str, days: f64) -> Result<Vec<(String, HashSet<String>)>> {
        let since = iso_hours_ago(days * 24.0);
        let scans: Vec<(i64, String)> = {
            let mut st = self.conn.prepare("SELECT id, at FROM scans WHERE network=? AND at>=? ORDER BY at")?;
            st.query_map(params![network, since], |r| Ok((r.get(0)?, r.get(1)?)))?.collect::<Result<_>>()?
        };
        let mut seen: HashMap<i64, HashSet<String>> = scans.iter().map(|(id, _)| (*id, HashSet::new())).collect();
        if let Some(first) = scans.first() {
            let mut st = self.conn.prepare(
                "SELECT sd.scan_id, sd.key FROM scan_devices sd JOIN scans s ON s.id=sd.scan_id \
                 WHERE s.network=? AND s.id>=?",
            )?;
            let rows = st.query_map(params![network, first.0], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?)))?;
            for row in rows {
                let (id, key) = row?;
                if let Some(set) = seen.get_mut(&id) {
                    set.insert(key);
                }
            }
        }
        Ok(scans.into_iter().map(|(id, at)| (at, seen.remove(&id).unwrap_or_default())).collect())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::scanner::Device;

    fn dev(ip: &str, mac: &str) -> Device {
        Device { mac: Some(mac.into()), ..Device::new(ip) }
    }

    #[test]
    fn personas_presencia_y_diferencias() {
        let mut s = Store::in_memory().unwrap();
        let net = "10.9.0.0/24";
        let a = dev("10.9.0.5", "02:00:00:00:00:05");
        let b = dev("10.9.0.6", "02:00:00:00:00:06");
        s.record_scan(net, std::slice::from_ref(&a)).unwrap();
        let first = s.last_scan(net).unwrap().unwrap().id;
        s.record_scan(net, &[b]).unwrap();
        let second = s.last_scan(net).unwrap().unwrap().id;
        let ka = s.find_key(net, "10.9.0.5").unwrap().unwrap();
        let kb = s.find_key(net, "10.9.0.6").unwrap().unwrap();
        s.set_owner(net, &ka, Some("Ana")).unwrap();
        s.set_owner(net, &kb, Some("Ana")).unwrap();
        s.set_room(net, &ka, "Salón").unwrap();
        s.set_watch(net, &ka, true).unwrap();
        assert_eq!(s.rooms(net).unwrap(), vec!["Salón"]);
        let people = s.people(net).unwrap();
        assert_eq!(people.len(), 1);
        assert!(people[0].at_home);
        let pres = s.presence(net).unwrap();
        assert_eq!(pres.len(), 1);
        assert!(!pres[0].at_home);
        let d = s.diff(net, first, second).unwrap();
        assert_eq!((d.added.len(), d.removed.len(), d.stayed), (1, 1, 0));
        assert_eq!(s.scan_timeline(net, 1.0).unwrap().len(), 2);
        assert_eq!(s.scan_history(net, &ka, 30).unwrap(), (1, 2));
        assert_eq!(s.scans(net, 10).unwrap().len(), 2);
    }
}
