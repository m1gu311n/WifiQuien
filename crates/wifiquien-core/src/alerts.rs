//! Motor central de alertas.
//!
//! Todas las alertas pasan por aquí: se guardan con fecha, aparato, descripción, motivo, gravedad
//! y recomendación; no se repiten (misma clave de duplicado mientras siga sin revisar o dentro de
//! su ventana de silencio) y cada categoría se puede activar o desactivar en Ajustes.

use rusqlite::{OptionalExtension, params};
use serde::Serialize;

use crate::db::{Result, Store};
use crate::util::{iso_hours_ago, now_iso};

pub const INFO: &str = "info";
pub const LOW: &str = "baja";
pub const MEDIUM: &str = "media";
pub const HIGH: &str = "alta";
pub const CRITICAL: &str = "critica";
pub const SEVERITIES: [&str; 5] = [INFO, LOW, MEDIUM, HIGH, CRITICAL];

pub fn severity_label(s: &str) -> &'static str {
    match s {
        INFO => "Informativa",
        LOW => "Baja",
        MEDIUM => "Media",
        HIGH => "Alta",
        CRITICAL => "Crítica",
        _ => "Desconocida",
    }
}

pub fn rank(s: &str) -> usize {
    SEVERITIES.iter().position(|x| *x == s).unwrap_or(0)
}

pub const CAT_NEW: &str = "nuevo_aparato";
pub const CAT_UNKNOWN: &str = "desconocido";
pub const CAT_GONE: &str = "desaparecido";
pub const CAT_CHANGED: &str = "cambio_aparato";
pub const CAT_ANOMALY: &str = "anomalia";
pub const CAT_SECURITY: &str = "seguridad";
pub const CAT_CONNECTION: &str = "conexion";
pub const CAT_ACCESS: &str = "control_acceso";

pub const CATEGORIES: [(&str, &str); 8] = [
    (CAT_NEW, "Nuevo aparato detectado"),
    (CAT_UNKNOWN, "Aparato desconocido en la red"),
    (CAT_GONE, "Aparato habitual desaparecido"),
    (CAT_CHANGED, "Aparato conocido con cambios (IP o MAC)"),
    (CAT_ANOMALY, "Posible anomalía en la red"),
    (CAT_SECURITY, "Seguridad (router, DHCP, DNS)"),
    (CAT_CONNECTION, "Cortes de conexión"),
    (CAT_ACCESS, "Control de acceso"),
];

/// Las que salen como notificación de Windows por defecto (el resto, solo dentro de la app).
pub const DEFAULT_NOTIFY: [&str; 4] = [CAT_NEW, CAT_CHANGED, CAT_ANOMALY, CAT_SECURITY];

#[derive(Debug, Clone, Serialize)]
pub struct Alert {
    pub id: i64,
    pub at: String,
    pub category: String,
    pub severity: String,
    pub severity_label: &'static str,
    pub device_key: Option<String>,
    pub title: String,
    pub detail: Option<String>,
    pub reason: Option<String>,
    pub advice: Option<String>,
    pub reviewed: bool,
}

/// Lo que describe una alerta nueva.
#[derive(Debug, Clone, Default)]
pub struct NewAlert<'a> {
    pub category: &'a str,
    pub severity: &'a str,
    pub title: String,
    pub detail: Option<String>,
    pub reason: Option<String>,
    pub advice: Option<String>,
    pub device_key: Option<String>,
    pub dedup: Option<String>,
    /// Horas en las que no se repite (por defecto 24).
    pub quiet_hours: Option<f64>,
}

pub struct AlertCenter<'a> {
    pub store: &'a Store,
}

impl<'a> AlertCenter<'a> {
    pub fn new(store: &'a Store) -> Self {
        Self { store }
    }

    pub fn enabled(&self, category: &str) -> bool {
        self.store.get_setting(&format!("alert_cat:{category}")).ok().flatten().as_deref().unwrap_or("1") == "1"
    }

    pub fn set_enabled(&self, category: &str, on: bool) -> Result<()> {
        self.store.set_setting(&format!("alert_cat:{category}"), if on { "1" } else { "0" })
    }

    pub fn notifies(&self, category: &str) -> bool {
        let default = if DEFAULT_NOTIFY.contains(&category) { "1" } else { "0" };
        self.store.get_setting(&format!("alert_notify:{category}")).ok().flatten().as_deref().unwrap_or(default) == "1"
    }

    pub fn set_notifies(&self, category: &str, on: bool) -> Result<()> {
        self.store.set_setting(&format!("alert_notify:{category}"), if on { "1" } else { "0" })
    }

    /// Crea una alerta. Devuelve None si la categoría está desactivada o si es un duplicado.
    pub fn raise(&self, network: &str, a: NewAlert) -> Result<Option<Alert>> {
        if !SEVERITIES.contains(&a.severity) {
            return Err(rusqlite::Error::InvalidParameterName(format!("gravedad no válida: {}", a.severity)));
        }
        if !self.enabled(a.category) {
            return Ok(None);
        }
        let dedup = a.dedup.clone().unwrap_or_else(|| {
            format!("{}:{}", a.category, a.device_key.clone().unwrap_or_else(|| a.title.clone()))
        });
        let cutoff = iso_hours_ago(a.quiet_hours.unwrap_or(24.0));
        let dup: Option<i64> = self
            .store
            .conn
            .query_row(
                "SELECT id FROM alerts WHERE network=? AND dedup=? AND (reviewed=0 OR at>=?) LIMIT 1",
                params![network, dedup, cutoff],
                |r| r.get(0),
            )
            .optional()?;
        if dup.is_some() {
            return Ok(None);
        }
        let at = now_iso();
        self.store.conn.execute(
            "INSERT INTO alerts(network, at, category, severity, device_key, title, detail, reason, advice, dedup) \
             VALUES(?,?,?,?,?,?,?,?,?,?)",
            params![network, at, a.category, a.severity, a.device_key, a.title, a.detail, a.reason, a.advice, dedup],
        )?;
        Ok(Some(Alert {
            id: self.store.conn.last_insert_rowid(),
            at,
            category: a.category.into(),
            severity: a.severity.into(),
            severity_label: severity_label(a.severity),
            device_key: a.device_key,
            title: a.title,
            detail: a.detail,
            reason: a.reason,
            advice: a.advice,
            reviewed: false,
        }))
    }

    pub fn list(&self, network: &str, only_open: bool, category: Option<&str>, min_severity: Option<&str>, limit: i64) -> Result<Vec<Alert>> {
        let mut sql = "SELECT id, at, category, severity, device_key, title, detail, reason, advice, reviewed FROM alerts WHERE network=?".to_string();
        let mut args: Vec<&dyn rusqlite::ToSql> = vec![&network];
        if only_open {
            sql.push_str(" AND reviewed=0");
        }
        if let Some(c) = category.as_ref() {
            sql.push_str(" AND category=?");
            args.push(c);
        }
        sql.push_str(" ORDER BY id DESC LIMIT ?");
        args.push(&limit);
        let mut st = self.store.conn.prepare(&sql)?;
        let mut out: Vec<Alert> = st
            .query_map(args.as_slice(), |r| {
                let sev: String = r.get(3)?;
                Ok(Alert {
                    id: r.get(0)?,
                    at: r.get(1)?,
                    category: r.get(2)?,
                    severity_label: severity_label(&sev),
                    severity: sev,
                    device_key: r.get(4)?,
                    title: r.get(5)?,
                    detail: r.get(6)?,
                    reason: r.get(7)?,
                    advice: r.get(8)?,
                    reviewed: r.get::<_, i64>(9)? != 0,
                })
            })?
            .collect::<Result<_>>()?;
        if let Some(floor) = min_severity {
            out.retain(|a| rank(&a.severity) >= rank(floor));
        }
        Ok(out)
    }

    pub fn open_count(&self, network: &str) -> Result<i64> {
        self.store.conn.query_row("SELECT COUNT(*) FROM alerts WHERE network=? AND reviewed=0", [network], |r| r.get(0))
    }

    pub fn worst_open(&self, network: &str) -> Result<Option<String>> {
        Ok(self.list(network, true, None, None, 500)?.into_iter().max_by_key(|a| rank(&a.severity)).map(|a| a.severity))
    }

    pub fn mark_reviewed(&self, network: &str, id: i64, reviewed: bool) -> Result<()> {
        self.store.conn.execute("UPDATE alerts SET reviewed=? WHERE network=? AND id=?", params![reviewed, network, id])?;
        Ok(())
    }

    pub fn mark_all_reviewed(&self, network: &str) -> Result<usize> {
        self.store.conn.execute("UPDATE alerts SET reviewed=1 WHERE network=? AND reviewed=0", [network])
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const NET: &str = "192.168.1.0/24";

    fn alert(title: &str) -> NewAlert<'static> {
        NewAlert { category: CAT_NEW, severity: MEDIUM, title: title.into(), device_key: Some("k".into()), ..Default::default() }
    }

    #[test]
    fn dedup_and_review() {
        let s = Store::in_memory().unwrap();
        let c = AlertCenter::new(&s);
        assert!(c.raise(NET, alert("Nuevo")).unwrap().is_some());
        assert!(c.raise(NET, alert("Nuevo")).unwrap().is_none()); // misma clave, sin revisar
        assert_eq!(c.open_count(NET).unwrap(), 1);
        assert_eq!(c.worst_open(NET).unwrap().as_deref(), Some(MEDIUM));
        assert_eq!(c.mark_all_reviewed(NET).unwrap(), 1);
        // revisada pero dentro de las 24 h de silencio: sigue sin repetirse
        assert!(c.raise(NET, alert("Nuevo")).unwrap().is_none());
        // pasadas las 24 h, vuelve a avisar
        s.conn.execute("UPDATE alerts SET at='2020-01-01T00:00:00'", []).unwrap();
        assert!(c.raise(NET, alert("Nuevo")).unwrap().is_some());
    }

    #[test]
    fn categories_and_filters() {
        let s = Store::in_memory().unwrap();
        let c = AlertCenter::new(&s);
        c.set_enabled(CAT_NEW, false).unwrap();
        assert!(c.raise(NET, alert("x")).unwrap().is_none());
        let high = NewAlert { category: CAT_SECURITY, severity: HIGH, title: "y".into(), ..Default::default() };
        c.raise(NET, high).unwrap();
        let low = NewAlert { category: CAT_SECURITY, severity: LOW, title: "z".into(), ..Default::default() };
        c.raise(NET, low).unwrap();
        assert_eq!(c.list(NET, false, None, Some(MEDIUM), 50).unwrap().len(), 1);
        assert_eq!(c.list(NET, false, Some(CAT_SECURITY), None, 50).unwrap().len(), 2);
        assert!(c.notifies(CAT_SECURITY) && !c.notifies(CAT_GONE));
        let bad = NewAlert { category: CAT_SECURITY, severity: "rara", title: "w".into(), ..Default::default() };
        assert!(c.raise(NET, bad).is_err());
    }
}
