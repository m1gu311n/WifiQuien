//! Seguridad de ESTE equipo: cortafuegos, programas que escuchan en la red y carpetas compartidas.
//!
//! Solo lee el estado con órdenes del sistema (sin permisos de administrador y sin cambiar nada):
//! - Windows: `netsh advfirewall show allprofiles state`, `netstat -ano`, `tasklist`, `net share`.
//! - Linux: `ufw status`, `ss -tlnp`, `net usershare list`. macOS: `socketfilterfw` y `lsof`.
//!
//! También revisa qué aparatos de la red ofrecen carpetas compartidas (SMB, puertos 445/139).

use std::collections::{BTreeMap, HashMap, HashSet};
use std::net::{IpAddr, SocketAddr, TcpStream};
use std::sync::LazyLock;
use std::time::Duration;

use regex::Regex;
use serde::Serialize;

use crate::alerts as A;
use crate::audit::Finding;
use crate::db::StoredDevice;
use crate::net::run;
use crate::scanner::par_map;

/// Puertos que no deberían escuchar en todas las interfaces sin motivo: (nombre, nivel).
pub fn risky_port(port: u16) -> Option<(&'static str, &'static str)> {
    Some(match port {
        21 => ("FTP", "alta"),
        23 => ("Telnet", "alta"),
        3389 => ("Escritorio remoto (RDP)", "media"),
        5900 => ("VNC (control remoto)", "media"),
        5800 => ("VNC por web", "media"),
        3306 => ("MySQL", "media"),
        5432 => ("PostgreSQL", "media"),
        27017 => ("MongoDB", "media"),
        6379 => ("Redis", "media"),
        1433 => ("SQL Server", "media"),
        9200 => ("Elasticsearch", "media"),
        11211 => ("Memcached", "media"),
        445 => ("Carpetas compartidas (SMB)", "baja"),
        139 => ("NetBIOS", "baja"),
        22 => ("SSH", "info"),
        80 | 8080 => ("Servidor web", "info"),
        443 => ("Servidor web cifrado", "info"),
        _ => return None,
    })
}

/// Puertos de Windows que siempre están y no son un problema en una red de casa.
pub const NORMAL_WINDOWS: [u16; 11] = [135, 5040, 5357, 7680, 49664, 49665, 49666, 49667, 49668, 49669, 49670];

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Listener {
    pub proto: String,
    pub address: String,
    pub port: u16,
    pub pid: Option<u32>,
    pub process: Option<String>,
}

impl Listener {
    fn new(address: &str, port: u16, pid: Option<u32>, process: Option<String>) -> Self {
        Self { proto: "TCP".into(), address: address.into(), port, pid, process }
    }

    /// ¿Escucha en todas las interfaces (no solo en este equipo)?
    pub fn everywhere(&self) -> bool {
        ["0.0.0.0", "::", "*", "[::]"].contains(&self.address.as_str())
    }

    pub fn loopback(&self) -> bool {
        let a = self.address.trim_matches(['[', ']']).split('%').next().unwrap_or("");
        a.parse::<IpAddr>().is_ok_and(|ip| ip.is_loopback())
    }
}

#[derive(Debug, Clone, Default, Serialize)]
pub struct HostReport {
    /// perfil -> activado (None: no se sabe)
    pub firewall: BTreeMap<String, Option<bool>>,
    pub listeners: Vec<Listener>,
    pub shares: Vec<String>,
    /// (ip, nombre)
    pub smb_devices: Vec<(String, String)>,
    pub errors: Vec<String>,
}

// ------------------------------------------------------------------ análisis de texto
fn profile_name(low: &str) -> Option<&'static str> {
    [("dominio", "Dominio"), ("domain", "Dominio"), ("privad", "Privado"), ("private", "Privado"), ("públic", "Público"), ("public", "Público")]
        .iter()
        .find(|(k, _)| low.contains(k))
        .map(|(_, v)| *v)
}

/// `netsh advfirewall show allprofiles state` (español o inglés).
pub fn parse_firewall(text: &str) -> BTreeMap<String, Option<bool>> {
    let mut out = BTreeMap::new();
    let mut current: Option<&str> = None;
    for line in text.lines() {
        let low = line.trim().to_lowercase();
        if low.is_empty() {
            continue;
        }
        if (low.contains("perfil") || low.contains("profile")) && low.ends_with(':') {
            current = profile_name(&low);
            continue;
        }
        if let Some(p) = current.filter(|_| low.starts_with("estado") || low.starts_with("state")) {
            let value = low.split_whitespace().last().unwrap_or("");
            let on = match value {
                "activar" | "on" | "activado" => Some(true),
                "desactivar" | "off" | "desactivado" => Some(false),
                _ => None,
            };
            out.insert(p.to_string(), on);
            current = None;
        }
    }
    out
}

pub fn parse_ufw(text: &str) -> BTreeMap<String, Option<bool>> {
    let low = text.to_lowercase();
    let mut out = BTreeMap::new();
    if low.contains("status: active") || low.contains("estado: activo") {
        out.insert("ufw".into(), Some(true));
    } else if low.contains("status: inactive") || low.contains("estado: inactivo") {
        out.insert("ufw".into(), Some(false));
    }
    out
}

fn split_addr(text: &str) -> Option<(String, u16)> {
    static RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^\[?(.*?)\]?:(\d+)$").unwrap());
    let c = RE.captures(text)?;
    Some((c[1].to_string(), c[2].parse().ok()?))
}

/// `netstat -ano` de Windows: solo las líneas TCP en escucha.
pub fn parse_netstat(text: &str) -> Vec<Listener> {
    text.lines()
        .filter_map(|line| {
            let p: Vec<&str> = line.split_whitespace().collect();
            if p.len() < 5 || !p[0].eq_ignore_ascii_case("TCP") || !["LISTENING", "ESCUCHANDO"].contains(&p[3].to_uppercase().as_str()) {
                return None;
            }
            let (addr, port) = split_addr(p[1])?;
            Some(Listener::new(&addr, port, p[4].parse().ok(), None))
        })
        .collect()
}

/// `ss -tlnpH` de Linux.
pub fn parse_ss(text: &str) -> Vec<Listener> {
    static PROC: LazyLock<Regex> = LazyLock::new(|| Regex::new(r#"users:\(\("([^"]+)""#).unwrap());
    text.lines()
        .filter_map(|line| {
            let p: Vec<&str> = line.split_whitespace().collect();
            if p.len() < 4 {
                return None;
            }
            let local = if p[0] == "LISTEN" { p[3] } else { p[2] };
            let (addr, port) = split_addr(local)?;
            let host = addr.split('%').next().unwrap_or("").to_string();
            let host = if host == "*" { "0.0.0.0".to_string() } else { host };
            Some(Listener::new(&host, port, None, PROC.captures(line).map(|c| c[1].to_string())))
        })
        .collect()
}

/// `tasklist /fo csv /nh` -> {pid: programa}.
pub fn parse_tasklist(text: &str) -> HashMap<u32, String> {
    text.lines()
        .filter_map(|line| {
            let cols: Vec<&str> = line.split("\",\"").map(|c| c.trim_matches('"')).collect();
            (cols.len() >= 2).then(|| Some((cols[1].parse().ok()?, cols[0].to_string())))?
        })
        .collect()
}

/// `net share`: carpetas compartidas, sin las administrativas (C$, IPC$, ADMIN$…).
pub fn parse_net_share(text: &str) -> Vec<String> {
    let mut out = vec![];
    let mut started = false;
    for line in text.lines() {
        if line.starts_with("---") {
            started = true;
            continue;
        }
        if !started || line.trim().is_empty() {
            continue;
        }
        let low = line.to_lowercase();
        if low.contains("completado") || low.contains("completed") {
            break;
        }
        if line.starts_with(' ') {
            continue; // continuación de la línea anterior
        }
        if let Some(name) = line.split_whitespace().next().filter(|n| !n.ends_with('$')) {
            out.push(name.to_string());
        }
    }
    out
}

pub fn parse_socketfilterfw(text: &str) -> BTreeMap<String, Option<bool>> {
    let low = text.to_lowercase();
    let mut out = BTreeMap::new();
    if low.contains("disabled") || low.contains("state = 0") {
        out.insert("macOS".into(), Some(false));
    } else if low.contains("enabled") || low.contains("state = 1") || low.contains("state = 2") {
        out.insert("macOS".into(), Some(true));
    }
    out
}

/// `lsof -nP -iTCP -sTCP:LISTEN` (macOS).
pub fn parse_lsof(text: &str) -> Vec<Listener> {
    text.lines()
        .skip(1)
        .filter_map(|line| {
            let p: Vec<&str> = line.split_whitespace().collect();
            if p.len() < 9 {
                return None;
            }
            let (addr, port) = split_addr(p[8])?;
            let host = if addr == "*" { "0.0.0.0".to_string() } else { addr };
            Some(Listener::new(&host, port, p[1].parse().ok(), Some(p[0].to_string())))
        })
        .collect()
}

// ------------------------------------------------------------------ recogida
pub fn smb_open(ip: &str, timeout: Duration) -> bool {
    let Ok(addr) = ip.parse::<IpAddr>() else { return false };
    [445, 139].iter().any(|port| TcpStream::connect_timeout(&SocketAddr::new(addr, *port), timeout).is_ok())
}

/// Aparatos de la red (sin contar este equipo) que ofrecen carpetas compartidas.
pub fn smb_scan(devices: &[StoredDevice], probe: &(dyn Fn(&str) -> bool + Sync)) -> Vec<(String, String)> {
    let targets: Vec<&StoredDevice> = devices.iter().filter(|d| d.ip.is_some() && !d.is_self && d.online).collect();
    let flags = par_map(&targets, 24, |d| probe(d.ip.as_deref().unwrap_or("")), None);
    targets.into_iter().zip(flags).filter(|(_, ok)| *ok).map(|(d, _)| (d.ip.clone().unwrap_or_default(), d.display_name())).collect()
}

pub fn gather(devices: Option<&[StoredDevice]>) -> HostReport {
    let t = Duration::from_secs(15);
    let mut rep = HostReport::default();
    if cfg!(windows) {
        rep.firewall = parse_firewall(&run(&["netsh", "advfirewall", "show", "allprofiles", "state"], t));
        if rep.firewall.is_empty() {
            rep.errors.push("No se pudo leer el estado del cortafuegos de Windows.".into());
        }
        let mut listeners = parse_netstat(&run(&["netstat", "-ano", "-p", "TCP"], t));
        listeners.extend(parse_netstat(&run(&["netstat", "-ano", "-p", "TCPv6"], t)));
        let names = parse_tasklist(&run(&["tasklist", "/fo", "csv", "/nh"], t));
        for l in &mut listeners {
            l.process = l.pid.and_then(|p| names.get(&p).cloned());
        }
        rep.listeners = listeners;
        rep.shares = parse_net_share(&run(&["net", "share"], t));
    } else if cfg!(target_os = "macos") {
        rep.firewall = parse_socketfilterfw(&run(&["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"], t));
        if rep.firewall.is_empty() {
            rep.errors.push("No se pudo leer el cortafuegos de macOS.".into());
        }
        rep.listeners = parse_lsof(&run(&["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"], t));
    } else {
        rep.firewall = parse_ufw(&run(&["ufw", "status"], t));
        if rep.firewall.is_empty() {
            rep.errors.push("No se pudo leer el cortafuegos (ufw necesita permisos o no está instalado).".into());
        }
        rep.listeners = parse_ss(&run(&["ss", "-tlnpH"], t));
        rep.shares = run(&["net", "usershare", "list"], t).lines().map(str::trim).filter(|l| !l.is_empty()).map(String::from).collect();
    }
    if let Some(devs) = devices {
        rep.smb_devices = smb_scan(devs, &|ip| smb_open(ip, Duration::from_millis(600)));
    }
    rep
}

// ------------------------------------------------------------------ conclusiones
/// Convierte el informe en hallazgos para la auditoría (área «Este equipo»).
pub fn findings(rep: &HostReport) -> Vec<Finding> {
    let mut out = vec![];
    let off: Vec<&str> = rep.firewall.iter().filter(|(_, on)| **on == Some(false)).map(|(p, _)| p.as_str()).collect();
    if !rep.firewall.is_empty() {
        if !off.is_empty() {
            out.push(Finding::new(
                "host:firewall",
                "Este equipo",
                "Cortafuegos desactivado",
                A::HIGH,
                true,
                format!("El cortafuegos está desactivado en: {}.", off.join(", ")),
                "Actívalo en Configuración → Privacidad y seguridad → Seguridad de Windows → Firewall (en Linux: «sudo ufw enable»).",
            ));
        } else {
            out.push(Finding::new("host:firewall", "Este equipo", "Cortafuegos activado", A::INFO, true, "El cortafuegos está activado en todos los perfiles.", "").passed());
        }
    }
    let mut seen = HashSet::new();
    for l in &rep.listeners {
        if !l.everywhere() || NORMAL_WINDOWS.contains(&l.port) || !seen.insert(l.port) {
            continue;
        }
        let Some((name, level @ ("alta" | "media"))) = risky_port(l.port) else { continue };
        let prog = l.process.as_ref().map(|p| format!(" ({p})")).unwrap_or_default();
        out.push(Finding::new(
            &format!("host:port:{}", l.port),
            "Este equipo",
            &format!("{name} abierto a la red local"),
            if level == "alta" { A::HIGH } else { A::MEDIUM },
            true,
            format!("El programa{prog} escucha en el puerto {} desde cualquier aparato de la red.", l.port),
            "Si no lo usas, ciérralo o desinstálalo. Si lo usas, ponle contraseña fuerte y no lo abras nunca hacia Internet en el router.",
        ));
    }
    if !rep.shares.is_empty() {
        let list: Vec<&str> = rep.shares.iter().take(8).map(String::as_str).collect();
        out.push(Finding::new(
            "host:shares",
            "Este equipo",
            "Carpetas compartidas en este equipo",
            A::LOW,
            true,
            format!("Compartes: {}.", list.join(", ")),
            "Comprueba que pidan contraseña y que solo tengan permiso de escritura quienes lo necesiten. Deja de compartir lo que ya no uses.",
        ));
    }
    if !rep.smb_devices.is_empty() {
        let list: Vec<String> = rep.smb_devices.iter().take(8).map(|(ip, n)| format!("{n} ({ip})")).collect();
        out.push(
            Finding::new(
                "lan:smb",
                "Red local",
                "Aparatos con carpetas compartidas",
                A::INFO,
                true,
                format!("{} aparato(s) ofrecen carpetas compartidas (SMB): {}.", rep.smb_devices.len(), list.join(", ")),
                "Es normal en un NAS o en un PC que comparte. Comprueba que pidan contraseña, que estén actualizados y que SMBv1 esté desactivado. Nunca abras el puerto 445 en el router.",
            )
            .passed(),
        );
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_windows_output() {
        let fw = "Configuración Perfil de dominio:\n----\nEstado                                ACTIVAR\n\nConfiguración Perfil privado:\n----\nEstado                                DESACTIVAR\n\nPublic Profile Settings:\nState                                 ON\n";
        let f = parse_firewall(fw);
        assert_eq!(f.get("Dominio"), Some(&Some(true)));
        assert_eq!(f.get("Privado"), Some(&Some(false)));
        assert_eq!(f.get("Público"), Some(&Some(true)));
        let ns = "  Proto  Dirección local  Dirección remota  Estado  PID\n  TCP    0.0.0.0:3389   0.0.0.0:0   ESCUCHANDO   1234\n  TCP    127.0.0.1:9000  0.0.0.0:0  LISTENING  55\n  TCP    [::]:445   [::]:0   LISTENING   4\n  TCP    192.168.1.5:50000  1.2.3.4:443  ESTABLISHED  9\n";
        let l = parse_netstat(ns);
        assert_eq!(l.len(), 3);
        assert!(l[0].everywhere() && l[1].loopback() && l[2].everywhere());
        assert_eq!(l[2].address, "::");
        let names = parse_tasklist("\"svchost.exe\",\"1234\",\"Services\",\"0\",\"10 KB\"\n");
        assert_eq!(names.get(&1234).map(String::as_str), Some("svchost.exe"));
        let share = "Nombre recurso  Recurso   Descripción\n-------------------------------------\nC$  C:\\  Recurso predeterminado\nFotos  C:\\Fotos\n          continúa\nIPC$  IPC remota\nSe ha completado el comando correctamente.\n";
        assert_eq!(parse_net_share(share), vec!["Fotos"]);
    }

    #[test]
    fn parses_unix_output() {
        assert_eq!(parse_ufw("Status: active").get("ufw"), Some(&Some(true)));
        let ss = "LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:((\"sshd\",pid=1,fd=3))\nLISTEN 0 128 *:5432 *:*\n";
        let l = parse_ss(ss);
        assert_eq!(l[0].process.as_deref(), Some("sshd"));
        assert_eq!(l[1].address, "0.0.0.0");
        let lsof = "COMMAND PID USER FD TYPE DEVICE SIZE/OFF NODE NAME\nrapportd 400 me 4u IPv4 0x1 0t0 TCP *:49152 (LISTEN)\n";
        assert_eq!(parse_lsof(lsof)[0].port, 49152);
        assert_eq!(parse_socketfilterfw("Firewall is disabled. (State = 0)").get("macOS"), Some(&Some(false)));
    }

    #[test]
    fn findings_from_report() {
        let mut fw = BTreeMap::new();
        fw.insert("Privado".to_string(), Some(false));
        let rep = HostReport {
            firewall: fw,
            listeners: vec![Listener::new("0.0.0.0", 3389, None, Some("svchost.exe".into())), Listener::new("0.0.0.0", 135, None, None), Listener::new("127.0.0.1", 23, None, None)],
            shares: vec!["Fotos".into()],
            smb_devices: vec![("192.168.1.20".into(), "NAS".into())],
            errors: vec![],
        };
        let f = findings(&rep);
        let ids: Vec<&str> = f.iter().map(|x| x.id.as_str()).collect();
        assert_eq!(ids, vec!["host:firewall", "host:port:3389", "host:shares", "lan:smb"]);
        assert!(f[1].detail.contains("(svchost.exe)"));
        let devs = vec![StoredDevice { ip: Some("192.168.1.20".into()), online: true, ..Default::default() }, StoredDevice { ip: Some("192.168.1.2".into()), is_self: true, online: true, ..Default::default() }];
        assert_eq!(smb_scan(&devs, &|_| true).len(), 1);
    }
}
