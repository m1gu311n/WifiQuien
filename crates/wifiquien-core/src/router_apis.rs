//! Routers con API de administración documentada: OpenWrt (ubus), Fritz!Box (TR-064), MikroTik (REST) y UniFi.
//!
//! Todos hacen falta con un usuario del propio router. Están hechos según la documentación oficial y
//! probados con respuestas simuladas, no en un aparato real: la interfaz los marca como experimentales.

use std::collections::{BTreeMap, BTreeSet};
use std::sync::Mutex;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use md5::{Digest, Md5};
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::http::{Request, Response, Transport, transport};
use crate::routers::*;

const TIMEOUT: Duration = Duration::from_secs(8);

pub const BACKENDS: [(&str, &str); 6] = [
    ("router", "Router (guiado: lo aplicas tú en su panel)"),
    ("openwrt", "OpenWrt por ubus (experimental, sin probar en un router real)"),
    ("fritzbox", "Fritz!Box por TR-064 (experimental, sin probar en un router real)"),
    ("mikrotik", "MikroTik por API REST (experimental, sin probar en un router real)"),
    ("unifi", "UniFi Network (experimental, sin probar en un aparato real)"),
    ("gateway", "WifiQuién Gateway"),
];

pub fn is_api(backend: &str) -> bool {
    matches!(backend, "openwrt" | "fritzbox" | "mikrotik" | "unifi")
}

/// Opciones guardadas con las credenciales (mismo JSON que la 0.9.1).
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct ApiOptions {
    pub url: String,
    pub site: String,
    pub https: bool,
    pub insecure_tls: bool,
    pub unifi_os: bool,
}

impl Default for ApiOptions {
    fn default() -> Self {
        Self { url: String::new(), site: "default".into(), https: true, insecure_tls: false, unifi_os: true }
    }
}

#[derive(Clone)]
pub struct Login {
    pub user: String,
    pub password: String,
}

impl Login {
    fn complete(&self) -> bool {
        !self.user.is_empty() && !self.password.is_empty()
    }
}

fn norm(mac: &str) -> String {
    mac.trim().to_uppercase().replace('-', ":")
}

fn notes(items: &[&str]) -> Vec<String> {
    items.iter().map(|s| s.to_string()).collect()
}

/// Crea el adaptador de un router con API. `candidates`: MAC con regla en WifiQuién (el Fritz!Box no sabe
/// listar sus bloqueos, así que se le pregunta por esas).
pub fn build(backend: &str, env: Environment, login: Login, o: ApiOptions, candidates: BTreeSet<String>) -> Option<Box<dyn RouterAdapter>> {
    let insecure = o.insecure_tls && matches!(backend, "mikrotik" | "unifi");
    let send = transport(TIMEOUT, insecure);
    Some(match backend {
        "openwrt" => Box::new(OpenWrt::new(env, login, send)),
        "fritzbox" => Box::new(FritzBox::new(env, login, candidates, send)),
        "mikrotik" => Box::new(MikroTik::new(env, login, o.https, send)),
        "unifi" => Box::new(UniFi::new(env, login, &o, send)),
        _ => return None,
    })
}

// =================================================================== OpenWrt (ubus por HTTP)
/// Bloqueo de Internet = regla de cortafuegos con `src_mac` y destino wan, aplicada con `uci apply` con
/// reversión automática: si algo falla, el router vuelve solo a la configuración anterior.
pub struct OpenWrt {
    env: Environment,
    login: Login,
    send: Transport,
    session: Mutex<Option<String>>,
    id: AtomicU64,
}

const NO_SESSION: &str = "00000000000000000000000000000000";
const RULE_PREFIX: &str = "wifiquien_";

impl OpenWrt {
    pub fn new(env: Environment, login: Login, send: Transport) -> Self {
        Self { env, login, send, session: Mutex::new(None), id: AtomicU64::new(0) }
    }

    fn rpc(&self, method: &str, params: Value) -> ApiResult<Value> {
        let gw = self.env.gateway.as_deref().ok_or("No se conoce la IP del router: escanea primero.")?;
        let id = self.id.fetch_add(1, Ordering::Relaxed) + 1;
        let body = json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params});
        let r = (self.send)(&Request::new("POST", format!("http://{gw}/ubus")).json(&body))
            .map_err(|e| format!("No se puede contactar con OpenWrt: {e}"))?;
        if r.status != 200 {
            return Err(format!("OpenWrt devolvió {} en /ubus (¿está instalado uhttpd-mod-ubus?).", r.status));
        }
        let v: Value = serde_json::from_str(&r.body).map_err(|_| "La respuesta de /ubus no es JSON.")?;
        if let Some(e) = v.get("error") {
            return Err(format!("ubus: {}", e["message"].as_str().unwrap_or("error")));
        }
        Ok(v["result"].clone())
    }

    fn invoke(&self, session: &str, object: &str, method: &str, args: Value) -> ApiResult<Value> {
        let r = self.rpc("call", json!([session, object, method, args]))?;
        match r[0].as_i64() {
            Some(0) => Ok(r.get(1).cloned().unwrap_or_else(|| json!({}))),
            Some(6) if object == "session" => Err("OpenWrt rechaza el usuario o la contraseña.".into()),
            Some(6) => Err(format!("OpenWrt no da permiso para {object}.{method} (revisa los permisos del usuario).")),
            code => Err(format!("ubus {object}.{method} devolvió el código {}", code.map_or("?".into(), |c| c.to_string()))),
        }
    }

    fn session(&self) -> ApiResult<String> {
        let mut s = self.session.lock().unwrap();
        if s.is_none() {
            let args = json!({"username": self.login.user, "password": self.login.password});
            let r = self.invoke(NO_SESSION, "session", "login", args)?;
            *s = r["ubus_rpc_session"].as_str().map(String::from);
        }
        s.clone().ok_or_else(|| "OpenWrt no ha devuelto sesión: revisa usuario y contraseña.".into())
    }

    fn call(&self, object: &str, method: &str, args: Value) -> ApiResult<Value> {
        self.invoke(&self.session()?, object, method, args)
    }

    /// Interfaces wifi publicadas por hostapd (hostapd.wlan0, hostapd.phy1-ap0…).
    fn hostapd(&self) -> ApiResult<Vec<String>> {
        let r = self.rpc("list", json!([self.session()?, "hostapd.*"]))?;
        Ok(r.as_object().map(|o| o.keys().cloned().collect()).unwrap_or_default())
    }

    fn rule_name(mac: &str) -> String {
        format!("{RULE_PREFIX}{}", norm(mac).replace(':', "").to_lowercase())
    }

    fn sections(&self) -> ApiResult<Vec<(String, Value)>> {
        let r = self.call("uci", "get", json!({"config": "firewall", "type": "rule"}))?;
        Ok(r["values"].as_object().map(|o| o.iter().map(|(k, v)| (k.clone(), v.clone())).collect()).unwrap_or_default())
    }

    fn commit(&self) -> ApiResult<()> {
        self.call("uci", "apply", json!({"rollback": true, "timeout": 30}))?;
        self.call("uci", "confirm", json!({}))?;
        Ok(())
    }
}

impl RouterAdapter for OpenWrt {
    fn name(&self) -> &str {
        "OpenWrt (experimental)"
    }
    fn env(&self) -> &Environment {
        &self.env
    }
    fn default_scope(&self) -> &'static str {
        SCOPE_INTERNET
    }
    fn tested(&self) -> bool {
        false
    }
    fn capabilities(&self) -> BTreeSet<&'static str> {
        let mut c = base_capabilities(&self.env);
        if self.login.complete() {
            c.extend([ACCESS, PAUSE, DISCONNECT, DISCOVERY]);
        }
        c
    }
    fn scopes(&self) -> Vec<&'static str> {
        if self.supports(ACCESS) { vec![SCOPE_INTERNET, SCOPE_PAUSE] } else { vec![] }
    }
    fn block(&self, mac: &str, _: &str, _: Option<u32>, _: &str) -> ApiResult<()> {
        let mac = norm(mac);
        if self.blocked()?.contains(&mac) {
            return Ok(());
        }
        let rule = json!({"name": Self::rule_name(&mac), "src": "lan", "dest": "wan", "src_mac": mac, "target": "REJECT",
                          "proto": "all"});
        self.call("uci", "add", json!({"config": "firewall", "type": "rule", "values": rule}))?;
        self.commit()
    }
    fn unblock(&self, mac: &str) -> ApiResult<()> {
        let name = Self::rule_name(mac);
        let found: Vec<String> = self.sections()?.into_iter().filter(|(_, s)| s["name"] == name.as_str()).map(|(id, _)| id).collect();
        for id in &found {
            self.call("uci", "delete", json!({"config": "firewall", "section": id}))?;
        }
        if found.is_empty() { Ok(()) } else { self.commit() }
    }
    fn blocked(&self) -> ApiResult<Vec<String>> {
        Ok(self
            .sections()?
            .iter()
            .filter(|(_, s)| s["name"].as_str().is_some_and(|n| n.starts_with(RULE_PREFIX)) && s["enabled"] != "0")
            .filter_map(|(_, s)| s["src_mac"].as_str().map(norm))
            .collect())
    }
    /// Una desconexión, sin bloqueo (`ban_time` 0), con el método `del_client` que documenta hostapd en ubus.
    fn disconnect(&self, mac: &str) -> ApiResult<()> {
        let objects = self.hostapd()?;
        if objects.is_empty() {
            return Err("OpenWrt no publica interfaces wifi de hostapd en ubus (¿falta permiso de ACL?).".into());
        }
        for o in objects {
            self.call(&o, "del_client", json!({"addr": mac.to_lowercase(), "reason": 5, "deauth": false, "ban_time": 0}))?;
        }
        Ok(())
    }
    fn clients(&self) -> ApiResult<Vec<RouterClient>> {
        let mut out = vec![];
        for o in self.hostapd()? {
            let r = self.call(&o, "get_clients", json!({}))?;
            let band = o.split_once('.').map(|(_, b)| b.to_string());
            for mac in r["clients"].as_object().into_iter().flat_map(|c| c.keys()) {
                out.push(RouterClient { mac: norm(mac), ip: None, name: None, band: band.clone() });
            }
        }
        Ok(out)
    }
    fn setup_notes(&self) -> Vec<String> {
        notes(&[
            "Necesita los paquetes rpcd y uhttpd-mod-ubus (vienen con LuCI) y un usuario con permisos sobre uci y hostapd.",
            "WifiQuién crea reglas de cortafuegos con el nombre «wifiquien_…». Si algo falla al aplicarlas, OpenWrt vuelve \
             solo a la configuración anterior.",
        ])
    }
}

// =================================================================== Fritz!Box (TR-064)
const HOSTFILTER: (&str, &str) = ("urn:dslforum-org:service:X_AVM-DE_HostFilter:1", "/upnp/control/x_hostfilter");
const HOSTS: (&str, &str) = ("urn:dslforum-org:service:Hosts:1", "/upnp/control/hosts");

pub struct FritzBox {
    env: Environment,
    login: Login,
    candidates: Mutex<BTreeSet<String>>,
    send: Transport,
}

/// Un fallo SOAP es una respuesta («no conozco ese aparato»); lo demás es no poder preguntar.
enum TrError {
    Fault(String),
    Other(String),
}

impl From<TrError> for String {
    fn from(e: TrError) -> String {
        match e {
            TrError::Fault(m) => format!("Fritz!Box: {m}"),
            TrError::Other(m) => m,
        }
    }
}

fn xml_escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

fn md5_hex(s: &str) -> String {
    Md5::digest(s.as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// Cabecera de autenticación Digest (RFC 2617, MD5), la que usa TR-064.
pub fn digest_header(challenge: &str, method: &str, uri: &str, login: &Login, cnonce: &str) -> Option<String> {
    let rest = challenge.trim().get(..7).filter(|p| p.eq_ignore_ascii_case("digest ")).map(|_| &challenge.trim()[7..])?;
    let re = Regex::new(r#"(\w+)\s*=\s*(?:"([^"]*)"|([^,\s]+))"#).unwrap();
    let p: BTreeMap<String, String> = re
        .captures_iter(rest)
        .map(|c| (c[1].to_lowercase(), c.get(2).or(c.get(3)).map_or("", |m| m.as_str()).to_string()))
        .collect();
    if p.get("algorithm").is_some_and(|a| !a.eq_ignore_ascii_case("md5")) {
        return None;
    }
    let (realm, nonce) = (p.get("realm")?, p.get("nonce")?);
    let ha1 = md5_hex(&format!("{}:{realm}:{}", login.user, login.password));
    let ha2 = md5_hex(&format!("{method}:{uri}"));
    let user = login.user.replace(['"', '\\'], "");
    let mut h = format!("Digest username=\"{user}\", realm=\"{realm}\", nonce=\"{nonce}\", uri=\"{uri}\"");
    if p.get("qop").is_some_and(|q| q.split(',').any(|x| x.trim() == "auth")) {
        let resp = md5_hex(&format!("{ha1}:{nonce}:00000001:{cnonce}:auth:{ha2}"));
        h += &format!(", qop=auth, nc=00000001, cnonce=\"{cnonce}\", response=\"{resp}\"");
    } else {
        h += &format!(", response=\"{}\"", md5_hex(&format!("{ha1}:{nonce}:{ha2}")));
    }
    if let Some(o) = p.get("opaque") {
        h += &format!(", opaque=\"{o}\"");
    }
    Some(h)
}

fn xml_value(xml: &str, tag: &str) -> Option<String> {
    let re = Regex::new(&format!(r"(?s)<(?:\w+:)?{tag}(?:\s[^>]*)?>(.*?)</(?:\w+:)?{tag}>")).ok()?;
    Some(re.captures(xml)?[1].trim().to_string())
}

impl FritzBox {
    pub fn new(env: Environment, login: Login, candidates: BTreeSet<String>, send: Transport) -> Self {
        Self { env, login, candidates: Mutex::new(candidates.iter().map(|m| norm(m)).collect()), send }
    }

    fn call(&self, (service, path): (&str, &str), action: &str, args: &[(&str, &str)]) -> Result<String, TrError> {
        let other = |m: String| TrError::Other(m);
        let gw = self.env.gateway.as_deref().ok_or_else(|| other("No se conoce la IP del router: escanea primero.".into()))?;
        let args: String = args.iter().map(|(k, v)| format!("<{k}>{}</{k}>", xml_escape(v))).collect();
        let mut req = Request::new("POST", format!("http://{gw}:49000{path}"))
            .header("Content-Type", "text/xml; charset=\"utf-8\"")
            .header("SOAPAction", format!("{service}#{action}"));
        req.body = Some(crate::upnp::soap_body(service, action, &args));
        let send = |r: &Request| (self.send)(r).map_err(|e| other(format!("No se puede contactar con el Fritz!Box: {e}")));
        let mut resp: Response = send(&req)?;
        if resp.status == 401 {
            let cnonce = format!("{:016x}", rand::random::<u64>());
            let auth = resp
                .header_all("www-authenticate")
                .into_iter()
                .find_map(|c| digest_header(c, "POST", path, &self.login, &cnonce))
                .ok_or_else(|| other("El Fritz!Box pide un tipo de autenticación que WifiQuién no conoce.".into()))?;
            resp = send(&req.clone().header("Authorization", auth))?;
        }
        if resp.status == 401 {
            return Err(other("El Fritz!Box rechaza el usuario o la contraseña.".into()));
        }
        if xml_value(&resp.body, "Fault").is_some() {
            return Err(TrError::Fault(xml_value(&resp.body, "errorDescription").unwrap_or_else(|| "error SOAP".into())));
        }
        if resp.status != 200 {
            return Err(other(format!("El Fritz!Box devolvió {} (¿está activado TR-064?).", resp.status)));
        }
        Ok(resp.body)
    }

    fn ip_for(&self, mac: &str) -> Result<String, TrError> {
        let xml = self.call(HOSTS, "GetSpecificHostEntry", &[("NewMACAddress", &norm(mac))])?;
        xml_value(&xml, "NewIPAddress")
            .filter(|ip| !ip.is_empty())
            .ok_or_else(|| TrError::Fault("no conoce la IP de ese aparato (¿está conectado?).".into()))
    }

    fn set(&self, mac: &str, blocked: bool) -> ApiResult<()> {
        let ip = self.ip_for(mac)?;
        self.call(HOSTFILTER, "DisallowWANAccessByIP", &[("NewIPv4Address", &ip), ("NewDisallow", if blocked { "1" } else { "0" })])?;
        Ok(())
    }

    fn is_blocked(&self, mac: &str) -> ApiResult<bool> {
        let ask = || {
            let ip = self.ip_for(mac)?;
            let xml = self.call(HOSTFILTER, "GetWANAccessByIP", &[("NewIPv4Address", &ip)])?;
            Ok(xml_value(&xml, "NewDisallow").as_deref() == Some("1") || xml_value(&xml, "NewWANAccess").as_deref() == Some("denied"))
        };
        match ask() {
            Err(TrError::Fault(_)) => Ok(false), // desconocido: no se da por bloqueado
            r => r.map_err(String::from),
        }
    }
}

impl RouterAdapter for FritzBox {
    fn name(&self) -> &str {
        "Fritz!Box (experimental)"
    }
    fn env(&self) -> &Environment {
        &self.env
    }
    fn default_scope(&self) -> &'static str {
        SCOPE_INTERNET
    }
    fn tested(&self) -> bool {
        false
    }
    fn capabilities(&self) -> BTreeSet<&'static str> {
        let mut c = base_capabilities(&self.env);
        if !self.login.password.is_empty() {
            c.extend([ACCESS, PAUSE]);
        }
        c
    }
    fn scopes(&self) -> Vec<&'static str> {
        if self.supports(ACCESS) { vec![SCOPE_INTERNET, SCOPE_PAUSE] } else { vec![] }
    }
    fn block(&self, mac: &str, _: &str, _: Option<u32>, _: &str) -> ApiResult<()> {
        self.set(mac, true)?;
        self.candidates.lock().unwrap().insert(norm(mac));
        Ok(())
    }
    fn unblock(&self, mac: &str) -> ApiResult<()> {
        self.set(mac, false)
    }
    fn blocked(&self) -> ApiResult<Vec<String>> {
        let candidates = self.candidates.lock().unwrap().clone();
        if candidates.is_empty() {
            // sin nada que preguntar, al menos se comprueba que las credenciales valen
            return match self.call(HOSTS, "GetHostNumberOfEntries", &[]) {
                Err(TrError::Other(m)) => Err(m),
                _ => Ok(vec![]),
            };
        }
        let mut out = vec![];
        for mac in candidates {
            if self.is_blocked(&mac)? {
                out.push(mac);
            }
        }
        Ok(out)
    }
    fn setup_notes(&self) -> Vec<String> {
        notes(&[
            "Activa en el Fritz!Box: Red doméstica → Red → Configuración de red → «Permitir acceso para aplicaciones» (TR-064).",
            "Crea un usuario propio para WifiQuién con permiso de configuración.",
            "El corte va por la IP que tiene el aparato en ese momento; el Fritz!Box lo asocia al aparato.",
        ])
    }
}

// =================================================================== MikroTik (RouterOS REST)
pub struct MikroTik {
    env: Environment,
    login: Login,
    https: bool,
    send: Transport,
}

const COMMENT: &str = "wifiquien:";

impl MikroTik {
    pub fn new(env: Environment, login: Login, https: bool, send: Transport) -> Self {
        Self { env, login, https, send }
    }

    fn call(&self, method: &'static str, path: &str, body: Option<Value>) -> ApiResult<Value> {
        use base64::Engine;
        let gw = self.env.gateway.as_deref().ok_or("No se conoce la IP del router: escanea primero.")?;
        let auth = base64::engine::general_purpose::STANDARD.encode(format!("{}:{}", self.login.user, self.login.password));
        let scheme = if self.https { "https" } else { "http" };
        let mut req = Request::new(method, format!("{scheme}://{gw}/rest{path}")).header("Authorization", format!("Basic {auth}"));
        if let Some(b) = body {
            req = req.json(&b);
        }
        let r = (self.send)(&req).map_err(|e| format!("No se puede contactar con MikroTik: {e}"))?;
        match r.status {
            200..=299 if r.body.trim().is_empty() => Ok(Value::Null),
            200..=299 => serde_json::from_str(&r.body).map_err(|_| "La respuesta de MikroTik no es JSON.".into()),
            401 => Err("MikroTik rechaza el usuario o la contraseña.".into()),
            code => Err(format!("MikroTik devolvió {code}: {}", r.body.chars().take(200).collect::<String>())),
        }
    }

    fn rules(&self) -> ApiResult<Vec<Value>> {
        let v = self.call("GET", "/ip/firewall/filter", None)?;
        let all = v.as_array().cloned().unwrap_or_default();
        Ok(all.into_iter().filter(|r| r["comment"].as_str().is_some_and(|c| c.starts_with(COMMENT))).collect())
    }

    fn mac_of(rule: &Value) -> String {
        norm(rule["src-mac-address"].as_str().unwrap_or(""))
    }
}

impl RouterAdapter for MikroTik {
    fn name(&self) -> &str {
        "MikroTik (experimental)"
    }
    fn env(&self) -> &Environment {
        &self.env
    }
    fn default_scope(&self) -> &'static str {
        SCOPE_INTERNET
    }
    fn tested(&self) -> bool {
        false
    }
    fn capabilities(&self) -> BTreeSet<&'static str> {
        let mut c = base_capabilities(&self.env);
        if self.login.complete() {
            c.extend([ACCESS, PAUSE]);
        }
        c
    }
    fn scopes(&self) -> Vec<&'static str> {
        if self.supports(ACCESS) { vec![SCOPE_INTERNET, SCOPE_PAUSE] } else { vec![] }
    }
    fn block(&self, mac: &str, _: &str, _: Option<u32>, _: &str) -> ApiResult<()> {
        let mac = norm(mac);
        if self.blocked()?.contains(&mac) {
            return Ok(());
        }
        let rule = json!({"chain": "forward", "src-mac-address": mac, "action": "drop", "comment": format!("{COMMENT}{mac}")});
        self.call("PUT", "/ip/firewall/filter", Some(rule)).map(|_| ())
    }
    fn unblock(&self, mac: &str) -> ApiResult<()> {
        let mac = norm(mac);
        for r in self.rules()?.iter().filter(|r| Self::mac_of(r) == mac) {
            if let Some(id) = r[".id"].as_str() {
                self.call("DELETE", &format!("/ip/firewall/filter/{id}"), None)?;
            }
        }
        Ok(())
    }
    fn blocked(&self) -> ApiResult<Vec<String>> {
        let on = |r: &&Value| r["action"] == "drop" && r["disabled"] != "true" && r["disabled"] != true;
        Ok(self.rules()?.iter().filter(on).map(Self::mac_of).collect())
    }
    fn setup_notes(&self) -> Vec<String> {
        notes(&[
            "Necesita RouterOS 7.1 o superior con el servicio www-ssl (o www) activo.",
            "Usa un usuario propio con permisos read, write y rest-api.",
            "La regla se añade al final: si tienes una regla que acepta todo el tráfico de la LAN antes, muévela o la de \
             WifiQuién no tendrá efecto. WifiQuién comprueba que la regla existe, no su posición.",
        ])
    }
}

// =================================================================== UniFi Network
pub struct UniFi {
    env: Environment,
    login: Login,
    base: String,
    site: String,
    unifi_os: bool,
    send: Transport,
    session: Mutex<Option<(BTreeMap<String, String>, String)>>,
}

impl UniFi {
    pub fn new(env: Environment, login: Login, o: &ApiOptions, send: Transport) -> Self {
        let base = match o.url.trim().trim_end_matches('/') {
            "" => format!("https://{}", env.gateway.as_deref().unwrap_or("")),
            u => u.to_string(),
        };
        let site: String = o.site.chars().filter(|c| c.is_ascii_alphanumeric() || "_-".contains(*c)).collect();
        let site = if site.is_empty() { "default".into() } else { site };
        Self { env, login, base, site, unifi_os: o.unifi_os, send, session: Mutex::new(None) }
    }

    fn request(&self, method: &'static str, path: &str, body: Option<Value>) -> ApiResult<Value> {
        let mut session = self.session.lock().unwrap();
        if session.is_none() {
            let login = if self.unifi_os { "/api/auth/login" } else { "/api/login" };
            let body = json!({"username": self.login.user, "password": self.login.password});
            let mut fresh = Default::default();
            self.exchange(&mut fresh, "POST", login, Some(body))?;
            *session = Some(fresh);
        }
        self.exchange(session.as_mut().unwrap(), method, path, body)
    }

    fn exchange(
        &self,
        (cookies, csrf): &mut (BTreeMap<String, String>, String),
        method: &'static str,
        path: &str,
        body: Option<Value>,
    ) -> ApiResult<Value> {
        let mut req = Request::new(method, format!("{}{path}", self.base));
        if !cookies.is_empty() {
            req = req.header("Cookie", cookies.iter().map(|(k, v)| format!("{k}={v}")).collect::<Vec<_>>().join("; "));
        }
        if !csrf.is_empty() {
            req = req.header("X-CSRF-Token", csrf.clone());
        }
        if let Some(b) = body {
            req = req.json(&b);
        }
        let r = (self.send)(&req).map_err(|e| format!("No se puede contactar con UniFi: {e}"))?;
        match r.status {
            200..=299 => {}
            401 | 403 => return Err("UniFi rechaza el usuario o la contraseña.".into()),
            code => return Err(format!("UniFi devolvió {code}.")),
        }
        for c in r.header_all("set-cookie") {
            if let Some((k, v)) = c.split(';').next().and_then(|kv| kv.split_once('=')) {
                cookies.insert(k.trim().into(), v.trim().into());
            }
        }
        if let Some(t) = r.header("x-csrf-token") {
            *csrf = t;
        }
        let v: Value = serde_json::from_str(&r.body).unwrap_or_else(|_| json!({}));
        match v["meta"]["rc"].as_str() {
            None | Some("ok") => Ok(v),
            Some(_) => Err(format!("UniFi: {}", v["meta"]["msg"].as_str().unwrap_or("error"))),
        }
    }

    fn path(&self, rest: &str) -> String {
        format!("{}/api/s/{}/{rest}", if self.unifi_os { "/proxy/network" } else { "" }, self.site)
    }

    fn command(&self, cmd: &str, mac: &str) -> ApiResult<()> {
        let body = json!({"cmd": cmd, "mac": norm(mac).to_lowercase()});
        self.request("POST", &self.path("cmd/stamgr"), Some(body)).map(|_| ())
    }
}

impl RouterAdapter for UniFi {
    fn name(&self) -> &str {
        "UniFi (experimental)"
    }
    fn env(&self) -> &Environment {
        &self.env
    }
    fn tested(&self) -> bool {
        false
    }
    fn capabilities(&self) -> BTreeSet<&'static str> {
        let mut c = base_capabilities(&self.env);
        if self.login.complete() {
            c.extend([ACCESS, DISCONNECT, DISCOVERY]);
        }
        c
    }
    fn scopes(&self) -> Vec<&'static str> {
        if self.supports(ACCESS) { vec![SCOPE_WIFI] } else { vec![] }
    }
    fn block(&self, mac: &str, _: &str, _: Option<u32>, _: &str) -> ApiResult<()> {
        self.command("block-sta", mac)
    }
    fn unblock(&self, mac: &str) -> ApiResult<()> {
        self.command("unblock-sta", mac)
    }
    /// `kick-sta`: la controladora desconecta al cliente una vez; puede volver a conectarse.
    fn disconnect(&self, mac: &str) -> ApiResult<()> {
        self.command("kick-sta", mac)
    }
    fn clients(&self) -> ApiResult<Vec<RouterClient>> {
        let r = self.request("GET", &self.path("stat/sta"), None)?;
        let text = |c: &Value, k: &str| c[k].as_str().map(String::from);
        Ok(r["data"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|c| {
                Some(RouterClient {
                    mac: norm(c["mac"].as_str()?),
                    ip: text(c, "ip"),
                    name: text(c, "hostname").or_else(|| text(c, "name")),
                    band: text(c, "radio"),
                })
            })
            .collect())
    }
    fn blocked(&self) -> ApiResult<Vec<String>> {
        let r = self.request("GET", &self.path("rest/user"), None)?;
        let users = r["data"].as_array().cloned().unwrap_or_default();
        Ok(users.iter().filter(|u| u["blocked"] == true).filter_map(|u| u["mac"].as_str().map(norm)).collect())
    }
    fn setup_notes(&self) -> Vec<String> {
        notes(&[
            "Usa una cuenta local de la controladora (no la de ui.com) con permisos de administración del sitio.",
            "El bloqueo de UniFi impide que el aparato se conecte a los puntos de acceso UniFi. Un aparato por cable no queda \
             bloqueado.",
            "Si la controladora usa un certificado propio, marca «certificado propio» sabiendo que no se verifica su identidad \
             (solo en tu red local).",
        ])
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::routers::tests::env;
    use std::sync::Arc;

    const MAC: &str = "AA:00:00:00:00:20";

    fn login() -> Login {
        Login { user: "wq".into(), password: "clave".into() }
    }
    fn ok(body: impl Into<String>) -> Result<Response, String> {
        Ok(Response { status: 200, body: body.into(), ..Default::default() })
    }
    type Log = Arc<Mutex<Vec<Request>>>;

    #[test]
    fn digest_matches_rfc_example() {
        let l = Login { user: "Mufasa".into(), password: "Circle Of Life".into() };
        let h = digest_header(
            "Digest realm=\"testrealm@host.com\", qop=\"auth,auth-int\", nonce=\"dcd98b7102dd2f0e8b11d0f600bfb0c093\", \
             opaque=\"5ccc069c403ebaf9f0171e9517f40e41\"",
            "GET",
            "/dir/index.html",
            &l,
            "0a4f113b",
        )
        .unwrap();
        assert!(h.contains("response=\"6629fae49393a05397450978507c4ef1\""), "{h}");
        assert!(digest_header("Basic realm=\"x\"", "GET", "/", &l, "a").is_none());
        assert!(digest_header("ñ", "GET", "/", &l, "a").is_none());
    }

    #[test]
    fn fritz_blocks_by_ip_with_digest() {
        let log: Log = Default::default();
        let blocked = Arc::new(Mutex::new(false));
        let (l, b) = (log.clone(), blocked.clone());
        let send: Transport = Arc::new(move |r: &Request| {
            l.lock().unwrap().push(r.clone());
            if !r.headers.iter().any(|(k, _)| k == "Authorization") {
                let h = ("WWW-Authenticate".to_string(), "Digest realm=\"F!Box\", nonce=\"N\", algorithm=MD5, qop=\"auth\"".into());
                return Ok(Response { status: 401, headers: vec![h], body: String::new() });
            }
            let body = r.body.clone().unwrap();
            if body.contains("GetSpecificHostEntry") {
                return if body.contains(MAC) {
                    ok("<s:Body><u:R><NewIPAddress>192.168.50.20</NewIPAddress></u:R></s:Body>")
                } else {
                    Ok(Response { status: 500, body: "<s:Fault><errorDescription>NoSuchEntryInArray</errorDescription></s:Fault>".into(), ..Default::default() })
                };
            }
            if body.contains("DisallowWANAccessByIP") {
                *b.lock().unwrap() = body.contains("<NewDisallow>1<");
            }
            ok(format!("<NewDisallow>{}</NewDisallow>", *b.lock().unwrap() as u8))
        });
        let a = FritzBox::new(env("AVM", ""), login(), BTreeSet::new(), send);
        assert!(a.supports(ACCESS) && !a.tested());
        assert_eq!(a.blocked().unwrap(), Vec::<String>::new());
        a.block("aa-00-00-00-00-20", SCOPE_INTERNET, None, "").unwrap();
        let last = log.lock().unwrap().last().unwrap().clone();
        assert_eq!(last.url, "http://192.168.50.1:49000/upnp/control/x_hostfilter");
        assert_eq!(a.blocked().unwrap(), [MAC]);
        a.unblock(MAC).unwrap();
        assert!(a.blocked().unwrap().is_empty());
        assert!(!a.is_blocked("AA:00:00:00:00:99").unwrap());
        assert!(a.block("AA:00:00:00:00:99", SCOPE_INTERNET, None, "").unwrap_err().contains("NoSuchEntryInArray"));
        // sin conexión no se dice «no está bloqueado»: es un error
        let down = FritzBox::new(env("AVM", ""), login(), [MAC.to_string()].into(), Arc::new(|_: &Request| Err("sin ruta".into())));
        assert!(down.blocked().is_err());
    }

    #[test]
    fn mikrotik_is_idempotent_and_only_touches_its_rules() {
        let rules = Arc::new(Mutex::new(vec![json!({".id": "*1", "chain": "input", "action": "accept"})]));
        let store = rules.clone();
        let send: Transport = Arc::new(move |r: &Request| {
            let mut rules = store.lock().unwrap();
            match r.method {
                "GET" => ok(Value::Array(rules.clone()).to_string()),
                "PUT" => {
                    let mut v: Value = serde_json::from_str(r.body.as_ref().unwrap()).unwrap();
                    v[".id"] = format!("*{}", rules.len() + 1).into();
                    v["disabled"] = "false".into();
                    rules.push(v);
                    ok("{}")
                }
                _ => {
                    let id = r.url.rsplit('/').next().unwrap().to_string();
                    rules.retain(|x| x[".id"] != id.as_str());
                    ok("")
                }
            }
        });
        let a = MikroTik::new(env("MikroTik", ""), login(), true, send);
        a.block(MAC, SCOPE_INTERNET, None, "").unwrap();
        a.block(MAC, SCOPE_INTERNET, None, "").unwrap();
        assert_eq!(rules.lock().unwrap().len(), 2);
        assert_eq!(a.blocked().unwrap(), [MAC]);
        rules.lock().unwrap()[1]["disabled"] = "true".into();
        assert!(a.blocked().unwrap().is_empty(), "una regla desactivada no bloquea");
        a.unblock(MAC).unwrap();
        assert_eq!(rules.lock().unwrap().len(), 1, "la regla ajena sigue");
    }

    #[test]
    fn unifi_session_and_commands() {
        let log: Log = Default::default();
        let l = log.clone();
        let send: Transport = Arc::new(move |r: &Request| {
            l.lock().unwrap().push(r.clone());
            if r.url.ends_with("/login") {
                let h = |k: &str, v: &str| (k.to_string(), v.to_string());
                let headers = vec![h("Set-Cookie", "TOKEN=abc; Path=/"), h("X-CSRF-Token", "csrf1")];
                return Ok(Response { status: 200, headers, body: "{}".into() });
            }
            ok(r#"{"meta":{"rc":"ok"},"data":[{"mac":"aa:00:00:00:00:20","blocked":true},{"mac":"aa:00:00:00:00:21"}]}"#)
        });
        let a = UniFi::new(env("Ubiquiti", ""), login(), &ApiOptions { site: "de/fault".into(), ..Default::default() }, send);
        a.disconnect(MAC).unwrap();
        assert_eq!(a.blocked().unwrap(), [MAC]);
        let l = log.lock().unwrap();
        assert_eq!(l.len(), 3, "inicia sesión una sola vez");
        assert_eq!(l[0].url, "https://192.168.50.1/api/auth/login");
        assert_eq!(l[1].url, "https://192.168.50.1/proxy/network/api/s/default/cmd/stamgr");
        assert!(l[1].headers.contains(&("Cookie".into(), "TOKEN=abc".into())));
        assert!(l[1].headers.contains(&("X-CSRF-Token".into(), "csrf1".into())));
        let body: Value = serde_json::from_str(l[1].body.as_ref().unwrap()).unwrap();
        assert_eq!(body, json!({"cmd": "kick-sta", "mac": "aa:00:00:00:00:20"}));
    }

    #[test]
    fn openwrt_rules_and_disconnect() {
        let log: Log = Default::default();
        let rules = Arc::new(Mutex::new(serde_json::Map::new()));
        let (l, rs) = (log.clone(), rules.clone());
        let send: Transport = Arc::new(move |r: &Request| {
            l.lock().unwrap().push(r.clone());
            let p: Value = serde_json::from_str(r.body.as_ref().unwrap()).unwrap();
            if p["method"] == "list" {
                return ok(r#"{"result":{"hostapd.wlan0":{},"hostapd.wlan1":{}}}"#);
            }
            let (obj, method, args) = (p["params"][1].as_str().unwrap(), p["params"][2].as_str().unwrap(), &p["params"][3]);
            let mut rs = rs.lock().unwrap();
            let data = match (obj, method) {
                ("session", _) => json!({"ubus_rpc_session": "S"}),
                ("uci", "get") => json!({"values": rs.clone()}),
                ("uci", "add") => {
                    rs.insert("cfg1".into(), args["values"].clone());
                    json!({"section": "cfg1"})
                }
                ("uci", "delete") => {
                    rs.remove(args["section"].as_str().unwrap());
                    json!({})
                }
                _ => json!({}),
            };
            ok(json!({"result": [0, data]}).to_string())
        });
        let a = OpenWrt::new(env("OpenWrt", ""), login(), send);
        a.block(MAC, SCOPE_INTERNET, None, "").unwrap();
        assert_eq!(a.blocked().unwrap(), [MAC]);
        assert_eq!(rules.lock().unwrap()["cfg1"]["name"], "wifiquien_aa0000000020");
        a.unblock(MAC).unwrap();
        assert!(a.blocked().unwrap().is_empty());
        a.disconnect(MAC).unwrap();
        let kicks: Vec<Value> = log
            .lock()
            .unwrap()
            .iter()
            .map(|r| serde_json::from_str::<Value>(r.body.as_ref().unwrap()).unwrap())
            .filter(|p| p["params"][2] == "del_client")
            .collect();
        assert_eq!(kicks.len(), 2);
        assert_eq!(kicks[0]["params"][3]["ban_time"], 0, "sin bloqueo");
    }

    #[test]
    fn without_credentials_only_the_guide() {
        for b in ["openwrt", "fritzbox", "mikrotik", "unifi"] {
            let empty = Login { user: String::new(), password: String::new() };
            let a = build(b, env("", ""), empty, ApiOptions::default(), BTreeSet::new()).unwrap();
            assert!(!a.supports(ACCESS) && a.scopes().is_empty(), "{b}");
            assert_eq!(a.guided_scopes(), [SCOPE_WIFI]);
            assert!(!a.setup_notes().is_empty());
        }
        assert!(build("router", env("", ""), login(), ApiOptions::default(), BTreeSet::new()).is_none());
        // opciones guardadas por la 0.9.1, con campos de menos
        let o: ApiOptions = serde_json::from_str(r#"{"https": false}"#).unwrap();
        assert!(!o.https && o.unifi_os && o.site == "default");
    }
}
