//! Ayuda para reservar IP en el router (DHCP estático).
//!
//! Reservar la IP de un aparato hace que siempre reciba la misma: útil para impresoras, cámaras,
//! NAS, consolas con puertos abiertos o cualquier cosa que configures por IP. WifiQuién no entra en
//! el router: prepara la lista y explica dónde se hace.

use serde::Serialize;

use crate::db::StoredDevice;

/// Tipos para los que tiene sentido reservar IP.
const SUGGESTED_TYPES: &[&str] = &["impresora", "camara", "nas", "consola", "servidor", "domotica", "tv", "altavoz"];

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Reservation {
    pub name: String,
    pub mac: String,
    pub ip: String,
    pub reason: String,
    pub warning: String,
}

fn ip_key(ip: &str) -> Vec<u32> {
    ip.split('.').map(|p| p.parse().unwrap_or(0)).collect()
}

pub fn suggest(devices: &[StoredDevice]) -> Vec<Reservation> {
    let mut out: Vec<Reservation> = devices
        .iter()
        .filter(|d| !d.is_gateway)
        .filter_map(|d| {
            let (mac, ip) = (d.mac.clone()?, d.ip.clone()?);
            let reason = if d.critical {
                "Marcado como imprescindible"
            } else if SUGGESTED_TYPES.contains(&d.device_type().as_str()) {
                "Se suele configurar por IP"
            } else if d.open_ports.as_ref().is_some_and(|p| !p.is_empty()) {
                "Tiene servicios abiertos en la red"
            } else {
                return None;
            };
            let warning = if d.private_mac() {
                "Usa MAC privada: si la cambia, la reserva deja de servir. Desactiva la «dirección privada» para esta red en el aparato."
            } else {
                ""
            };
            Some(Reservation { name: d.display_name(), mac, ip, reason: reason.into(), warning: warning.into() })
        })
        .collect();
    out.sort_by_key(|r| ip_key(&r.ip));
    out
}

pub fn as_text(items: &[Reservation]) -> String {
    let mut lines = vec!["Nombre\tMAC\tIP".to_string()];
    lines.extend(items.iter().map(|r| format!("{}\t{}\t{}", r.name, r.mac, r.ip)));
    lines.join("\n")
}

pub fn steps(panel_url: Option<&str>, brand: &str) -> Vec<String> {
    let place = match brand {
        "ZTE" => "En ZTE suele estar en «Red local» → «LAN» → «DHCP» → «Asignación de IP estática» / «DHCP Binding».",
        "TP-Link" => "En TP-Link: «Avanzado» → «Red» → «Servidor DHCP» → «Reserva de direcciones».",
        "ASUS" => "En ASUS: «LAN» → «Servidor DHCP» → «Asignación manual».",
        "Huawei" => "En Huawei: «Más funciones» → «Ajustes de red» → «LAN» → «Asignación de IP estática».",
        _ => "Busca «DHCP», «Reserva de direcciones», «IP estática» o «DHCP Binding».",
    };
    vec![
        format!("Abre el panel del router: {} y entra como administrador.", panel_url.unwrap_or("la IP de tu router")),
        place.into(),
        "Añade cada aparato con su MAC y la IP que quieres (puedes usar la que tiene ahora).".into(),
        "Guarda. El aparato recibirá esa IP la próxima vez que se conecte (o reinícialo).".into(),
        "No pongas dos aparatos con la misma IP: provocarías un conflicto.".into(),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sugerencias() {
        let printer = StoredDevice {
            ip: Some("10.0.0.20".into()),
            mac: Some("00:11:22:33:44:55".into()),
            user_type: Some("impresora".into()),
            ..Default::default()
        };
        let phone = StoredDevice { ip: Some("10.0.0.3".into()), mac: Some("02:11:22:33:44:55".into()), critical: true, ..Default::default() };
        let plain = StoredDevice { ip: Some("10.0.0.4".into()), mac: Some("00:11:22:33:44:66".into()), ..Default::default() };
        let r = suggest(&[printer, phone, plain]);
        assert_eq!(r.len(), 2);
        assert_eq!(r[0].ip, "10.0.0.3");
        assert!(!r[0].warning.is_empty());
        assert_eq!(r[1].reason, "Se suele configurar por IP");
        assert!(as_text(&r).starts_with("Nombre\tMAC\tIP\n"));
        assert!(steps(None, "ZTE")[1].contains("ZTE"));
    }
}
