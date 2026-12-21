//! Integración con Home Assistant por MQTT (opcional y desactivada por defecto).
//!
//! Cliente MQTT 3.1.1 mínimo: conecta, publica (QoS 0) y se desconecta. Avisa a TU bróker de los aparatos
//! nuevos, de cuántos hay conectados y, si activas «Personas», de quién está en casa. Con el descubrimiento
//! automático, Home Assistant crea las entidades solo. No se conecta a nada más que al bróker que escribas.

use std::io::{Read, Write};
use std::net::{TcpStream, ToSocketAddrs};
use std::sync::Arc;
use std::time::Duration;

use serde_json::json;

use crate::db::{Person, StoredDevice};

const DISCOVERY: &str = "homeassistant";
const BASE: &str = "wifiquien";
const TIMEOUT: Duration = Duration::from_secs(5);

#[derive(Debug, Clone, Default)]
pub struct Settings {
    pub host: String,
    pub port: u16,
    pub username: String,
    pub password: String,
    pub tls: bool,
    pub discovery: bool,
}

fn text(s: &str) -> Vec<u8> {
    let raw = &s.as_bytes()[..s.len().min(u16::MAX as usize)];
    [&(raw.len() as u16).to_be_bytes()[..], raw].concat()
}

fn packet(head: u8, body: &[u8]) -> Vec<u8> {
    let mut out = vec![head];
    let mut n = body.len();
    loop {
        let byte = (n % 128) as u8;
        n /= 128;
        out.push(if n > 0 { byte | 0x80 } else { byte });
        if n == 0 {
            break;
        }
    }
    out.extend_from_slice(body);
    out
}

pub fn connect_packet(client_id: &str, user: &str, password: &str) -> Vec<u8> {
    let mut flags = 0x02; // sesión limpia
    let mut payload = text(client_id);
    if !user.is_empty() {
        flags |= 0x80;
        payload.extend(text(user));
        if !password.is_empty() {
            flags |= 0x40;
            payload.extend(text(password));
        }
    }
    let mut body = text("MQTT");
    body.extend([4, flags, 0, 30]);
    body.extend(payload);
    packet(0x10, &body)
}

pub fn publish_packet(topic: &str, payload: &str, retain: bool) -> Vec<u8> {
    let mut body = text(topic);
    body.extend(payload.as_bytes());
    packet(0x30 | u8::from(retain), &body)
}

trait Stream: Read + Write {}
impl<T: Read + Write> Stream for T {}

struct Client(Box<dyn Stream>);

impl Client {
    fn connect(s: &Settings) -> Result<Self, String> {
        if s.host.is_empty() {
            return Err("Falta la dirección del bróker.".into());
        }
        let addrs = (s.host.as_str(), s.port).to_socket_addrs().map_err(|e| format!("No encuentro «{}»: {e}", s.host))?;
        let mut last = format!("No encuentro «{}».", s.host);
        let mut tcp = None;
        for a in addrs {
            match TcpStream::connect_timeout(&a, TIMEOUT) {
                Ok(t) => {
                    tcp = Some(t);
                    break;
                }
                Err(e) => last = format!("No se pudo conectar con {}:{} ({e}).", s.host, s.port),
            }
        }
        let tcp = tcp.ok_or(last)?;
        let _ = tcp.set_read_timeout(Some(TIMEOUT));
        let _ = tcp.set_write_timeout(Some(TIMEOUT));
        let mut c = Self(if s.tls { tls(tcp, &s.host)? } else { Box::new(tcp) });
        c.send(&connect_packet("wifiquien", &s.username, &s.password))?;
        let mut resp = [0u8; 4];
        c.0.read_exact(&mut resp).map_err(|_| "El bróker ha cerrado la conexión sin contestar.".to_string())?;
        if resp[0] != 0x20 {
            return Err("El servidor no ha respondido como un bróker MQTT.".into());
        }
        let why = match resp[3] {
            0 => return Ok(c),
            1 => "versión de protocolo no aceptada",
            2 => "identificador rechazado",
            3 => "bróker no disponible",
            4 => "usuario o contraseña incorrectos",
            5 => "sin autorización",
            _ => "motivo desconocido",
        };
        Err(format!("El bróker ha rechazado la conexión: {why}."))
    }

    fn send(&mut self, data: &[u8]) -> Result<(), String> {
        self.0.write_all(data).and_then(|_| self.0.flush()).map_err(|e| format!("Se ha cortado la conexión con el bróker: {e}"))
    }
}

/// TLS con los certificados en los que confía el sistema (para poder usar una autoridad propia instalada).
fn tls(tcp: TcpStream, host: &str) -> Result<Box<dyn Stream>, String> {
    let mut roots = rustls::RootCertStore::empty();
    roots.add_parsable_certificates(rustls_native_certs::load_native_certs().certs);
    // «ring» está marcado como obsoleto solo por no tener algoritmos poscuánticos; es el que ya usa ureq
    #[allow(deprecated)]
    let provider = Arc::new(rustls::crypto::ring::default_provider());
    let config = rustls::ClientConfig::builder_with_provider(provider)
        .with_safe_default_protocol_versions()
        .map_err(|e| e.to_string())?
        .with_root_certificates(roots)
        .with_no_client_auth();
    let name = rustls::pki_types::ServerName::try_from(host.to_string()).map_err(|_| "Dirección no válida para TLS.".to_string())?;
    let conn = rustls::ClientConnection::new(Arc::new(config), name).map_err(|e| e.to_string())?;
    let mut s = rustls::StreamOwned::new(conn, tcp);
    // el saludo TLS se hace aquí para que un certificado no válido dé un error claro
    while s.conn.is_handshaking() {
        s.conn.complete_io(&mut s.sock).map_err(|e| format!("No se pudo establecer la conexión cifrada: {e}"))?;
    }
    Ok(Box::new(s))
}

/// Nombre apto para un tema MQTT: «Portátil de Ana» → «portatil_de_ana».
pub fn slug(name: &str) -> String {
    let mut out = String::new();
    for c in name.to_lowercase().chars() {
        let c = match c {
            'á' => 'a',
            'é' => 'e',
            'í' => 'i',
            'ó' => 'o',
            'ú' | 'ü' => 'u',
            'ñ' => 'n',
            c => c,
        };
        if c.is_ascii_alphanumeric() {
            out.push(c);
        } else if !out.is_empty() && !out.ends_with('_') {
            out.push('_');
        }
    }
    let out = out.trim_end_matches('_');
    if out.is_empty() { "x".into() } else { out.into() }
}

#[derive(Debug, Clone, PartialEq)]
pub struct Message {
    pub topic: String,
    pub payload: String,
    pub retain: bool,
}

/// Lo que se publica después de un escaneo. `people`: `None` si «Personas» no está activado.
pub fn messages(network: &str, device_count: usize, new: &[StoredDevice], people: Option<&[Person]>, discovery: bool) -> Vec<Message> {
    let net = slug(network);
    let mut out = vec![];
    let mut put = |topic: String, payload: String, retain: bool| out.push(Message { topic, payload, retain });
    let count_topic = format!("{BASE}/{net}/aparatos");
    if discovery {
        let cfg = json!({
            "name": format!("Aparatos en la red {network}"), "state_topic": count_topic, "unique_id": format!("wifiquien_{net}_count"),
            "icon": "mdi:lan", "unit_of_measurement": "aparatos",
            "device": {"identifiers": [format!("wifiquien_{net}")], "name": "WifiQuién", "manufacturer": "WifiQuién"},
        });
        put(format!("{DISCOVERY}/sensor/wifiquien_{net}_aparatos/config"), cfg.to_string(), true);
    }
    put(count_topic, device_count.to_string(), true);
    for d in new {
        let ev = json!({"red": network, "ip": d.ip, "mac": d.mac, "nombre": d.display_name(), "fabricante": d.vendor});
        put(format!("{BASE}/evento/nuevo_aparato"), ev.to_string(), false);
    }
    for p in people.unwrap_or_default() {
        let who = slug(&p.name);
        let topic = format!("{BASE}/{net}/persona/{who}");
        if discovery {
            let cfg = json!({
                "name": p.name, "state_topic": topic, "payload_home": "home", "payload_not_home": "not_home",
                "source_type": "router", "unique_id": format!("wifiquien_{net}_{who}"),
                "device": {"identifiers": [format!("wifiquien_{net}")], "name": "WifiQuién"},
            });
            put(format!("{DISCOVERY}/device_tracker/wifiquien_{net}_{who}/config"), cfg.to_string(), true);
        }
        put(topic, if p.at_home { "home" } else { "not_home" }.into(), true);
    }
    out
}

pub fn publish_all(s: &Settings, msgs: &[Message]) -> Result<(), String> {
    let mut c = Client::connect(s)?;
    for m in msgs {
        c.send(&publish_packet(&m.topic, &m.payload, m.retain))?;
    }
    let _ = c.send(&[0xe0, 0]); // DISCONNECT
    Ok(())
}

pub fn test_connection(s: &Settings) -> Result<(), String> {
    publish_all(s, &[Message { topic: format!("{BASE}/prueba"), payload: "WifiQuién conectado".into(), retain: false }])
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

    #[test]
    fn packets() {
        assert_eq!(publish_packet("a/b", "hi", true), b"\x31\x07\x00\x03a/bhi");
        let long = publish_packet("t", &"x".repeat(200), false);
        assert_eq!(&long[..3], &[0x30, 0xcb, 0x01]);
        let c = connect_packet("id", "ana", "pw");
        assert_eq!(&c[..12], b"\x10\x17\x00\x04MQTT\x04\xc2\x00\x1e");
        assert!(c.ends_with(b"\x00\x02id\x00\x03ana\x00\x02pw"));
        assert_eq!(slug("Portátil de Ana (2)"), "portatil_de_ana_2");
        assert_eq!(slug("///"), "x");
    }

    fn broker(answer: &'static [u8]) -> (u16, std::thread::JoinHandle<Vec<u8>>) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = l.local_addr().unwrap().port();
        let h = std::thread::spawn(move || {
            let (mut s, _) = l.accept().unwrap();
            s.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
            let mut first = [0u8; 512];
            let n = s.read(&mut first).unwrap();
            s.write_all(answer).unwrap();
            let mut rest = vec![];
            let _ = s.read_to_end(&mut rest);
            [&first[..n], &rest[..]].concat()
        });
        (port, h)
    }

    #[test]
    fn publishes_and_reports_errors() {
        let d = StoredDevice { alias: Some("Tele".into()), ip: Some("192.168.50.9".into()), ..Default::default() };
        let people = [Person { name: "Ana".into(), at_home: true, devices: vec![] }];
        let msgs = messages("192.168.50.0/24", 3, &[d], Some(&people), true);
        assert_eq!(msgs.len(), 5);
        assert!(messages("r", 3, &[], None, false).len() == 1);

        let (port, h) = broker(&[0x20, 2, 0, 0]);
        let s = Settings { host: "127.0.0.1".into(), port, ..Default::default() };
        publish_all(&s, &msgs).unwrap();
        let got = String::from_utf8_lossy(&h.join().unwrap()).into_owned();
        assert!(got.contains("wifiquien/192_168_50_0_24/persona/anahome") && got.contains("Tele"));

        let (port, _h) = broker(&[0x20, 2, 0, 4]);
        assert!(test_connection(&Settings { port, ..s.clone() }).unwrap_err().contains("usuario o contraseña"));
        let (port, _h) = broker(b"HTTP");
        assert!(test_connection(&Settings { port, ..s.clone() }).unwrap_err().contains("bróker MQTT"));
        let (port, _h) = broker(b"HTTP/1.1 400");
        assert!(test_connection(&Settings { port, tls: true, ..s }).unwrap_err().contains("cifrada"));
        assert!(test_connection(&Settings::default()).is_err());
    }
}
