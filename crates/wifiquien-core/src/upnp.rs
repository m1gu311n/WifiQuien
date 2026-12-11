//! Puertos que tus aparatos han abierto hacia Internet a través del router (UPnP),
//! y contadores de tráfico del router.
//!
//! Muchos routers dejan que consolas, programas de descargas o cámaras abran puertos hacia
//! Internet con UPnP, sin avisarte. Esto PREGUNTA al router por esa lista y la enseña.
//! Solo lee: no abre ni cierra nada.

use std::net::{Ipv4Addr, SocketAddrV4, UdpSocket};
use std::time::{Duration, Instant};

use regex::Regex;
use serde::Serialize;

use crate::ports::{COMMON_PORTS, Risk};
use crate::speedtest::agent;

const SSDP: SocketAddrV4 = SocketAddrV4::new(Ipv4Addr::new(239, 255, 255, 250), 1900);
const IGD_TARGETS: &[&str] = &[
    "urn:schemas-upnp-org:device:InternetGatewayDevice:1",
    "urn:schemas-upnp-org:service:WANIPConnection:1",
    "urn:schemas-upnp-org:service:WANPPPConnection:1",
];
const WAN_SERVICES: &[&str] = &["WANIPConnection", "WANPPPConnection"];
pub const WAN_COMMON: &str = "WANCommonInterfaceConfig";

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct PortMapping {
    pub external_port: u16,
    pub protocol: String,
    pub internal_client: String,
    pub internal_port: u16,
    pub description: String,
    pub enabled: bool,
}

fn ssdp_socket(local_ip: Option<&str>) -> Option<UdpSocket> {
    let ip: Ipv4Addr = local_ip.and_then(|s| s.parse().ok()).unwrap_or(Ipv4Addr::UNSPECIFIED);
    let sock = UdpSocket::bind(SocketAddrV4::new(ip, 0)).ok()?;
    sock.set_read_timeout(Some(Duration::from_millis(400))).ok()?;
    Some(sock)
}

fn m_search(target: &str) -> String {
    format!("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: {target}\r\n\r\n")
}

/// Busca el router por SSDP y devuelve su URL de descripción (LOCATION).
pub fn discover_igd(local_ip: Option<&str>, timeout: Duration) -> Option<String> {
    let sock = ssdp_socket(local_ip)?;
    for t in IGD_TARGETS {
        let _ = sock.send_to(m_search(t).as_bytes(), SSDP);
    }
    let end = Instant::now() + timeout;
    let mut buf = [0u8; 4096];
    while Instant::now() < end {
        let Ok((n, _)) = sock.recv_from(&mut buf) else { continue };
        if let Some(loc) = parse_header(&String::from_utf8_lossy(&buf[..n]), "location") {
            return Some(loc);
        }
    }
    None
}

/// Pregunta por UPnP y, si el router (`gateway`) contesta, devuelve su cabecera SERVER.
pub fn ssdp_server(gateway: &str, local_ip: Option<&str>, timeout: Duration) -> Option<String> {
    let sock = ssdp_socket(local_ip)?;
    sock.send_to(m_search("upnp:rootdevice").as_bytes(), SSDP).ok()?;
    let end = Instant::now() + timeout;
    let mut buf = [0u8; 4096];
    while Instant::now() < end {
        let Ok((n, from)) = sock.recv_from(&mut buf) else { continue };
        if from.ip().to_string() != gateway {
            continue;
        }
        return Some(parse_header(&String::from_utf8_lossy(&buf[..n]), "server").unwrap_or_else(|| "UPnP".into()));
    }
    None
}

pub fn parse_header(response: &str, name: &str) -> Option<String> {
    response.lines().find_map(|line| {
        let (k, v) = line.split_once(':')?;
        (k.trim().eq_ignore_ascii_case(name)).then(|| v.trim().to_string())
    })
}

/// Une una URL relativa con la base (como `urljoin`).
pub fn url_join(base: &str, rel: &str) -> String {
    if rel.starts_with("http://") || rel.starts_with("https://") {
        return rel.to_string();
    }
    let after_scheme = base.find("://").map(|i| i + 3).unwrap_or(0);
    let host_end = base[after_scheme..].find('/').map(|i| after_scheme + i).unwrap_or(base.len());
    if rel.starts_with('/') {
        return format!("{}{rel}", &base[..host_end]);
    }
    let dir_end = base.rfind('/').filter(|&i| i >= host_end).map(|i| i + 1).unwrap_or(host_end);
    let prefix = &base[..dir_end];
    if prefix.ends_with('/') { format!("{prefix}{rel}") } else { format!("{prefix}/{rel}") }
}

fn tag(xml: &str, name: &str) -> Option<String> {
    let re = Regex::new(&format!(r"(?is)<{name}>(.*?)</{name}>")).ok()?;
    re.captures(xml).map(|c| c[1].trim().to_string())
}

fn services(xml: &str) -> Vec<String> {
    let re = Regex::new(r"(?is)<service>(.*?)</service>").unwrap();
    re.captures_iter(xml).map(|c| c[1].to_string()).collect()
}

/// Encuentra el servicio cuyo tipo contiene alguno de `wanted` y devuelve (tipo, URL de control).
pub fn find_service(description_xml: &str, base_url: &str, wanted: &[&str]) -> Option<(String, String)> {
    services(description_xml).into_iter().find_map(|svc| {
        let st = tag(&svc, "serviceType")?;
        let ctrl = tag(&svc, "controlURL")?;
        wanted.iter().any(|w| st.contains(w)).then(|| (st, url_join(base_url, &ctrl)))
    })
}

pub fn soap_body(service: &str, action: &str, args: &str) -> String {
    format!(
        "<?xml version=\"1.0\"?><s:Envelope xmlns:s=\"http://schemas.xmlsoap.org/soap/envelope/\" \
         s:encodingStyle=\"http://schemas.xmlsoap.org/soap/encoding/\"><s:Body><u:{action} xmlns:u=\"{service}\">{args}\
         </u:{action}></s:Body></s:Envelope>"
    )
}

pub fn soap(control_url: &str, service: &str, action: &str, args: &str) -> Result<String, String> {
    let mut resp = agent(Duration::from_secs(5))
        .post(control_url)
        .header("Content-Type", "text/xml; charset=\"utf-8\"")
        .header("SOAPAction", format!("\"{service}#{action}\""))
        .send(soap_body(service, action, args))
        .map_err(|e| e.to_string())?;
    resp.body_mut().read_to_string().map_err(|e| e.to_string())
}

pub fn fetch(url: &str) -> Result<String, String> {
    let mut resp = agent(Duration::from_secs(5)).get(url).call().map_err(|e| e.to_string())?;
    resp.body_mut().read_to_string().map_err(|e| e.to_string())
}

pub fn parse_mapping(xml: &str) -> Option<PortMapping> {
    let ext = tag(xml, "NewExternalPort")?;
    let client = tag(xml, "NewInternalClient")?;
    Some(PortMapping {
        external_port: ext.parse().ok()?,
        protocol: tag(xml, "NewProtocol").unwrap_or_else(|| "?".into()),
        internal_client: client,
        internal_port: tag(xml, "NewInternalPort").and_then(|p| p.parse().ok()).unwrap_or(0),
        description: tag(xml, "NewPortMappingDescription").unwrap_or_default(),
        enabled: matches!(tag(xml, "NewEnabled").as_deref().unwrap_or("1"), "1" | "true"),
    })
}

/// Lista los puertos abiertos hacia Internet. Error en español si el router no habla UPnP.
pub fn list_mappings(local_ip: Option<&str>, max_entries: usize) -> Result<Vec<PortMapping>, String> {
    let location = discover_igd(local_ip, Duration::from_millis(2500)).ok_or(
        "Tu router no responde por UPnP (o lo tiene desactivado). No se puede ver la lista de puertos abiertos.",
    )?;
    let desc = fetch(&location)?;
    let (service, control) = find_service(&desc, &location, WAN_SERVICES)
        .ok_or("El router anuncia UPnP pero no he encontrado el servicio de puertos.")?;
    let mut out = vec![];
    for i in 0..max_entries {
        let args = format!("<NewPortMappingIndex>{i}</NewPortMappingIndex>");
        // El router devuelve un error al pasarse del índice: es el final de la lista.
        let Ok(resp) = soap(&control, &service, "GetGenericPortMappingEntry", &args) else { break };
        let Some(m) = parse_mapping(&resp) else { break };
        out.push(m);
    }
    Ok(out)
}

/// Puertos abiertos hacia Internet que conviene mirar con lupa.
pub fn risky(mappings: &[PortMapping]) -> Vec<PortMapping> {
    mappings
        .iter()
        .filter(|m| {
            let risk = COMMON_PORTS.iter().find(|p| p.0 == m.internal_port).map(|p| p.3).unwrap_or(Risk::Ok);
            risk != Risk::Ok || [22, 23, 3389, 445, 5900].contains(&m.internal_port)
        })
        .cloned()
        .collect()
}

pub fn parse_counter(xml: &str, name: &str) -> Option<u64> {
    tag(xml, name)?.parse().ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    const DESC: &str = "<root><device><serviceList>\
        <service><serviceType>urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1</serviceType><controlURL>/ctl/CommonIfCfg</controlURL></service>\
        <service><serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType><controlURL>ctl/IPConn</controlURL></service>\
        </serviceList></device></root>";

    #[test]
    fn joins_urls() {
        assert_eq!(url_join("http://192.168.1.1:5000/rootDesc.xml", "/ctl/IPConn"), "http://192.168.1.1:5000/ctl/IPConn");
        assert_eq!(url_join("http://192.168.1.1:5000/desc/root.xml", "ctl/IPConn"), "http://192.168.1.1:5000/desc/ctl/IPConn");
        assert_eq!(url_join("http://192.168.1.1:5000", "ctl"), "http://192.168.1.1:5000/ctl");
        assert_eq!(url_join("http://a/b", "http://c/d"), "http://c/d");
    }

    #[test]
    fn finds_services() {
        let base = "http://192.168.1.1:5000/rootDesc.xml";
        let (st, url) = find_service(DESC, base, WAN_SERVICES).unwrap();
        assert!(st.contains("WANIPConnection"));
        assert_eq!(url, "http://192.168.1.1:5000/ctl/IPConn");
        let (_, url) = find_service(DESC, base, &[WAN_COMMON]).unwrap();
        assert_eq!(url, "http://192.168.1.1:5000/ctl/CommonIfCfg");
    }

    #[test]
    fn mappings_and_risk() {
        let xml = "<NewExternalPort>3389</NewExternalPort><NewProtocol>TCP</NewProtocol>\
            <NewInternalClient>192.168.1.20</NewInternalClient><NewInternalPort>3389</NewInternalPort>\
            <NewPortMappingDescription>Escritorio</NewPortMappingDescription><NewEnabled>1</NewEnabled>";
        let m = parse_mapping(xml).unwrap();
        assert_eq!((m.external_port, m.internal_port, m.enabled), (3389, 3389, true));
        let safe = PortMapping { internal_port: 443, ..m.clone() };
        assert_eq!(risky(&[m, safe]).len(), 1);
        assert_eq!(parse_counter("<NewTotalBytesReceived> 123 </NewTotalBytesReceived>", "NewTotalBytesReceived"), Some(123));
        assert_eq!(parse_header("HTTP/1.1 200 OK\r\nLOCATION: http://x/y\r\n", "location").as_deref(), Some("http://x/y"));
    }
}
