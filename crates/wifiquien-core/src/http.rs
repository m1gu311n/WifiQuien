//! Peticiones HTTP a aparatos de la red local (routers con API y gateway).
//!
//! El transporte se puede sustituir en las pruebas: así los adaptadores se prueban sin red.

use std::sync::Arc;
use std::time::Duration;

use ureq::tls::TlsConfig;

#[derive(Debug, Clone, Default)]
pub struct Request {
    pub method: &'static str,
    pub url: String,
    pub headers: Vec<(String, String)>,
    pub body: Option<String>,
}

#[derive(Debug, Clone, Default)]
pub struct Response {
    pub status: u16,
    pub headers: Vec<(String, String)>,
    pub body: String,
}

impl Response {
    pub fn header_all(&self, name: &str) -> Vec<&str> {
        self.headers.iter().filter(|(k, _)| k.eq_ignore_ascii_case(name)).map(|(_, v)| v.as_str()).collect()
    }
    pub fn header(&self, name: &str) -> Option<String> {
        self.header_all(name).first().map(|v| v.to_string())
    }
}

impl Request {
    pub fn new(method: &'static str, url: impl Into<String>) -> Self {
        Self { method, url: url.into(), ..Default::default() }
    }
    pub fn header(mut self, k: &str, v: impl Into<String>) -> Self {
        self.headers.push((k.into(), v.into()));
        self
    }
    pub fn json(self, body: &serde_json::Value) -> Self {
        let mut r = self.header("Content-Type", "application/json");
        r.body = Some(body.to_string());
        r
    }
}

/// Envía la petición. Un código 4xx/5xx NO es un error aquí: solo lo es no poder contactar.
pub type Transport = Arc<dyn Fn(&Request) -> Result<Response, String> + Send + Sync>;

/// `insecure_tls`: acepta el certificado propio del aparato (solo si el usuario lo ha marcado).
pub fn transport(timeout: Duration, insecure_tls: bool) -> Transport {
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .timeout_global(Some(timeout))
        .user_agent(format!("WifiQuien/{}", crate::VERSION))
        .http_status_as_error(false)
        .proxy(None)
        .tls_config(TlsConfig::builder().disable_verification(insecure_tls).build())
        .build()
        .into();
    Arc::new(move |r: &Request| {
        let mut b = ureq::http::Request::builder().method(r.method).uri(&r.url);
        for (k, v) in &r.headers {
            b = b.header(k, v);
        }
        let mut resp = match &r.body {
            Some(body) => agent.run(b.body(body.as_str()).map_err(|e| e.to_string())?),
            None => agent.run(b.body(()).map_err(|e| e.to_string())?),
        }
        .map_err(|e| e.to_string())?;
        let headers = resp
            .headers()
            .iter()
            .map(|(k, v)| (k.to_string(), String::from_utf8_lossy(v.as_bytes()).into_owned()))
            .collect();
        let body = resp.body_mut().with_config().limit(4_000_000).lossy_utf8(true).read_to_string().map_err(|e| e.to_string())?;
        Ok(Response { status: resp.status().as_u16(), headers, body })
    })
}
