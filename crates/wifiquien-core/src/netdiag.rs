//! Herramientas de diagnóstico de conectividad: ping, ping continuo con estadísticas, traceroute,
//! DNS, nombre del equipo, prueba TCP, disponibilidad y Wake-on-LAN.
//!
//! Hay límites de número, intervalo, tiempo y alcance:
//! - las pruebas TCP solo se permiten contra la **red local** o este equipo, nunca contra Internet;
//! - ping, traceroute y DNS sí aceptan destinos de Internet (son diagnóstico estándar), con límites.

use std::net::{IpAddr, SocketAddr, TcpStream, ToSocketAddrs, UdpSocket};
use std::sync::LazyLock;
use std::sync::mpsc;
use std::time::{Duration, Instant};

use regex::Regex;
use serde::{Deserialize, Serialize};

use crate::net::{IS_MAC, IS_WINDOWS, Ipv4Net, run};
use crate::scanner::{par_map, parse_ping_ms};

pub const PING_MAX_COUNT: u32 = 500;
pub const PING_MIN_INTERVAL: f64 = 0.5;
pub const PING_MAX_INTERVAL: f64 = 60.0;
pub const TRACE_MAX_HOPS: u32 = 30;
const DNS_TIMEOUT: f64 = 5.0;
pub const QUICK_PORTS: [u16; 6] = [80, 443, 22, 445, 8080, 62078];

static HOST_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$").unwrap());

/// Acepta una IP o un nombre de equipo. Rechaza cualquier cosa que pudiera colarse como opción de una orden.
pub fn valid_target(host: &str) -> Result<String, String> {
    let h = host.trim();
    if let Ok(ip) = h.parse::<IpAddr>() {
        return Ok(ip.to_string());
    }
    if h.is_empty() || h.len() > 253 || !HOST_RE.is_match(h) || h.starts_with('-') {
        return Err(format!("Destino no válido: '{host}'"));
    }
    Ok(h.to_string())
}

/// ¿Es una dirección de la red local indicada (o de este propio equipo)?
pub fn in_local_scope(ip: &str, network: Option<&str>) -> bool {
    let Ok(addr) = ip.parse::<IpAddr>() else { return false };
    if addr.is_loopback() {
        return true;
    }
    match (addr, network.and_then(Ipv4Net::parse)) {
        (IpAddr::V4(v4), Some(net)) => net.contains(v4),
        _ => false,
    }
}

pub fn require_local(ip: &str, network: Option<&str>) -> Result<String, String> {
    let target = valid_target(ip)?;
    if !in_local_scope(&target, network) {
        return Err(format!(
            "{target} no está en tu red local ({}). Esta prueba solo se permite contra aparatos de tu propia red.",
            network.unwrap_or("—")
        ));
    }
    Ok(target)
}

// ------------------------------------------------------------------------------------------------ ping
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PingResult {
    pub target: String,
    pub ok: bool,
    pub ms: Option<f64>,
    pub elapsed: f64,
    pub error: String,
}

pub fn ping_command(target: &str, timeout_ms: u32) -> Vec<String> {
    let t = timeout_ms.to_string();
    if IS_WINDOWS {
        return ["ping", "-n", "1", "-w", &t, target].map(String::from).to_vec();
    }
    let secs = ((timeout_ms as f64 / 1000.0).round() as u32).max(1).to_string();
    ["ping", "-c", "1", "-W", if IS_MAC { &t } else { &secs }, target].map(String::from).to_vec()
}

pub fn ping_error(out: &str) -> String {
    let low = out.to_lowercase();
    if out.trim().is_empty() {
        "La orden ping no devolvió nada (¿no está disponible o tardó demasiado?).".into()
    } else if ["could not find host", "no se pudo encontrar", "unknown host", "name or service not known"]
        .iter()
        .any(|x| low.contains(x))
    {
        "No se pudo resolver el nombre.".into()
    } else if low.contains("unreachable") || low.contains("inaccesible") {
        "Destino inaccesible (no hay ruta hasta él).".into()
    } else {
        "Sin respuesta: tiempo agotado. Puede estar apagado o su cortafuegos no responde al ping.".into()
    }
}

pub fn ping_once(host: &str, timeout_ms: u32) -> Result<PingResult, String> {
    let target = valid_target(host)?;
    let timeout_ms = timeout_ms.clamp(200, 5000);
    let cmd = ping_command(&target, timeout_ms);
    let args: Vec<&str> = cmd.iter().map(String::as_str).collect();
    let t0 = Instant::now();
    let out = run(&args, Duration::from_millis(timeout_ms as u64 + 3000));
    let elapsed = t0.elapsed().as_secs_f64();
    Ok(match parse_ping_ms(&out) {
        Some(ms) => PingResult { target, ok: true, ms: Some(ms), elapsed, error: String::new() },
        None => PingResult { target, ok: false, ms: None, elapsed, error: ping_error(&out) },
    })
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct PingStats {
    pub sent: usize,
    pub received: usize,
    pub loss_pct: f64,
    pub min_ms: Option<f64>,
    pub avg_ms: Option<f64>,
    pub max_ms: Option<f64>,
    /// media de las diferencias entre respuestas seguidas
    pub jitter_ms: Option<f64>,
    pub stdev_ms: Option<f64>,
}

fn r2(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

pub fn stats(results: &[PingResult]) -> PingStats {
    let times: Vec<f64> = results.iter().filter(|r| r.ok).filter_map(|r| r.ms).collect();
    let sent = results.len();
    let recv = times.len();
    let mean = |v: &[f64]| v.iter().sum::<f64>() / v.len() as f64;
    let jitter = (times.len() > 1).then(|| {
        let d: Vec<f64> = times.windows(2).map(|w| (w[0] - w[1]).abs()).collect();
        r2(mean(&d))
    });
    let stdev = (times.len() > 1).then(|| {
        let m = mean(&times);
        r2((times.iter().map(|x| (x - m).powi(2)).sum::<f64>() / times.len() as f64).sqrt())
    });
    PingStats {
        sent,
        received: recv,
        loss_pct: if sent > 0 { ((1000.0 * (sent - recv) as f64 / sent as f64).round()) / 10.0 } else { 0.0 },
        min_ms: times.iter().copied().reduce(f64::min),
        avg_ms: (!times.is_empty()).then(|| r2(mean(&times))),
        max_ms: times.iter().copied().reduce(f64::max),
        jitter_ms: jitter,
        stdev_ms: stdev,
    }
}

// ------------------------------------------------------------------------------------------- traceroute
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Hop {
    pub n: u32,
    pub ip: Option<String>,
    pub times_ms: Vec<f64>,
}

#[derive(Debug, Clone, Serialize)]
pub struct TraceResult {
    pub target: String,
    pub hops: Vec<Hop>,
    pub elapsed: f64,
    pub reached: bool,
    pub error: String,
}

static HOP_LINE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^\s*(\d{1,2})\s+(.*)$").unwrap());
static TIME: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)(<?)(\d+(?:[.,]\d+)?)\s*ms").unwrap());
static IPV4: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b").unwrap());

pub fn parse_traceroute(text: &str) -> Vec<Hop> {
    let mut hops = vec![];
    for line in text.lines() {
        let Some(m) = HOP_LINE.captures(line) else { continue };
        let rest = &m[2];
        let times: Vec<f64> = TIME
            .captures_iter(rest)
            .filter_map(|c| {
                let v: f64 = c[2].replace(',', ".").parse().ok()?;
                Some(if c[1].is_empty() { v } else { v / 2.0 })
            })
            .collect();
        let ips: Vec<String> = IPV4
            .captures_iter(rest)
            .map(|c| c[1].to_string())
            .filter(|x| x.split('.').all(|p| p.parse::<u32>().is_ok_and(|n| n <= 255)))
            .collect();
        if times.is_empty() && ips.is_empty() && !rest.contains('*') {
            continue;
        }
        hops.push(Hop { n: m[1].parse().unwrap_or(0), ip: ips.last().cloned(), times_ms: times });
    }
    hops
}

pub fn traceroute(host: &str, max_hops: u32, timeout_ms: u32) -> Result<TraceResult, String> {
    let target = valid_target(host)?;
    let max_hops = max_hops.clamp(1, TRACE_MAX_HOPS);
    let timeout_ms = timeout_ms.clamp(200, 3000);
    let (h, w) = (max_hops.to_string(), timeout_ms.to_string());
    let ws = ((timeout_ms as f64 / 1000.0).round() as u32).max(1).to_string();
    let cmd: Vec<&str> = if IS_WINDOWS {
        vec!["tracert", "-d", "-h", &h, "-w", &w, &target]
    } else {
        vec!["traceroute", "-n", "-m", &h, "-w", &ws, "-q", "1", &target]
    };
    let budget = max_hops as f64 * 3.0 * timeout_ms as f64 / 1000.0 + 10.0;
    let t0 = Instant::now();
    let out = run(&cmd, Duration::from_secs_f64(budget));
    let elapsed = t0.elapsed().as_secs_f64();
    let hops = parse_traceroute(&out);
    if out.trim().is_empty() {
        return Ok(TraceResult {
            target,
            hops: vec![],
            elapsed,
            reached: false,
            error: "No se pudo ejecutar traceroute (¿no está instalado? En Linux: paquete «traceroute»).".into(),
        });
    }
    let dest: Option<String> = target.parse::<IpAddr>().ok().map(|i| i.to_string());
    let reached = match (hops.last(), &dest) {
        (Some(last), Some(d)) => last.ip.as_ref() == Some(d),
        (Some(last), None) => last.ip.is_some(),
        _ => false,
    };
    Ok(TraceResult { target, hops, elapsed, reached, error: String::new() })
}

// ------------------------------------------------------------------------------------------------- DNS
#[derive(Debug, Clone, Serialize)]
pub struct LookupResult {
    pub query: String,
    pub answers: Vec<String>,
    pub elapsed: f64,
    pub error: String,
}

fn with_timeout<T: Send + 'static>(secs: f64, job: impl FnOnce() -> T + Send + 'static) -> Option<T> {
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || {
        let _ = tx.send(job());
    });
    rx.recv_timeout(Duration::from_secs_f64(secs)).ok()
}

/// Nombre -> direcciones (IPv4 e IPv6), con el resolutor del sistema.
pub fn resolve(name: &str) -> Result<LookupResult, String> {
    let q = valid_target(name)?;
    let t0 = Instant::now();
    let qq = q.clone();
    let res = with_timeout(DNS_TIMEOUT, move || (qq.as_str(), 0).to_socket_addrs().map(|i| i.collect::<Vec<_>>()));
    let elapsed = t0.elapsed().as_secs_f64();
    Ok(match res {
        None => LookupResult { query: q, answers: vec![], elapsed, error: "Sin respuesta del DNS en 5 s.".into() },
        Some(Err(e)) => LookupResult {
            query: q,
            answers: vec![],
            elapsed,
            error: format!("El DNS no conoce ese nombre ({e})."),
        },
        Some(Ok(addrs)) => {
            let mut list: Vec<String> = addrs.iter().map(|a: &SocketAddr| a.ip().to_string()).collect();
            list.sort_by(|a, b| (a.contains(':'), a).cmp(&(b.contains(':'), b)));
            list.dedup();
            LookupResult { query: q, answers: list, elapsed, error: String::new() }
        }
    })
}

/// IP -> nombre de equipo (DNS inverso / nombre local).
pub fn reverse(ip: &str) -> Result<LookupResult, String> {
    let addr: IpAddr = ip.trim().parse().map_err(|_| format!("IP no válida: '{ip}'"))?;
    let q = addr.to_string();
    let t0 = Instant::now();
    let res = with_timeout(DNS_TIMEOUT, move || dns_lookup::lookup_addr(&addr));
    let elapsed = t0.elapsed().as_secs_f64();
    Ok(match res {
        None => LookupResult { query: q, answers: vec![], elapsed, error: "Sin respuesta en 5 s.".into() },
        Some(Ok(name)) if name != q => LookupResult { query: q, answers: vec![name], elapsed, error: String::new() },
        Some(_) => LookupResult {
            query: q,
            answers: vec![],
            elapsed,
            error: "Ese aparato no tiene nombre registrado (ni en el DNS ni en la red local).".into(),
        },
    })
}

// ------------------------------------------------------------------------------------------------- TCP
#[derive(Debug, Clone, Serialize)]
pub struct TcpResult {
    pub target: String,
    pub port: u16,
    /// "abierto", "cerrado", "sin respuesta", "error"
    pub state: String,
    pub ms: Option<f64>,
    pub elapsed: f64,
    pub error: String,
}

/// Intenta abrir una conexión TCP a un puerto de un aparato de la red local (y la cierra en seguida).
pub fn tcp_check(ip: &str, port: u16, network: Option<&str>, timeout: f64) -> Result<TcpResult, String> {
    let target = require_local(ip, network)?;
    if port == 0 {
        return Err("El puerto va de 1 a 65535.".into());
    }
    let timeout = timeout.clamp(0.2, 10.0);
    let addr: IpAddr = target.parse().map_err(|_| format!("IP no válida: '{target}'"))?;
    let t0 = Instant::now();
    let res = TcpStream::connect_timeout(&SocketAddr::new(addr, port), Duration::from_secs_f64(timeout));
    let el = t0.elapsed().as_secs_f64();
    let ms = Some((el * 10000.0).round() / 10.0);
    let r = |state: &str, ms: Option<f64>, error: String| TcpResult {
        target: target.clone(),
        port,
        state: state.into(),
        ms,
        elapsed: el,
        error,
    };
    Ok(match res {
        Ok(_) => r("abierto", ms, String::new()),
        Err(e) if e.kind() == std::io::ErrorKind::ConnectionRefused => {
            r("cerrado", ms, "El aparato responde, pero nada escucha en ese puerto.".into())
        }
        Err(e) if e.kind() == std::io::ErrorKind::TimedOut => r(
            "sin respuesta",
            None,
            format!(
                "Sin respuesta en {timeout:.1} s: apagado, filtrado por un cortafuegos o puerto cerrado en silencio."
            ),
        ),
        Err(e) => r("error", None, e.to_string()),
    })
}

// ------------------------------------------------------------------------------------------ disponibilidad
#[derive(Debug, Clone, Serialize)]
pub struct Availability {
    pub target: String,
    pub ping: PingResult,
    pub tcp_open: Vec<u16>,
    pub in_arp: Option<bool>,
    pub elapsed: f64,
    pub available: bool,
    pub summary: String,
}

pub fn summary(ping: &PingResult, tcp_open: &[u16], in_arp: Option<bool>) -> String {
    if ping.ok {
        return format!("Disponible: responde al ping en {:.0} ms.", ping.ms.unwrap_or(0.0));
    }
    if !tcp_open.is_empty() {
        let list: Vec<String> = tcp_open.iter().map(u16::to_string).collect();
        return format!(
            "Disponible: no responde al ping (su cortafuegos lo filtra), pero acepta conexiones en {}.",
            list.join(", ")
        );
    }
    if in_arp == Some(true) {
        return "Probablemente disponible: no responde al ping ni a puertos comunes, pero está en la tabla ARP.".into();
    }
    "No disponible: no responde al ping, a los puertos comunes ni aparece en la tabla ARP.".into()
}

pub fn availability(ip: &str, network: Option<&str>, in_arp: Option<bool>) -> Result<Availability, String> {
    let target = require_local(ip, network)?;
    let t0 = Instant::now();
    let p = ping_once(&target, 1000)?;
    let mut open = vec![];
    if !p.ok {
        let ok = par_map(
            &QUICK_PORTS,
            QUICK_PORTS.len(),
            |port| tcp_check(&target, *port, network, 0.6).map(|r| r.state == "abierto").unwrap_or(false),
            None,
        );
        open = QUICK_PORTS.iter().zip(ok).filter(|(_, ok)| *ok).map(|(p, _)| *p).collect();
    }
    Ok(Availability {
        available: p.ok || !open.is_empty() || in_arp == Some(true),
        summary: summary(&p, &open, in_arp),
        target,
        ping: p,
        tcp_open: open,
        in_arp,
        elapsed: t0.elapsed().as_secs_f64(),
    })
}

// ------------------------------------------------------------------------------------------ Wake-on-LAN
/// 6 bytes 0xFF seguidos de la MAC repetida 16 veces.
pub fn magic_packet(mac: &str) -> Result<Vec<u8>, String> {
    let clean: String = mac.chars().filter(|c| !matches!(c, ':' | '-' | '.')).collect();
    if clean.len() != 12 || !clean.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err("La MAC no es válida.".into());
    }
    let bytes: Vec<u8> = (0..6).map(|i| u8::from_str_radix(&clean[i * 2..i * 2 + 2], 16).unwrap()).collect();
    let mut out = vec![0xFF; 6];
    for _ in 0..16 {
        out.extend_from_slice(&bytes);
    }
    Ok(out)
}

/// Manda el paquete mágico por difusión a la red local (a los puertos 7 y 9).
pub fn wake(mac: &str) -> Result<(), String> {
    let packet = magic_packet(mac)?;
    let sock = UdpSocket::bind("0.0.0.0:0").map_err(|e| e.to_string())?;
    sock.set_broadcast(true).map_err(|e| e.to_string())?;
    for port in [9u16, 7] {
        sock.send_to(&packet, ("255.255.255.255", port)).map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn destinos_y_alcance() {
        assert_eq!(valid_target(" 10.0.0.1 ").unwrap(), "10.0.0.1");
        assert!(valid_target("-n 5").is_err());
        assert!(valid_target("ejemplo.com").is_ok());
        assert!(in_local_scope("10.0.0.9", Some("10.0.0.0/24")));
        assert!(!in_local_scope("8.8.8.8", Some("10.0.0.0/24")));
        assert!(in_local_scope("127.0.0.1", None));
        assert!(require_local("8.8.8.8", Some("10.0.0.0/24")).is_err());
    }

    #[test]
    fn estadisticas() {
        let p = |ms: Option<f64>| PingResult { target: "x".into(), ok: ms.is_some(), ms, elapsed: 0.0, error: String::new() };
        let s = stats(&[p(Some(10.0)), p(None), p(Some(20.0)), p(Some(14.0))]);
        assert_eq!(s.received, 3);
        assert_eq!(s.loss_pct, 25.0);
        assert_eq!(s.avg_ms, Some(14.67));
        assert_eq!(s.jitter_ms, Some(8.0));
        assert_eq!((s.min_ms, s.max_ms), (Some(10.0), Some(20.0)));
    }

    #[test]
    fn traceroute_de_windows() {
        let text = "Traza a 10.0.0.9 sobre caminos de 15 saltos como máximo:\n\n  \
             1    <1 ms    <1 ms     1 ms  10.0.0.1\n  \
             2     *        *        *     Tiempo de espera agotado para esta solicitud.\n  \
             3    12 ms    11 ms    13 ms  10.0.0.9\n\nTraza completa.";
        let hops = parse_traceroute(text);
        assert_eq!(hops.len(), 3);
        assert_eq!(hops[0].times_ms, vec![0.5, 0.5, 1.0]);
        assert_eq!(hops[1].ip, None);
        assert_eq!(hops[2].ip.as_deref(), Some("10.0.0.9"));
    }

    #[test]
    fn paquete_magico() {
        let p = magic_packet("02-00-00-AA-BB-CC").unwrap();
        assert_eq!(p.len(), 102);
        assert_eq!(&p[6..12], &[2, 0, 0, 0xAA, 0xBB, 0xCC]);
        assert!(magic_packet("zz").is_err());
    }
}
