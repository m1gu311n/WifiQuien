//! Modo privacidad para informes: oculta MAC, nombres y la red wifi antes de compartir un informe.
//!
//! Cada aparato pasa a llamarse por su tipo y un número («Móvil 2») y de la MAC solo queda la parte del
//! fabricante (los 3 primeros bytes), que no identifica al aparato concreto.

use std::collections::HashMap;

use crate::classify;
use crate::db::StoredDevice;
use crate::wifi::WifiStatus;

pub fn mask_mac(mac: &str) -> String {
    let m = mac.replace('-', ":");
    let parts: Vec<&str> = m.split(':').collect();
    if parts.len() != 6 { "xx:xx:xx:xx:xx:xx".into() } else { format!("{}:xx:xx:xx", parts[..3].join(":")) }
}

pub fn anonymize_devices(devices: &[StoredDevice]) -> Vec<StoredDevice> {
    let mut counts: HashMap<&'static str, u32> = HashMap::new();
    devices
        .iter()
        .map(|d| {
            let alias = if d.is_self {
                "Este equipo".to_string()
            } else if d.is_gateway {
                "Router".into()
            } else {
                let kind = classify::label(Some(&d.device_type()));
                let n = counts.entry(kind).or_default();
                *n += 1;
                format!("{kind} {n}")
            };
            StoredDevice {
                alias: Some(alias),
                hostname: None,
                mac: d.mac.as_deref().map(mask_mac),
                notes: None,
                owner: None,
                room: None,
                tags: vec![],
                ..d.clone()
            }
        })
        .collect()
}

pub fn anonymize_wifi(w: &WifiStatus) -> WifiStatus {
    if !w.connected {
        return w.clone();
    }
    WifiStatus { ssid: Some("(oculta)".into()), bssid: None, ..w.clone() }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nothing_personal_left() {
        let d = StoredDevice {
            mac: Some("AA:BB:CC:11:22:33".into()),
            alias: Some("Móvil de Ana".into()),
            hostname: Some("ana-phone".into()),
            owner: Some("Ana".into()),
            room: Some("Salón".into()),
            notes: Some("secreta".into()),
            user_type: Some("movil".into()),
            ..Default::default()
        };
        let out = anonymize_devices(&[d.clone(), d]);
        for x in &out {
            assert!(x.hostname.is_none() && x.owner.is_none() && x.room.is_none() && x.notes.is_none());
            assert!(!x.display_name().contains("Ana"));
        }
        assert!(out[0].alias != out[1].alias);
        assert_eq!(out[0].mac.as_deref(), Some("AA:BB:CC:xx:xx:xx"));
        assert_eq!(mask_mac("raro"), "xx:xx:xx:xx:xx:xx");
    }
}
