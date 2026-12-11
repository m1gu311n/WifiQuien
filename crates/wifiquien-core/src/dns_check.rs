//! Comprobación del DNS: ¿a quién pregunta tu equipo y responde con honradez?
//!
//! Si alguien controla tu DNS puede mandarte a una web falsa aunque escribas bien la dirección.
//! Qué se mira (solo con consultas DNS normales):
//! 1. Qué servidores DNS usa tu equipo.
//! 2. Si webs conocidas se resuelven a una IP privada o reservada (señal de secuestro).
//! 3. Si un nombre que NO existe recibe una IP (redirección de errores, normalmente publicidad).

use std::net::{IpAddr, Ipv4Addr, ToSocketAddrs};
use std::sync::LazyLock;
use std::time::Duration;

use regex::Regex;
use serde::Serialize;

use crate::net::{IS_WINDOWS, run};

pub const KNOWN_DOMAINS: [&str; 3] = ["www.wikipedia.org", "www.google.com", "www.microsoft.com"];

pub fn public_resolver(ip: &str) -> Option<&'static str> {
    match ip {
        "1.1.1.1" | "1.0.0.1" => Some("Cloudflare"),
        "8.8.8.8" | "8.8.4.4" => Some("Google"),
        "9.9.9.9" | "149.112.112.112" => Some("Quad9"),
        "208.67.222.222" | "208.67.220.220" => Some("OpenDNS"),
        _ => None,
    }
}

#[derive(Debug, Clone, Default, Serialize)]
pub struct DnsReport {
    pub servers: Vec<String>,
    /// (dominio, IP sospechosa)
    pub hijacked: Vec<(String, String)>,
    pub unresolved: Vec<String>,
    /// IP a la que manda lo inexistente
    pub nxdomain_redirect: Option<String>,
    pub probe_name: String,
}

/// Saca los servidores DNS de `ipconfig /all` (español o inglés).
pub fn parse_ipconfig_dns(text: &str) -> Vec<String> {
    static HEAD: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)(Servidores DNS|DNS Servers)").unwrap());
    static CONT: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^\s+[0-9a-fA-F:.%]+\s*$").unwrap());
    static V4: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(\d{1,3}(?:\.\d{1,3}){3})$").unwrap());
    let mut out: Vec<String> = vec![];
    let mut capturing = false;
    for line in text.lines() {
        let value = if HEAD.is_match(line) && line.contains(':') {
            capturing = true;
            line.split_once(':').unwrap().1.trim().to_string()
        } else if capturing && CONT.is_match(line) {
            line.trim().to_string() // línea de continuación: solo una dirección
        } else {
            capturing = false;
            continue;
        };
        if let Some(c) = V4.captures(&value)
            && !out.contains(&c[1].to_string()) {
                out.push(c[1].to_string());
            }
    }
    out
}

pub fn parse_resolv_conf(text: &str) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for line in text.lines() {
        let parts: Vec<&str> = line.split_whitespace().collect();
        if parts.len() >= 2 && parts[0] == "nameserver" && !out.iter().any(|s| s == parts[1]) {
            out.push(parts[1].to_string());
        }
    }
    out
}

pub fn system_servers() -> Vec<String> {
    if IS_WINDOWS {
        parse_ipconfig_dns(&run(&["ipconfig", "/all"], Duration::from_secs(10)))
    } else {
        std::fs::read_to_string("/etc/resolv.conf").map(|t| parse_resolv_conf(&t)).unwrap_or_default()
    }
}

pub fn resolve(name: &str) -> Vec<String> {
    let mut ips: Vec<String> = (name, 80)
        .to_socket_addrs()
        .map(|it| it.filter(|a| a.is_ipv4()).map(|a| a.ip().to_string()).collect())
        .unwrap_or_default();
    ips.sort();
    ips.dedup();
    ips
}

pub fn suspicious(ip: &str) -> bool {
    let Ok(a) = ip.parse::<Ipv4Addr>() else { return false };
    a.is_private() || a.is_loopback() || a.is_unspecified() || a.is_link_local() || a.octets()[0] >= 240
}

pub fn check(resolver: &dyn Fn(&str) -> Vec<String>, servers: Vec<String>) -> DnsReport {
    let mut rep = DnsReport { servers, ..Default::default() };
    for name in KNOWN_DOMAINS {
        let ips = resolver(name);
        if ips.is_empty() {
            rep.unresolved.push(name.into());
        }
        rep.hijacked.extend(ips.into_iter().filter(|ip| suspicious(ip)).map(|ip| (name.to_string(), ip)));
    }
    rep.probe_name = format!("wq-{:016x}.com", rand::random::<u64>());
    rep.nxdomain_redirect = resolver(&rep.probe_name).into_iter().next();
    rep
}

pub fn describe_server(ip: &str, gateway: Option<&str>) -> String {
    if Some(ip) == gateway {
        return format!("{ip} (tu router)");
    }
    if let Some(name) = public_resolver(ip) {
        return format!("{ip} ({name})");
    }
    match ip.parse::<IpAddr>() {
        Ok(IpAddr::V4(a)) if a.is_private() => format!("{ip} (un equipo de tu red)"),
        _ => format!("{ip} (probablemente de tu operadora)"),
    }
}

/// Lista de (nivel, texto) en lenguaje claro.
pub fn verdict(rep: &DnsReport, gateway: Option<&str>) -> Vec<(&'static str, String)> {
    let mut out = vec![];
    if rep.servers.is_empty() {
        out.push(("manual", "No he podido averiguar qué servidores DNS usa tu equipo.".to_string()));
    } else {
        let list: Vec<String> = rep.servers.iter().map(|s| describe_server(s, gateway)).collect();
        out.push(("ok", format!("Tu equipo pregunta los nombres a: {}.", list.join(", "))));
    }
    if !rep.hijacked.is_empty() {
        let detail: Vec<String> = rep.hijacked.iter().map(|(d, ip)| format!("{d} → {ip}")).collect();
        out.push(("riesgo", format!("Webs conocidas apuntan a direcciones privadas ({}). Eso no debería pasar: tu DNS podría estar manipulado. Revisa el DNS configurado en el router y en este equipo, y cambia la contraseña del router.", detail.join(", "))));
    } else if rep.unresolved.len() == KNOWN_DOMAINS.len() {
        out.push(("manual", "No se ha podido resolver ninguna web conocida. ¿Tienes Internet?".into()));
    } else {
        out.push(("ok", "Las webs conocidas se resuelven a direcciones públicas normales.".into()));
    }
    match &rep.nxdomain_redirect {
        Some(ip) => out.push(("ojo", format!("Un nombre que no existe ({}) recibe la IP {ip}. Tu operadora o tu router redirigen los errores de DNS, normalmente para enseñarte publicidad. No es peligroso, pero puedes evitarlo usando un DNS como 1.1.1.1 o 9.9.9.9.", rep.probe_name))),
        None => out.push(("ok", "Los nombres que no existen dan error, como debe ser.".into())),
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_server_lists() {
        let text = "   Servidores DNS. . . . . . . . . . . . . . : 192.168.1.1\n                                       8.8.8.8\n   NetBIOS sobre TCP/IP. . . . . . . . . . . : habilitado\n   DNS Servers . . . . . . . . . . . : 192.168.1.1\n";
        assert_eq!(parse_ipconfig_dns(text), vec!["192.168.1.1", "8.8.8.8"]);
        assert_eq!(parse_resolv_conf("# x\nnameserver 1.1.1.1\nnameserver 1.1.1.1\nnameserver 9.9.9.9\n"), vec!["1.1.1.1", "9.9.9.9"]);
    }

    #[test]
    fn detects_hijack_and_redirect() {
        let bad = |n: &str| if n.starts_with("wq-") { vec!["203.0.113.5".to_string()] } else { vec!["192.168.1.66".to_string()] };
        let rep = check(&bad, vec!["192.168.1.1".into()]);
        assert_eq!(rep.hijacked.len(), 3);
        let v = verdict(&rep, Some("192.168.1.1"));
        assert!(v[0].1.contains("(tu router)"));
        assert_eq!(v[1].0, "riesgo");
        assert_eq!(v[2].0, "ojo");
        let good = |n: &str| if n.starts_with("wq-") { vec![] } else { vec!["198.51.100.7".to_string()] };
        let v = verdict(&check(&good, vec!["1.1.1.1".into()]), None);
        assert!(v.iter().all(|x| x.0 == "ok"));
        assert!(v[0].1.contains("Cloudflare"));
        let none = |_: &str| vec![];
        assert_eq!(verdict(&check(&none, vec![]), None)[1].0, "manual");
    }

    #[test]
    fn suspicious_ranges() {
        assert!(suspicious("10.0.0.1") && suspicious("127.0.0.1") && suspicious("0.0.0.0") && suspicious("250.0.0.1"));
        assert!(!suspicious("198.51.100.7"));
    }
}
