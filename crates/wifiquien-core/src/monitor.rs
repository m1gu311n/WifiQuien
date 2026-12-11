//! Detector de cortes y latencia: ¿va el wifi? ¿va Internet? ¿de quién es la culpa?
//!
//! Hace ping al router (tu red local) y a un servidor de Internet. Con las dos respuestas
//! distingue un corte del wifi o del router de un corte de la operadora.
//!
//! AVISO DE PRIVACIDAD: para saber si Internet funciona hay que enviar un ping a un servidor
//! de fuera (1.1.1.1 de Cloudflare). Solo se le envía un ping, ningún dato.

use serde::Serialize;

use crate::linequality::{INTERNET_TARGET, summarize};
use crate::scanner::{default_gateway, ping_ms};

pub const OK: &str = "ok";
pub const NO_INTERNET: &str = "sin_internet";
pub const NO_RED: &str = "sin_red";

/// Pings a Internet en cada comprobación (para medir pérdida y jitter).
pub const PINGS: usize = 4;

#[derive(Debug, Clone, Serialize)]
pub struct ConnState {
    pub router_ok: bool,
    pub internet_ok: bool,
    pub router_ms: Option<f64>,
    pub internet_ms: Option<f64>,
    pub loss_pct: Option<f64>,
    pub jitter_ms: Option<f64>,
    pub status: &'static str,
    pub text: &'static str,
}

impl ConnState {
    pub fn new(router_ms: Option<f64>, internet: &[Option<f64>]) -> Self {
        let router_ok = router_ms.is_some();
        let q = summarize(internet);
        let internet_ok = router_ok && q.received > 0;
        let status = if !router_ok {
            NO_RED
        } else if internet_ok {
            OK
        } else {
            NO_INTERNET
        };
        let text = match status {
            OK => "Todo va bien: router e Internet responden.",
            NO_INTERNET => "Tu red funciona, pero no hay Internet. Suele ser culpa de la operadora.",
            _ => "No se llega ni al router. Revisa el wifi o el cable.",
        };
        Self {
            router_ok,
            internet_ok,
            router_ms,
            internet_ms: if router_ok { q.avg_ms } else { None },
            loss_pct: (router_ok && q.received > 0).then_some(q.loss_pct),
            jitter_ms: if router_ok { q.jitter_ms } else { None },
            status,
            text,
        }
    }
}

/// Cómo de rápida responde la conexión, en palabras.
pub fn latency_words(ms: Option<f64>) -> &'static str {
    match ms {
        None => "sin respuesta",
        Some(m) if m < 30.0 => "muy rápida",
        Some(m) if m < 80.0 => "buena",
        Some(m) if m < 150.0 => "algo lenta",
        Some(_) => "lenta",
    }
}

pub fn check(gateway: Option<&str>) -> ConnState {
    let gw = gateway.map(String::from).or_else(default_gateway);
    let router_ms = gw.as_deref().and_then(|g| ping_ms(g, 800));
    // Solo se pregunta por Internet si el router responde (si no, ya sabemos el resultado).
    if router_ms.is_none() {
        return ConnState::new(None, &[]);
    }
    let samples: Vec<Option<f64>> = (0..PINGS).map(|_| ping_ms(INTERNET_TARGET, 1500)).collect();
    ConnState::new(router_ms, &samples)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn states() {
        let s = ConnState::new(None, &[]);
        assert_eq!(s.status, NO_RED);
        let s = ConnState::new(Some(2.0), &[None, None, None, None]);
        assert_eq!(s.status, NO_INTERNET);
        assert_eq!(s.loss_pct, None);
        let s = ConnState::new(Some(2.0), &[Some(10.0), None, Some(12.0), Some(14.0)]);
        assert_eq!(s.status, OK);
        assert_eq!(s.loss_pct, Some(25.0));
        assert_eq!(s.internet_ms, Some(12.0));
    }

    #[test]
    fn words() {
        assert_eq!(latency_words(Some(10.0)), "muy rápida");
        assert_eq!(latency_words(Some(200.0)), "lenta");
        assert_eq!(latency_words(None), "sin respuesta");
    }
}
