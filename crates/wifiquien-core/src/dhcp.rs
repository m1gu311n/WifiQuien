//! ¿Hay más de un servidor DHCP en tu red?
//!
//! En una casa normal solo el router reparte direcciones IP. Si aparecen dos, puede ser un
//! repetidor o un segundo router mal configurado (lo más habitual) o un «DHCP pirata».
//!
//! Cómo se comprueba: se envía UNA petición DHCPDISCOVER (la misma pregunta que hace cualquier
//! móvil al conectarse) y se escuchan las ofertas unos segundos. No se acepta ninguna oferta, así
//! que no cambia tu IP ni la de nadie.

use std::collections::BTreeMap;
use std::net::{Ipv4Addr, SocketAddrV4};
use std::time::{Duration, Instant};

use serde::Serialize;
use socket2::{Domain, Protocol, Socket, Type};

const MAGIC_COOKIE: [u8; 4] = [0x63, 0x82, 0x53, 0x63];

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Offer {
    /// IP del servidor DHCP (opción 54 o remitente)
    pub server: String,
    pub offered_ip: Option<String>,
    pub router: Option<String>,
    pub dns: Vec<String>,
}

fn mac_bytes(mac: &str) -> [u8; 6] {
    let clean: String = mac.chars().filter(|c| c.is_ascii_hexdigit()).collect();
    let mut out = [0u8; 6];
    if clean.len() == 12 {
        for (i, b) in out.iter_mut().enumerate() {
            *b = u8::from_str_radix(&clean[i * 2..i * 2 + 2], 16).unwrap_or(0);
        }
    } else {
        out = rand::random();
    }
    out
}

pub fn build_discover(mac: &str, xid: u32) -> Vec<u8> {
    let mut p = vec![1u8, 1, 6, 0]; // petición, ethernet, longitud MAC, saltos
    p.extend_from_slice(&xid.to_be_bytes());
    p.extend_from_slice(&0u16.to_be_bytes()); // segundos
    p.extend_from_slice(&0x8000u16.to_be_bytes()); // respuesta por difusión
    p.extend_from_slice(&[0u8; 16]); // ciaddr, yiaddr, siaddr, giaddr
    p.extend_from_slice(&mac_bytes(mac));
    p.extend_from_slice(&[0u8; 10 + 64 + 128]);
    p.extend_from_slice(&MAGIC_COOKIE);
    p.extend_from_slice(&[53, 1, 1]); // tipo de mensaje: DISCOVER
    p.extend_from_slice(&[55, 3, 1, 3, 6]); // pedimos máscara, router y DNS
    p.push(255);
    p
}

fn ip(b: &[u8]) -> String {
    Ipv4Addr::new(b[0], b[1], b[2], b[3]).to_string()
}

/// Lee una respuesta DHCP. Devuelve la oferta si es para nuestra petición.
pub fn parse_offer(packet: &[u8], xid: u32, sender: Option<&str>) -> Option<Offer> {
    if packet.len() < 240 || packet[0] != 2 {
        return None;
    }
    if u32::from_be_bytes(packet[4..8].try_into().ok()?) != xid || packet[236..240] != MAGIC_COOKIE {
        return None;
    }
    let yiaddr = ip(&packet[16..20]);
    let (mut msg_type, mut server, mut router, mut dns) = (None, None, None, vec![]);
    let mut i = 240;
    while i < packet.len() {
        let code = packet[i];
        if code == 255 {
            break;
        }
        if code == 0 {
            i += 1;
            continue;
        }
        let Some(&len) = packet.get(i + 1) else { break };
        let data = packet.get(i + 2..i + 2 + len as usize).unwrap_or(&[]);
        match code {
            53 if !data.is_empty() => msg_type = Some(data[0]),
            54 if data.len() == 4 => server = Some(ip(data)),
            3 if data.len() >= 4 => router = Some(ip(&data[..4])),
            6 => dns = data.as_chunks::<4>().0.iter().map(|c| ip(c)).collect(),
            _ => {}
        }
        i += 2 + len as usize;
    }
    if msg_type != Some(2) {
        return None; // 2 = OFFER
    }
    Some(Offer {
        server: server.or_else(|| sender.map(String::from)).unwrap_or_else(|| "?".into()),
        offered_ip: (yiaddr != "0.0.0.0").then_some(yiaddr),
        router,
        dns,
    })
}

/// Envía un DHCPDISCOVER y devuelve una oferta por cada servidor que conteste.
pub fn discover(local_ip: &str, mac: Option<&str>, wait: Duration) -> Result<Vec<Offer>, String> {
    let xid: u32 = rand::random();
    let sock = Socket::new(Domain::IPV4, Type::DGRAM, Some(Protocol::UDP)).map_err(|e| e.to_string())?;
    let _ = sock.set_reuse_address(true);
    let _ = sock.set_broadcast(true);
    // En Windows solo llegan las ofertas si se escucha en la IP de la interfaz.
    let local: Ipv4Addr = local_ip.parse().unwrap_or(Ipv4Addr::UNSPECIFIED);
    if sock.bind(&SocketAddrV4::new(local, 68).into()).is_err() {
        sock.bind(&SocketAddrV4::new(Ipv4Addr::UNSPECIFIED, 68).into()).map_err(|e| {
            format!("No se puede escuchar el puerto 68 (lo está usando el sistema). En Linux hace falta ejecutarlo con permisos de administrador. Detalle: {e}")
        })?;
    }
    sock.set_read_timeout(Some(Duration::from_millis(500))).map_err(|e| e.to_string())?;
    sock.send_to(&build_discover(mac.unwrap_or(""), xid), &SocketAddrV4::new(Ipv4Addr::BROADCAST, 67).into())
        .map_err(|e| e.to_string())?;
    let mut offers: BTreeMap<String, Offer> = BTreeMap::new();
    let end = Instant::now() + wait;
    let mut buf = [std::mem::MaybeUninit::<u8>::uninit(); 4096];
    while Instant::now() < end {
        let Ok((n, from)) = sock.recv_from(&mut buf) else { continue };
        // SAFETY: recv_from ha escrito `n` bytes al principio del búfer.
        let data: Vec<u8> = buf[..n].iter().map(|b| unsafe { b.assume_init() }).collect();
        let sender = from.as_socket_ipv4().map(|a| a.ip().to_string());
        if let Some(o) = parse_offer(&data, xid, sender.as_deref()) {
            offers.entry(o.server.clone()).or_insert(o);
        }
    }
    Ok(offers.into_values().collect())
}

/// (nivel, texto) en lenguaje claro. Nivel: ok, ojo, riesgo o manual.
pub fn verdict(offers: &[Offer], gateway: Option<&str>) -> (&'static str, String) {
    match offers {
        [] => ("manual", "Ningún servidor DHCP ha contestado en unos segundos. Es normal en algunas redes (o si el router solo responde a aparatos ya conocidos). No es una mala señal.".into()),
        [o] => {
            if let Some(g) = gateway.filter(|g| o.server != *g && o.router.as_deref() != Some(g)) {
                ("ojo", format!("Solo hay un servidor DHCP ({}), pero no es tu router ({g}). Puede ser normal si usas una red de empresa o un sistema mesh; si no, revísalo.", o.server))
            } else {
                ("ok", format!("Solo hay un servidor DHCP en tu red ({}). Es lo normal.", o.server))
            }
        }
        many => {
            let servers: Vec<&str> = many.iter().map(|o| o.server.as_str()).collect();
            ("riesgo", format!("Hay {} servidores DHCP repartiendo IPs: {}. Lo más habitual es un repetidor o un segundo router con el DHCP activado (desactívalo en ese aparato). Si no tienes ninguno, alguien podría estar intentando desviar tu tráfico: cambia la contraseña del wifi.", many.len(), servers.join(", ")))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn offer_packet(xid: u32, server: [u8; 4]) -> Vec<u8> {
        let mut p = build_discover("00:11:22:33:44:55", xid);
        p[0] = 2; // respuesta
        p[16..20].copy_from_slice(&[192, 168, 1, 50]);
        p.truncate(240);
        p.extend_from_slice(&[53, 1, 2, 54, 4]);
        p.extend_from_slice(&server);
        p.extend_from_slice(&[3, 4, 192, 168, 1, 1, 6, 8, 1, 1, 1, 1, 8, 8, 8, 8, 255]);
        p
    }

    #[test]
    fn discover_layout() {
        let p = build_discover("00:11:22:33:44:55", 0xDEADBEEF);
        assert_eq!(p.len(), 240 + 9);
        assert_eq!(&p[28..34], &[0, 0x11, 0x22, 0x33, 0x44, 0x55]);
        assert_eq!(&p[236..240], &MAGIC_COOKIE);
    }

    #[test]
    fn parses_offers() {
        let o = parse_offer(&offer_packet(7, [192, 168, 1, 1]), 7, None).unwrap();
        assert_eq!(o.server, "192.168.1.1");
        assert_eq!(o.offered_ip.as_deref(), Some("192.168.1.50"));
        assert_eq!(o.dns, vec!["1.1.1.1", "8.8.8.8"]);
        assert!(parse_offer(&offer_packet(7, [192, 168, 1, 1]), 8, None).is_none());
        assert!(parse_offer(&build_discover("x", 7), 7, None).is_none()); // es una petición
    }

    #[test]
    fn verdicts() {
        let a = parse_offer(&offer_packet(1, [192, 168, 1, 1]), 1, None).unwrap();
        let b = Offer { server: "192.168.1.77".into(), ..a.clone() };
        assert_eq!(verdict(&[], None).0, "manual");
        assert_eq!(verdict(std::slice::from_ref(&a), Some("192.168.1.1")).0, "ok");
        let other = Offer { router: None, ..b.clone() };
        assert_eq!(verdict(&[other], Some("192.168.1.1")).0, "ojo");
        assert_eq!(verdict(&[a, b], Some("192.168.1.1")).0, "riesgo");
    }
}
