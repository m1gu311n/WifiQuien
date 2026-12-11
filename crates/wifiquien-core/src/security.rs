//! Alertas de seguridad: cosas raras en la red que conviene mirar.
//!
//! Todo se deduce de lo que ya se ve en el escaneo. No ataca ni prueba nada: solo avisa.
//! El caso principal es la suplantación del router: si de repente la MAC de tu router cambia,
//! alguien podría estar haciéndose pasar por él para espiar tu tráfico.

use std::collections::BTreeMap;

use serde::Serialize;

use crate::db::{Result, StoredDevice, Store};

pub const GATEWAY_MAC_CHANGED: &str = "router_cambiado";
pub const GATEWAY_IMPERSONATED: &str = "router_suplantado";
pub const DUPLICATE_MAC: &str = "mac_duplicada";

#[derive(Debug, Clone, Serialize)]
pub struct Issue {
    pub kind: &'static str,
    pub detail: String,
    /// «ojo» o «riesgo»
    pub level: &'static str,
}

/// Busca problemas en los aparatos de un escaneo. `known_gateway_mac`: la MAC del router la última vez.
pub fn detect(devices: &[StoredDevice], known_gateway_mac: Option<&str>) -> Vec<Issue> {
    let mut issues = vec![];
    let gateway = devices.iter().find(|d| d.is_gateway);
    let gw_mac = gateway.map(|g| g.mac.clone().unwrap_or_default().to_uppercase()).filter(|m| !m.is_empty());

    if let (Some(now), Some(before)) = (&gw_mac, known_gateway_mac)
        && *now != before.to_uppercase() {
            issues.push(Issue {
                kind: GATEWAY_MAC_CHANGED,
                detail: format!(
                    "La MAC de tu router ha cambiado (antes {before}, ahora {now}). Puede ser porque has cambiado de router, pero también es la señal típica de que alguien se está haciendo pasar por él para espiar (ARP spoofing). Si no has tocado el router, apaga el wifi y avisa a alguien de confianza."
                ),
                level: "riesgo",
            });
        }
    if let Some(gw) = &gw_mac {
        for d in devices.iter().filter(|d| !d.is_gateway && d.mac.as_deref().map(str::to_uppercase).as_ref() == Some(gw)) {
            issues.push(Issue {
                kind: GATEWAY_IMPERSONATED,
                detail: format!(
                    "El aparato {} tiene la misma MAC que tu router. Dos cosas no pueden ser el router a la vez: alguien podría estar suplantándolo.",
                    d.ip.as_deref().unwrap_or("?")
                ),
                level: "riesgo",
            });
        }
    }
    let mut macs: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for d in devices {
        if let Some(m) = &d.mac {
            macs.entry(m.to_uppercase()).or_default().push(d.ip.clone().unwrap_or_default());
        }
    }
    for (mac, ips) in macs {
        if ips.len() > 1 && Some(&mac) != gw_mac.as_ref() {
            issues.push(Issue {
                kind: DUPLICATE_MAC,
                detail: format!("Hay {} aparatos con la misma MAC ({mac}): {}. Puede ser un fallo o una suplantación.", ips.len(), ips.join(", ")),
                level: "ojo",
            });
        }
    }
    issues
}

/// Ejecuta las comprobaciones usando y actualizando la MAC conocida del router en la base.
pub fn check_and_record(store: &Store, network: &str, devices: &[StoredDevice]) -> Result<Vec<Issue>> {
    let key = format!("gateway_mac:{network}");
    let known = store.get_setting(&key)?;
    let issues = detect(devices, known.as_deref());
    if let Some(mac) = devices.iter().find(|d| d.is_gateway).and_then(|g| g.mac.clone()) {
        // Solo se guarda como «de confianza» la primera vez; si cambia, se avisa antes.
        if known.is_none() {
            store.set_setting(&key, &mac.to_uppercase())?;
        }
    }
    for i in &issues {
        store.record_sec_alert(network, i.kind, &i.detail)?;
    }
    Ok(issues)
}

/// El usuario confirma que el router nuevo es suyo: se guarda su MAC como de confianza.
pub fn trust_current_gateway(store: &Store, network: &str, mac: &str) -> Result<()> {
    store.set_setting(&format!("gateway_mac:{network}"), &mac.to_uppercase())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(ip: &str, mac: &str, gw: bool) -> StoredDevice {
        StoredDevice { ip: Some(ip.into()), mac: Some(mac.into()), is_gateway: gw, ..Default::default() }
    }

    #[test]
    fn detects_spoofing() {
        let devs = vec![d("192.168.1.1", "aa:aa:aa:aa:aa:aa", true), d("192.168.1.66", "AA:AA:AA:AA:AA:AA", false)];
        let i = detect(&devs, Some("BB:BB:BB:BB:BB:BB"));
        assert!(i.iter().any(|x| x.kind == GATEWAY_MAC_CHANGED));
        assert!(i.iter().any(|x| x.kind == GATEWAY_IMPERSONATED));
        assert!(!i.iter().any(|x| x.kind == DUPLICATE_MAC)); // la del router ya se cuenta como suplantación
    }

    #[test]
    fn duplicate_macs_and_memory() {
        let s = Store::in_memory().unwrap();
        let net = "192.168.1.0/24";
        let devs = vec![d("192.168.1.1", "AA:AA:AA:AA:AA:AA", true), d("192.168.1.5", "CC:CC:CC:CC:CC:CC", false), d("192.168.1.6", "CC:CC:CC:CC:CC:CC", false)];
        let i = check_and_record(&s, net, &devs).unwrap();
        assert_eq!(i.len(), 1);
        assert_eq!(i[0].kind, DUPLICATE_MAC);
        assert_eq!(s.get_setting("gateway_mac:192.168.1.0/24").unwrap().as_deref(), Some("AA:AA:AA:AA:AA:AA"));
        let changed = vec![d("192.168.1.1", "DD:DD:DD:DD:DD:DD", true)];
        assert_eq!(check_and_record(&s, net, &changed).unwrap()[0].kind, GATEWAY_MAC_CHANGED);
        trust_current_gateway(&s, net, "dd:dd:dd:dd:dd:dd").unwrap();
        assert!(check_and_record(&s, net, &changed).unwrap().is_empty());
        assert_eq!(s.sec_alerts(net, 10).unwrap().len(), 2);
    }
}
