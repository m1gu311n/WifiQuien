//! Comparador de DNS (opcional): ¿qué servidor DNS te contesta más rápido?
//!
//! Envía preguntas DNS normales (registro A de webs muy conocidas) al DNS de tu equipo y a varios
//! DNS públicos, y mide cuánto tardan, con un cliente DNS mínimo sobre UDP.
//!
//! AVISO DE PRIVACIDAD: los DNS públicos verán tu IP pública y los nombres de prueba (siempre los
//! mismos, ninguno tuyo). Solo se ejecuta al pulsar el botón.

use std::net::{IpAddr, SocketAddr, UdpSocket};
use std::time::{Duration, Instant};

use serde::Serialize;

use crate::util::{median, round_to};

pub const PUBLIC_SERVERS: &[(&str, &str)] = &[("1.1.1.1", "Cloudflare"), ("8.8.8.8", "Google"), ("9.9.9.9", "Quad9")];
pub const TEST_NAMES: &[&str] =
    &["www.google.com", "www.wikipedia.org", "www.youtube.com", "www.amazon.es", "www.rtve.es"];

/// Pregunta DNS estándar (RFC 1035) con recursión pedida.
pub fn build_query(name: &str, qid: u16, qtype: u16) -> Result<Vec<u8>, String> {
    let mut out = Vec::new();
    for v in [qid, 0x0100, 1, 0, 0, 0] {
        out.extend_from_slice(&v.to_be_bytes());
    }
    for part in name.trim_matches('.').split('.') {
        if part.is_empty() || part.len() >= 64 || !part.is_ascii() {
            return Err("nombre DNS no válido".into());
        }
        out.push(part.len() as u8);
        out.extend_from_slice(part.as_bytes());
    }
    out.push(0);
    out.extend_from_slice(&qtype.to_be_bytes());
    out.extend_from_slice(&1u16.to_be_bytes());
    Ok(out)
}

/// (rcode, respuestas) o error si no es la respuesta a nuestra pregunta.
pub fn parse_response(data: &[u8], qid: u16) -> Result<(u16, u16), String> {
    if data.len() < 12 {
        return Err("respuesta demasiado corta".into());
    }
    let rid = u16::from_be_bytes([data[0], data[1]]);
    let flags = u16::from_be_bytes([data[2], data[3]]);
    let an = u16::from_be_bytes([data[6], data[7]]);
    if rid != qid || flags & 0x8000 == 0 {
        return Err("respuesta que no corresponde".into());
    }
    Ok((flags & 0x000F, an))
}

/// Tiempo de respuesta en ms (None si no contesta o da error).
pub fn query_ms(server: &str, name: &str, timeout: Duration) -> Option<f64> {
    let ip: IpAddr = server.parse().ok()?;
    let qid: u16 = rand::random();
    let packet = build_query(name, qid, 1).ok()?;
    let sock = UdpSocket::bind(if ip.is_ipv4() { "0.0.0.0:0" } else { "[::]:0" }).ok()?;
    sock.set_read_timeout(Some(timeout)).ok()?;
    let start = Instant::now();
    sock.send_to(&packet, SocketAddr::new(ip, 53)).ok()?;
    let mut buf = [0u8; 4096];
    loop {
        let (n, _) = sock.recv_from(&mut buf).ok()?;
        match parse_response(&buf[..n], qid) {
            // 0 = bien, 3 = no existe (también es una respuesta válida)
            Ok((rcode, _)) if rcode == 0 || rcode == 3 => {
                return Some(round_to(start.elapsed().as_secs_f64() * 1000.0, 1));
            }
            Ok(_) => return None,
            Err(_) if start.elapsed() > timeout => return None,
            Err(_) => continue,
        }
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct DnsBench {
    pub server: String,
    pub label: String,
    pub median_ms: Option<f64>,
    pub failures: usize,
    pub queries: usize,
}

/// Pregunta cada nombre `rounds` veces a cada servidor. La primera ronda puede ir sin caché.
pub fn bench(
    servers: &[(String, String)],
    rounds: usize,
    progress: &(dyn Fn(usize, usize) + Sync),
    query: &(dyn Fn(&str, &str) -> Option<f64> + Sync),
) -> Vec<DnsBench> {
    let total = servers.len() * TEST_NAMES.len() * rounds;
    let mut done = 0;
    let mut out: Vec<DnsBench> = servers
        .iter()
        .map(|(server, label)| {
            let mut times = vec![];
            let mut fails = 0;
            for _ in 0..rounds {
                for name in TEST_NAMES {
                    match query(server, name) {
                        Some(ms) => times.push(ms),
                        None => fails += 1,
                    }
                    done += 1;
                    progress(done, total);
                }
            }
            DnsBench {
                server: server.clone(),
                label: label.clone(),
                median_ms: median(&times).map(|m| round_to(m, 1)),
                failures: fails,
                queries: rounds * TEST_NAMES.len(),
            }
        })
        .collect();
    out.sort_by(|a, b| match (a.median_ms, b.median_ms) {
        (Some(x), Some(y)) => x.total_cmp(&y),
        (Some(_), None) => std::cmp::Ordering::Less,
        (None, Some(_)) => std::cmp::Ordering::Greater,
        _ => std::cmp::Ordering::Equal,
    });
    out
}

pub fn servers_to_test(system: &[String], gateway: Option<&str>) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = system
        .iter()
        .filter(|ip| ip.parse::<IpAddr>().is_ok())
        .map(|ip| {
            let label = if Some(ip.as_str()) == gateway { "Tu router" } else { "El de tu equipo" };
            (ip.clone(), label.to_string())
        })
        .collect();
    for (ip, label) in PUBLIC_SERVERS {
        if !out.iter().any(|(s, _)| s == ip) {
            out.push((ip.to_string(), label.to_string()));
        }
    }
    out
}

pub fn verdict(results: &[DnsBench]) -> String {
    let ok: Vec<&DnsBench> = results.iter().filter(|r| r.median_ms.is_some()).collect();
    let Some(best) = ok.first() else { return "Ningún servidor DNS ha contestado. Comprueba la conexión.".into() };
    let best_ms = best.median_ms.unwrap_or(0.0);
    let mine = results.iter().find(|r| r.label == "Tu router" || r.label == "El de tu equipo");
    match mine.and_then(|m| m.median_ms.map(|ms| (m, ms))) {
        None => format!("El más rápido ha sido {} ({best_ms} ms).", best.label),
        Some((m, ms)) if m.server == best.server || ms - best_ms < 10.0 => {
            format!("Tu DNS actual ({ms} ms) va bien: no merece la pena cambiarlo.")
        }
        Some((_, ms)) => format!(
            "{} contesta en {best_ms} ms y el tuyo en {ms} ms. La diferencia se nota poco al navegar, pero si quieres puedes cambiar el DNS en el router o en este equipo.",
            best.label
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn query_roundtrip() {
        let q = build_query("www.example.com", 0xABCD, 1).unwrap();
        assert_eq!(&q[..4], &[0xAB, 0xCD, 0x01, 0x00]);
        assert!(build_query("a..b", 1, 1).is_err());
        let mut resp = q.clone();
        resp[2] |= 0x80;
        resp[7] = 1;
        assert_eq!(parse_response(&resp, 0xABCD).unwrap(), (0, 1));
        assert!(parse_response(&resp, 1).is_err());
        assert!(parse_response(&q, 0xABCD).is_err()); // es una pregunta, no una respuesta
    }

    #[test]
    fn bench_with_fake_query() {
        let servers = servers_to_test(&["192.168.1.1".into()], Some("192.168.1.1"));
        assert_eq!(servers.len(), 4);
        assert_eq!(servers[0].1, "Tu router");
        let fake = |s: &str, _: &str| if s == "8.8.8.8" { None } else if s == "1.1.1.1" { Some(5.0) } else { Some(20.0) };
        let r = bench(&servers, 1, &|_, _| {}, &fake);
        assert_eq!(r[0].server, "1.1.1.1");
        assert_eq!(r.last().unwrap().server, "8.8.8.8");
        assert!(verdict(&r).contains("Cloudflare contesta en 5"));
    }
}
