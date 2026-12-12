//! Lector de capturas de Wireshark (.pcap y .pcapng) que explica cada paquete en español.
//!
//! WifiQuién NO captura tráfico: solo abre un archivo que ya tienes (por ejemplo, el que has hecho en clase con
//! Wireshark sobre tu propio equipo). Entiende Ethernet, VLAN, ARP, IPv4, IPv6, ICMP, ICMPv6, TCP, UDP, DNS y DHCP,
//! y nombra los servicios más comunes por su puerto.

use std::collections::HashMap;
use std::net::{Ipv4Addr, Ipv6Addr};

use serde::Serialize;

pub const MAX_PACKETS: usize = 20_000;
const LINK_ETHERNET: u32 = 1;
const LINK_RAW: u32 = 101;
const LINK_SLL: u32 = 113;

fn port_name(p: u16) -> Option<&'static str> {
    Some(match p {
        20 => "FTP-datos",
        21 => "FTP",
        22 => "SSH",
        23 => "Telnet",
        25 | 587 => "SMTP",
        53 => "DNS",
        67 | 68 => "DHCP",
        80 | 8080 => "HTTP",
        110 => "POP3",
        123 => "NTP",
        137..=139 => "NetBIOS",
        143 => "IMAP",
        161 => "SNMP",
        443 | 8443 => "HTTPS",
        445 => "SMB",
        465 => "SMTPS",
        554 => "RTSP",
        631 => "IPP",
        853 => "DNS cifrado",
        993 => "IMAPS",
        995 => "POP3S",
        1900 => "SSDP (UPnP)",
        3389 => "RDP",
        5353 => "mDNS",
        5355 => "LLMNR",
        _ => return None,
    })
}

fn dns_type(t: u16) -> String {
    match t {
        1 => "A", 2 => "NS", 5 => "CNAME", 6 => "SOA", 12 => "PTR", 15 => "MX", 16 => "TXT", 28 => "AAAA", 33 => "SRV",
        65 => "HTTPS", 255 => "ANY",
        _ => return t.to_string(),
    }
    .into()
}

#[derive(Clone, Debug, Serialize)]
pub struct Layer {
    pub name: String,
    pub lines: Vec<String>,
}

#[derive(Clone, Debug, Default, Serialize)]
pub struct Packet {
    pub number: usize,
    pub time: f64,
    pub length: u32,
    pub src: String,
    pub dst: String,
    pub protocol: String,
    pub summary: String,
    pub layers: Vec<Layer>,
}

impl Packet {
    fn layer(&mut self, name: &str, lines: Vec<String>) {
        self.layers.push(Layer { name: name.into(), lines });
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct Stats {
    pub packets: usize,
    pub protocols: Vec<(String, usize)>,
    pub talkers: Vec<(String, usize)>,
    pub duration: f64,
    pub bytes: u64,
}

#[derive(Clone, Debug, Serialize)]
pub struct Capture {
    pub packets: Vec<Packet>,
    pub link_type: u32,
    pub truncated: bool,
    pub stats: Stats,
}

fn most_common<'a>(items: impl Iterator<Item = &'a str>) -> Vec<(String, usize)> {
    let mut order: Vec<String> = Vec::new();
    let mut count: HashMap<String, usize> = HashMap::new();
    for i in items {
        if !count.contains_key(i) {
            order.push(i.to_string());
        }
        *count.entry(i.to_string()).or_default() += 1;
    }
    let mut out: Vec<(String, usize)> = order.into_iter().map(|k| (k.clone(), count[&k])).collect();
    out.sort_by_key(|x| std::cmp::Reverse(x.1)); // estable: a igualdad, el que apareció antes
    out
}

fn stats(packets: &[Packet]) -> Stats {
    let dur = if packets.len() > 1 { packets[packets.len() - 1].time - packets[0].time } else { 0.0 };
    let mut talkers = most_common(packets.iter().filter(|p| !p.src.is_empty()).map(|p| p.src.as_str()));
    talkers.truncate(8);
    Stats {
        packets: packets.len(),
        protocols: most_common(packets.iter().map(|p| p.protocol.as_str())),
        talkers,
        duration: (dur * 1000.0).round() / 1000.0,
        bytes: packets.iter().map(|p| p.length as u64).sum(),
    }
}

// ------------------------------------------------------------------ lectura de archivos

type Frame<'a> = (f64, u32, &'a [u8]);

fn u16_at(d: &[u8], p: usize, le: bool) -> Option<u16> {
    let b: [u8; 2] = d.get(p..p + 2)?.try_into().ok()?;
    Some(if le { u16::from_le_bytes(b) } else { u16::from_be_bytes(b) })
}

fn u32_at(d: &[u8], p: usize, le: bool) -> Option<u32> {
    let b: [u8; 4] = d.get(p..p + 4)?.try_into().ok()?;
    Some(if le { u32::from_le_bytes(b) } else { u32::from_be_bytes(b) })
}

fn be16(d: &[u8], p: usize) -> Option<u16> {
    u16_at(d, p, false)
}

fn read_pcap(data: &[u8]) -> Result<(u32, Vec<Frame<'_>>), String> {
    let magic = data.get(..4).ok_or("No es un archivo pcap")?;
    let (le, nano) = match magic {
        [0xd4, 0xc3, 0xb2, 0xa1] => (true, false),
        [0x4d, 0x3c, 0xb2, 0xa1] => (true, true),
        [0xa1, 0xb2, 0xc3, 0xd4] => (false, false),
        [0xa1, 0xb2, 0x3c, 0x4d] => (false, true),
        _ => return Err("No es un archivo pcap".into()),
    };
    if data.len() < 24 {
        return Err("Archivo pcap demasiado corto".into());
    }
    let link = u32_at(data, 20, le).unwrap();
    let mut pos = 24;
    let mut out = Vec::new();
    while pos + 16 <= data.len() && out.len() < MAX_PACKETS {
        let sec = u32_at(data, pos, le).unwrap();
        let frac = u32_at(data, pos + 4, le).unwrap();
        let incl = u32_at(data, pos + 8, le).unwrap() as usize;
        let orig = u32_at(data, pos + 12, le).unwrap();
        pos += 16;
        let end = (pos + incl).min(data.len());
        out.push((sec as f64 + frac as f64 / if nano { 1e9 } else { 1e6 }, orig, &data[pos..end]));
        pos += incl;
    }
    Ok((link, out))
}

fn read_pcapng(data: &[u8]) -> (u32, Vec<Frame<'_>>) {
    let mut pos = 0;
    let mut le = true;
    let mut links: Vec<(u32, f64)> = Vec::new(); // (tipo de enlace, divisor de tiempo)
    let mut out = Vec::new();
    while pos + 12 <= data.len() && out.len() < MAX_PACKETS {
        let btype = u32_at(data, pos, le).unwrap();
        if btype == 0x0A0D_0D0A {
            // cabecera de sección: decide el orden de bytes
            le = data[pos + 8..pos + 12] == [0x4d, 0x3c, 0x2b, 0x1a];
            links.clear();
        }
        let blen = u32_at(data, pos + 4, le).unwrap() as usize;
        if blen < 12 || pos + blen > data.len() {
            break;
        }
        let body = &data[pos + 8..pos + blen - 4];
        match btype {
            1 => {
                // descripción de interfaz
                let link = u16_at(body, 0, le).unwrap_or(1) as u32;
                let mut div = 1e6;
                let mut opt = 8;
                while opt + 4 <= body.len() {
                    let (code, olen) = (u16_at(body, opt, le).unwrap(), u16_at(body, opt + 2, le).unwrap() as usize);
                    if code == 0 {
                        break;
                    }
                    if let (9, 1.., Some(v)) = (code, olen, body.get(opt + 4)) {
                        div = if v & 0x80 != 0 { 2f64.powi((v & 0x7F) as i32) } else { 10f64.powi(*v as i32) };
                    }
                    opt += 4 + ((olen + 3) & !3);
                }
                links.push((link, div));
            }
            6 => {
                // paquete mejorado
                if let (Some(iface), Some(hi), Some(lo), Some(cap), Some(orig)) = (
                    u32_at(body, 0, le), u32_at(body, 4, le), u32_at(body, 8, le), u32_at(body, 12, le), u32_at(body, 16, le),
                ) {
                    let (_link, div) = links.get(iface as usize).copied().unwrap_or((LINK_ETHERNET, 1e6));
                    let end = (20 + cap as usize).min(body.len());
                    out.push(((((hi as u64) << 32) | lo as u64) as f64 / div, orig, &body[20.min(end)..end]));
                }
            }
            3 => {
                // paquete simple
                if let Some(orig) = u32_at(body, 0, le) {
                    let end = (4 + orig as usize).min(body.len());
                    out.push((0.0, orig, &body[4.min(end)..end]));
                }
            }
            _ => {}
        }
        pos += blen;
    }
    (links.first().map(|l| l.0).unwrap_or(LINK_ETHERNET), out)
}

pub fn read_bytes(data: &[u8]) -> Result<Capture, String> {
    let (link, frames) = if data.starts_with(&[0x0a, 0x0d, 0x0d, 0x0a]) { read_pcapng(data) } else { read_pcap(data)? };
    if frames.is_empty() {
        return Err("La captura no tiene paquetes".into());
    }
    let t0 = frames[0].0;
    let truncated = frames.len() >= MAX_PACKETS;
    let packets: Vec<Packet> =
        frames.iter().enumerate().map(|(i, (ts, orig, frame))| decode(i + 1, ts - t0, *orig, frame, link)).collect();
    Ok(Capture { stats: stats(&packets), packets, link_type: link, truncated })
}

pub fn read_file(path: &std::path::Path) -> Result<Capture, String> {
    read_bytes(&std::fs::read(path).map_err(|e| e.to_string())?)
}

// ------------------------------------------------------------------ decodificación

fn mac(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02X}")).collect::<Vec<_>>().join(":")
}

fn mac_words(m: &str) -> String {
    if m == "FF:FF:FF:FF:FF:FF" {
        return format!("{m} (difusión: a todos los aparatos de la red)");
    }
    if u8::from_str_radix(&m[..2], 16).unwrap_or(0) & 1 == 1 {
        return format!("{m} (multidifusión: a un grupo de aparatos)");
    }
    m.into()
}

fn ip_words(ip: &str) -> String {
    let Ok(a) = ip.parse::<std::net::IpAddr>() else { return ip.into() };
    let kind = super::subnet::address_type(ip).unwrap_or_default();
    if a.is_loopback() {
        format!("{ip} (este mismo equipo)")
    } else if a.is_multicast() {
        format!("{ip} (multidifusión)")
    } else if ip == "255.255.255.255" {
        format!("{ip} (difusión)")
    } else if kind.contains("enlace local") {
        format!("{ip} (local de enlace)")
    } else if kind == "privada" || kind.contains("ULA") {
        format!("{ip} (red privada)")
    } else {
        format!("{ip} (Internet)")
    }
}

fn dns_name(data: &[u8], mut pos: usize) -> (String, usize) {
    let mut labels = Vec::new();
    let mut jumped_end = None;
    let mut depth = 0;
    while pos < data.len() && depth < 20 {
        let n = data[pos] as usize;
        if n == 0 {
            pos += 1;
            break;
        }
        if n & 0xC0 == 0xC0 {
            if pos + 1 >= data.len() {
                break;
            }
            let ptr = ((n & 0x3F) << 8) | data[pos + 1] as usize;
            jumped_end.get_or_insert(pos + 2);
            pos = ptr;
            depth += 1;
            continue;
        }
        let end = (pos + 1 + n).min(data.len());
        labels.push(String::from_utf8_lossy(&data[pos + 1..end]).to_string());
        pos += 1 + n;
    }
    let name = if labels.is_empty() { ".".into() } else { labels.join(".") };
    (name, jumped_end.unwrap_or(pos))
}

fn decode_dns(data: &[u8], pkt: &mut Packet, mdns: bool) {
    if data.len() < 12 {
        return;
    }
    let (id, flags, qd, an) = (be16(data, 0).unwrap(), be16(data, 2).unwrap(), be16(data, 4).unwrap(), be16(data, 6).unwrap());
    let resp = flags & 0x8000 != 0;
    let mut lines = vec![format!("{} (identificador {id})", if resp { "Respuesta" } else { "Pregunta" })];
    let mut pos = 12;
    let mut names = Vec::new();
    for _ in 0..qd.min(10) {
        let (name, p) = dns_name(data, pos);
        pos = p;
        let Some(qtype) = be16(data, pos) else { break };
        pos += 4;
        names.push(format!("{name} ({})", dns_type(qtype)));
    }
    if !names.is_empty() {
        lines.push(format!("Nombre preguntado: {}", names.join(", ")));
    }
    if resp {
        let rcode = flags & 0x0F;
        lines.push(format!("{an} respuesta(s){}", if rcode == 3 { " · el nombre no existe" } else { "" }));
        let mut answers = Vec::new();
        for _ in 0..an.min(10) {
            let (_n, p) = dns_name(data, pos);
            pos = p;
            if pos + 10 > data.len() {
                break;
            }
            let atype = be16(data, pos).unwrap();
            let rdlen = be16(data, pos + 8).unwrap() as usize;
            pos += 10;
            let rdata = data.get(pos..pos + rdlen).unwrap_or(&[]);
            pos += rdlen;
            if atype == 1 && rdata.len() == 4 {
                answers.push(Ipv4Addr::new(rdata[0], rdata[1], rdata[2], rdata[3]).to_string());
            } else if atype == 28 && rdata.len() == 16 {
                answers.push(Ipv6Addr::from(<[u8; 16]>::try_from(rdata).unwrap()).to_string());
            }
        }
        if !answers.is_empty() {
            lines.push(format!("Direcciones: {}", answers.join(", ")));
        }
    }
    let proto = if mdns { "mDNS" } else { "DNS" };
    lines.push(if mdns {
        "mDNS: los aparatos de casa se anuncian y se buscan por nombre sin servidor (impresoras, Chromecast, AirPlay…).".into()
    } else {
        "El DNS traduce nombres (como www.ejemplo.com) a direcciones IP.".to_string()
    });
    pkt.layer(proto, lines);
    pkt.protocol = proto.into();
    pkt.summary = format!("{}{proto}: {}", if resp { "Respuesta " } else { "Pregunta " }, names.first().cloned().unwrap_or_default())
        .trim()
        .to_string();
}

fn dhcp_type(t: Option<u8>) -> String {
    match t {
        Some(1) => "DISCOVER (busco servidor)".into(),
        Some(2) => "OFFER (te ofrezco una IP)".into(),
        Some(3) => "REQUEST (quiero esa IP)".into(),
        Some(4) => "DECLINE".into(),
        Some(5) => "ACK (concedida)".into(),
        Some(6) => "NAK (denegada)".into(),
        Some(7) => "RELEASE (la devuelvo)".into(),
        Some(8) => "INFORM".into(),
        Some(x) => format!("tipo {x}"),
        None => "tipo None".into(),
    }
}

fn decode_dhcp(data: &[u8], pkt: &mut Packet) {
    if data.len() < 240 || data[236..240] != [0x63, 0x82, 0x53, 0x63] {
        return;
    }
    let yiaddr = Ipv4Addr::new(data[16], data[17], data[18], data[19]).to_string();
    let chaddr = mac(&data[28..34]);
    let (mut pos, mut msg, mut host) = (240, None, None);
    while pos < data.len() {
        let code = data[pos];
        if code == 255 {
            break;
        }
        if code == 0 {
            pos += 1;
            continue;
        }
        if pos + 1 >= data.len() {
            break;
        }
        let ln = data[pos + 1] as usize;
        let val = &data[(pos + 2).min(data.len())..(pos + 2 + ln).min(data.len())];
        if code == 53 && !val.is_empty() {
            msg = Some(val[0]);
        } else if code == 12 {
            host = Some(String::from_utf8_lossy(val).to_string());
        }
        pos += 2 + ln;
    }
    let text = dhcp_type(msg);
    let mut lines = vec![
        format!("Mensaje DHCP {text}"),
        format!("Aparato que pide: {chaddr}{}", host.map(|h| format!(" («{h}»)")).unwrap_or_default()),
    ];
    let has_ip = yiaddr != "0.0.0.0";
    if has_ip {
        lines.push(format!("IP ofrecida/concedida: {yiaddr}"));
    }
    lines.push("DHCP es como el router reparte automáticamente las IP a los aparatos que se conectan.".into());
    pkt.layer("DHCP", lines);
    pkt.protocol = "DHCP".into();
    pkt.summary = format!("DHCP {}{}", text.split(' ').next().unwrap_or(""), if has_ip { format!(" → {yiaddr}") } else { String::new() });
}

const TCP_FLAGS: [(u16, &str); 6] = [(0x02, "SYN"), (0x10, "ACK"), (0x01, "FIN"), (0x04, "RST"), (0x08, "PSH"), (0x20, "URG")];

fn decode_tcp(data: &[u8], pkt: &mut Packet) {
    if data.len() < 20 {
        return;
    }
    let (sport, dport) = (be16(data, 0).unwrap(), be16(data, 2).unwrap());
    let seq = u32_at(data, 4, false).unwrap();
    let off_flags = be16(data, 12).unwrap();
    let flags = off_flags & 0x3F;
    let hlen = ((off_flags >> 12) * 4) as usize;
    let names: Vec<&str> = TCP_FLAGS.iter().filter(|(b, _)| flags & b != 0).map(|(_, n)| *n).collect();
    let payload = data.get(hlen..).unwrap_or(&[]);
    let service = port_name(dport).or(port_name(sport));
    let mut lines = vec![
        format!("Puerto origen {sport} → puerto destino {dport}{}", service.map(|s| format!(" ({s})")).unwrap_or_default()),
        format!("Indicadores: {} · secuencia {seq}", if names.is_empty() { "ninguno".into() } else { names.join(", ") }),
        format!("Datos: {} bytes", payload.len()),
    ];
    if flags & 0x02 != 0 && flags & 0x10 == 0 {
        lines.push("SYN: primer paso del saludo en tres pasos. Alguien quiere abrir una conexión.".into());
    } else if flags & 0x02 != 0 && flags & 0x10 != 0 {
        lines.push("SYN+ACK: segundo paso del saludo. El servidor acepta la conexión (el puerto está abierto).".into());
    } else if flags & 0x04 != 0 {
        lines.push("RST: conexión rechazada o cortada de golpe (si responde a un SYN, el puerto está cerrado).".into());
    } else if flags & 0x01 != 0 {
        lines.push("FIN: uno de los dos lados cierra la conexión ordenadamente.".into());
    }
    if matches!(service, Some("HTTPS" | "SSH" | "IMAPS" | "POP3S" | "SMTPS" | "DNS cifrado")) {
        lines.push("El contenido va cifrado: solo se ven las direcciones y los puertos.".into());
    } else if matches!(service, Some("HTTP" | "FTP" | "Telnet")) && !payload.is_empty() {
        lines.push("¡Ojo! Este servicio va SIN cifrar: cualquiera en el camino podría leer el contenido.".into());
    }
    pkt.layer("TCP", lines);
    pkt.protocol = service.unwrap_or("TCP").into();
    pkt.summary = format!(
        "{sport} → {dport} [{}]{}",
        names.join(", "),
        if payload.is_empty() { String::new() } else { format!(" {} B", payload.len()) }
    );
    if !payload.is_empty() && service == Some("HTTP") {
        let line_end = payload.windows(2).position(|w| w == b"\r\n").unwrap_or(payload.len());
        let first: String = payload[..line_end.min(120)].iter().map(|b| *b as char).collect();
        let verb = first.split(' ').next().unwrap_or("");
        if ["GET", "POST", "PUT", "HEAD", "DELETE"].contains(&verb) || first.starts_with("HTTP/") {
            pkt.layer("HTTP", vec![first.clone(), "Petición o respuesta web sin cifrar.".into()]);
            pkt.summary = first;
        }
    }
}

fn decode_udp(data: &[u8], pkt: &mut Packet) {
    if data.len() < 8 {
        return;
    }
    let (sport, dport) = (be16(data, 0).unwrap(), be16(data, 2).unwrap());
    let payload = &data[8..];
    let service = port_name(dport).or(port_name(sport));
    pkt.layer("UDP", vec![
        format!("Puerto origen {sport} → puerto destino {dport}{}", service.map(|s| format!(" ({s})")).unwrap_or_default()),
        format!("Datos: {} bytes", payload.len()),
        "UDP envía sin establecer conexión: rápido, pero sin garantía de entrega.".into(),
    ]);
    pkt.protocol = service.unwrap_or("UDP").into();
    pkt.summary = format!("{sport} → {dport} {} B", payload.len());
    let has = |p: u16| sport == p || dport == p;
    if has(53) {
        decode_dns(payload, pkt, false);
    } else if has(5353) {
        decode_dns(payload, pkt, true);
    } else if has(67) || has(68) {
        decode_dhcp(payload, pkt);
    } else if has(1900) {
        let end = payload.windows(2).position(|w| w == b"\r\n").unwrap_or(payload.len()).min(80);
        let first: String = payload[..end].iter().map(|b| *b as char).collect();
        pkt.layer("SSDP", vec![first.clone(),
            "SSDP/UPnP: los aparatos anuncian sus servicios (teles, routers, altavoces). El router lo usa para abrir \
             puertos solo.".into()]);
        pkt.summary = format!("SSDP {first}");
    }
}

fn decode_icmp(data: &[u8], pkt: &mut Packet, v6: bool) {
    if data.len() < 4 {
        return;
    }
    let (typ, code) = (data[0], data[1]);
    let text = if v6 {
        pkt.protocol = "ICMPv6".into();
        match typ {
            128 => "petición de eco (ping)".into(),
            129 => "respuesta de eco (pong)".into(),
            133 => "solicitud de router".into(),
            134 => "anuncio de router".into(),
            135 => "solicitud de vecino (el ARP de IPv6)".into(),
            136 => "anuncio de vecino".into(),
            1 => "destino inalcanzable".into(),
            3 => "tiempo excedido".into(),
            t => format!("tipo {t}"),
        }
    } else {
        pkt.protocol = "ICMP".into();
        match typ {
            0 => "respuesta de eco (pong)".into(),
            3 => "destino inalcanzable".into(),
            5 => "redirección".into(),
            8 => "petición de eco (ping)".into(),
            11 => "tiempo excedido (TTL agotado, típico de traceroute)".into(),
            t => format!("tipo {t}"),
        }
    };
    let proto = pkt.protocol.clone();
    pkt.layer(&proto, vec![format!("Mensaje: {text} (código {code})"),
                           "ICMP sirve para mensajes de control: ping, errores y avisos de la red.".into()]);
    pkt.summary = text;
}

fn decode_ip(data: &[u8], pkt: &mut Packet, version: u8) {
    let (proto, src, dst, payload) = if version == 4 {
        if data.len() < 20 {
            return;
        }
        let ihl = ((data[0] & 0x0F) * 4) as usize;
        let (ttl, proto) = (data[8], data[9]);
        let src = Ipv4Addr::new(data[12], data[13], data[14], data[15]).to_string();
        let dst = Ipv4Addr::new(data[16], data[17], data[18], data[19]).to_string();
        pkt.layer("IPv4", vec![format!("De {}", ip_words(&src)), format!("A {}", ip_words(&dst)),
                               format!("TTL {ttl}: saltos que le quedan antes de descartarse")]);
        (proto, src, dst, data.get(ihl..).unwrap_or(&[]))
    } else {
        if data.len() < 40 {
            return;
        }
        let (proto, ttl) = (data[6], data[7]);
        let src = Ipv6Addr::from(<[u8; 16]>::try_from(&data[8..24]).unwrap()).to_string();
        let dst = Ipv6Addr::from(<[u8; 16]>::try_from(&data[24..40]).unwrap()).to_string();
        pkt.layer("IPv6", vec![format!("De {}", ip_words(&src)), format!("A {}", ip_words(&dst)),
                               format!("Límite de saltos {ttl}")]);
        (proto, src, dst, &data[40..])
    };
    pkt.src = src;
    pkt.dst = dst;
    pkt.protocol = format!("IPv{version}");
    match proto {
        6 => decode_tcp(payload, pkt),
        17 => decode_udp(payload, pkt),
        1 => decode_icmp(payload, pkt, false),
        58 => decode_icmp(payload, pkt, true),
        p => pkt.summary = format!("Protocolo IP {p}"),
    }
}

fn decode_arp(data: &[u8], pkt: &mut Packet) {
    if data.len() < 28 {
        return;
    }
    let op = be16(data, 6).unwrap();
    let sha = mac(&data[8..14]);
    let spa = Ipv4Addr::new(data[14], data[15], data[16], data[17]).to_string();
    let tpa = Ipv4Addr::new(data[24], data[25], data[26], data[27]).to_string();
    pkt.protocol = "ARP".into();
    pkt.src = spa.clone();
    pkt.dst = tpa.clone();
    let (text, expl) = if op == 1 {
        (format!("¿Quién tiene {tpa}? Que se lo diga a {spa}"),
         "ARP pregunta a toda la red qué MAC tiene una IP. Es como WifiQuién descubre los aparatos.")
    } else {
        (format!("{spa} está en {sha}"),
         "Respuesta ARP: un aparato dice cuál es su MAC. Si dos aparatos responden por la misma IP (la del router), \
          podría ser un ataque de suplantación (ARP spoofing).")
    };
    pkt.layer("ARP", vec![text.clone(), expl.into()]);
    pkt.summary = text;
}

pub fn decode(number: usize, ts: f64, length: u32, frame: &[u8], link: u32) -> Packet {
    let mut pkt = Packet { number, time: (ts * 1e6).round() / 1e6, length, ..Default::default() };
    if link == LINK_RAW {
        if let Some(b) = frame.first() {
            decode_ip(frame, &mut pkt, b >> 4);
        }
        return pkt;
    }
    let (etype, payload) = if link == LINK_SLL {
        match be16(frame, 14) {
            Some(t) => (t, &frame[16..]),
            None => {
                pkt.summary = "Paquete que no se ha podido leer entero".into();
                return pkt;
            }
        }
    } else {
        if frame.len() < 14 {
            pkt.summary = "Trama demasiado corta".into();
            return pkt;
        }
        let (dst, src) = (mac(&frame[0..6]), mac(&frame[6..12]));
        let mut etype = be16(frame, 12).unwrap();
        let mut payload = &frame[14..];
        let mut lines = vec![format!("De {}", mac_words(&src)), format!("A {}", mac_words(&dst))];
        if etype == 0x8100 && payload.len() >= 4 {
            let vlan = be16(payload, 0).unwrap() & 0x0FFF;
            etype = be16(payload, 2).unwrap();
            payload = &payload[4..];
            lines.push(format!("VLAN {vlan}"));
        }
        pkt.layer("Ethernet", lines);
        pkt.src = src;
        pkt.dst = dst;
        pkt.protocol = "Ethernet".into();
        (etype, payload)
    };
    match etype {
        0x0800 => decode_ip(payload, &mut pkt, 4),
        0x86DD => decode_ip(payload, &mut pkt, 6),
        0x0806 => decode_arp(payload, &mut pkt),
        t => pkt.summary = format!("Tipo de trama 0x{t:04X}"),
    }
    pkt
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pcap_with(frames: &[&[u8]]) -> Vec<u8> {
        let mut d = vec![0xd4, 0xc3, 0xb2, 0xa1, 2, 0, 4, 0];
        d.extend([0u8; 8]);
        d.extend(65535u32.to_le_bytes());
        d.extend(1u32.to_le_bytes());
        for (i, f) in frames.iter().enumerate() {
            d.extend((1000 + i as u32).to_le_bytes());
            d.extend(0u32.to_le_bytes());
            d.extend((f.len() as u32).to_le_bytes());
            d.extend((f.len() as u32).to_le_bytes());
            d.extend(*f);
        }
        d
    }

    fn eth(etype: u16, payload: &[u8]) -> Vec<u8> {
        let mut f = vec![0xff; 6];
        f.extend([0x02, 0x11, 0x22, 0x33, 0x44, 0x55]);
        f.extend(etype.to_be_bytes());
        f.extend(payload);
        f
    }

    #[test]
    fn arp_y_dns() {
        let mut arp = vec![0, 1, 8, 0, 6, 4, 0, 1, 0x02, 0x11, 0x22, 0x33, 0x44, 0x55, 192, 168, 1, 20];
        arp.extend([0u8; 6]);
        arp.extend([192, 168, 1, 1]);
        // IPv4 + UDP + pregunta DNS de «ejemplo.com» (A)
        let mut dns = vec![0x12, 0x34, 0x01, 0x00, 0, 1, 0, 0, 0, 0, 0, 0, 7];
        dns.extend(b"ejemplo");
        dns.push(3);
        dns.extend(b"com");
        dns.extend([0, 0, 1, 0, 1]);
        let mut udp = vec![0xc3, 0x50, 0, 53];
        udp.extend(((8 + dns.len()) as u16).to_be_bytes());
        udp.extend([0, 0]);
        udp.extend(&dns);
        let mut ip = vec![0x45, 0, 0, 0, 0, 0, 0, 0, 64, 17, 0, 0, 192, 168, 1, 20, 1, 1, 1, 1];
        ip.extend(&udp);
        let cap = read_bytes(&pcap_with(&[&eth(0x0806, &arp), &eth(0x0800, &ip)])).unwrap();
        assert_eq!(cap.packets.len(), 2);
        assert_eq!(cap.packets[0].protocol, "ARP");
        assert_eq!(cap.packets[0].summary, "¿Quién tiene 192.168.1.1? Que se lo diga a 192.168.1.20");
        assert_eq!(cap.packets[1].protocol, "DNS");
        assert_eq!(cap.packets[1].summary, "Pregunta DNS: ejemplo.com (A)");
        assert_eq!(cap.stats.duration, 1.0);
        assert!(read_bytes(b"hola, no soy una captura").is_err());
    }
}
