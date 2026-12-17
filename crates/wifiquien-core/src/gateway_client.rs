//! Cliente de la API de WifiQuién Gateway.
//!
//! El token se guarda cifrado (ver `secret`). La conexión es HTTP en la red local: no expongas el
//! gateway a Internet.

use std::net::IpAddr;
use std::time::Duration;

use serde_json::{Value, json};

use crate::db::{MetricRow, Schedule};
use crate::http::{Request, Transport, transport};

/// Solo http(s) a una dirección privada, localhost o un nombre .local/.lan. Devuelve la base sin ruta.
pub fn validate_url(url: &str) -> Result<String, String> {
    const HELP: &str = "Escribe la dirección completa, por ejemplo http://192.168.1.2:8787";
    let uri: ureq::http::Uri = url.trim().parse().map_err(|_| HELP)?;
    let (scheme, auth) = (uri.scheme_str().ok_or(HELP)?, uri.authority().ok_or(HELP)?);
    if !["http", "https"].contains(&scheme) || auth.as_str().contains('@') || auth.host().is_empty() {
        return Err(HELP.into());
    }
    let host = auth.host().trim_matches(['[', ']']).to_lowercase();
    let ok = match host.parse::<IpAddr>() {
        Ok(IpAddr::V4(ip)) => ip.is_private() || ip.is_loopback() || ip.is_link_local(),
        Ok(IpAddr::V6(ip)) => ip.is_loopback() || ip.is_unique_local() || ip.is_unicast_link_local(),
        Err(_) => host == "localhost" || host.ends_with(".local") || host.ends_with(".lan"),
    };
    if !ok {
        return Err("Debe estar en tu red local: usa su IP privada o un nombre .local/.lan.".into());
    }
    Ok(format!("{scheme}://{auth}"))
}

pub struct GatewayClient {
    base: String,
    token: String,
    send: Transport,
}

impl GatewayClient {
    pub fn new(url: &str, token: &str) -> Result<Self, String> {
        Self::with_transport(url, token, transport(Duration::from_secs(6), false))
    }

    pub fn with_transport(url: &str, token: &str, send: Transport) -> Result<Self, String> {
        Ok(Self { base: validate_url(url)?, token: token.trim().into(), send })
    }

    fn call(&self, method: &'static str, path: &str, body: Option<Value>) -> Result<Value, String> {
        let mut req = Request::new(method, format!("{}/api/v1{path}", self.base))
            .header("Authorization", format!("Bearer {}", self.token));
        if let Some(b) = body {
            req = req.json(&b);
        }
        let r = (self.send)(&req).map_err(|e| format!("No se puede contactar con el gateway en {}: {e}", self.base))?;
        let parsed: Option<Value> = serde_json::from_str(&r.body).ok();
        match r.status {
            200..=299 => parsed.ok_or_else(|| "La respuesta no parece de WifiQuién Gateway.".into()),
            401 => Err("El gateway rechaza el token. Cópialo de nuevo («wifiquien-gateway token»).".into()),
            code => Err(parsed
                .and_then(|v| v["error"].as_str().map(String::from))
                .unwrap_or_else(|| format!("El gateway devolvió el error {code}."))),
        }
    }

    pub fn status(&self) -> Result<Value, String> {
        self.call("GET", "/status", None)
    }
    pub fn rules(&self) -> Result<Value, String> {
        self.call("GET", "/rules", None)
    }
    pub fn usage(&self) -> Result<Value, String> {
        self.call("GET", "/usage", None)
    }
    pub fn block(&self, mac: &str, scope: &str, minutes: Option<u32>, name: &str) -> Result<Value, String> {
        let mut body = json!({"mac": mac, "scope": scope, "name": name});
        if let Some(m) = minutes {
            body["minutes"] = m.into();
        }
        self.call("POST", "/block", Some(body))
    }
    pub fn unblock(&self, mac: &str) -> Result<Value, String> {
        self.call("POST", "/unblock", Some(json!({"mac": mac})))
    }
    /// `None` quita el límite.
    pub fn limit(&self, mac: &str, kbit: Option<u32>, name: &str) -> Result<Value, String> {
        self.call("POST", "/limit", Some(json!({"mac": mac, "kbit": kbit, "name": name})))
    }
    pub fn set_dns(&self, domains: &[String]) -> Result<Value, String> {
        self.call("PUT", "/dns", Some(json!({"domains": domains})))
    }
    pub fn add_schedule(&self, s: &Schedule) -> Result<Value, String> {
        self.call(
            "POST",
            "/schedules",
            Some(json!({"mac": s.mac, "scope": s.kind, "start": s.start_time, "end": s.end_time, "days": s.days,
                        "date_from": s.date_from, "date_to": s.date_to, "name": s.name})),
        )
    }
    /// Borra del gateway el horario equivalente a este. `false` si allí ya no estaba.
    pub fn remove_schedule(&self, s: &Schedule) -> Result<bool, String> {
        let rules = self.rules()?;
        let same = |g: &Value| {
            let eq = |k: &str, v: &str| g[k].as_str().unwrap_or("").eq_ignore_ascii_case(v);
            eq("mac", &s.mac) && eq("scope", &s.kind) && eq("start", &s.start_time) && eq("end", &s.end_time) && eq("name", &s.name)
        };
        let id = rules["schedules"].as_array().into_iter().flatten().find(|g| same(g)).and_then(|g| g["id"].as_i64());
        match id {
            None => Ok(false),
            Some(id) => self.call("DELETE", &format!("/schedules/{id}"), None).map(|_| true),
        }
    }
}

// ------------------------------------------------------------------ consumo por aparato
/// Una lectura de los contadores del gateway (bytes acumulados por aparato).
#[derive(Debug, Clone, PartialEq)]
pub struct UsageReading {
    pub ip: String,
    pub mac: String,
    pub down: i64,
    pub up: i64,
}

pub fn parse_usage(v: &Value) -> Vec<UsageReading> {
    let text = |d: &Value, k: &str| d[k].as_str().map(String::from).filter(|s| !s.is_empty());
    v["devices"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|d| {
            Some(UsageReading {
                ip: text(d, "ip")?,
                mac: text(d, "mac")?.to_uppercase(),
                down: d["down_bytes"].as_i64().unwrap_or(0),
                up: d["up_bytes"].as_i64().unwrap_or(0),
            })
        })
        .collect()
}

/// Medidas del intervalo entre dos lecturas. Si un contador baja (gateway reiniciado) o la IP ha pasado a
/// otro aparato, ese intervalo se descarta: no se inventa nada.
pub fn usage_metrics(prev: &[UsageReading], cur: &[UsageReading], seconds: f64) -> Vec<MetricRow> {
    use crate::analytics::{CALCULATED, MEASURED, SRC_GATEWAY, measurement};
    if seconds <= 0.0 {
        return vec![];
    }
    let mut out = vec![];
    for c in cur {
        let Some(p) = prev.iter().find(|p| p.ip == c.ip && p.mac == c.mac) else { continue };
        let (down, up) = ((c.down - p.down) as f64, (c.up - p.up) as f64);
        if down < 0.0 || up < 0.0 {
            continue;
        }
        let rows = [
            ("bytes_bajada_aparato", down, "B", "diferencia de contadores nftables", MEASURED),
            ("bytes_subida_aparato", up, "B", "diferencia de contadores nftables", MEASURED),
            ("bajada_aparato", down * 8.0 / seconds, "bit/s", "bytes del intervalo / segundos", CALCULATED),
            ("subida_aparato", up * 8.0 / seconds, "bit/s", "bytes del intervalo / segundos", CALCULATED),
        ];
        out.extend(rows.map(|(metric, v, unit, method, kind)| MetricRow {
            device_key: c.mac.clone(),
            ..measurement(metric, Some(v), unit, SRC_GATEWAY, method, kind, 1.0)
        }));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::http::Response;
    use std::sync::{Arc, Mutex};

    #[test]
    fn only_local_addresses() {
        assert_eq!(validate_url(" http://192.168.1.2:8787/panel ").unwrap(), "http://192.168.1.2:8787");
        for ok in ["http://localhost:1", "https://gw.lan", "http://10.0.0.3", "http://[fe80::1]:80"] {
            assert!(validate_url(ok).is_ok(), "{ok}");
        }
        for bad in ["192.168.1.2", "ftp://10.0.0.3", "http://8.8.8.8", "http://ejemplo.com", "http://a@10.0.0.3", "", "http://"] {
            assert!(validate_url(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn errors_are_readable_and_token_is_sent() {
        let seen = Arc::new(Mutex::new(vec![]));
        let log = seen.clone();
        let send: Transport = Arc::new(move |r: &Request| {
            log.lock().unwrap().push(r.clone());
            let (status, body) = if r.url.ends_with("/status") { (401, "{}") } else { (403, r#"{"error":"protegido"}"#) };
            Ok(Response { status, body: body.into(), ..Default::default() })
        });
        let c = GatewayClient::with_transport("http://10.0.0.3:8787", " tok ", send).unwrap();
        assert!(c.status().unwrap_err().contains("token"));
        assert_eq!(c.block("AA:00:00:00:00:20", "internet", Some(5), "x").unwrap_err(), "protegido");
        let s = seen.lock().unwrap();
        assert!(s[0].headers.contains(&("Authorization".into(), "Bearer tok".into())));
        assert!(s[1].body.as_ref().unwrap().contains("\"minutes\":5"));
    }

    #[test]
    fn usage_discards_resets_and_reused_ips() {
        let read = |ip: &str, mac: &str, down, up| UsageReading { ip: ip.into(), mac: mac.into(), down, up };
        let prev = [read("10.0.0.5", "A", 1000, 100), read("10.0.0.6", "B", 5000, 0), read("10.0.0.7", "C", 10, 10)];
        let cur = [read("10.0.0.5", "A", 2000, 200), read("10.0.0.6", "B", 10, 0), read("10.0.0.7", "D", 900, 900)];
        let m = usage_metrics(&prev, &cur, 8.0);
        assert_eq!(m.len(), 4);
        assert!(m.iter().all(|r| r.device_key == "A"));
        assert_eq!((m[0].value, m[2].value), (Some(1000.0), Some(1000.0)));
        assert!(usage_metrics(&prev, &cur, 0.0).is_empty());
    }
}
