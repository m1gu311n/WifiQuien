//! Detector de intrusos: aparatos nuevos o inesperados en tu red.
//!
//! Compara cada escaneo con lo que ya se sabe y genera alertas. Reglas importantes:
//! - Un aparato desconocido NO es malicioso por serlo: suele ser una visita, un enchufe nuevo o
//!   un móvil que ha cambiado de MAC privada. Las alertas lo dicen así.
//! - La MAC se puede cambiar o falsificar: es una pista, no una prueba de identidad.
//! - Nada se bloquea solo. El detector solo avisa; decidir es cosa del dueño de la red.

use std::collections::{BTreeMap, HashSet};

use chrono::{Local, NaiveDateTime};

use crate::alerts::{self as A, Alert, AlertCenter, NewAlert};
use crate::classify::label as type_label;
use crate::db::{IP_CHANGE, MAC_CHANGE, Result, StoredDevice, Store};
use crate::security::Issue;

pub const LOW: &str = "baja";
pub const NORMAL: &str = "normal";
pub const HIGH: &str = "alta";

#[derive(Debug, Clone, Copy)]
pub struct Sensitivity {
    /// «nunca», «sin_identificar» o «todos»
    pub unknown_alerts: &'static str,
    /// Avisar de cambios de IP (suelen ser normales: DHCP).
    pub ip_changes: bool,
    /// Horas sin verlo para avisar de que un habitual falta.
    pub gone_after_hours: f64,
    /// En qué proporción de escaneos tiene que aparecer para ser «habitual».
    pub habitual_ratio: f64,
    /// Cuántos aparatos nuevos de golpe son una anomalía.
    pub burst_new: usize,
}

pub fn profile(name: Option<&str>) -> Sensitivity {
    match name.unwrap_or(NORMAL) {
        LOW => Sensitivity { unknown_alerts: "nunca", ip_changes: false, gone_after_hours: 72.0, habitual_ratio: 0.8, burst_new: 5 },
        HIGH => Sensitivity { unknown_alerts: "todos", ip_changes: true, gone_after_hours: 6.0, habitual_ratio: 0.5, burst_new: 2 },
        _ => Sensitivity { unknown_alerts: "sin_identificar", ip_changes: false, gone_after_hours: 24.0, habitual_ratio: 0.6, burst_new: 3 },
    }
}

fn describe(d: &StoredDevice) -> String {
    let mut parts = vec![if d.alias.is_some() || d.hostname.is_some() {
        d.display_name()
    } else {
        type_label(Some(&d.device_type())).to_string()
    }];
    if let Some(v) = &d.vendor {
        parts.push(format!("({v})"));
    }
    parts.push(format!("IP {}", d.ip.as_deref().unwrap_or("?")));
    if let Some(m) = &d.mac {
        parts.push(format!("MAC {m}"));
    }
    parts.join(" ")
}

fn short_name(d: &StoredDevice) -> String {
    if d.alias.is_some() || d.hostname.is_some() { d.display_name() } else { type_label(Some(&d.device_type())).to_string() }
}

/// Genera las alertas de un escaneo recién guardado y devuelve solo las nuevas.
///
/// `devices` es lo que devolvió `Store::record_scan`. `scan_started` es la hora (ISO) justo antes
/// de guardar el escaneo: los cambios de IP o MAC posteriores son de este escaneo.
pub fn analyze(
    store: &Store,
    center: &AlertCenter,
    network: &str,
    devices: &[StoredDevice],
    scan_started: &str,
    sensitivity: Option<&str>,
    now: Option<NaiveDateTime>,
) -> Result<Vec<Alert>> {
    let prof = profile(sensitivity);
    let now = now.unwrap_or_else(|| Local::now().naive_local());
    let mut out = vec![];
    let mut add = |a: Option<Alert>| out.extend(a);

    let new: Vec<&StoredDevice> = devices.iter().filter(|d| d.is_new).collect();
    let online: HashSet<&str> = devices.iter().map(|d| d.key.as_str()).collect();

    // 1. Aparatos nuevos
    for d in &new {
        add(center.raise(network, NewAlert {
            category: A::CAT_NEW,
            severity: if d.identified() { A::LOW } else { A::MEDIUM },
            title: format!("Nuevo aparato: {}", short_name(d)),
            device_key: Some(d.key.clone()),
            detail: Some(describe(d)),
            reason: Some("Es la primera vez que esta MAC aparece en tu red.".into()),
            advice: Some("Si lo reconoces (una visita, un aparato nuevo), márcalo como de confianza. Si no, comprueba quién tiene la contraseña del wifi y cámbiala. Un aparato nuevo no es malicioso por serlo; los móviles con MAC privada también aparecen como nuevos.".into()),
            dedup: Some(format!("nuevo:{}", d.key)),
            quiet_hours: Some(24.0 * 365.0),
        })?);
    }

    // 2. Aparatos desconocidos que siguen en la red (no nuevos, sin confianza)
    if prof.unknown_alerts != "nunca" {
        for d in devices.iter().filter(|d| !d.is_new && !d.known && !d.trusted()) {
            if prof.unknown_alerts == "sin_identificar" && d.identified() {
                continue;
            }
            add(center.raise(network, NewAlert {
                category: A::CAT_UNKNOWN,
                severity: A::LOW,
                title: format!("Aparato sin identificar conectado: {}", d.ip.as_deref().unwrap_or("?")),
                device_key: Some(d.key.clone()),
                detail: Some(describe(d)),
                reason: Some("Está en tu red y todavía no lo has marcado como conocido o de confianza.".into()),
                advice: Some("Ábrelo, ponle nombre y márcalo como de confianza si es tuyo.".into()),
                dedup: Some(format!("desconocido:{}", d.key)),
                quiet_hours: Some(24.0),
            })?);
        }
    }

    // 3. Aparatos conocidos con cambios (IP o MAC) en este escaneo
    let by_key: BTreeMap<String, StoredDevice> = store.devices(network)?.into_iter().map(|d| (d.key.clone(), d)).collect();
    for e in store.events_between(network, Some(scan_started), None, &[IP_CHANGE, MAC_CHANGE], "", 200)? {
        let Some(d) = by_key.get(&e.key).filter(|d| d.known || d.trusted()) else { continue };
        let detail = e.detail.clone().unwrap_or_default();
        if e.kind == IP_CHANGE {
            if !prof.ip_changes {
                continue;
            }
            add(center.raise(network, NewAlert {
                category: A::CAT_CHANGED,
                severity: A::INFO,
                title: format!("{} ha cambiado de IP", d.display_name()),
                device_key: Some(d.key.clone()),
                detail: e.detail.clone(),
                reason: Some("El router le ha dado otra dirección. Es lo normal con DHCP.".into()),
                advice: Some("No hace falta hacer nada. Si quieres que no cambie, reserva su IP en el router.".into()),
                dedup: Some(format!("ip:{}:{detail}", d.key)),
                quiet_hours: None,
            })?);
        } else {
            add(center.raise(network, NewAlert {
                category: A::CAT_CHANGED,
                severity: A::LOW,
                title: format!("{} ha cambiado de MAC", d.display_name()),
                device_key: Some(d.key.clone()),
                detail: e.detail.clone(),
                reason: Some("Un aparato con el mismo nombre de red aparece con otra MAC privada. Casi siempre es un móvil que la ha renovado; también podría ser otro aparato usando ese nombre.".into()),
                advice: Some("Si el aparato es tuyo y está en casa, no hace falta hacer nada.".into()),
                dedup: Some(format!("mac:{}:{detail}", d.key)),
                quiet_hours: None,
            })?);
        }
    }

    // 4. Aparatos habituales que han desaparecido
    let limit = (now - chrono::Duration::milliseconds((prof.gone_after_hours * 3_600_000.0) as i64)).format("%Y-%m-%dT%H:%M:%S").to_string();
    for d in by_key.values() {
        if online.contains(d.key.as_str()) || d.is_self || d.is_gateway || !(d.trusted() || d.watch) || d.last_seen > limit {
            continue;
        }
        let (seen, total) = store.scan_history(network, &d.key, 30)?;
        if total < 5 || (seen as f64 / total as f64) < prof.habitual_ratio {
            continue;
        }
        add(center.raise(network, NewAlert {
            category: A::CAT_GONE,
            severity: A::INFO,
            title: format!("{} lleva tiempo sin aparecer", d.display_name()),
            device_key: Some(d.key.clone()),
            detail: Some(format!("Visto por última vez: {}", d.last_seen.replace('T', " ").chars().take(16).collect::<String>())),
            reason: Some(format!(
                "Solía estar en la red ({seen} de los últimos {total} escaneos) y no aparece desde hace más de {} h.",
                prof.gone_after_hours as i64
            )),
            advice: Some("Puede estar apagado o fuera de casa. Si es un aparato fijo (cámara, NAS), compruébalo.".into()),
            dedup: Some(format!("gone:{}:{}", d.key, &d.last_seen[..d.last_seen.len().min(10)])),
            quiet_hours: Some(24.0 * 7.0),
        })?);
    }

    // 5. Anomalía: muchos aparatos nuevos de golpe
    if new.len() >= prof.burst_new {
        let ips: Vec<&str> = new.iter().take(10).map(|d| d.ip.as_deref().unwrap_or("?")).collect();
        add(center.raise(network, NewAlert {
            category: A::CAT_ANOMALY,
            severity: A::HIGH,
            title: format!("{} aparatos nuevos en un solo escaneo", new.len()),
            detail: Some(ips.join(", ")),
            reason: Some("Es poco habitual que entren tantos aparatos a la vez.".into()),
            advice: Some("Si no has conectado nada nuevo ni tienes visitas, cambia la contraseña del wifi y revisa que el router no tenga activado WPS.".into()),
            dedup: Some(format!("burst:{}", &scan_started[..scan_started.len().min(13)])),
            ..Default::default()
        })?);
    }
    Ok(out)
}

/// Pasa las alertas de suplantación del router y MAC duplicada al motor central.
pub fn record_security_issues(center: &AlertCenter, network: &str, issues: &[Issue]) -> Result<Vec<Alert>> {
    let mut out = vec![];
    for i in issues {
        let title = match i.kind {
            "router_cambiado" => "La MAC del router ha cambiado",
            "router_suplantado" => "Otro aparato usa la MAC del router",
            "mac_duplicada" => "Dos aparatos comparten MAC",
            other => other,
        };
        let short: String = i.detail.chars().take(80).collect();
        out.extend(center.raise(network, NewAlert {
            category: A::CAT_SECURITY,
            severity: if i.level == "riesgo" { A::HIGH } else { A::MEDIUM },
            title: title.into(),
            detail: Some(i.detail.clone()),
            reason: Some("Detectado comparando el escaneo con el estado anterior de tu red.".into()),
            advice: Some("Si has cambiado de router, confírmalo en Seguridad. Si no, desconecta el wifi y revisa los aparatos de la red.".into()),
            dedup: Some(format!("sec:{}:{short}", i.kind)),
            ..Default::default()
        })?);
    }
    Ok(out)
}

/// Aparatos marcados como imprescindibles que dejan de responder (faltan en los dos últimos escaneos).
pub fn critical_missing(store: &Store, center: &AlertCenter, network: &str, devices: &[StoredDevice]) -> Result<Vec<Alert>> {
    let online: HashSet<&str> = devices.iter().map(|d| d.key.as_str()).collect();
    let mut out = vec![];
    for d in store.devices(network)? {
        if !d.critical || online.contains(d.key.as_str()) || !store.missed_last_scans(network, &d.key, 2)? {
            continue;
        }
        out.extend(center.raise(network, NewAlert {
            category: A::CAT_GONE,
            severity: A::MEDIUM,
            title: format!("{} no responde", d.display_name()),
            detail: Some(format!("{} · visto por última vez {}", describe(&d), crate::util::ago(&d.last_seen, None))),
            reason: Some("Lo marcaste como imprescindible y no ha aparecido en los dos últimos escaneos.".into()),
            advice: Some("Comprueba que esté encendido y conectado. Si es una cámara o una alarma, revisa su app.".into()),
            device_key: Some(d.key.clone()),
            dedup: Some(format!("critical:{}", d.key)),
            quiet_hours: Some(6.0),
        })?);
    }
    Ok(out)
}

/// IP que van y vienen entre dos o más MAC en poco tiempo: posible conflicto de IP.
pub fn ip_conflicts(claims: &BTreeMap<String, Vec<(String, String)>>, min_switches: usize) -> Vec<(String, Vec<String>)> {
    claims
        .iter()
        .filter_map(|(ip, seq)| {
            let macs: Vec<&str> = seq.iter().map(|(_, m)| m.as_str()).collect();
            let distinct: std::collections::BTreeSet<&str> = macs.iter().copied().collect();
            let switches = macs.windows(2).filter(|w| w[0] != w[1]).count();
            (distinct.len() >= 2 && switches >= min_switches).then(|| (ip.clone(), distinct.into_iter().map(String::from).collect()))
        })
        .collect()
}

/// La misma IP con dos MAC en un mismo escaneo.
pub fn duplicate_ips(devices: &[StoredDevice]) -> Vec<(String, Vec<String>)> {
    let mut seen: BTreeMap<String, std::collections::BTreeSet<String>> = BTreeMap::new();
    for d in devices {
        if let (Some(ip), Some(mac)) = (&d.ip, &d.mac) {
            seen.entry(ip.clone()).or_default().insert(mac.clone());
        }
    }
    seen.into_iter().filter(|(_, m)| m.len() > 1).map(|(ip, m)| (ip, m.into_iter().collect())).collect()
}

/// Guarda qué MAC tenía cada IP y avisa de los posibles conflictos.
pub fn record_ip_conflicts(store: &Store, center: &AlertCenter, network: &str, found: &[StoredDevice]) -> Result<Vec<Alert>> {
    let pairs: Vec<(String, String)> = found.iter().filter_map(|d| Some((d.ip.clone()?, d.mac.clone()?))).collect();
    store.record_ip_claims(network, &pairs)?;
    let names: BTreeMap<String, String> = store.devices(network)?.into_iter().filter_map(|d| Some((d.mac.clone()?, d.display_name()))).collect();
    let mut out = vec![];
    let mut all = duplicate_ips(found);
    all.extend(ip_conflicts(&store.ip_claims(network, 24.0)?, 3));
    for (ip, macs) in all {
        let who: Vec<String> = macs.iter().map(|m| format!("{} ({m})", names.get(m).map(String::as_str).unwrap_or("Sin nombre"))).collect();
        out.extend(center.raise(network, NewAlert {
            category: A::CAT_ANOMALY,
            severity: A::MEDIUM,
            title: format!("Posible conflicto de IP en {ip}"),
            detail: Some(format!("La IP {ip} ha ido pasando de un aparato a otro: {}.", who.join(", "))),
            reason: Some("Dos aparatos parecen usar la misma IP. Es una deducción a partir de los escaneos, no una certeza.".into()),
            advice: Some("Suele pasar cuando un aparato tiene una IP fija puesta a mano dentro del rango del DHCP. Pon esa IP fuera del rango o, mejor, reserva la IP en el router (Dispositivos → Reservar IP).".into()),
            dedup: Some(format!("ipconflict:{ip}")),
            quiet_hours: Some(24.0),
            ..Default::default()
        })?);
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::scanner::Device;
    use crate::util::now_iso;

    const NET: &str = "192.168.1.0/24";

    fn dev(ip: &str, mac: &str) -> Device {
        let mut d = Device::new(ip);
        d.mac = Some(mac.into());
        d
    }

    #[test]
    fn new_unknown_and_burst() {
        let mut s = Store::in_memory().unwrap();
        s.record_scan(NET, &[dev("192.168.1.2", "00:11:22:33:44:01")]).unwrap();
        let started = now_iso();
        let devs: Vec<Device> = (3..6).map(|i| dev(&format!("192.168.1.{i}"), &format!("00:11:22:33:44:0{i}"))).collect();
        let stored = s.record_scan(NET, &devs).unwrap();
        let c = AlertCenter::new(&s);
        let alerts = analyze(&s, &c, NET, &stored, &started, None, None).unwrap();
        assert_eq!(alerts.iter().filter(|a| a.category == A::CAT_NEW).count(), 3);
        assert!(alerts.iter().any(|a| a.category == A::CAT_ANOMALY && a.title.starts_with("3 aparatos")));
        // segundo análisis del mismo escaneo: nada nuevo (deduplicado)
        assert!(analyze(&s, &c, NET, &stored, &started, None, None).unwrap().is_empty());
    }

    #[test]
    fn conflicts() {
        let mut claims = BTreeMap::new();
        claims.insert("192.168.1.9".to_string(), vec![("a".into(), "M1".into()), ("b".into(), "M2".into()), ("c".into(), "M1".into()), ("d".into(), "M2".into())]);
        claims.insert("192.168.1.8".to_string(), vec![("a".into(), "M1".into()), ("b".into(), "M1".into())]);
        assert_eq!(ip_conflicts(&claims, 3), vec![("192.168.1.9".to_string(), vec!["M1".to_string(), "M2".to_string()])]);
        let a = StoredDevice { ip: Some("1.1.1.1".into()), mac: Some("A".into()), ..Default::default() };
        let b = StoredDevice { mac: Some("B".into()), ..a.clone() };
        assert_eq!(duplicate_ips(&[a, b]).len(), 1);
    }

    #[test]
    fn sensitivity_profiles() {
        assert_eq!(profile(Some(LOW)).unknown_alerts, "nunca");
        assert!(profile(Some(HIGH)).ip_changes);
        assert_eq!(profile(Some("rara")).burst_new, 3);
    }
}
