//! Modelo del router: lo que él mismo anuncia (UPnP) y el título de su panel. No se inicia sesión.

use std::time::Duration;

use regex::Regex;
use serde::{Deserialize, Serialize};

use crate::{http, upnp};

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct RouterInfo {
    pub manufacturer: Option<String>,
    pub model_name: Option<String>,
    pub model_number: Option<String>,
    pub friendly_name: Option<String>,
    pub panel_title: Option<String>,
    pub server_header: Option<String>,
    pub serial_number: Option<String>,
}

impl RouterInfo {
    pub fn summary(&self) -> Option<String> {
        let mut out: Vec<&str> = vec![];
        for p in [&self.manufacturer, &self.model_name, &self.model_number].into_iter().flatten() {
            let low = p.to_lowercase();
            if out.iter().any(|o| o.to_lowercase().contains(&low)) {
                continue; // ya está dicho
            }
            out.retain(|o| !low.contains(&o.to_lowercase())); // «ZTE» + «ZTE F680» → «ZTE F680»
            out.push(p);
        }
        if out.is_empty() { self.friendly_name.clone().or_else(|| self.panel_title.clone()) } else { Some(out.join(" ")) }
    }
}

fn unescape(s: &str) -> String {
    let numeric = Regex::new(r"&#(x[0-9a-fA-F]+|\d+);").unwrap();
    let s = numeric.replace_all(s, |c: &regex::Captures| {
        let n = &c[1];
        let code = match n.strip_prefix('x') {
            Some(h) => u32::from_str_radix(h, 16).ok(),
            None => n.parse().ok(),
        };
        code.and_then(char::from_u32).unwrap_or(' ').to_string()
    });
    [("&lt;", "<"), ("&gt;", ">"), ("&quot;", "\""), ("&apos;", "'"), ("&nbsp;", " "), ("&amp;", "&")]
        .iter()
        .fold(s.into_owned(), |acc, (a, b)| acc.replace(a, b))
}

fn tag(xml: &str, name: &str) -> Option<String> {
    let re = Regex::new(&format!(r"(?is)<{name}(?:\s[^>]*)?>(.*?)</{name}>")).ok()?;
    let text = unescape(re.captures(xml)?[1].trim());
    let text = text.split_whitespace().collect::<Vec<_>>().join(" ");
    (!text.is_empty()).then_some(text)
}

/// Lee la descripción UPnP. Usa el primer `<device>` (el router en sí).
pub fn parse_description(xml: &str) -> RouterInfo {
    RouterInfo {
        manufacturer: tag(xml, "manufacturer"),
        model_name: tag(xml, "modelName"),
        model_number: tag(xml, "modelNumber"),
        friendly_name: tag(xml, "friendlyName"),
        serial_number: tag(xml, "serialNumber").as_deref().and_then(clean_serial),
        ..Default::default()
    }
}

/// Número de serie, descartando valores de relleno («0000», «N/A»…) y caracteres raros.
pub fn clean_serial(value: &str) -> Option<String> {
    const FILLER: [&str; 10] =
        ["na", "n/a", "none", "null", "unknown", "serial", "serialnumber", "123456789", "12345678", "1234567890"];
    let v: String = value.chars().filter(|c| c.is_ascii_alphanumeric() || "._:/ -".contains(*c)).collect();
    let v: String = v.trim().chars().take(64).collect();
    let first = v.chars().next()?;
    let filler = FILLER.contains(&v.to_lowercase().as_str()) || v.chars().all(|c| c == first);
    (!filler && v.chars().any(|c| c.is_ascii_alphanumeric())).then_some(v)
}

/// Título y cabecera Server de la página de entrada del panel. Es pública: no se envía ninguna clave,
/// por eso se acepta el certificado propio que traen casi todos los routers.
fn panel(gateway: &str) -> (Option<String>, Option<String>) {
    let send = http::transport(Duration::from_secs(3), true);
    for scheme in ["http", "https"] {
        if let Ok(r) = send(&http::Request::new("GET", format!("{scheme}://{gateway}/"))) {
            return (tag(&r.body, "title"), r.header("server"));
        }
    }
    (None, None)
}

pub fn gather(gateway: Option<&str>, local_ip: Option<&str>) -> RouterInfo {
    let mut info = upnp::discover_igd(local_ip, Duration::from_secs(2))
        .and_then(|url| upnp::fetch(&url).ok())
        .map(|xml| parse_description(&xml))
        .unwrap_or_default();
    if let Some(g) = gateway {
        (info.panel_title, info.server_header) = panel(g);
    }
    info
}

pub fn advice(info: &RouterInfo) -> String {
    match info.summary() {
        None => "Tu router no dice qué modelo es (tiene UPnP desactivado y su página no lo indica). Mira la pegatina de \
                 debajo del router: ahí vienen el modelo y la versión."
            .into(),
        Some(name) => format!(
            "Tu router se identifica como «{name}». Busca en la web del fabricante «{name} firmware» y comprueba que \
             tienes la última versión. Si el modelo lleva años sin actualizaciones, pide a tu operadora uno nuevo: los \
             routers sin parches son la puerta de entrada más habitual de los ataques a redes de casa."
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn description_and_summary() {
        let i = parse_description(
            "<root><device><manufacturer>ZTE</manufacturer><modelName>ZTE F680</modelName><modelNumber>F680</modelNumber>\
             <friendlyName>Router &amp; wifi</friendlyName><serialNumber>SN-EJEMPLO-01</serialNumber></device></root>",
        );
        assert_eq!(i.summary().as_deref(), Some("ZTE F680"));
        assert_eq!(i.friendly_name.as_deref(), Some("Router & wifi"));
        assert_eq!(i.serial_number.as_deref(), Some("SN-EJEMPLO-01"));
        let t = RouterInfo { panel_title: tag("<title lang='es'>\n Mi\n router </title>", "title"), ..Default::default() };
        assert_eq!(t.summary().as_deref(), Some("Mi router"));
        assert!(advice(&RouterInfo::default()).contains("pegatina"));
    }

    #[test]
    fn serial_filler_and_html() {
        for v in ["0000000", "N/A", "", "123456789", "--"] {
            assert_eq!(clean_serial(v), None, "{v}");
        }
        assert_eq!(clean_serial("<b>AB12</b>").as_deref(), Some("bAB12/b"));
        // cachés antiguas, sin número de serie, siguen valiendo
        assert_eq!(serde_json::from_str::<RouterInfo>(r#"{"manufacturer":"X"}"#).unwrap().serial_number, None);
    }
}
