//! Motor de escaneo: barrido de ping, tabla ARP, nombres y puertos.
//!
//! Todo funciona sin permisos de administrador ni drivers de captura.

use std::collections::{BTreeSet, HashMap, HashSet};
use std::net::{IpAddr, Ipv4Addr, SocketAddr, TcpStream};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{LazyLock, Mutex, mpsc};
use std::time::Duration;

use regex::Regex;
use serde::Serialize;

use crate::classify::classify;
use crate::names;
use crate::net::{IS_MAC, IS_WINDOWS, LocalNetwork, normalize_mac, run};
use crate::oui;
use crate::ports::common_port_numbers;

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Device {
    pub ip: String,
    pub mac: Option<String>,
    pub hostname: Option<String>,
    pub vendor: String,
    pub is_self: bool,
    pub is_gateway: bool,
    pub open_ports: Vec<u16>,
}

impl Device {
    pub fn new(ip: &str) -> Self {
        Self {
            ip: ip.into(),
            mac: None,
            hostname: None,
            vendor: oui::UNKNOWN_LABEL.into(),
            is_self: false,
            is_gateway: false,
            open_ports: vec![],
        }
    }

    pub fn auto_type(&self) -> &'static str {
        classify(
            Some(&self.vendor),
            self.hostname.as_deref(),
            self.mac.as_deref(),
            Some(&self.open_ports),
            self.is_gateway,
            self.is_self,
        )
    }

    pub fn key(&self) -> String {
        self.mac.clone().unwrap_or_else(|| format!("ip:{}", self.ip))
    }

    pub fn private_mac(&self) -> bool {
        oui::is_private_mac(self.mac.as_deref())
    }
}

/// Ejecuta `f` sobre cada elemento con `workers` hilos y devuelve los resultados en orden.
pub fn par_map<T: Sync, R: Send>(
    items: &[T],
    workers: usize,
    f: impl Fn(&T) -> R + Sync,
    progress: Option<&(dyn Fn(usize, usize) + Sync)>,
) -> Vec<R> {
    let next = AtomicUsize::new(0);
    let done = AtomicUsize::new(0);
    let results: Mutex<Vec<Option<R>>> = Mutex::new((0..items.len()).map(|_| None).collect());
    std::thread::scope(|s| {
        for _ in 0..workers.clamp(1, items.len().max(1)) {
            s.spawn(|| {
                loop {
                    let i = next.fetch_add(1, Ordering::SeqCst);
                    if i >= items.len() {
                        break;
                    }
                    let r = f(&items[i]);
                    results.lock().unwrap()[i] = Some(r);
                    let n = done.fetch_add(1, Ordering::SeqCst) + 1;
                    if let Some(p) = progress {
                        p(n, items.len());
                    }
                }
            });
        }
    });
    results.into_inner().unwrap().into_iter().map(|r| r.expect("procesado")).collect()
}

fn is_unicast(mac: &str) -> bool {
    let first = u8::from_str_radix(mac.split(':').next().unwrap_or("01"), 16).unwrap_or(1);
    first & 1 == 0 && mac != "FF:FF:FF:FF:FF:FF"
}

fn ping_output(ip: &str, timeout_ms: u64) -> String {
    if IS_WINDOWS {
        return run(
            &["ping", "-n", "1", "-w", &timeout_ms.to_string(), ip],
            Duration::from_millis(timeout_ms + 3000),
        );
    }
    let secs = ((timeout_ms as f64 / 1000.0).round() as u64).max(1);
    // en macOS -W va en milisegundos
    let wait = if IS_MAC { timeout_ms.to_string() } else { secs.to_string() };
    run(&["ping", "-c", "1", "-W", &wait, ip], Duration::from_secs(secs + 3))
}

pub fn ping(ip: &str, timeout_ms: u64) -> bool {
    // En Windows «Host de destino inaccesible» también devuelve 0: buscamos el TTL.
    ping_output(ip, timeout_ms).to_lowercase().contains("ttl=")
}

static PING_TIME: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)(?:time|tiempo)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*ms?\b").unwrap());

/// Saca el tiempo de respuesta en milisegundos de la salida de ping (español o inglés).
pub fn parse_ping_ms(output: &str) -> Option<f64> {
    if !output.to_lowercase().contains("ttl=") {
        return None;
    }
    let c = PING_TIME.captures(output)?;
    let value: f64 = c[2].replace(',', ".").parse().ok()?;
    Some(if &c[1] == "<" { value / 2.0 } else { value })
}

/// Como `ping`, pero devuelve la latencia en ms (o None si no responde).
pub fn ping_ms(ip: &str, timeout_ms: u64) -> Option<f64> {
    parse_ping_ms(&ping_output(ip, timeout_ms))
}

pub fn ping_sweep(hosts: &[String], progress: Option<&(dyn Fn(usize, usize) + Sync)>) -> HashSet<String> {
    let alive = par_map(hosts, 96, |h| ping(h, 600), progress);
    hosts.iter().zip(alive).filter(|(_, a)| *a).map(|(h, _)| h.clone()).collect()
}

static ARP_LINE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(\d{1,3}(?:\.\d{1,3}){3})\s.*?\b((?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2})\b").unwrap()
});
static ARP_BSD: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\((\d{1,3}(?:\.\d{1,3}){3})\)\s+at\s+([0-9a-fA-F:]{11,17})").unwrap());

fn keep_mac(mac: Option<String>) -> Option<String> {
    mac.filter(|m| m != "00:00:00:00:00:00" && is_unicast(m))
}

/// Saca pares IP → MAC de la salida de `arp -a` (Windows) o de /proc/net/arp (Linux).
pub fn parse_arp_output(text: &str) -> HashMap<String, String> {
    let mut table = HashMap::new();
    for line in text.lines() {
        if let Some(c) = ARP_LINE.captures(line)
            && let Some(mac) = keep_mac(normalize_mac(Some(&c[2]))) {
                table.insert(c[1].to_string(), mac);
            }
    }
    table
}

/// `arp -an` de macOS: «? (192.168.1.1) at a4:2b:b0:1:2:3 on en0» (quita los ceros a la izquierda).
pub fn parse_arp_bsd(text: &str) -> HashMap<String, String> {
    let mut table = HashMap::new();
    for c in ARP_BSD.captures_iter(text) {
        let padded: Vec<String> = c[2].split(':').map(|p| format!("{p:0>2}")).collect();
        if let Some(mac) = keep_mac(normalize_mac(Some(&padded.join(":")))) {
            table.insert(c[1].to_string(), mac);
        }
    }
    table
}

pub fn arp_table(local_ip: &str) -> HashMap<String, String> {
    let t = Duration::from_secs(10);
    if IS_WINDOWS {
        return parse_arp_output(&run(&["arp", "-a", "-N", local_ip], t));
    }
    if IS_MAC {
        return parse_arp_bsd(&run(&["arp", "-an"], t));
    }
    match std::fs::read_to_string("/proc/net/arp") {
        Ok(text) => parse_arp_output(&text),
        Err(_) => parse_arp_output(&run(&["ip", "neigh"], t)),
    }
}

static GW_WIN: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?m)^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d{1,3}(?:\.\d{1,3}){3})").unwrap());
static GW_MAC: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"gateway:\s*(\d{1,3}(?:\.\d{1,3}){3})").unwrap());
static GW_LINUX: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"default via (\d{1,3}(?:\.\d{1,3}){3})").unwrap());

pub fn parse_gateway(text: &str) -> Option<String> {
    [&*GW_WIN, &*GW_MAC, &*GW_LINUX].iter().find_map(|re| re.captures(text).map(|c| c[1].to_string()))
}

pub fn default_gateway() -> Option<String> {
    let t = Duration::from_secs(10);
    let out = if IS_WINDOWS {
        run(&["route", "print", "-4", "0.0.0.0"], t)
    } else if IS_MAC {
        run(&["route", "-n", "get", "default"], t)
    } else {
        run(&["ip", "route", "show", "default"], t)
    };
    parse_gateway(&out)
}

fn reverse_dns(ip: &str) -> Option<String> {
    let addr: IpAddr = ip.parse().ok()?;
    let name = dns_lookup::lookup_addr(&addr).ok()?;
    if name.is_empty() || name == ip { None } else { Some(name) }
}

/// DNS inverso en paralelo; los que no respondan a tiempo se quedan sin nombre.
pub fn resolve_names(ips: &[String], timeout: Duration) -> HashMap<String, String> {
    let (tx, rx) = mpsc::channel();
    for ip in ips {
        let tx = tx.clone();
        let ip = ip.clone();
        std::thread::spawn(move || {
            if let Some(n) = reverse_dns(&ip) {
                let _ = tx.send((ip, n));
            }
        });
    }
    drop(tx);
    let deadline = std::time::Instant::now() + timeout;
    let mut names = HashMap::new();
    while let Some(left) = deadline.checked_duration_since(std::time::Instant::now()) {
        match rx.recv_timeout(left) {
            Ok((ip, n)) => {
                names.insert(ip, n);
            }
            Err(_) => break,
        }
    }
    names
}

/// Junta los nombres de mDNS, NetBIOS y DNS inverso (en ese orden de preferencia).
///
/// El DNS inverso se pregunta directamente al router (`dns_server`) y, a la vez, al sistema
/// con poco tiempo de espera: el del sistema en Windows suele tardar segundos en rendirse.
pub fn lookup_names(ips: &[String], local_ip: Option<&str>, dns_server: Option<&str>) -> HashMap<String, String> {
    let wait = Duration::from_millis(1500);
    let (mdns, nb, router, system) = std::thread::scope(|s| {
        let m = s.spawn(|| names::mdns_names(ips, wait, local_ip));
        let n = s.spawn(|| names::netbios_names(ips, wait));
        let r = s.spawn(|| dns_server.map(|d| names::unicast_ptr_names(ips, d, wait)).unwrap_or_default());
        let d = s.spawn(|| resolve_names(ips, wait));
        (m.join().unwrap_or_default(), n.join().unwrap_or_default(), r.join().unwrap_or_default(), d.join().unwrap_or_default())
    });
    let mut out: HashMap<String, String> = system
        .into_iter()
        .chain(router)
        .filter_map(|(ip, n)| names::clean_name(&n).map(|c| (ip, c)))
        .collect();
    out.extend(nb);
    out.extend(mdns);
    out
}

/// Conexión TCP a los puertos más comunes de un solo equipo. Solo bajo demanda.
pub fn scan_ports(ip: &str, ports: Option<&[u16]>, timeout: Duration) -> Vec<u16> {
    let Ok(addr) = ip.parse::<Ipv4Addr>() else { return vec![] };
    let mut list: Vec<u16> = ports.map(|p| p.to_vec()).unwrap_or_else(common_port_numbers);
    list.sort_unstable();
    list.dedup();
    let open = par_map(
        &list,
        list.len(),
        |&p| TcpStream::connect_timeout(&SocketAddr::new(IpAddr::V4(addr), p), timeout).is_ok(),
        None,
    );
    list.into_iter().zip(open).filter(|(_, o)| *o).map(|(p, _)| p).collect()
}

fn hostname() -> Option<String> {
    let out = run(&["hostname"], Duration::from_secs(5));
    let name = out.trim();
    if name.is_empty() { None } else { Some(name.to_string()) }
}

/// Escanea la red local y devuelve los dispositivos encontrados, ordenados por IP.
pub fn scan(local: &LocalNetwork, progress: Option<&(dyn Fn(usize, usize) + Sync)>) -> Vec<Device> {
    let alive = ping_sweep(&local.hosts(), progress);
    let mut own: HashMap<String, Option<String>> = local.own_addresses.clone().into_iter().collect();
    own.insert(local.ip.clone(), local.mac.clone());

    let read_arp = || -> HashMap<String, String> {
        arp_table(&local.ip)
            .into_iter()
            .filter(|(ip, _)| ip.parse().map(|a| local.network.contains(a)).unwrap_or(false))
            .collect()
    };
    let mut arp = read_arp();
    // Si alguno respondió al ping pero aún no está en la tabla ARP, un segundo intento suele bastar.
    let missing: Vec<String> =
        alive.iter().filter(|ip| !arp.contains_key(*ip) && !own.contains_key(*ip)).cloned().collect();
    if !missing.is_empty() {
        ping_sweep(&missing, None);
        arp = read_arp();
    }
    let gateway = default_gateway();

    let mut ips: BTreeSet<String> = alive.into_iter().chain(arp.keys().cloned()).collect();
    ips.remove(&local.network.network_address().to_string());
    ips.remove(&local.network.broadcast_address().to_string());
    ips.extend(own.keys().cloned());
    let ip_list: Vec<String> = ips.into_iter().collect();
    let found = lookup_names(&ip_list, Some(&local.ip), gateway.as_deref());
    let me = hostname();

    let mut devices: Vec<Device> = ip_list
        .iter()
        .map(|ip| {
            let is_self = own.contains_key(ip);
            let mac = if is_self { own[ip].clone() } else { arp.get(ip).cloned() };
            let hostname = found.get(ip).cloned().or_else(|| if is_self { me.clone() } else { None });
            Device {
                ip: ip.clone(),
                vendor: oui::vendor(mac.as_deref()),
                mac,
                hostname,
                is_self,
                is_gateway: Some(ip) == gateway.as_ref(),
                open_ports: vec![],
            }
        })
        .collect();
    devices.sort_by_key(|d| d.ip.parse::<Ipv4Addr>().map(u32::from).unwrap_or(u32::MAX));
    devices
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arp_windows_and_linux() {
        let win = "Interfaz: 192.168.1.10 --- 0x5\n  192.168.1.1   a4-2b-b0-11-22-33   dinámico\n  192.168.1.255  ff-ff-ff-ff-ff-ff  estático\n  224.0.0.22  01-00-5e-00-00-16  estático\n";
        let t = parse_arp_output(win);
        assert_eq!(t.len(), 1);
        assert_eq!(t["192.168.1.1"], "A4:2B:B0:11:22:33");
        let linux = "IP address HW type Flags HW address Mask Device\n192.168.1.30 0x1 0x2 00:11:22:33:44:55 * wlan0\n192.168.1.31 0x1 0x0 00:00:00:00:00:00 * wlan0\n";
        let t = parse_arp_output(linux);
        assert_eq!(t.len(), 1);
    }

    #[test]
    fn arp_bsd() {
        let t = parse_arp_bsd("? (192.168.1.1) at a4:2b:b0:1:2:3 on en0 ifscope [ethernet]\n");
        assert_eq!(t["192.168.1.1"], "A4:2B:B0:01:02:03");
    }

    #[test]
    fn ping_times() {
        assert_eq!(parse_ping_ms("Respuesta desde 192.168.1.1: bytes=32 tiempo=4ms TTL=64"), Some(4.0));
        assert_eq!(parse_ping_ms("Reply from 192.168.1.1: bytes=32 time<1ms TTL=64"), Some(0.5));
        assert_eq!(parse_ping_ms("64 bytes from 192.168.1.1: icmp_seq=1 ttl=64 time=3,5 ms"), Some(3.5));
        assert_eq!(parse_ping_ms("Host de destino inaccesible."), None);
    }

    #[test]
    fn gateways() {
        assert_eq!(parse_gateway("default via 192.168.1.1 dev wlan0").as_deref(), Some("192.168.1.1"));
        assert_eq!(parse_gateway("   gateway: 10.0.0.1\n").as_deref(), Some("10.0.0.1"));
        let win = "IPv4 Tabla de enrutamiento\n          0.0.0.0          0.0.0.0      192.168.1.1     192.168.1.10     35\n";
        assert_eq!(parse_gateway(win).as_deref(), Some("192.168.1.1"));
        assert_eq!(parse_gateway("nada"), None);
    }

    #[test]
    fn device_key_and_type() {
        let mut d = Device::new("192.168.1.5");
        assert_eq!(d.key(), "ip:192.168.1.5");
        d.mac = Some("00:11:22:33:44:55".into());
        d.hostname = Some("iphone-de-ana".into());
        assert_eq!(d.key(), "00:11:22:33:44:55");
        assert_eq!(d.auto_type(), "movil");
    }

    #[test]
    fn par_map_keeps_order() {
        let v: Vec<u32> = (0..50).collect();
        let r = par_map(&v, 8, |x| x * 2, None);
        assert_eq!(r, (0..50).map(|x| x * 2).collect::<Vec<_>>());
    }

    #[test]
    fn ports_on_closed_localhost() {
        // Un puerto que casi seguro está cerrado: no debe colgarse ni dar falsos positivos.
        assert!(scan_ports("127.0.0.1", Some(&[1]), Duration::from_millis(200)).is_empty());
    }
}
