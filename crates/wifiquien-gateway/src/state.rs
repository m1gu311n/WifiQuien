//! Estado persistente del gateway (un JSON en disco, escrito de forma atómica).
//!
//! Guarda las reglas por aparato, los horarios, la lista de dominios filtrados y las MAC protegidas. Al
//! arrancar, el gateway relee este archivo y vuelve a aplicar las reglas: los bloqueos sobreviven a un
//! reinicio del gateway y no dependen de que la aplicación de escritorio esté abierta. El formato es el
//! mismo que el del gateway en Python de la 0.9.1, así que se reutiliza su `estado.json` tal cual.

use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

use chrono::NaiveDateTime;
use serde::{Deserialize, Serialize};

use crate::timewin::Window;

/// Sin salida a Internet (el tráfico hacia la WAN se descarta).
pub const SCOPE_INTERNET: &str = "internet";
/// Tampoco puede hablar con el gateway (DNS/DHCP del gateway incluidos).
pub const SCOPE_FULL: &str = "red_completa";
/// Como internet, pero pensado para pausas cortas.
pub const SCOPE_PAUSE: &str = "pausa";
pub const SCOPES: [&str; 3] = [SCOPE_INTERNET, SCOPE_FULL, SCOPE_PAUSE];

/// Error de una petición: el código HTTP sale de la variante.
#[derive(Debug, PartialEq)]
pub enum GwError {
    Bad(String),
    Forbidden(String),
    NotFound(String),
}

impl std::fmt::Display for GwError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Bad(m) | Self::Forbidden(m) | Self::NotFound(m) => f.write_str(m),
        }
    }
}

pub type Res<T> = Result<T, GwError>;

fn bad(msg: impl Into<String>) -> GwError {
    GwError::Bad(msg.into())
}

pub fn norm_mac(mac: &str) -> Res<String> {
    let m = mac.trim().to_uppercase().replace('-', ":");
    let ok = m.len() == 17
        && m.split(':').count() == 6
        && m.split(':').all(|p| p.len() == 2 && p.chars().all(|c| c.is_ascii_hexdigit()));
    if ok { Ok(m) } else { Err(bad(format!("MAC no válida: «{mac}»"))) }
}

pub fn norm_domain(d: &str) -> Res<String> {
    let mut x = d.trim().to_lowercase();
    while x.ends_with('.') {
        x.pop();
    }
    if let Some(rest) = x.strip_prefix("*.") {
        x = rest.to_string();
    }
    let labels: Vec<&str> = x.split('.').collect();
    let label_ok = |l: &&str| {
        (1..=63).contains(&l.len())
            && l.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
            && !l.starts_with('-')
            && !l.ends_with('-')
    };
    let tld = labels.last().copied().unwrap_or("");
    let ok = (1..=253).contains(&x.len())
        && labels.len() >= 2
        && labels[..labels.len() - 1].iter().all(label_ok)
        && (2..=63).contains(&tld.len())
        && tld.bytes().all(|b| b.is_ascii_lowercase());
    if ok { Ok(x) } else { Err(bad(format!("dominio no válido: «{d}»"))) }
}

pub fn now_iso(now: NaiveDateTime) -> String {
    now.format("%Y-%m-%dT%H:%M:%S").to_string()
}

pub fn parse_iso(s: &str) -> Option<NaiveDateTime> {
    ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S%.f", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"]
        .iter()
        .find_map(|f| NaiveDateTime::parse_from_str(s, f).ok())
}

fn local_now() -> String {
    now_iso(chrono::Local::now().naive_local())
}

fn yes() -> bool {
    true
}

fn cut(name: &str) -> String {
    name.chars().take(60).collect()
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Rule {
    pub mac: String,
    /// None = sin bloqueo (p. ej. solo límite de velocidad).
    #[serde(default)]
    pub scope: Option<String>,
    /// Fin de un bloqueo temporal (ISO).
    #[serde(default)]
    pub until: Option<String>,
    /// Límite de velocidad de bajada + subida.
    #[serde(default)]
    pub rate_kbit: Option<u64>,
    #[serde(default)]
    pub name: String,
    #[serde(default = "local_now")]
    pub created: String,
}

impl Rule {
    fn new(mac: &str, name: &str) -> Self {
        Self { mac: mac.into(), scope: None, until: None, rate_kbit: None, name: cut(name), created: local_now() }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Schedule {
    pub id: u64,
    pub mac: String,
    pub scope: String,
    pub start: String,
    pub end: String,
    #[serde(default)]
    pub days: String,
    #[serde(default)]
    pub date_from: Option<String>,
    #[serde(default)]
    pub date_to: Option<String>,
    #[serde(default = "yes")]
    pub enabled: bool,
    #[serde(default)]
    pub name: String,
}

impl Schedule {
    fn window(&self) -> Option<Window> {
        Window::new(&self.start, &self.end, &self.days, self.date_from.as_deref(), self.date_to.as_deref()).ok()
    }
}

/// Lo que hay que aplicar a una MAC ahora mismo.
#[derive(Debug, Clone, Serialize, PartialEq, Default)]
pub struct Effective {
    pub scope: Option<String>,
    pub rate_kbit: Option<u64>,
}

#[derive(Serialize, Deserialize, Default)]
struct OnDisk {
    #[serde(default)]
    rules: Vec<Rule>,
    #[serde(default)]
    schedules: Vec<Schedule>,
    #[serde(default)]
    dns_blocklist: Vec<String>,
    #[serde(default)]
    protected: Vec<String>,
}

pub struct State {
    path: PathBuf,
    pub rules: BTreeMap<String, Rule>,
    pub schedules: Vec<Schedule>,
    pub dns_blocklist: Vec<String>,
    pub protected: BTreeSet<String>,
}

impl State {
    pub fn open(path: &Path) -> Result<Self, String> {
        let mut st = Self {
            path: path.to_path_buf(),
            rules: BTreeMap::new(),
            schedules: vec![],
            dns_blocklist: vec![],
            protected: BTreeSet::new(),
        };
        if path.exists() {
            let text = std::fs::read_to_string(path).map_err(|e| format!("No se puede leer {}: {e}", path.display()))?;
            let d: OnDisk =
                serde_json::from_str(&text).map_err(|e| format!("{} está dañado: {e}", path.display()))?;
            st.rules = d.rules.into_iter().map(|r| (r.mac.clone(), r)).collect();
            st.schedules = d.schedules;
            st.dns_blocklist = d.dns_blocklist;
            st.protected = d.protected.into_iter().collect();
        }
        Ok(st)
    }

    pub fn save(&self) -> Result<(), String> {
        let data = serde_json::json!({
            "version": 1,
            "rules": self.rules.values().collect::<Vec<_>>(),
            "schedules": self.schedules,
            "dns_blocklist": self.dns_blocklist,
            "protected": self.protected,
        });
        if let Some(dir) = self.path.parent() {
            std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
        }
        let tmp = self.path.with_extension("tmp");
        std::fs::write(&tmp, serde_json::to_string_pretty(&data).unwrap_or_default()).map_err(|e| e.to_string())?;
        std::fs::rename(&tmp, &self.path).map_err(|e| e.to_string())
    }

    fn persist(&self) -> Res<()> {
        self.save().map_err(|e| bad(format!("No se pudo guardar el estado: {e}")))
    }

    fn check_protected(&self, mac: &str, long: bool) -> Res<()> {
        if !self.protected.contains(mac) {
            return Ok(());
        }
        Err(GwError::Forbidden(if long {
            "Esa MAC está protegida (el propio gateway o un equipo de administración).".into()
        } else {
            "Esa MAC está protegida.".into()
        }))
    }

    pub fn set_block(&mut self, mac: &str, scope: &str, until: Option<String>, name: &str) -> Res<Rule> {
        let mac = norm_mac(mac)?;
        if !SCOPES.contains(&scope) {
            return Err(bad(format!("ámbito no válido: {scope}")));
        }
        self.check_protected(&mac, true)?;
        let r = self.rules.entry(mac.clone()).or_insert_with(|| Rule::new(&mac, ""));
        r.scope = Some(scope.into());
        r.until = until;
        if !name.is_empty() {
            r.name = cut(name);
        }
        let out = r.clone();
        self.persist()?;
        Ok(out)
    }

    pub fn clear_block(&mut self, mac: &str) -> Res<bool> {
        let mac = norm_mac(mac)?;
        let Some(r) = self.rules.get_mut(&mac) else { return Ok(false) };
        if r.scope.is_none() {
            return Ok(false);
        }
        r.scope = None;
        r.until = None;
        if r.rate_kbit.is_none() {
            self.rules.remove(&mac);
        }
        self.persist()?;
        Ok(true)
    }

    pub fn set_limit(&mut self, mac: &str, kbit: Option<u64>, name: &str) -> Res<()> {
        let mac = norm_mac(mac)?;
        if kbit.is_some_and(|k| !(64..=10_000_000).contains(&k)) {
            return Err(bad("el límite va de 64 kbit/s a 10 Gbit/s"));
        }
        self.check_protected(&mac, false)?;
        let r = self.rules.entry(mac.clone()).or_insert_with(|| Rule::new(&mac, name));
        r.rate_kbit = kbit;
        if r.rate_kbit.is_none() && r.scope.is_none() {
            self.rules.remove(&mac);
        }
        self.persist()
    }

    fn expired(r: &Rule, now: NaiveDateTime) -> bool {
        r.until.as_deref().and_then(parse_iso).is_some_and(|u| u <= now)
    }

    /// Quita los bloqueos temporales vencidos. Devuelve las MAC liberadas.
    pub fn expire(&mut self, now: NaiveDateTime) -> Vec<String> {
        let out: Vec<String> =
            self.rules.values().filter(|r| r.scope.is_some() && Self::expired(r, now)).map(|r| r.mac.clone()).collect();
        for mac in &out {
            if let Some(r) = self.rules.get_mut(mac) {
                r.scope = None;
                r.until = None;
                if r.rate_kbit.is_none() {
                    self.rules.remove(mac);
                }
            }
        }
        if !out.is_empty() {
            let _ = self.save();
        }
        out
    }

    pub fn set_dns_blocklist(&mut self, domains: &[String]) -> Res<Vec<String>> {
        let clean: BTreeSet<String> =
            domains.iter().filter(|d| !d.trim().is_empty()).map(|d| norm_domain(d)).collect::<Res<_>>()?;
        if clean.len() > 20_000 {
            return Err(bad("demasiados dominios (máximo 20 000)"));
        }
        self.dns_blocklist = clean.into_iter().collect();
        self.persist()?;
        Ok(self.dns_blocklist.clone())
    }

    #[allow(clippy::too_many_arguments)]
    pub fn add_schedule(
        &mut self,
        mac: &str,
        scope: &str,
        start: &str,
        end: &str,
        days: &str,
        date_from: Option<String>,
        date_to: Option<String>,
        name: &str,
    ) -> Res<Schedule> {
        let mac = norm_mac(mac)?;
        if !SCOPES.contains(&scope) {
            return Err(bad(format!("ámbito no válido: {scope}")));
        }
        self.check_protected(&mac, false)?;
        Window::new(start, end, days, date_from.as_deref(), date_to.as_deref()).map_err(bad)?;
        let id = self.schedules.iter().map(|s| s.id).max().unwrap_or(0) + 1;
        let s = Schedule {
            id,
            mac,
            scope: scope.into(),
            start: start.trim().into(),
            end: end.trim().into(),
            days: days.into(),
            date_from,
            date_to,
            enabled: true,
            name: cut(name),
        };
        self.schedules.push(s.clone());
        self.persist()?;
        Ok(s)
    }

    pub fn delete_schedule(&mut self, id: u64) -> Res<bool> {
        let before = self.schedules.len();
        self.schedules.retain(|s| s.id != id);
        if self.schedules.len() == before {
            return Ok(false);
        }
        self.persist()?;
        Ok(true)
    }

    /// Lo que hay que aplicar ahora (reglas + horarios activos). El ámbito más estricto gana.
    pub fn effective(&self, now: NaiveDateTime) -> BTreeMap<String, Effective> {
        let mut out = BTreeMap::new();
        for r in self.rules.values() {
            let block = r.scope.clone().filter(|_| !Self::expired(r, now));
            if block.is_some() || r.rate_kbit.is_some() {
                out.insert(r.mac.clone(), Effective { scope: block, rate_kbit: r.rate_kbit });
            }
        }
        for s in &self.schedules {
            if !s.enabled || self.protected.contains(&s.mac) || !s.window().is_some_and(|w| w.active(now)) {
                continue;
            }
            let cur = out.entry(s.mac.clone()).or_insert_with(Effective::default);
            if cur.scope.as_deref() != Some(SCOPE_FULL) {
                cur.scope = Some(if s.scope == SCOPE_FULL { SCOPE_FULL.into() } else { cur.scope.take().unwrap_or(s.scope.clone()) });
            }
        }
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::{Duration, NaiveDate};

    fn tmp() -> PathBuf {
        let d = std::env::temp_dir().join(format!("wq-gw-{}", rand::random::<u64>()));
        std::fs::create_dir_all(&d).unwrap();
        d.join("estado.json")
    }

    #[test]
    fn persistence_and_protection() {
        let p = tmp();
        let mut st = State::open(&p).unwrap();
        st.protected.insert("10:00:00:00:00:99".into());
        st.set_block("aa-00-00-00-00-20", "internet", None, "móvil").unwrap();
        assert!(matches!(st.set_block("10:00:00:00:00:99", "internet", None, ""), Err(GwError::Forbidden(_))));
        assert!(matches!(st.set_block("AA:00:00:00:00:21", "inventado", None, ""), Err(GwError::Bad(_))));
        let again = State::open(&p).unwrap();
        assert_eq!(again.rules["AA:00:00:00:00:20"].name, "móvil");
        assert!(again.protected.contains("10:00:00:00:00:99"));
    }

    #[test]
    fn effective_with_schedules_and_expiry() {
        let mut st = State::open(&tmp()).unwrap();
        let now = NaiveDate::from_ymd_opt(2026, 12, 7).unwrap().and_hms_opt(18, 0, 0).unwrap();
        st.add_schedule("AA:00:00:00:00:30", "internet", "17:00", "19:00", "", None, None, "").unwrap();
        st.set_block("AA:00:00:00:00:31", "pausa", Some(now_iso(now + Duration::minutes(5))), "").unwrap();
        st.set_limit("AA:00:00:00:00:32", Some(2000), "").unwrap();
        let eff = st.effective(now);
        assert_eq!(eff["AA:00:00:00:00:30"].scope.as_deref(), Some("internet"));
        assert_eq!(eff["AA:00:00:00:00:31"].scope.as_deref(), Some("pausa"));
        assert_eq!(eff["AA:00:00:00:00:32"], Effective { scope: None, rate_kbit: Some(2000) });
        assert_eq!(st.expire(now + Duration::minutes(6)), vec!["AA:00:00:00:00:31".to_string()]);
        assert!(!st.effective(now + Duration::hours(2)).contains_key("AA:00:00:00:00:30"));
        // un horario de red completa gana a un bloqueo de solo Internet
        st.set_block("AA:00:00:00:00:30", "internet", None, "").unwrap();
        st.add_schedule("AA:00:00:00:00:30", "red_completa", "17:00", "19:00", "L", None, None, "").unwrap();
        assert_eq!(st.effective(now)["AA:00:00:00:00:30"].scope.as_deref(), Some("red_completa"));
        assert!(st.add_schedule("AA:00:00:00:00:30", "internet", "10:00", "10:00", "", None, None, "").is_err());
    }

    #[test]
    fn reads_the_python_state_file() {
        let p = tmp();
        std::fs::write(
            &p,
            r#"{"version": 1, "rules": [{"mac": "AA:00:00:00:00:20", "scope": "internet", "until": null,
            "rate_kbit": null, "name": "tele", "created": "2026-12-01T10:00:00"}],
            "schedules": [{"id": 3, "mac": "AA:00:00:00:00:21", "scope": "pausa", "start": "22:00", "end": "07:00",
            "days": "L,M", "date_from": null, "date_to": null, "enabled": true, "name": ""}],
            "dns_blocklist": ["ads.example.com"], "protected": ["10:00:00:00:00:99"]}"#,
        )
        .unwrap();
        let mut st = State::open(&p).unwrap();
        assert_eq!(st.rules["AA:00:00:00:00:20"].name, "tele");
        assert_eq!(st.schedules[0].id, 3);
        assert_eq!(st.add_schedule("AA:00:00:00:00:22", "internet", "09:00", "10:00", "", None, None, "").unwrap().id, 4);
        assert!(st.clear_block("AA:00:00:00:00:20").unwrap());
        assert!(!st.clear_block("AA:00:00:00:00:20").unwrap());
    }

    #[test]
    fn domains_and_macs() {
        assert_eq!(norm_domain("*.ADS.Example.com.").unwrap(), "ads.example.com");
        for d in ["mal dominio", "com", "-a.com", "a.c", "a..com", "a.c0m"] {
            assert!(norm_domain(d).is_err(), "{d}");
        }
        assert_eq!(norm_mac(" aa-bb-cc-00-00-01 ").unwrap(), "AA:BB:CC:00:00:01");
        assert!(norm_mac("AA:BB:CC:00:00").is_err() && norm_mac("no-es-mac").is_err());
        let mut st = State::open(&tmp()).unwrap();
        assert_eq!(st.set_dns_blocklist(&["ads.example.com".into(), "ADS.example.com".into(), " ".into()]).unwrap().len(), 1);
        assert!(st.set_limit("AA:00:00:00:00:01", Some(10), "").is_err());
    }
}
