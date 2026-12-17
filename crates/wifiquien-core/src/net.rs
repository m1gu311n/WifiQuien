//! Detecta la red local a la que está conectado el equipo.
//!
//! WifiQuién solo escanea esa red: nunca acepta rangos de IP ajenos.

use std::collections::BTreeMap;
use std::net::{Ipv4Addr, UdpSocket};
use std::process::Command;
use std::sync::LazyLock;
use std::time::Duration;

use regex::Regex;
use serde::Serialize;

/// Más de 1024 direcciones es una red de empresa: limitamos el barrido a la /24 del equipo.
pub const MIN_PREFIX: u8 = 22;

pub const IS_WINDOWS: bool = cfg!(windows);
pub const IS_MAC: bool = cfg!(target_os = "macos");

/// Red IPv4 (dirección de red y prefijo).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct Ipv4Net {
    pub addr: Ipv4Addr,
    pub prefix: u8,
}

impl Ipv4Net {
    /// Lee «a.b.c.d/n» (o una IP sola, como /32), sin exigir que los bits de host sean cero.
    pub fn parse(text: &str) -> Option<Self> {
        let (ip, prefix) = match text.trim().split_once('/') {
            Some((ip, p)) => (ip, p.parse().ok()?),
            None => (text.trim(), 32),
        };
        if prefix > 32 {
            return None;
        }
        Some(Self::new(ip.parse().ok()?, prefix))
    }

    /// Como `ipaddress.IPv4Network(..., strict=False)`: pone a cero los bits de host.
    pub fn new(ip: Ipv4Addr, prefix: u8) -> Self {
        let mask = Self::mask_bits(prefix);
        Self { addr: Ipv4Addr::from(u32::from(ip) & mask), prefix }
    }

    fn mask_bits(prefix: u8) -> u32 {
        if prefix == 0 { 0 } else { u32::MAX << (32 - prefix as u32) }
    }

    pub fn network_address(&self) -> Ipv4Addr {
        self.addr
    }

    pub fn broadcast_address(&self) -> Ipv4Addr {
        Ipv4Addr::from(u32::from(self.addr) | !Self::mask_bits(self.prefix))
    }

    pub fn contains(&self, ip: Ipv4Addr) -> bool {
        u32::from(ip) & Self::mask_bits(self.prefix) == u32::from(self.addr)
    }

    /// Direcciones usables (sin la de red ni la de difusión, salvo en /31 y /32).
    pub fn hosts(&self) -> Vec<Ipv4Addr> {
        let start = u32::from(self.addr);
        let end = u32::from(self.broadcast_address());
        if self.prefix >= 31 {
            return (start..=end).map(Ipv4Addr::from).collect();
        }
        (start + 1..end).map(Ipv4Addr::from).collect()
    }
}

impl std::fmt::Display for Ipv4Net {
    /// Igual que `str(IPv4Network)` en Python: es la clave «network» de la base de datos.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}/{}", self.addr, self.prefix)
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct LocalNetwork {
    pub ip: String,
    pub network: Ipv4Net,
    pub mac: Option<String>,
    pub interface: Option<String>,
    /// Otras IPs de este mismo equipo en la misma red (p. ej. wifi y cable a la vez).
    pub own_addresses: BTreeMap<String, Option<String>>,
}

impl LocalNetwork {
    pub fn hosts(&self) -> Vec<String> {
        self.network.hosts().iter().map(|h| h.to_string()).collect()
    }
}

/// Ejecuta un comando del sistema y devuelve su salida como texto (vacío si falla).
pub fn run(cmd: &[&str], timeout: Duration) -> String {
    let mut command = Command::new(cmd[0]);
    command.args(&cmd[1..]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: sin consolas que parpadeen
    }
    command.stdin(std::process::Stdio::null());
    let Ok(mut child) = command
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .spawn()
    else {
        return String::new();
    };
    let mut stdout = child.stdout.take();
    let reader = std::thread::spawn(move || {
        let mut buf = Vec::new();
        if let Some(out) = stdout.as_mut() {
            let _ = std::io::Read::read_to_end(out, &mut buf);
        }
        buf
    });
    let deadline = std::time::Instant::now() + timeout;
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) if std::time::Instant::now() < deadline => std::thread::sleep(Duration::from_millis(20)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                break;
            }
        }
    }
    decode(&reader.join().unwrap_or_default())
}

/// UTF-8 si se puede; si no, la página de códigos de la consola de Windows (latín).
pub fn decode(raw: &[u8]) -> String {
    match std::str::from_utf8(raw) {
        Ok(s) => s.to_string(),
        Err(_) => raw.iter().map(|&b| cp850(b)).collect(),
    }
}

fn cp850(b: u8) -> char {
    const HIGH: &str = "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜø£Ø×ƒáíóúñÑªº¿®¬½¼¡«»░▒▓│┤ÁÂÀ©╣║╗╝¢¥┐└┴┬├─┼ãÃ╚╔╩╦╠═╬¤ðÐÊËÈıÍÎÏ┘┌█▄¦Ì▀ÓßÔÒõÕµþÞÚÛÙýÝ¯´\u{AD}±‗¾¶§÷¸°¨·¹³²■\u{A0}";
    if b < 0x80 { b as char } else { HIGH.chars().nth((b - 0x80) as usize).unwrap_or('?') }
}

/// IP de la interfaz que sale a Internet (la que tiene la puerta de enlace).
///
/// No envía ningún paquete: conectar un socket UDP solo elige la ruta.
pub fn primary_ip() -> Option<String> {
    let s = UdpSocket::bind("0.0.0.0:0").ok()?;
    s.connect("192.0.2.1:9").ok()?; // TEST-NET-1, nunca se usa de verdad
    let ip = s.local_addr().ok()?.ip().to_string();
    if ip.starts_with("127.") || ip.starts_with("0.") {
        return None;
    }
    Some(ip)
}

pub fn normalize_mac(mac: Option<&str>) -> Option<String> {
    let hex: String = mac?.chars().filter(|c| c.is_ascii_hexdigit()).collect();
    if hex.len() != 12 {
        return None;
    }
    let pairs: Vec<String> = (0..12).step_by(2).map(|i| hex[i..i + 2].to_uppercase()).collect();
    Some(pairs.join(":"))
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Interface {
    pub ip: String,
    pub prefix: u8,
    pub mac: Option<String>,
    pub name: Option<String>,
}

#[derive(serde::Deserialize)]
struct PsIface {
    ip: Option<String>,
    prefix: Option<serde_json::Value>,
    mac: Option<String>,
    name: Option<String>,
}

pub fn parse_windows_interfaces(json: &str) -> Vec<Interface> {
    let json = json.trim();
    let list: Vec<PsIface> = if json.starts_with('{') {
        serde_json::from_str::<PsIface>(json).map(|x| vec![x]).unwrap_or_default()
    } else {
        serde_json::from_str(if json.is_empty() { "[]" } else { json }).unwrap_or_default()
    };
    list.into_iter()
        .filter_map(|d| {
            let ip = d.ip.filter(|s| !s.is_empty())?;
            let prefix = match d.prefix? {
                serde_json::Value::Number(n) => n.as_u64()? as u8,
                serde_json::Value::String(s) => s.parse().ok()?,
                _ => return None,
            };
            Some(Interface { ip, prefix, mac: normalize_mac(d.mac.as_deref()), name: d.name })
        })
        .collect()
}

fn windows_interfaces() -> Vec<Interface> {
    let script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;\
        $m = @{}; Get-NetAdapter -ErrorAction SilentlyContinue | ForEach-Object { $m[[int]$_.ifIndex] = $_.MacAddress };\
        @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | ForEach-Object {\
        [pscustomobject]@{ip=$_.IPAddress; prefix=$_.PrefixLength; mac=$m[[int]$_.InterfaceIndex]; name=$_.InterfaceAlias} })\
         | ConvertTo-Json -Compress";
    let out = run(
        &["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        Duration::from_secs(20),
    );
    parse_windows_interfaces(&out)
}

static LINUX_ADDR: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^\d+:\s+(\S+)\s+inet\s+([\d.]+)/(\d+)").unwrap());

pub fn parse_ip_addr(text: &str) -> Vec<(String, String, u8)> {
    text.lines()
        .filter_map(|line| {
            let c = LINUX_ADDR.captures(line)?;
            Some((c[1].to_string(), c[2].to_string(), c[3].parse().ok()?))
        })
        .collect()
}

fn linux_interfaces() -> Vec<Interface> {
    parse_ip_addr(&run(&["ip", "-o", "-f", "inet", "addr", "show"], Duration::from_secs(10)))
        .into_iter()
        .map(|(iface, ip, prefix)| {
            let mac = std::fs::read_to_string(format!("/sys/class/net/{iface}/address"))
                .ok()
                .and_then(|s| normalize_mac(Some(s.trim())));
            Interface { ip, prefix, mac, name: Some(iface) }
        })
        .collect()
}

static IFC_HEAD: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(\S+?):\s+flags=").unwrap());
static IFC_ETHER: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\bether\s+([0-9a-fA-F:]{11,17})").unwrap());
static IFC_INET: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\binet\s+([\d.]+)\s+netmask\s+(0x[0-9a-fA-F]+|[\d.]+)").unwrap());

fn pad_mac(m: &str) -> Option<String> {
    let padded: Vec<String> = m.split(':').map(|p| format!("{p:0>2}")).collect();
    normalize_mac(Some(&padded.join(":")))
}

/// `ifconfig` de macOS/BSD: bloques por interfaz con «ether» e «inet … netmask 0xffffff00».
pub fn parse_ifconfig(text: &str) -> Vec<Interface> {
    let mut result = Vec::new();
    let (mut name, mut mac): (Option<String>, Option<String>) = (None, None);
    for line in text.lines() {
        if let Some(c) = IFC_HEAD.captures(line) {
            name = Some(c[1].to_string());
            mac = None;
            continue;
        }
        if let Some(c) = IFC_ETHER.captures(line) {
            mac = pad_mac(&c[1]);
            continue;
        }
        if let (Some(c), Some(n)) = (IFC_INET.captures(line), name.as_ref()) {
            let mask = &c[2];
            let bits = if let Some(hex) = mask.strip_prefix("0x") {
                u32::from_str_radix(hex, 16).map(|v| v.count_ones()).unwrap_or(24)
            } else {
                mask.parse::<Ipv4Addr>().map(|a| u32::from(a).count_ones()).unwrap_or(24)
            };
            result.push(Interface { ip: c[1].to_string(), prefix: bits as u8, mac: mac.clone(), name: Some(n.clone()) });
        }
    }
    result
}

pub fn interfaces() -> Vec<Interface> {
    if IS_WINDOWS {
        windows_interfaces()
    } else if IS_MAC {
        parse_ifconfig(&run(&["ifconfig"], Duration::from_secs(10)))
    } else {
        linux_interfaces()
    }
}

/// Elige la red a escanear a partir de la IP principal y las interfaces del equipo.
pub fn build_local(ip: &str, all: &[Interface]) -> Option<LocalNetwork> {
    let addr: Ipv4Addr = ip.parse().ok()?;
    let main = all.iter().find(|i| i.ip == ip);
    let mut prefix = main.map(|m| m.prefix).unwrap_or(24);
    if !(MIN_PREFIX..=30).contains(&prefix) {
        prefix = 24;
    }
    let network = Ipv4Net::new(addr, prefix);
    let own = all
        .iter()
        .filter(|i| i.ip != ip && i.ip.parse().map(|a| network.contains(a)).unwrap_or(false))
        .map(|i| (i.ip.clone(), i.mac.clone()))
        .collect();
    Some(LocalNetwork {
        ip: ip.to_string(),
        network,
        mac: main.and_then(|m| m.mac.clone()),
        interface: main.and_then(|m| m.name.clone()),
        own_addresses: own,
    })
}

/// Devuelve la red local conectada o un error en español si no hay ninguna.
pub fn detect() -> Result<LocalNetwork, String> {
    const NO_NET: &str = "No estás conectado a ninguna red. Conéctate a tu wifi y vuelve a intentarlo.";
    let ip = primary_ip().ok_or(NO_NET)?;
    build_local(&ip, &interfaces()).ok_or_else(|| NO_NET.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn network_math() {
        let n = Ipv4Net::new("192.168.1.77".parse().unwrap(), 24);
        assert_eq!(n.to_string(), "192.168.1.0/24");
        assert_eq!(n.broadcast_address().to_string(), "192.168.1.255");
        assert_eq!(n.hosts().len(), 254);
        assert!(n.contains("192.168.1.200".parse().unwrap()));
        assert!(!n.contains("192.168.2.1".parse().unwrap()));
        assert_eq!(Ipv4Net::new("10.0.0.5".parse().unwrap(), 22).hosts().len(), 1022);
    }

    #[test]
    fn mac_normalization() {
        assert_eq!(normalize_mac(Some("aa-bb-cc-dd-ee-ff")).as_deref(), Some("AA:BB:CC:DD:EE:FF"));
        assert_eq!(normalize_mac(Some("aabb.ccdd.eeff")).as_deref(), Some("AA:BB:CC:DD:EE:FF"));
        assert_eq!(normalize_mac(Some("123")), None);
        assert_eq!(normalize_mac(None), None);
    }

    #[test]
    fn windows_json_single_and_list() {
        let one = r#"{"ip":"192.168.1.10","prefix":24,"mac":"00-11-22-33-44-55","name":"Wi-Fi"}"#;
        let v = parse_windows_interfaces(one);
        assert_eq!(v.len(), 1);
        assert_eq!(v[0].mac.as_deref(), Some("00:11:22:33:44:55"));
        let many = r#"[{"ip":"192.168.1.10","prefix":24,"mac":null,"name":"Wi-Fi"},{"ip":"127.0.0.1","prefix":8,"mac":null,"name":"Loopback"}]"#;
        assert_eq!(parse_windows_interfaces(many).len(), 2);
        assert!(parse_windows_interfaces("").is_empty());
    }

    #[test]
    fn ifconfig_parsing() {
        let text = "en0: flags=8863<UP,BROADCAST> mtu 1500\n\tether a4:2b:b0:1:2:3\n\tinet 192.168.1.20 netmask 0xffffff00 broadcast 192.168.1.255\nlo0: flags=8049<UP,LOOPBACK> mtu 16384\n\tinet 127.0.0.1 netmask 0xff000000\n";
        let v = parse_ifconfig(text);
        assert_eq!(v.len(), 2);
        assert_eq!(v[0].prefix, 24);
        assert_eq!(v[0].mac.as_deref(), Some("A4:2B:B0:01:02:03"));
        assert_eq!(v[1].prefix, 8);
    }

    #[test]
    fn local_network_choice() {
        let ifaces = vec![
            Interface { ip: "192.168.1.10".into(), prefix: 16, mac: Some("00:11:22:33:44:55".into()), name: Some("Wi-Fi".into()) },
            Interface { ip: "192.168.1.11".into(), prefix: 24, mac: None, name: Some("Ethernet".into()) },
        ];
        let l = build_local("192.168.1.10", &ifaces).unwrap();
        // /16 es demasiado grande: se limita a /24
        assert_eq!(l.network.to_string(), "192.168.1.0/24");
        assert!(l.own_addresses.contains_key("192.168.1.11"));
        assert_eq!(l.interface.as_deref(), Some("Wi-Fi"));
    }

    #[test]
    fn cp850_fallback() {
        assert_eq!(decode(&[0x82, b'x']), "éx");
    }
}
