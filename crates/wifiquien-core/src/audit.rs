//! Auditoría de seguridad: junta todas las comprobaciones en una nota y una lista de riesgos.
//!
//! Fuentes (todas de solo lectura): revisión del router, puertos abiertos por UPnP, DHCP falso,
//! DNS secuestrado, alertas de suplantación del router, aparatos sin identificar y este equipo.
//!
//! Reglas:
//! - Solo se marca un riesgo cuando se ha comprobado. Lo que no se puede ver desde fuera (WPS,
//!   contraseña del panel, firmware) aparece como «no verificable» y no resta puntos.
//! - No se explota nada ni se hacen pruebas destructivas.

use std::collections::{BTreeMap, HashSet};

use serde::{Deserialize, Serialize};

use crate::alerts::{self as A, SEVERITIES, rank, severity_label};
use crate::db::{SecAlert, StoredDevice};
use crate::router_check::Check;
use crate::upnp::PortMapping;

pub const PENDING: &str = "pendiente";
pub const RESOLVED: &str = "resuelto";
pub const ACCEPTED: &str = "aceptado";

pub fn weight(severity: &str) -> i64 {
    match severity {
        A::CRITICAL => 40,
        A::HIGH => 20,
        A::MEDIUM => 10,
        A::LOW => 4,
        _ => 0,
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Finding {
    pub id: String,
    /// Wifi, Router, Internet, Red local, Este equipo
    pub area: String,
    pub title: String,
    pub severity: String,
    /// true: comprobado por WifiQuién; false: hay que mirarlo a mano
    pub verified: bool,
    pub detail: String,
    pub advice: String,
    pub status: String,
    /// comprobado y correcto
    pub passed: bool,
    #[serde(default)]
    pub severity_label: String,
}

impl Finding {
    pub fn new(id: &str, area: &str, title: &str, severity: &str, verified: bool, detail: impl Into<String>, advice: &str) -> Self {
        Self {
            id: id.into(),
            area: area.into(),
            title: title.into(),
            severity: severity.into(),
            verified,
            detail: detail.into(),
            advice: advice.into(),
            status: PENDING.into(),
            passed: false,
            severity_label: severity_label(severity).into(),
        }
    }

    pub fn passed(mut self) -> Self {
        self.passed = true;
        self
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct AuditResult {
    pub score: i64,
    pub grade: &'static str,
    pub findings: Vec<Finding>,
}

impl AuditResult {
    pub fn risks(&self) -> Vec<&Finding> {
        self.findings.iter().filter(|f| !f.passed && f.verified).collect()
    }

    pub fn unverified(&self) -> Vec<&Finding> {
        self.findings.iter().filter(|f| !f.verified && !f.passed).collect()
    }

    pub fn passed(&self) -> Vec<&Finding> {
        self.findings.iter().filter(|f| f.passed).collect()
    }

    /// Riesgos pendientes por gravedad.
    pub fn counts(&self) -> BTreeMap<&'static str, usize> {
        let mut out: BTreeMap<&'static str, usize> = SEVERITIES.iter().map(|s| (*s, 0)).collect();
        for f in self.risks().into_iter().filter(|f| f.status == PENDING) {
            if let Some(n) = SEVERITIES.iter().find(|s| **s == f.severity).and_then(|s| out.get_mut(s)) {
                *n += 1;
            }
        }
        out
    }
}

pub fn grade(score: i64) -> &'static str {
    match score {
        90.. => "Excelente",
        75..=89 => "Buena",
        50..=74 => "Mejorable",
        _ => "Deficiente",
    }
}

fn router_severity(id: &str) -> &'static str {
    match id {
        "cifrado" | "telnet" => A::HIGH,
        "ssid" | "panel" | "upnp" => A::LOW,
        "ftp" => A::MEDIUM,
        "tr069" => A::INFO,
        _ => A::MEDIUM,
    }
}

fn area(id: &str) -> &'static str {
    match id {
        "cifrado" | "ssid" | "wps" => "Wifi",
        "invitados" => "Red local",
        _ => "Router",
    }
}

/// Lo que ya sabe la aplicación. Todo es opcional: lo no comprobado no aparece como riesgo.
#[derive(Debug, Clone, Default)]
pub struct AuditInput<'a> {
    pub router_checks: &'a [Check],
    pub wifi_auth: Option<&'a str>,
    pub router_model: Option<&'a str>,
    pub upnp_risky: &'a [PortMapping],
    /// (nivel, texto) del DHCP
    pub dhcp: Option<(&'a str, &'a str)>,
    /// (nivel, texto) del DNS
    pub dns: &'a [(&'a str, String)],
    pub security_alerts: &'a [SecAlert],
    pub unknown_devices: &'a [StoredDevice],
    pub manual_done: HashSet<String>,
    pub statuses: BTreeMap<String, String>,
    pub extra: Vec<Finding>,
}

pub fn run(input: AuditInput) -> AuditResult {
    let mut out: Vec<Finding> = vec![];

    for c in input.router_checks {
        let ar = area(&c.id);
        match c.status {
            "ok" => out.push(Finding::new(&c.id, ar, &c.title, A::INFO, true, c.detail.clone(), &c.fix).passed()),
            "manual" => {
                let done = input.manual_done.contains(&c.id);
                let mut detail = c.detail.clone();
                if let (Some(model), "firmware") = (input.router_model, c.id.as_str()) {
                    detail.push_str(&format!(
                        " Modelo detectado: {model}. WifiQuién no puede saber si hay versiones nuevas: no existe una fuente oficial que consultar automáticamente."
                    ));
                }
                let mut f = Finding::new(&c.id, ar, &c.title, A::INFO, false, detail, &c.fix);
                f.passed = done;
                f.status = if done { RESOLVED } else { PENDING }.into();
                out.push(f);
            }
            _ => {
                let mut sev = router_severity(&c.id);
                if c.id == "cifrado" {
                    let auth = input.wifi_auth.unwrap_or("").to_lowercase();
                    sev = if auth.is_empty() || auth.contains("abierta") || auth.contains("open") { A::CRITICAL } else { A::HIGH };
                }
                out.push(Finding::new(&c.id, ar, &c.title, sev, true, c.detail.clone(), &c.fix));
            }
        }
    }

    for m in input.upnp_risky {
        let desc = if m.description.is_empty() { "sin descripción" } else { &m.description };
        out.push(Finding::new(
            &format!("upnp:{}:{}", m.protocol, m.external_port),
            "Internet",
            &format!("Puerto {}/{} abierto hacia Internet", m.external_port, m.protocol),
            A::MEDIUM,
            true,
            format!(
                "El aparato {} ha abierto el puerto {} en el router por UPnP («{desc}»). Cualquiera en Internet puede intentar conectarse.",
                m.internal_client, m.external_port
            ),
            "Si no reconoces el programa, ciérralo en ese aparato o desactiva UPnP en el router.",
        ));
    }

    if let Some((level, text)) = input.dhcp {
        if level == "riesgo" || level == "ojo" {
            out.push(Finding::new(
                "dhcp",
                "Red local",
                "Servidor DHCP inesperado",
                if level == "riesgo" { A::HIGH } else { A::MEDIUM },
                true,
                text,
                "Desactiva el DHCP del repetidor o segundo router. Si no tienes ninguno, cambia la contraseña del wifi.",
            ));
        } else if level == "ok" {
            out.push(Finding::new("dhcp", "Red local", "DHCP", A::INFO, true, text, "").passed());
        }
    }

    if !input.dns.is_empty() {
        let bad: Vec<&(&str, String)> = input.dns.iter().filter(|(lv, _)| *lv == "riesgo" || *lv == "ojo").collect();
        if !bad.is_empty() {
            let worst = if bad.iter().any(|(lv, _)| *lv == "riesgo") { A::HIGH } else { A::LOW };
            let text: Vec<&str> = bad.iter().map(|(_, t)| t.as_str()).collect();
            out.push(Finding::new(
                "dns",
                "Internet",
                "Respuestas de DNS alteradas",
                worst,
                true,
                text.join(" "),
                "Pon en el router un DNS de confianza (el de tu operadora, 1.1.1.1 o 9.9.9.9) y revisa que nadie haya cambiado su configuración.",
            ));
        } else if input.dns.iter().any(|(lv, _)| *lv == "ok") {
            let text: Vec<&str> = input.dns.iter().filter(|(lv, _)| *lv == "ok").map(|(_, t)| t.as_str()).collect();
            out.push(Finding::new("dns", "Internet", "DNS", A::INFO, true, text.join(" "), "").passed());
        }
    }

    for (i, a) in input.security_alerts.iter().enumerate() {
        out.push(Finding::new(
            &format!("sec:{}:{i}", a.kind),
            "Red local",
            "Posible suplantación del router",
            A::HIGH,
            true,
            a.detail.clone(),
            "Si has cambiado de router, confírmalo en Seguridad. Si no, desconecta el wifi y revisa qué aparatos hay conectados.",
        ));
    }

    let unknown = input.unknown_devices;
    if !unknown.is_empty() {
        let names: Vec<&str> = unknown.iter().take(8).map(|d| d.ip.as_deref().unwrap_or("?")).collect();
        out.push(Finding::new(
            "desconocidos",
            "Red local",
            &format!("{} aparato(s) sin identificar conectados", unknown.len()),
            A::LOW,
            true,
            format!(
                "Conectados ahora y sin marcar como conocidos: {}. No significa que sean intrusos: suelen ser aparatos tuyos sin nombre.",
                names.join(", ")
            ),
            "Abre cada uno, ponle nombre y márcalo como de confianza si es tuyo.",
        ));
    }

    out.extend(input.extra);

    // estado elegido por el usuario
    for f in &mut out {
        match input.statuses.get(&f.id) {
            Some(st) if st == RESOLVED && f.verified && !f.passed => {
                // comprobado de nuevo y sigue ahí: no se puede dar por resuelto
                f.detail.push_str(" (Lo marcaste como resuelto, pero la última comprobación lo sigue detectando.)");
            }
            Some(st) if !f.passed => f.status = st.clone(),
            _ if f.passed && f.verified => f.status = RESOLVED.into(),
            _ => {}
        }
    }

    let open = |f: &&Finding| f.verified && !f.passed;
    let penalty: i64 = out.iter().filter(open).filter(|f| f.status == PENDING).map(|f| weight(&f.severity)).sum::<i64>()
        + out.iter().filter(open).filter(|f| f.status == ACCEPTED).map(|f| weight(&f.severity) / 2).sum::<i64>();
    let score = (100 - penalty).max(0);
    out.sort_by_key(|f| (f.passed, !f.verified, SEVERITIES.len() - rank(&f.severity)));
    AuditResult { score, grade: grade(score), findings: out }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::router_check::{RouterFacts, WifiInfo, run_checks};

    fn checks() -> Vec<Check> {
        run_checks(&RouterFacts {
            gateway: Some("192.168.1.1".into()),
            open_ports: vec![23, 443],
            upnp_server: None,
            wifi: WifiInfo { ssid: Some("Casa".into()), auth: Some("WPA2-Personal".into()), cipher: None },
        })
    }

    #[test]
    fn scores_and_orders() {
        let c = checks();
        let res = run(AuditInput { router_checks: &c, wifi_auth: Some("WPA2-Personal"), ..Default::default() });
        // solo Telnet (alta, 20) resta puntos
        assert_eq!(res.score, 80);
        assert_eq!(res.grade, "Buena");
        assert_eq!(res.findings[0].id, "telnet");
        assert_eq!(res.risks().len(), 1);
        assert_eq!(res.unverified().len(), 4);
        assert_eq!(res.counts()[A::HIGH], 1);
    }

    #[test]
    fn statuses_and_extras() {
        let c = checks();
        let mut statuses = BTreeMap::new();
        statuses.insert("telnet".to_string(), ACCEPTED.to_string());
        let dns = vec![("riesgo", "DNS raro".to_string())];
        let unknown = vec![StoredDevice { ip: Some("192.168.1.9".into()), ..Default::default() }];
        let res = run(AuditInput {
            router_checks: &c,
            statuses,
            dns: &dns,
            dhcp: Some(("ok", "Un solo DHCP")),
            unknown_devices: &unknown,
            manual_done: ["wps".to_string()].into(),
            ..Default::default()
        });
        // telnet aceptado (10) + DNS alta (20) + desconocidos baja (4)
        assert_eq!(res.score, 66);
        assert!(res.findings.iter().any(|f| f.id == "wps" && f.passed));
        assert!(res.findings.iter().any(|f| f.id == "dhcp" && f.passed));

        let mut statuses = BTreeMap::new();
        statuses.insert("telnet".to_string(), RESOLVED.to_string());
        let res = run(AuditInput { router_checks: &c, statuses, ..Default::default() });
        assert!(res.findings[0].detail.contains("sigue detectando"));
        assert_eq!(grade(10), "Deficiente");
    }
}
