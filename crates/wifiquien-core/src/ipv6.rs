//! IPv6 en tu red: ¿la tienes? ¿qué aparatos la usan?
//!
//! Se lee la tabla de vecinos IPv6 del sistema (el equivalente a la tabla ARP) para asociar
//! direcciones IPv6 a cada aparato por su MAC.

use std::collections::{BTreeMap, BTreeSet};
use std::net::{Ipv6Addr, SocketAddr};
use std::sync::LazyLock;
use std::time::Duration;

use regex::Regex;
use serde::Serialize;

use crate::net::{IS_WINDOWS, normalize_mac, run};

static WIN_LINE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^\s*([0-9a-fA-F:]+(?:%\d+)?)\s+((?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2})\s+(\S+)").unwrap()
});
static LINUX_LINE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^([0-9a-fA-F:]+)\s+dev\s+\S+\s+lladdr\s+((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})").unwrap()
});

#[derive(Debug, Clone, Default, Serialize)]
pub struct Ipv6Info {
    /// Este equipo tiene una IPv6 pública.
    pub has_global: bool,
    pub own: Vec<String>,
    /// MAC -> IPv6
    pub neighbors: BTreeMap<String, Vec<String>>,
}

fn usable(addr: &str, mac: &str) -> bool {
    let Ok(ip) = addr.split('%').next().unwrap_or("").parse::<Ipv6Addr>() else { return false };
    if ip.is_multicast() || ip.is_unspecified() || ip.is_loopback() {
        return false;
    }
    !(mac == "00:00:00:00:00:00" || mac == "FF:FF:FF:FF:FF:FF" || mac.starts_with("33:33"))
}

/// Lee `netsh interface ipv6 show neighbors` (Windows) o `ip -6 neigh` (Linux).
pub fn parse_neighbors(text: &str) -> BTreeMap<String, Vec<String>> {
    let mut out: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for line in text.lines() {
        let (addr, mac) = if let Some(m) = WIN_LINE.captures(line) {
            if matches!(m[3].to_lowercase().as_str(), "unreachable" | "inaccesible" | "inalcanzable") {
                continue;
            }
            (m[1].to_string(), m[2].to_string())
        } else if let Some(m) = LINUX_LINE.captures(line.trim()) {
            (m[1].to_string(), m[2].to_string())
        } else {
            continue;
        };
        let addr = addr.split('%').next().unwrap_or("").to_string();
        let Some(mac) = normalize_mac(Some(&mac)) else { continue };
        if usable(&addr, &mac) {
            let list = out.entry(mac).or_default();
            if !list.contains(&addr) {
                list.push(addr);
            }
        }
    }
    for list in out.values_mut() {
        // primero las globales, luego las de enlace local (fe80)
        list.sort_by_key(|a| a.to_lowercase().starts_with("fe80"));
    }
    out
}

fn own_sockets() -> Vec<(Ipv6Addr, u32)> {
    let Ok(host) = dns_lookup::get_hostname() else { return vec![] };
    let Ok(iter) = dns_lookup::getaddrinfo(Some(&host), None, None) else { return vec![] };
    iter.filter_map(|a| a.ok())
        .filter_map(|a| match a.sockaddr {
            SocketAddr::V6(v6) => Some((*v6.ip(), v6.scope_id())),
            SocketAddr::V4(_) => None,
        })
        .collect()
}

pub fn own_addresses() -> Vec<String> {
    let set: BTreeSet<String> = own_sockets().into_iter().map(|(ip, _)| ip.to_string()).collect();
    set.into_iter().collect()
}

/// Como `ipaddress.IPv6Address.is_global` de Python para lo que importa aquí: 2000::/3 sin la de documentación.
pub fn is_global(addr: &str) -> bool {
    let Ok(ip) = addr.split('%').next().unwrap_or("").parse::<Ipv6Addr>() else { return false };
    let s = ip.segments();
    (s[0] & 0xe000) == 0x2000 && !(s[0] == 0x2001 && s[1] == 0x0db8) && !(s[0] == 0x2001 && s[1] < 0x0200)
}

/// Un ping a «todos los aparatos» (ff02::1) rellena la tabla de vecinos. Inofensivo.
fn wake_neighbors() {
    let scopes: BTreeSet<u32> = own_sockets()
        .into_iter()
        .filter(|(ip, scope)| (ip.segments()[0] & 0xffc0) == 0xfe80 && *scope != 0)
        .map(|(_, s)| s)
        .collect();
    for scope in scopes.into_iter().take(3) {
        let target = format!("ff02::1%{scope}");
        if IS_WINDOWS {
            run(&["ping", "-n", "2", "-w", "500", &target], Duration::from_secs(5));
        } else {
            run(&["ping", "-6", "-c", "2", "-W", "1", &target], Duration::from_secs(5));
        }
    }
}

pub fn gather(wake: bool) -> Ipv6Info {
    if wake {
        wake_neighbors();
    }
    let text = if IS_WINDOWS {
        run(&["netsh", "interface", "ipv6", "show", "neighbors"], Duration::from_secs(10))
    } else {
        run(&["ip", "-6", "neigh"], Duration::from_secs(10))
    };
    let own = own_addresses();
    Ipv6Info { has_global: own.iter().any(|a| is_global(a)), own, neighbors: parse_neighbors(&text) }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn vecinos_de_windows_y_linux() {
        let win = "Interfaz 12: Wi-Fi\n\n\
            Dirección de Internet                         Dirección física   Tipo\n\
            --------------------------------------------  -----------------  -----------\n\
            fe80::1                                       02-aa-bb-cc-dd-01  Alcanzable (Enrutador)\n\
            2001:db8::10                                  02-aa-bb-cc-dd-01  Obsoleto\n\
            fe80::99                                      02-aa-bb-cc-dd-02  Unreachable\n\
            ff02::1                                       33-33-00-00-00-01  Permanente\n";
        let n = parse_neighbors(win);
        assert_eq!(n.len(), 1);
        assert_eq!(n["02:AA:BB:CC:DD:01"], vec!["2001:db8::10", "fe80::1"]);
        let linux = "fe80::5 dev wlan0 lladdr 02:11:22:33:44:55 REACHABLE\n";
        assert_eq!(parse_neighbors(linux)["02:11:22:33:44:55"], vec!["fe80::5"]);
        assert!(is_global("2a01:4f8::1"));
        assert!(!is_global("2001:db8::1"));
        assert!(!is_global("fe80::1"));
    }
}
