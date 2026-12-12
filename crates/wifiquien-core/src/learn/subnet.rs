//! Cálculo de subredes para clase: calculadora IPv4/IPv6, planificador VLSM y utilidades que usan los ejercicios.
//!
//! Todo se calcula en local con aritmética de enteros: no hay nada aproximado.

use std::net::{IpAddr, Ipv4Addr, Ipv6Addr};

use serde::Serialize;

pub type Res<T> = Result<T, String>;

// ------------------------------------------------------------------------------------------- IPv4 básica

/// Red IPv4 en forma de entero + prefijo.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Net4 {
    pub addr: u32,
    pub prefix: u8,
}

impl Net4 {
    /// Red que contiene `ip` con ese prefijo (pone a 0 los bits de equipo).
    pub fn containing(ip: u32, prefix: u8) -> Self {
        Self { addr: ip & mask(prefix), prefix }
    }
    pub fn size(&self) -> u64 {
        1u64 << (32 - self.prefix as u32)
    }
    pub fn broadcast(&self) -> u32 {
        self.addr | !mask(self.prefix)
    }
    pub fn contains(&self, ip: u32) -> bool {
        ip & mask(self.prefix) == self.addr
    }
    pub fn netmask(&self) -> Ipv4Addr {
        Ipv4Addr::from(mask(self.prefix))
    }
    pub fn hostmask(&self) -> Ipv4Addr {
        Ipv4Addr::from(!mask(self.prefix))
    }
    pub fn network_address(&self) -> Ipv4Addr {
        Ipv4Addr::from(self.addr)
    }
    pub fn broadcast_address(&self) -> Ipv4Addr {
        Ipv4Addr::from(self.broadcast())
    }
    /// Subredes iguales de `new_prefix`.
    pub fn subnets(&self, new_prefix: u8) -> Vec<Net4> {
        let step = 1u64 << (32 - new_prefix as u32);
        let count = 1u64 << (new_prefix - self.prefix);
        (0..count).map(|i| Net4 { addr: (self.addr as u64 + i * step) as u32, prefix: new_prefix }).collect()
    }
}

impl std::fmt::Display for Net4 {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}/{}", Ipv4Addr::from(self.addr), self.prefix)
    }
}

pub fn mask(prefix: u8) -> u32 {
    if prefix == 0 { 0 } else { u32::MAX << (32 - prefix as u32) }
}

pub fn ip4(text: &str) -> Res<u32> {
    text.trim().parse::<Ipv4Addr>().map(u32::from).map_err(|_| format!("«{}» no es una IPv4 válida", text.trim()))
}

pub fn ip4s(n: u32) -> String {
    Ipv4Addr::from(n).to_string()
}

/// Prefijo de una máscara escrita como número (24) o en decimal (255.255.255.0).
pub fn prefix_of(text: &str) -> Res<u8> {
    let t = text.trim().trim_start_matches('/');
    if let Ok(p) = t.parse::<u8>() {
        return if p <= 32 { Ok(p) } else { Err(format!("Prefijo no válido: /{p}")) };
    }
    let m = ip4(t).map_err(|_| format!("Máscara no válida: {t}"))?;
    let p = m.leading_ones() as u8;
    if mask(p) != m {
        return Err(format!("Máscara no válida: {t}"));
    }
    Ok(p)
}

/// Acepta «192.168.1.130/24», «192.168.1.130 255.255.255.0» o «192.168.1.130/255.255.255.0».
pub fn parse_cidr(text: &str) -> Res<(u32, u8)> {
    let clean = text.trim().replace('/', " ");
    let parts: Vec<&str> = clean.split_whitespace().collect();
    match parts.as_slice() {
        [_] => Err("Falta la máscara: escribe por ejemplo 192.168.1.130/24".into()),
        [ip, m] => Ok((ip4(ip)?, prefix_of(m)?)),
        _ => Err("Formato: IP/prefijo o IP máscara".into()),
    }
}

/// Red escrita como «192.168.1.0/24» (los bits de equipo se ignoran).
pub fn parse_net(text: &str) -> Res<Net4> {
    let t = text.trim();
    let (ip, p) = if t.contains('/') || t.contains(' ') { parse_cidr(t)? } else { (ip4(t)?, 32) };
    Ok(Net4::containing(ip, p))
}

fn in_net(ip: u32, net: &str) -> bool {
    parse_net(net).map(|n| n.contains(ip)).unwrap_or(false)
}

/// Redes privadas según la lista de Python (`ipaddress.is_private`).
pub fn is_private_v4(ip: u32) -> bool {
    [
        "0.0.0.0/8", "10.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/29",
        "192.0.0.170/31", "192.0.2.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24",
        "240.0.0.0/4", "255.255.255.255/32",
    ]
    .iter()
    .any(|n| in_net(ip, n))
}

fn v6_in(a: &Ipv6Addr, net: &str) -> bool {
    let (base, p) = net.split_once('/').unwrap();
    let base: u128 = base.parse::<Ipv6Addr>().unwrap().into();
    let p: u32 = p.parse().unwrap();
    let m = if p == 0 { 0 } else { u128::MAX << (128 - p) };
    u128::from(*a) & m == base & m
}

/// Tipo de dirección IPv4 o IPv6, en palabras de clase.
pub fn address_type(ip: &str) -> Res<String> {
    let a: IpAddr = ip.trim().parse().map_err(|_| format!("«{}» no es una dirección IP", ip.trim()))?;
    let kind = match a {
        IpAddr::V4(v4) => {
            let n = u32::from(v4);
            if v4.is_loopback() {
                "loopback"
            } else if v4.is_link_local() {
                "APIPA (enlace local)"
            } else if v4.is_multicast() {
                "multicast"
            } else if v4.is_broadcast() {
                "broadcast limitado"
            } else if in_net(n, "100.64.0.0/10") {
                "CGNAT (compartida de operadora)"
            } else if is_private_v4(n) {
                "privada"
            } else if in_net(n, "240.0.0.0/4") || v4.is_unspecified() {
                "reservada"
            } else {
                "pública"
            }
        }
        IpAddr::V6(v6) => {
            if v6.is_loopback() {
                "loopback"
            } else if v6_in(&v6, "fe80::/10") {
                "enlace local"
            } else if v6.is_multicast() {
                "multicast"
            } else if v6_in(&v6, "fc00::/7") {
                "única local (ULA)"
            } else if v6_in(&v6, "2001:db8::/32") {
                "documentación"
            } else if v6_in(&v6, "2000::/3") {
                "global unicast"
            } else if v6.is_unspecified() {
                "sin especificar"
            } else {
                "reservada"
            }
        }
    };
    Ok(kind.into())
}

/// Clase histórica (antes de CIDR). Hoy no se usa para enrutar, pero sale en los temarios.
pub fn historic_class(ip: &str) -> Res<&'static str> {
    let first: u32 = ip.trim().split('.').next().and_then(|x| x.parse().ok()).ok_or("IP no válida")?;
    Ok(match first {
        0..=127 => "A",
        128..=191 => "B",
        192..=223 => "C",
        224..=239 => "D (multicast)",
        _ => "E (experimental)",
    })
}

// ------------------------------------------------------------------------------------- calculadora IPv4

fn bits(n: u32) -> String {
    n.to_be_bytes().iter().map(|b| format!("{b:08b}")).collect::<Vec<_>>().join(".")
}

/// Bits de red y bits de equipo, con los puntos de separación de octetos en su sitio.
fn split_bits(n: u32, prefix: u8) -> (String, String) {
    let raw = format!("{n:032b}");
    let mut out = String::new();
    for (i, ch) in raw.chars().enumerate() {
        if i > 0 && i % 8 == 0 {
            out.push('.');
        }
        if i == prefix as usize {
            out.push('|');
        }
        out.push(ch);
    }
    match out.split_once('|') {
        Some((a, b)) => (a.to_string(), b.to_string()),
        None => (out, String::new()),
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct Ipv4Info {
    pub ip: String,
    pub prefix: u8,
    pub network: String,
    pub netmask: String,
    pub wildcard: String,
    pub broadcast: String,
    pub first: String,
    pub last: String,
    pub hosts: u64,
    pub total: u64,
    pub kind: String,
    pub klass: String,
    pub ip_bits: String,
    pub mask_bits: String,
    pub net_bits: String,
    pub host_bits: String,
}

pub fn ipv4_info(text: &str) -> Res<Ipv4Info> {
    let (ip, p) = parse_cidr(text)?;
    Ok(info_of(ip, p))
}

pub fn info_of(ip: u32, p: u8) -> Ipv4Info {
    let net = Net4::containing(ip, p);
    let (first, last, hosts) = match p {
        32 => (net.addr, net.addr, 1),
        31 => (net.addr, net.broadcast(), 2), // RFC 3021: enlaces punto a punto
        _ => (net.addr + 1, net.broadcast() - 1, net.size() - 2),
    };
    let (nb, hb) = split_bits(ip, p);
    Ipv4Info {
        ip: ip4s(ip),
        prefix: p,
        network: ip4s(net.addr),
        netmask: net.netmask().to_string(),
        wildcard: net.hostmask().to_string(),
        broadcast: ip4s(net.broadcast()),
        first: ip4s(first),
        last: ip4s(last),
        hosts,
        total: net.size(),
        kind: address_type(&ip4s(ip)).unwrap_or_default(),
        klass: historic_class(&ip4s(ip)).unwrap_or("C").into(),
        ip_bits: bits(ip),
        mask_bits: bits(mask(p)),
        net_bits: nb,
        host_bits: hb,
    }
}

/// Prefijo más largo (subred más pequeña) en el que caben `hosts` equipos utilizables.
pub fn prefix_for_hosts(hosts: u64) -> Res<u8> {
    if hosts < 1 {
        return Err("Hace falta al menos un equipo".into());
    }
    (0..=30u8).rev().find(|p| (1u64 << (32 - *p as u32)) - 2 >= hosts).ok_or_else(|| "No caben tantos equipos en IPv4".into())
}

#[derive(Clone, Debug, Serialize)]
pub struct SubnetRow {
    pub network: String,
    pub broadcast: String,
}

pub fn split(network: &str, new_prefix: u8) -> Res<Vec<SubnetRow>> {
    let net = parse_net(network)?;
    if new_prefix < net.prefix || new_prefix > 32 {
        return Err(format!("El nuevo prefijo tiene que estar entre /{} y /32", net.prefix));
    }
    if new_prefix - net.prefix > 12 {
        return Err("Saldrían más de 4096 subredes: elige un prefijo más corto".into());
    }
    Ok(net
        .subnets(new_prefix)
        .into_iter()
        .map(|s| SubnetRow { network: s.to_string(), broadcast: ip4s(s.broadcast()) })
        .collect())
}

// ----------------------------------------------------------------------------------------------- VLSM

#[derive(Clone, Debug, Serialize)]
pub struct VlsmRow {
    pub name: String,
    pub needed: u64,
    pub prefix: u8,
    pub network: String,
    pub first: String,
    pub last: String,
    pub broadcast: String,
    pub capacity: u64,
    pub waste: u64,
}

#[derive(Clone, Debug, Serialize)]
pub struct VlsmPlan {
    pub base: String,
    pub rows: Vec<VlsmRow>,
    pub used: u64,
    pub free: Vec<String>,
}

/// Bloques CIDR que cubren exactamente el rango [start, end].
pub fn summarize_range(mut start: u64, end: u64) -> Vec<Net4> {
    let mut out = Vec::new();
    while start <= end {
        let mut size = if start == 0 { 1u64 << 32 } else { 1u64 << start.trailing_zeros().min(32) };
        while start + size - 1 > end {
            size >>= 1;
        }
        out.push(Net4 { addr: start as u32, prefix: (32 - size.trailing_zeros()) as u8 });
        start += size;
    }
    out
}

/// Reparte `base` entre departamentos con VLSM: de mayor a menor, cada uno en el primer hueco alineado.
pub fn vlsm(base: &str, needs: &[(String, u64)]) -> Res<VlsmPlan> {
    let net = parse_net(base)?;
    if needs.is_empty() {
        return Err("Añade al menos una subred".into());
    }
    let mut order: Vec<(usize, &(String, u64))> = needs.iter().enumerate().collect();
    order.sort_by(|a, b| b.1 .1.cmp(&a.1 .1).then(a.0.cmp(&b.0)));
    let start = net.addr as u64;
    let end = net.broadcast() as u64;
    let mut cursor = start;
    let mut rows = Vec::new();
    for (_i, (name, hosts)) in order {
        let p = prefix_for_hosts(*hosts)?;
        let size = 1u64 << (32 - p as u32);
        if !cursor.is_multiple_of(size) {
            cursor += size - cursor % size;
        }
        if p < net.prefix || cursor + size - 1 > end {
            return Err(format!("No cabe «{name}» ({hosts} equipos): la red {net} se queda pequeña"));
        }
        let sub = Net4 { addr: cursor as u32, prefix: p };
        rows.push(VlsmRow {
            name: name.clone(),
            needed: *hosts,
            prefix: p,
            network: ip4s(sub.addr),
            first: ip4s(sub.addr + 1),
            last: ip4s(sub.broadcast() - 1),
            broadcast: ip4s(sub.broadcast()),
            capacity: size - 2,
            waste: size - 2 - hosts,
        });
        cursor += size;
    }
    let free = if cursor <= end { summarize_range(cursor, end).iter().map(|n| n.to_string()).collect() } else { vec![] };
    Ok(VlsmPlan { base: net.to_string(), rows, used: cursor - start, free })
}

// ----------------------------------------------------------------------------------------------- IPv6

pub fn v6_exploded(a: &Ipv6Addr) -> String {
    a.segments().iter().map(|g| format!("{g:04x}")).collect::<Vec<_>>().join(":")
}

/// Dirección de enlace local IPv6 que sale de una MAC con EUI-64 modificado (RFC 4291).
pub fn eui64_link_local(mac: &str) -> Res<String> {
    let digits: String = mac.chars().filter(|c| c.is_ascii_hexdigit()).collect();
    if digits.len() != 12 {
        return Err("Una MAC tiene 12 cifras hexadecimales".into());
    }
    let b: Vec<u8> = (0..6).map(|i| u8::from_str_radix(&digits[i * 2..i * 2 + 2], 16).unwrap()).collect();
    let iid = [b[0] ^ 0x02, b[1], b[2], 0xff, 0xfe, b[3], b[4], b[5]];
    let mut bytes = [0u8; 16];
    bytes[0] = 0xfe;
    bytes[1] = 0x80;
    bytes[8..].copy_from_slice(&iid);
    Ok(Ipv6Addr::from(bytes).to_string())
}

#[derive(Clone, Debug, Serialize)]
pub struct Ipv6Info {
    pub address: String,
    pub compressed: String,
    pub exploded: String,
    pub prefix: Option<u8>,
    pub network: Option<String>,
    pub kind: String,
    /// Redes /64 que caben (como texto: puede pasar de 2^53).
    pub subnets_64: Option<String>,
}

pub fn ipv6_info(text: &str) -> Res<Ipv6Info> {
    let t = text.trim();
    let bad = || format!("«{t}» no es una dirección IPv6 válida");
    let (addr_txt, prefix) = match t.split_once('/') {
        Some((a, p)) => (a, Some(p.parse::<u8>().ok().filter(|p| *p <= 128).ok_or_else(bad)?)),
        None => (t, None),
    };
    let a: Ipv6Addr = addr_txt.parse().map_err(|_| bad())?;
    let (network, n64) = match prefix {
        Some(p) => {
            let m = if p == 0 { 0 } else { u128::MAX << (128 - p as u32) };
            let net = Ipv6Addr::from(u128::from(a) & m);
            let n64 = (p <= 64).then(|| (1u128 << (64 - p as u32)).to_string());
            (Some(format!("{net}/{p}")), n64)
        }
        None => (None, None),
    };
    Ok(Ipv6Info {
        address: t.into(),
        compressed: a.to_string(),
        exploded: v6_exploded(&a),
        prefix,
        network,
        kind: address_type(&a.to_string())?,
        subnets_64: n64,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn calculadora_ipv4() {
        let i = ipv4_info("192.168.1.130/26").unwrap();
        assert_eq!(i.network, "192.168.1.128");
        assert_eq!(i.broadcast, "192.168.1.191");
        assert_eq!((i.first.as_str(), i.last.as_str(), i.hosts), ("192.168.1.129", "192.168.1.190", 62));
        assert_eq!(i.wildcard, "0.0.0.63");
        assert_eq!(i.kind, "privada");
        assert_eq!(i.net_bits, "11000000.10101000.00000001.10");
        assert_eq!(i.host_bits, "000010");
        assert_eq!(ipv4_info("10.0.0.1 255.255.0.0").unwrap().prefix, 16);
        assert_eq!(ipv4_info("10.0.0.1/31").unwrap().hosts, 2);
        assert!(ipv4_info("10.0.0.1").is_err());
        assert!(ipv4_info("10.0.0.1/255.0.255.0").is_err());
    }

    #[test]
    fn tipos() {
        for (ip, kind) in [
            ("169.254.1.1", "APIPA (enlace local)"), ("100.70.1.2", "CGNAT (compartida de operadora)"),
            ("172.32.0.1", "pública"), ("172.20.1.5", "privada"), ("8.8.8.8", "pública"), ("224.0.0.5", "multicast"),
            ("fe80::1", "enlace local"), ("fd00::1", "única local (ULA)"), ("2001:db8::1", "documentación"),
            ("2a02::1", "global unicast"),
        ] {
            assert_eq!(address_type(ip).unwrap(), kind, "{ip}");
        }
        assert_eq!(historic_class("150.1.1.1").unwrap(), "B");
    }

    #[test]
    fn vlsm_y_huecos() {
        let needs = vec![("A".to_string(), 100), ("B".to_string(), 50), ("C".to_string(), 10)];
        let plan = vlsm("192.168.10.0/24", &needs).unwrap();
        let nets: Vec<String> = plan.rows.iter().map(|r| format!("{}/{}", r.network, r.prefix)).collect();
        assert_eq!(nets, ["192.168.10.0/25", "192.168.10.128/26", "192.168.10.192/28"]);
        assert_eq!(plan.free, ["192.168.10.208/28", "192.168.10.224/27"]);
        assert!(vlsm("192.168.10.0/26", &needs).is_err());
        assert_eq!(prefix_for_hosts(62).unwrap(), 26);
        assert_eq!(prefix_for_hosts(63).unwrap(), 25);
        assert_eq!(split("10.0.0.0/24", 26).unwrap().len(), 4);
    }

    #[test]
    fn ipv6() {
        assert_eq!(eui64_link_local("00:1A:2B:3C:4D:5E").unwrap(), "fe80::21a:2bff:fe3c:4d5e");
        let i = ipv6_info("2001:0db8:0000:0000:0001:0000:0000:0005/48").unwrap();
        assert_eq!(i.compressed, "2001:db8::1:0:0:5");
        assert_eq!(i.network.as_deref(), Some("2001:db8::/48"));
        assert_eq!(i.subnets_64.as_deref(), Some("65536"));
        assert_eq!(v6_exploded(&"::1".parse().unwrap()), "0000:0000:0000:0000:0000:0000:0000:0001");
    }
}
