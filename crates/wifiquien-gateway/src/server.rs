//! API HTTP del gateway (JSON, con token).
//!
//! Todas las rutas exigen la cabecera `Authorization: Bearer <token>`. El token se genera al inicializar y
//! se guarda en el directorio de estado (permisos 600). La API no usa TLS: escúchala solo en la red local
//! (nunca la abras hacia Internet en el router).
//!
//! Rutas (prefijo /api/v1):
//!   GET  /status                 estado del gateway, backend y problemas detectados
//!   GET  /rules                  reglas guardadas, horarios, filtro DNS y lo que hay aplicado ahora
//!   POST /block      {mac, scope, minutes?, name?}
//!   POST /unblock    {mac}
//!   POST /limit      {mac, kbit|null, name?}
//!   PUT  /dns        {domains: [...]}
//!   POST /schedules  {mac, scope, start, end, days?, date_from?, date_to?, name?}
//!   DELETE /schedules/<id>
//!   GET  /verify/<mac>           ¿está realmente cargada la regla en el sistema?
//!   GET  /usage                  bytes subidos y bajados por aparato desde que arrancó el gateway
//!
//! Sin token: GET / (panel web para el móvil) y GET /panel.js. No contienen datos.

use std::path::Path;
use std::sync::{Arc, Mutex};

use base64::Engine;
use chrono::{Duration, NaiveDateTime};
use serde_json::{Value, json};

use crate::backends::{ApplyResult, Backend};
use crate::httpd::{RawHandler, Req, Response, Server};
use crate::log;
use crate::state::{GwError, Res, State, norm_mac, now_iso};

pub const VERSION: &str = env!("CARGO_PKG_VERSION");
const MAX_BODY: usize = 1_000_000;
const PANEL_HTML: &str = include_str!("panel/panel.html");
const PANEL_JS: &str = include_str!("panel/panel.js");

pub fn load_or_create_token(state_dir: &Path) -> Result<String, String> {
    let p = state_dir.join("token");
    if p.exists() {
        return std::fs::read_to_string(&p).map(|t| t.trim().to_string()).map_err(|e| e.to_string());
    }
    std::fs::create_dir_all(state_dir).map_err(|e| format!("No se puede crear {}: {e}", state_dir.display()))?;
    let tok = base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(rand::random::<[u8; 32]>());
    let mut opts = std::fs::OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut opts, 0o600);
    let mut f = opts.open(&p).map_err(|e| format!("No se puede crear {}: {e}", p.display()))?;
    std::io::Write::write_all(&mut f, tok.as_bytes()).map_err(|e| e.to_string())?;
    Ok(tok)
}

pub type Clock = Box<dyn Fn() -> NaiveDateTime + Send>;

/// Núcleo: estado + backend + lo último que se aplicó.
pub struct Gateway {
    pub state: State,
    pub backend: Box<dyn Backend>,
    pub clock: Clock,
    pub last_apply: Option<String>,
    pub last_result: Option<ApplyResult>,
    last_effective: Option<String>,
    pub accounting_problem: String,
}

impl Gateway {
    pub fn new(state: State, backend: Box<dyn Backend>) -> Self {
        Self {
            state,
            backend,
            clock: Box::new(|| chrono::Local::now().naive_local()),
            last_apply: None,
            last_result: None,
            last_effective: None,
            accounting_problem: String::new(),
        }
    }

    pub fn reconcile(&mut self, mut force: bool) -> ApplyResult {
        let now = (self.clock)();
        self.state.expire(now);
        let eff = self.state.effective(now);
        let snapshot = serde_json::to_string(&(&eff, &self.state.dns_blocklist)).unwrap_or_default();
        let same = self.last_effective.as_deref() == Some(snapshot.as_str());
        if !force && same && self.drifted(&eff) {
            log::warn("Las reglas cargadas no coinciden con las guardadas (¿alguien las borró?): se reaplican.");
            force = true;
        }
        if force || !same {
            let res = self.backend.apply(&eff, &self.state.dns_blocklist);
            self.last_apply = Some(now_iso(now));
            if res.ok {
                self.last_effective = Some(snapshot);
            } else {
                log::error(&format!("No se pudieron aplicar las reglas: {}", res.detail));
            }
            self.last_result = Some(res);
        }
        self.last_result.clone().unwrap_or(ApplyResult { ok: true, detail: String::new() })
    }

    /// ¿Falta en el sistema alguna regla que debería estar cargada?
    fn drifted(&self, eff: &std::collections::BTreeMap<String, crate::state::Effective>) -> bool {
        let applied = self.backend.applied();
        eff.iter().any(|(mac, r)| {
            let got = applied.get(mac);
            let has = |s: &str| got.is_some_and(|g| g.contains(s));
            match &r.scope {
                Some(scope) => !has(scope),
                None => r.rate_kbit.is_some() && !has("marca"),
            }
        })
    }

    fn status(&self) -> Value {
        let st = &self.state;
        let cfg = self.backend.cfg();
        json!({
            "version": VERSION, "backend": self.backend.name(), "problems": self.backend.check(),
            "last_apply": self.last_apply,
            "last_result": self.last_result.as_ref().map(|r| &r.detail),
            "last_ok": self.last_result.as_ref().map(|r| r.ok),
            "rules": st.rules.len(), "schedules": st.schedules.len(),
            "dns_domains": st.dns_blocklist.len(), "dns_enabled": !cfg.dnsmasq_file.is_empty(),
            "accounting": !cfg.lan_if.is_empty() && self.accounting_problem.is_empty(),
            "accounting_problem": self.accounting_problem,
        })
    }

    pub fn dispatch(&mut self, method: &str, path: &str, body: &Value) -> Res<Value> {
        let now = (self.clock)();
        match (method, path) {
            ("GET", "/status") => Ok(self.status()),
            ("GET", "/usage") => {
                let devices = self.backend.usage();
                let note = if !self.accounting_problem.is_empty() {
                    self.accounting_problem.clone()
                } else if devices.is_empty() {
                    "Aún no ha pasado tráfico por el gateway.".into()
                } else {
                    String::new()
                };
                Ok(json!({"at": now_iso(now), "devices": devices, "note": note}))
            }
            ("GET", "/rules") => Ok(json!({
                "rules": self.state.rules.values().collect::<Vec<_>>(),
                "schedules": self.state.schedules, "dns_blocklist": self.state.dns_blocklist,
                "effective": self.state.effective(now), "applied": self.backend.applied(),
            })),
            ("POST", "/block") => {
                let until = match opt_int(body, "minutes")? {
                    None | Some(0) => None,
                    Some(m) if (1..=60 * 24 * 30).contains(&m) => Some(now_iso(now + Duration::minutes(m))),
                    Some(_) => return Err(GwError::Bad("los minutos van de 1 a 43 200".into())),
                };
                let r = self.state.set_block(&req_str(body, "mac")?, &opt_str(body, "scope", "internet"), until, &opt_str(body, "name", ""))?;
                let res = self.reconcile(false);
                Ok(json!({"rule": r, "applied_ok": res.ok, "detail": res.detail}))
            }
            ("POST", "/unblock") => {
                let removed = self.state.clear_block(&req_str(body, "mac")?)?;
                let res = self.reconcile(false);
                Ok(json!({"removed": removed, "applied_ok": res.ok, "detail": res.detail}))
            }
            ("POST", "/limit") => {
                let kbit = opt_int(body, "kbit")?.map(|k| u64::try_from(k).unwrap_or(0));
                self.state.set_limit(&req_str(body, "mac")?, kbit, &opt_str(body, "name", ""))?;
                let res = self.reconcile(false);
                Ok(json!({"applied_ok": res.ok, "detail": res.detail}))
            }
            ("PUT", "/dns") => {
                let domains: Vec<String> = match &body["domains"] {
                    Value::Null => vec![],
                    Value::Array(a) => a
                        .iter()
                        .map(|d| d.as_str().map(String::from).ok_or_else(|| GwError::Bad("cada dominio debe ser un texto".into())))
                        .collect::<Res<_>>()?,
                    _ => return Err(GwError::Bad("«domains» debe ser una lista".into())),
                };
                let n = self.state.set_dns_blocklist(&domains)?.len();
                let res = self.reconcile(false);
                Ok(json!({"domains": n, "applied_ok": res.ok, "detail": res.detail,
                          "dns_enabled": !self.backend.cfg().dnsmasq_file.is_empty()}))
            }
            ("POST", "/schedules") => {
                let date = |k: &str| body[k].as_str().filter(|s| !s.is_empty()).map(String::from);
                let s = self.state.add_schedule(
                    &req_str(body, "mac")?,
                    &opt_str(body, "scope", "internet"),
                    &req_str(body, "start")?,
                    &req_str(body, "end")?,
                    &opt_str(body, "days", ""),
                    date("date_from"),
                    date("date_to"),
                    &opt_str(body, "name", ""),
                )?;
                let res = self.reconcile(false);
                Ok(json!({"schedule": s, "applied_ok": res.ok}))
            }
            ("DELETE", p) if p.starts_with("/schedules/") => {
                let id: u64 = p["/schedules/".len()..]
                    .parse()
                    .map_err(|_| GwError::Bad("número de horario no válido".into()))?;
                if !self.state.delete_schedule(id)? {
                    return Err(GwError::NotFound("no existe ese horario".into()));
                }
                self.reconcile(false);
                Ok(json!({"deleted": true}))
            }
            ("GET", p) if p.starts_with("/verify/") => {
                let mac = norm_mac(&p["/verify/".len()..])?;
                let applied = self.backend.applied().remove(&mac).unwrap_or_default();
                let want = self.state.effective(now).remove(&mac).and_then(|e| e.scope);
                let verified = want.as_ref().is_some_and(|s| applied.contains(s));
                Ok(json!({"mac": mac, "expected_scope": want, "applied": applied, "verified": verified}))
            }
            _ => Err(GwError::NotFound("ruta desconocida".into())),
        }
    }
}

fn req_str(b: &Value, k: &str) -> Res<String> {
    match &b[k] {
        Value::String(s) => Ok(s.clone()),
        Value::Null => Err(GwError::Bad(format!("falta el campo «{k}»"))),
        _ => Err(GwError::Bad(format!("el campo «{k}» debe ser un texto"))),
    }
}

fn opt_str(b: &Value, k: &str, default: &str) -> String {
    b[k].as_str().filter(|s| !s.is_empty()).unwrap_or(default).to_string()
}

/// Número entero que puede llegar como número o como texto; null o ausente = None.
fn opt_int(b: &Value, k: &str) -> Res<Option<i64>> {
    let bad = || GwError::Bad(format!("el campo «{k}» debe ser un número entero"));
    match &b[k] {
        Value::Null => Ok(None),
        Value::Number(n) => n.as_i64().or_else(|| n.as_f64().filter(|f| f.fract() == 0.0).map(|f| f as i64)).map(Some).ok_or_else(bad),
        Value::String(s) if s.trim().is_empty() => Ok(None),
        Value::String(s) => s.trim().parse().map(Some).map_err(|_| bad()),
        _ => Err(bad()),
    }
}

/// Comparación en tiempo constante, para no dar pistas del token por lo que tarda la respuesta.
fn same_secret(a: &[u8], b: &[u8]) -> bool {
    let mut diff = a.len() ^ b.len();
    for (i, x) in a.iter().enumerate() {
        diff |= usize::from(x ^ b.get(i % b.len().max(1)).copied().unwrap_or(0));
    }
    diff == 0
}

fn json_answer(code: u16, v: Value) -> Response {
    (code, v).into()
}

fn panel(path: &str) -> Option<Response> {
    let (body, content_type) = match path {
        "/" | "/panel" => (PANEL_HTML, "text/html; charset=utf-8"),
        "/panel.js" => (PANEL_JS, "application/javascript; charset=utf-8"),
        _ => return None,
    };
    Some(Response {
        code: 200,
        content_type,
        body: body.as_bytes().to_vec(),
        headers: vec![
            ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
            ("Cache-Control", "no-store"),
        ],
    })
}

pub fn handle(gw: &Mutex<Gateway>, token: &str, r: &Req) -> Response {
    let path = r.path.split('?').next().unwrap_or("");
    if r.method == "GET"
        && let Some(p) = panel(path)
    {
        return p;
    }
    let auth = r.header("Authorization");
    let ok = auth.strip_prefix("Bearer ").is_some_and(|t| same_secret(t.trim().as_bytes(), token.as_bytes()));
    if !ok {
        return json_answer(401, json!({"error": "token no válido"}));
    }
    let path = path.trim_end_matches('/');
    let Some(api) = path.strip_prefix("/api/v1") else {
        return json_answer(404, json!({"error": "ruta desconocida"}));
    };
    let body: Value = if r.body.is_empty() {
        json!({})
    } else {
        match serde_json::from_slice::<Value>(&r.body) {
            Ok(v @ Value::Object(_)) => v,
            Ok(_) => return json_answer(400, json!({"error": "se esperaba un objeto JSON"})),
            Err(e) => return json_answer(400, json!({"error": format!("JSON no válido: {e}")})),
        }
    };
    let mut g = gw.lock().unwrap_or_else(|e| e.into_inner());
    match g.dispatch(&r.method, api, &body) {
        Ok(v) => json_answer(200, v),
        Err(e @ GwError::Bad(_)) => json_answer(400, json!({"error": e.to_string()})),
        Err(e @ GwError::Forbidden(_)) => json_answer(403, json!({"error": e.to_string()})),
        Err(e @ GwError::NotFound(_)) => json_answer(404, json!({"error": e.to_string()})),
    }
}

/// Arranca la API. Cada petición se apunta en el registro sin cabeceras (podrían llevar el token).
pub fn serve(gw: Arc<Mutex<Gateway>>, token: String, host: &str, port: u16) -> std::io::Result<Server> {
    let handler: RawHandler = Arc::new(move |r: &Req| {
        let resp = handle(&gw, &token, r);
        let path = r.path.split('?').next().unwrap_or("");
        log::info(&format!("{} \"{} {path}\" {}", r.peer, r.method, resp.code));
        resp
    });
    Server::start_raw((host, port), MAX_BODY, handler)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::backends::{DryRun, NetConfig};
    use std::io::{Read, Write};
    use std::net::TcpStream;

    fn state() -> State {
        let d = std::env::temp_dir().join(format!("wq-gw-{}", rand::random::<u64>()));
        State::open(&d.join("estado.json")).unwrap()
    }

    /// Petición HTTP cruda: devuelve (código, cabeceras, cuerpo).
    fn call(port: u16, method: &str, path: &str, token: Option<&str>, body: Option<Value>) -> (u16, String, String) {
        let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
        let body = body.map(|b| b.to_string()).unwrap_or_default();
        let auth = token.map(|t| format!("Authorization: Bearer {t}\r\n")).unwrap_or_default();
        write!(s, "{method} {path} HTTP/1.1\r\nHost: x\r\n{auth}Content-Length: {}\r\n\r\n{body}", body.len()).unwrap();
        let mut out = String::new();
        s.read_to_string(&mut out).unwrap();
        let (head, body) = out.split_once("\r\n\r\n").unwrap();
        (head[9..12].parse().unwrap(), head.to_string(), body.to_string())
    }

    fn api(port: u16, method: &str, path: &str, body: Option<Value>) -> (u16, Value) {
        let (code, _, b) = call(port, method, &format!("/api/v1{path}"), Some("secreto-de-prueba"), body);
        (code, serde_json::from_str(&b).unwrap())
    }

    fn start(cfg: NetConfig) -> (Arc<Mutex<Gateway>>, Server) {
        let mut st = state();
        st.protected.insert("10:00:00:00:00:99".into());
        let mut gw = Gateway::new(st, Box::new(DryRun::new(cfg)));
        gw.accounting_problem = gw.backend.setup_accounting();
        let gw = Arc::new(Mutex::new(gw));
        let srv = serve(gw.clone(), "secreto-de-prueba".into(), "127.0.0.1", 0).unwrap();
        (gw, srv)
    }

    #[test]
    fn auth_block_verify_unblock() {
        let (_gw, srv) = start(NetConfig::new("", "/tmp/x.conf"));
        let p = srv.port;
        let (code, _, b) = call(p, "GET", "/api/v1/status", Some("otro"), None);
        assert_eq!(code, 401);
        assert!(b.contains("token"));
        assert_eq!(call(p, "GET", "/api/v1/rules", None, None).0, 401);
        assert_eq!(api(p, "GET", "/status", None).1["backend"], "simulacion");
        let (c, r) = api(p, "POST", "/block", Some(json!({"mac": "AA:00:00:00:00:20", "scope": "internet", "name": "móvil"})));
        assert_eq!(c, 200);
        assert_eq!(r["applied_ok"], true);
        assert_eq!(r["rule"]["name"], "móvil");
        assert_eq!(api(p, "GET", "/verify/aa-00-00-00-00-20", None).1["verified"], true);
        assert!(api(p, "GET", "/rules", None).1["applied"].get("AA:00:00:00:00:20").is_some());
        assert_eq!(api(p, "POST", "/unblock", Some(json!({"mac": "AA:00:00:00:00:20"}))).1["removed"], true);
        assert_eq!(api(p, "GET", "/verify/AA:00:00:00:00:20", None).1["verified"], false);
        // pausa con minutos (también como texto)
        let (_, r) = api(p, "POST", "/block", Some(json!({"mac": "AA:00:00:00:00:21", "scope": "pausa", "minutes": "30"})));
        assert!(r["rule"]["until"].is_string());
        assert_eq!(api(p, "POST", "/block", Some(json!({"mac": "AA:00:00:00:00:21", "minutes": 99999}))).0, 400);
        assert_eq!(api(p, "GET", "/nada", None).0, 404);
        assert_eq!(call(p, "GET", "/otra", Some("secreto-de-prueba"), None).0, 404);
    }

    #[test]
    fn protected_validation_dns_and_schedules() {
        let (_gw, srv) = start(NetConfig::new("", "/tmp/x.conf"));
        let p = srv.port;
        assert_eq!(api(p, "POST", "/block", Some(json!({"mac": "10:00:00:00:00:99", "scope": "internet"}))).0, 403);
        assert_eq!(api(p, "POST", "/block", Some(json!({"mac": "no-es-mac", "scope": "internet"}))).0, 400);
        assert_eq!(api(p, "POST", "/block", Some(json!({"scope": "internet"}))).0, 400);
        assert_eq!(api(p, "PUT", "/dns", Some(json!({"domains": ["mal dominio"]}))).0, 400);
        let (c, r) = api(p, "PUT", "/dns", Some(json!({"domains": ["ads.example.com", "ADS.example.com"]})));
        assert_eq!((c, r["domains"].as_u64(), r["dns_enabled"].as_bool()), (200, Some(1), Some(true)));
        let (c, r) = api(p, "POST", "/schedules", Some(json!({"mac": "AA:00:00:00:00:40", "scope": "internet",
            "start": "22:00", "end": "07:00", "days": "L,M", "date_from": null, "name": "tele"})));
        assert_eq!(c, 200);
        let id = r["schedule"]["id"].as_u64().unwrap();
        assert_eq!(api(p, "GET", "/rules", None).1["schedules"].as_array().unwrap().len(), 1);
        assert_eq!(api(p, "POST", "/schedules", Some(json!({"mac": "AA:00:00:00:00:40", "start": "10:00", "end": "10:00"}))).0, 400);
        assert_eq!(api(p, "DELETE", &format!("/schedules/{id}"), None).1["deleted"], true);
        assert_eq!(api(p, "DELETE", &format!("/schedules/{id}"), None).0, 404);
        assert_eq!(api(p, "POST", "/limit", Some(json!({"mac": "AA:00:00:00:00:41", "kbit": 800}))).1["applied_ok"], true);
        assert_eq!(api(p, "POST", "/limit", Some(json!({"mac": "AA:00:00:00:00:41", "kbit": 10}))).0, 400);
        let (c, _, b) = call(p, "POST", "/api/v1/block", Some("secreto-de-prueba"), None);
        assert_eq!(c, 400, "{b}");
        let mut s = TcpStream::connect(("127.0.0.1", p)).unwrap();
        write!(s, "POST /api/v1/block HTTP/1.1\r\nAuthorization: Bearer secreto-de-prueba\r\nContent-Length: 3\r\n\r\n[1]").unwrap();
        let mut out = String::new();
        s.read_to_string(&mut out).unwrap();
        assert!(out.starts_with("HTTP/1.1 400") && out.contains("objeto JSON"), "{out}");
    }

    #[test]
    fn usage_status_and_panel() {
        let (gw, srv) = start(NetConfig::new("br-lan", ""));
        let p = srv.port;
        let (_, u) = api(p, "GET", "/usage", None);
        assert_eq!(u["devices"], json!([]));
        assert!(u["note"].as_str().unwrap().contains("Aún no ha pasado tráfico"));
        assert_eq!(call(p, "GET", "/api/v1/usage", Some("otro"), None).0, 401);
        let st = api(p, "GET", "/status", None).1;
        assert_eq!((st["accounting"].as_bool(), st["accounting_problem"].as_str()), (Some(true), Some("")));
        assert_eq!(st["version"], VERSION);
        drop(gw);
        let mut bodies = String::new();
        for (path, ctype) in [("/", "text/html"), ("/panel", "text/html"), ("/panel.js", "application/javascript")] {
            let (code, head, body) = call(p, "GET", path, None, None);
            assert_eq!(code, 200);
            assert!(head.contains(&format!("Content-Type: {ctype}")), "{head}");
            assert!(head.contains("Content-Security-Policy: default-src 'self'") && head.contains("frame-ancestors 'none'"));
            assert!(head.contains("X-Content-Type-Options: nosniff") && head.contains("Cache-Control: no-store"));
            bodies += &body;
        }
        assert!(bodies.contains("sessionStorage"));
        assert!(!bodies.contains("innerHTML"), "solo textContent: nada de HTML inyectable");
        assert!(!bodies.contains("secreto-de-prueba"), "la página no lleva el token ni datos");
    }

    #[test]
    fn reapplies_when_rules_disappear() {
        let mut st = state();
        st.set_block("AA:00:00:00:00:20", "internet", None, "").unwrap();
        st.set_limit("AA:00:00:00:00:21", Some(800), "").unwrap();
        let mut gw = Gateway::new(st, Box::new(DryRun::new(NetConfig::new("br-lan", ""))));
        let applies = |g: &mut Gateway| g.backend.as_dry().unwrap().applies;
        gw.reconcile(false);
        assert_eq!(applies(&mut gw), 1);
        gw.reconcile(false);
        assert_eq!(applies(&mut gw), 1, "nada cambió: no se reaplica");
        gw.backend.as_dry().unwrap().last_script.clear(); // alguien borra la tabla a mano
        gw.reconcile(false);
        assert_eq!(applies(&mut gw), 2);
        let dry = gw.backend.as_dry().unwrap();
        dry.last_script = dry.last_script.replace("comment \"wq:marca\"", "comment \"otra\""); // falta el límite
        gw.reconcile(false);
        assert_eq!(applies(&mut gw), 3);
    }

    #[test]
    fn token_is_created_once() {
        let d = std::env::temp_dir().join(format!("wq-gw-{}", rand::random::<u64>()));
        let t = load_or_create_token(&d).unwrap();
        assert_eq!(t.len(), 43);
        assert_eq!(load_or_create_token(&d).unwrap(), t);
        assert!(same_secret(b"abc", b"abc") && !same_secret(b"abc", b"abd") && !same_secret(b"ab", b"abc"));
        assert!(!same_secret(b"", b"x"));
    }
}
