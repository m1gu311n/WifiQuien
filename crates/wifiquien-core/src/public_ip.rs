//! IP pública (opcional): saber si la operadora te la ha cambiado.
//!
//! Solo importa si entras a casa desde fuera (puertos abiertos, DNS dinámico, VPN). Para conocerla hay que
//! preguntar fuera: se usa https://1.1.1.1/cdn-cgi/trace (Cloudflare), solo si el usuario lo activa o lo pide,
//! y como mucho una vez cada 30 minutos.

use std::net::IpAddr;
use std::time::Duration;

use crate::http::{Request, transport};
use crate::util::iso_hours_ago;

const URL: &str = "https://1.1.1.1/cdn-cgi/trace";

pub fn parse_trace(text: &str) -> Option<String> {
    let ip: IpAddr = text.lines().find_map(|l| l.strip_prefix("ip="))?.trim().parse().ok()?;
    Some(ip.to_string())
}

pub fn fetch() -> Result<String, String> {
    let r = transport(Duration::from_secs(8), false)(&Request::new("GET", URL)).map_err(|_| "No se pudo consultar la IP pública. ¿Hay Internet?")?;
    parse_trace(&r.body).ok_or_else(|| "La respuesta no trae la IP pública.".into())
}

/// ¿Han pasado 30 minutos desde la última consulta?
pub fn due(last: Option<&str>) -> bool {
    last.is_none_or(|l| l <= iso_hours_ago(0.5).as_str())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn trace() {
        assert_eq!(parse_trace("fl=1\nip=203.0.113.7\nts=1"), Some("203.0.113.7".into()));
        assert_eq!(parse_trace("ip=2001:db8::1"), Some("2001:db8::1".into()));
        assert_eq!(parse_trace("ip=<b>x</b>"), None);
        assert!(due(None) && due(Some("2020-01-01T00:00:00")) && !due(Some(&crate::util::now_iso())));
    }
}
