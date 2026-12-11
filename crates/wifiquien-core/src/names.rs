//! Nombres de los dispositivos por mDNS y NetBIOS.
//!
//! - mDNS (puerto 5353): móviles, Mac, Chromecast, impresoras y muchos aparatos de domótica.
//! - NetBIOS (puerto 137): ordenadores con Windows y NAS con Samba.
//!
//! Se envía una pregunta UDP pequeña a cada IP y se recogen las respuestas en un solo socket.
//! No hace falta ser administrador.

use std::collections::{HashMap, HashSet};
use std::net::{IpAddr, Ipv4Addr, SocketAddr, SocketAddrV4};
use std::time::{Duration, Instant};

use socket2::{Domain, Protocol, Socket, Type};

// --- DNS / mDNS -----------------------------------------------------------------

fn encode_name(name: &str) -> Vec<u8> {
    let mut out = Vec::new();
    for label in name.trim_end_matches('.').split('.') {
        out.push(label.len() as u8);
        out.extend_from_slice(label.as_bytes());
    }
    out.push(0);
    out
}

fn be16(data: &[u8], at: usize) -> Option<u16> {
    Some(u16::from_be_bytes([*data.get(at)?, *data.get(at + 1)?]))
}

/// Lee un nombre DNS (con compresión). Devuelve (nombre, posición tras el nombre).
fn read_name(data: &[u8], mut offset: usize) -> Option<(String, usize)> {
    let mut labels = Vec::new();
    let mut end = None;
    let mut depth = 0;
    loop {
        if depth > 20 {
            return None;
        }
        let len = *data.get(offset)? as usize;
        if len == 0 {
            offset += 1;
            break;
        }
        if len & 0xC0 == 0xC0 {
            let pointer = (be16(data, offset)? & 0x3FFF) as usize;
            end.get_or_insert(offset + 2);
            offset = pointer;
            depth += 1;
            continue;
        }
        offset += 1;
        let raw = data.get(offset..offset + len)?;
        labels.push(String::from_utf8_lossy(raw).into_owned());
        offset += len;
    }
    Some((labels.join("."), end.unwrap_or(offset)))
}

pub fn build_ptr_query(ip: &str, txid: u16) -> Vec<u8> {
    let reverse: Vec<&str> = ip.split('.').rev().collect();
    let name = format!("{}.in-addr.arpa", reverse.join("."));
    let mut out = Vec::new();
    for v in [txid, 0, 1, 0, 0, 0] {
        out.extend_from_slice(&v.to_be_bytes());
    }
    out.extend(encode_name(&name));
    out.extend_from_slice(&12u16.to_be_bytes()); // PTR
    out.extend_from_slice(&1u16.to_be_bytes()); // IN
    out
}

pub fn parse_ptr_response(data: &[u8]) -> Option<String> {
    if data.len() < 12 {
        return None;
    }
    let flags = be16(data, 2)?;
    let qd = be16(data, 4)?;
    let an = be16(data, 6)?;
    if flags & 0x8000 == 0 || an == 0 {
        return None;
    }
    let mut offset = 12;
    for _ in 0..qd {
        offset = read_name(data, offset)?.1 + 4;
    }
    for _ in 0..an {
        offset = read_name(data, offset)?.1;
        let rtype = be16(data, offset)?;
        let rdlen = be16(data, offset + 8)? as usize;
        offset += 10;
        if rtype == 12 {
            return clean_name(&read_name(data, offset)?.0);
        }
        offset += rdlen;
    }
    None
}

pub fn clean_name(name: &str) -> Option<String> {
    let mut name = name.trim().trim_end_matches('.').to_string();
    for suffix in [".local", ".lan", ".home", ".localdomain"] {
        if name.to_lowercase().ends_with(suffix) {
            name.truncate(name.len() - suffix.len());
        }
    }
    if name.is_empty() { None } else { Some(name) }
}

// --- NetBIOS --------------------------------------------------------------------

pub fn build_nbstat_query(txid: u16) -> Vec<u8> {
    let mut out = Vec::new();
    for v in [txid, 0, 1, 0, 0, 0] {
        out.extend_from_slice(&v.to_be_bytes());
    }
    out.push(0x20); // nombre «*» codificado
    out.extend_from_slice(b"CK");
    out.extend_from_slice(&[b'A'; 30]);
    out.push(0);
    out.extend_from_slice(&0x21u16.to_be_bytes()); // NBSTAT
    out.extend_from_slice(&1u16.to_be_bytes()); // IN
    out
}

fn skip_nb_name(data: &[u8], mut offset: usize) -> Option<usize> {
    if *data.get(offset)? & 0xC0 == 0xC0 {
        return Some(offset + 2);
    }
    while *data.get(offset)? != 0 {
        offset += *data.get(offset)? as usize + 1;
    }
    Some(offset + 1)
}

/// Devuelve el nombre del equipo (sufijo 0x00, no de grupo) de una respuesta NBSTAT.
pub fn parse_nbstat_response(data: &[u8]) -> Option<String> {
    let mut offset = skip_nb_name(data, 12)?;
    if be16(data, offset)? != 0x21 {
        return None;
    }
    offset += 10;
    let count = *data.get(offset)? as usize;
    offset += 1;
    for i in 0..count {
        let Some(entry) = data.get(offset + i * 18..offset + (i + 1) * 18) else { break };
        let name = String::from_utf8_lossy(&entry[..15]).trim().to_string();
        let suffix = entry[15];
        let flags = u16::from_be_bytes([entry[16], entry[17]]);
        if suffix == 0 && flags & 0x8000 == 0 && !name.is_empty() {
            return Some(name);
        }
    }
    None
}

// --- Consulta en bloque ------------------------------------------------------------

const MDNS_GROUP: Ipv4Addr = Ipv4Addr::new(224, 0, 0, 251);

fn query_all(
    ips: &[String],
    port: u16,
    build: impl Fn(&str, u16) -> Vec<u8>,
    parse: impl Fn(&[u8]) -> Option<String>,
    timeout: Duration,
    multicast_from: Option<Ipv4Addr>,
) -> HashMap<String, String> {
    let mut results = HashMap::new();
    if ips.is_empty() {
        return results;
    }
    let Ok(sock) = Socket::new(Domain::IPV4, Type::DGRAM, Some(Protocol::UDP)) else { return results };
    let _ = sock.set_broadcast(true);
    let _ = sock.set_read_timeout(Some(Duration::from_millis(200)));
    let bind_ip = multicast_from.unwrap_or(Ipv4Addr::UNSPECIFIED);
    if sock.bind(&SocketAddrV4::new(bind_ip, 0).into()).is_err() {
        return results;
    }
    if let Some(local) = multicast_from {
        let _ = sock.set_multicast_ttl_v4(255);
        let _ = sock.set_multicast_if_v4(&local);
    }
    let base: u16 = rand::random();
    for (n, ip) in ips.iter().enumerate() {
        let Ok(addr) = ip.parse::<Ipv4Addr>() else { continue };
        let packet = build(ip, base.wrapping_add(n as u16));
        let _ = sock.send_to(&packet, &SocketAddrV4::new(addr, port).into());
        if multicast_from.is_some() {
            // Misma pregunta al grupo mDNS pidiendo respuesta unicast (bit QU):
            // muchos Android solo contestan así.
            let mut mc = packet.clone();
            mc[0] = 0;
            mc[1] = 0;
            let len = mc.len();
            mc[len - 2..].copy_from_slice(&0x8001u16.to_be_bytes());
            let _ = sock.send_to(&mc, &SocketAddrV4::new(MDNS_GROUP, port).into());
        }
    }
    let wanted: HashSet<&str> = ips.iter().map(|s| s.as_str()).collect();
    let deadline = Instant::now() + timeout;
    let mut buf = [std::mem::MaybeUninit::<u8>::uninit(); 4096];
    while Instant::now() < deadline && results.len() < wanted.len() {
        // En Windows el ICMP «puerto inaccesible» llega como error: se ignora y se sigue.
        let Ok((len, from)) = sock.recv_from(&mut buf) else { continue };
        let Some(SocketAddr::V4(from)) = from.as_socket() else { continue };
        let src = from.ip().to_string();
        if !wanted.contains(src.as_str()) || results.contains_key(&src) {
            continue;
        }
        // SAFETY: recv_from ha escrito `len` bytes al principio del búfer.
        let data: Vec<u8> = buf[..len].iter().map(|b| unsafe { b.assume_init() }).collect();
        if let Some(name) = parse(&data) {
            results.insert(src, name);
        }
    }
    results
}

/// DNS inverso preguntando directamente a un servidor DNS (normalmente el router).
///
/// Las respuestas llegan todas desde el servidor, así que se emparejan por el id de la pregunta.
/// Es mucho más rápido que la búsqueda del sistema, que en Windows prueba antes otros métodos.
pub fn unicast_ptr_names(ips: &[String], server: &str, timeout: Duration) -> HashMap<String, String> {
    let mut results = HashMap::new();
    let Ok(server) = server.parse::<Ipv4Addr>() else { return results };
    let Ok(sock) = std::net::UdpSocket::bind("0.0.0.0:0") else { return results };
    let _ = sock.set_read_timeout(Some(Duration::from_millis(200)));
    let base: u16 = rand::random();
    let mut by_id = HashMap::new();
    for (n, ip) in ips.iter().enumerate() {
        let id = base.wrapping_add(n as u16);
        if sock.send_to(&build_ptr_query(ip, id), SocketAddrV4::new(server, 53)).is_ok() {
            by_id.insert(id, ip.clone());
        }
    }
    let deadline = Instant::now() + timeout;
    let mut buf = [0u8; 4096];
    while Instant::now() < deadline && results.len() < by_id.len() {
        let Ok((len, from)) = sock.recv_from(&mut buf) else { continue };
        if from.ip() != IpAddr::V4(server) || len < 2 {
            continue;
        }
        let id = u16::from_be_bytes([buf[0], buf[1]]);
        if let (Some(ip), Some(name)) = (by_id.get(&id), parse_ptr_response(&buf[..len])) {
            results.insert(ip.clone(), name);
        }
    }
    results
}

pub fn mdns_names(ips: &[String], timeout: Duration, local_ip: Option<&str>) -> HashMap<String, String> {
    let from = local_ip.and_then(|s| s.parse().ok());
    query_all(ips, 5353, build_ptr_query, parse_ptr_response, timeout, from)
}

pub fn netbios_names(ips: &[String], timeout: Duration) -> HashMap<String, String> {
    query_all(ips, 137, |_, t| build_nbstat_query(t), parse_nbstat_response, timeout, None)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ptr_answer(name: &str) -> Vec<u8> {
        let mut q = build_ptr_query("192.168.1.20", 7);
        q[2] = 0x84; // respuesta autoritativa
        q[7] = 1; // una respuesta
        q.extend_from_slice(&[0xC0, 0x0C]); // puntero a la pregunta
        q.extend_from_slice(&12u16.to_be_bytes());
        q.extend_from_slice(&1u16.to_be_bytes());
        q.extend_from_slice(&120u32.to_be_bytes());
        let rdata = encode_name(name);
        q.extend_from_slice(&(rdata.len() as u16).to_be_bytes());
        q.extend(rdata);
        q
    }

    #[test]
    fn ptr_query_layout() {
        let q = build_ptr_query("192.168.1.20", 0x1234);
        assert_eq!(&q[..2], &[0x12, 0x34]);
        assert!(String::from_utf8_lossy(&q).contains("in-addr"));
        assert_eq!(&q[q.len() - 4..], &[0, 12, 0, 1]);
    }

    #[test]
    fn ptr_answer_parsing() {
        assert_eq!(parse_ptr_response(&ptr_answer("salon-tv.local")).as_deref(), Some("salon-tv"));
        assert_eq!(parse_ptr_response(&build_ptr_query("1.2.3.4", 1)), None); // es una pregunta
        assert_eq!(parse_ptr_response(&[0; 5]), None);
    }

    #[test]
    fn clean_names() {
        assert_eq!(clean_name("Portatil.lan.").as_deref(), Some("Portatil"));
        assert_eq!(clean_name(".local"), None);
    }

    #[test]
    fn nbstat_parsing() {
        let mut r = vec![0u8; 12];
        r.push(0x20);
        r.extend_from_slice(&[b'A'; 32]);
        r.push(0);
        r.extend_from_slice(&0x21u16.to_be_bytes());
        r.extend_from_slice(&[0, 1, 0, 0, 0, 0, 0, 0]);
        r.push(2);
        let mut group = b"GRUPO          ".to_vec();
        group.extend_from_slice(&[0x00, 0x84, 0x00]); // de grupo
        let mut host = b"ESCRITORIO     ".to_vec();
        host.extend_from_slice(&[0x00, 0x04, 0x00]);
        r.extend(group);
        r.extend(host);
        assert_eq!(parse_nbstat_response(&r).as_deref(), Some("ESCRITORIO"));
        assert_eq!(parse_nbstat_response(&[0; 10]), None);
    }
}
