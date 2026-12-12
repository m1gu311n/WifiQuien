//! Modo laboratorio: una red de casa simulada para practicar en clase sin tocar ninguna red real.
//!
//! Cada «escaneo» avanza un paso de un guion: aparece un aparato desconocido, otro cambia de IP, un móvil usa MAC
//! privada, alguien se va… Todo lo que se ve en este modo es INVENTADO y se guarda en una base de datos aparte
//! (laboratorio.db), que se puede borrar sin perder nada.

use std::collections::BTreeMap;
use std::net::Ipv4Addr;
use std::path::PathBuf;

use crate::net::{Ipv4Net, LocalNetwork};
use crate::scanner::Device;

pub const SELF_IP: &str = "192.168.50.10";
pub const SELF_MAC: &str = "02:1A:B0:00:00:10";
pub const GATEWAY_IP: &str = "192.168.50.1";

type OwnedRow = (String, &'static str, Option<&'static str>, &'static str, &'static [u16]);
type Row = (&'static str, &'static str, Option<&'static str>, &'static str, &'static [u16]);

/// (ip, mac, nombre de red, fabricante, puertos)
const BASE: [Row; 8] = [
    ("192.168.50.1", "A4:2B:B0:11:22:01", None, "TP-Link", &[53, 80, 443]),
    (SELF_IP, SELF_MAC, Some("PC-AULA"), "Intel", &[]),
    ("192.168.50.20", "F0:18:98:3C:4D:20", Some("iPhone-de-Ana"), "Apple", &[62078]),
    ("192.168.50.21", "3C:2E:F9:5A:6B:21", Some("Galaxy-S23"), "Samsung", &[]),
    ("192.168.50.30", "00:1B:A9:70:80:30", Some("IMPRESORA-SALON"), "Brother", &[80, 631, 9100]),
    ("192.168.50.40", "B8:27:EB:90:A0:40", Some("raspberrypi"), "Raspberry Pi", &[22, 80]),
    ("192.168.50.50", "70:EE:50:B1:C2:50", Some("Chromecast"), "Google", &[8008]),
    ("192.168.50.60", "C0:56:27:D3:E4:60", Some("camara-entrada"), "Belkin", &[80, 554]),
];

/// Qué cambia en cada paso del guion (se acumula).
pub const SCRIPT: [&str; 7] = [
    "Red inicial: 8 aparatos. Es el punto de partida (todo se da por conocido).",
    "Aparece un aparato desconocido (fabricante VMware) en 192.168.50.77.",
    "La Raspberry Pi cambia de IP (de .40 a .41).",
    "Un móvil nuevo con MAC privada se conecta.",
    "La cámara de la entrada deja de responder.",
    "Aparecen tres aparatos nuevos de golpe (posible intruso o visita).",
    "Vuelve todo a la normalidad excepto el aparato desconocido, que sigue ahí.",
];

pub fn db_path() -> PathBuf {
    crate::paths::data_dir().join("laboratorio.db")
}

pub fn local_network() -> LocalNetwork {
    LocalNetwork {
        ip: SELF_IP.into(),
        network: Ipv4Net::new(Ipv4Addr::new(192, 168, 50, 0), 24),
        mac: Some(SELF_MAC.into()),
        interface: Some("Wi-Fi (simulada)".into()),
        own_addresses: BTreeMap::from([(SELF_IP.to_string(), Some(SELF_MAC.to_string()))]),
    }
}

pub fn devices_for_step(step: usize) -> Vec<Device> {
    let step = step % SCRIPT.len();
    let mut rows: Vec<OwnedRow> =
        BASE.iter().map(|(ip, mac, host, vendor, ports)| (ip.to_string(), *mac, *host, *vendor, *ports)).collect();
    let mut extra: Vec<Row> = Vec::new();
    if step >= 1 {
        extra.push(("192.168.50.77", "00:0C:29:4F:8E:77", None, "VMware", &[22, 3389]));
    }
    if (2..=5).contains(&step) {
        for r in rows.iter_mut().filter(|r| r.2 == Some("raspberrypi")) {
            r.0 = "192.168.50.41".into();
        }
    }
    if (3..=5).contains(&step) {
        extra.push(("192.168.50.90", "DA:A1:19:00:00:90", None, "(MAC privada)", &[]));
    }
    if (4..=5).contains(&step) {
        rows.retain(|r| r.2 != Some("camara-entrada"));
    }
    if step == 5 {
        for i in 1..=3 {
            extra.push((["192.168.50.101", "192.168.50.102", "192.168.50.103"][i - 1],
                        ["08:00:27:00:01:01", "08:00:27:00:01:02", "08:00:27:00:01:03"][i - 1],
                        None, "Oracle VirtualBox", &[]));
        }
    }
    rows.extend(extra.into_iter().map(|(ip, mac, host, vendor, ports)| (ip.to_string(), mac, host, vendor, ports)));
    rows.into_iter()
        .map(|(ip, mac, host, vendor, ports)| {
            let mut d = Device::new(&ip);
            d.mac = Some(mac.into());
            d.hostname = host.map(String::from);
            d.vendor = vendor.into();
            d.is_self = ip == SELF_IP;
            d.is_gateway = ip == GATEWAY_IP;
            d.open_ports = ports.to_vec();
            d
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn guion() {
        let count = |s| devices_for_step(s).len();
        assert_eq!((count(0), count(1), count(3), count(4), count(5), count(6)), (8, 9, 10, 9, 12, 9));
        assert!(devices_for_step(2).iter().any(|d| d.ip == "192.168.50.41"));
        assert!(devices_for_step(6).iter().any(|d| d.ip == "192.168.50.40"));
        assert_eq!(devices_for_step(7).len(), 8); // vuelve a empezar
        assert!(devices_for_step(0).iter().any(|d| d.is_self) && devices_for_step(0).iter().any(|d| d.is_gateway));
        assert_eq!(local_network().network.to_string(), "192.168.50.0/24");
    }
}
