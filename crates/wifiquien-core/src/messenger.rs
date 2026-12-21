//! Avisos voluntarios entre aparatos de tu red mediante un agente WifiQuién.
//!
//! No se puede «mandar un texto a una IP» sin nada que lo reciba. El aparato que recibe tiene que tener el
//! agente encendido, y es él quien decide: puede apagarlo o activar «No molestar», solo acepta a los
//! remitentes emparejados con un código de 6 cifras que él enseña durante 5 minutos, y puede revocarlos.
//!
//! Protocolo (HTTP + JSON, puerto 8791, solo red local), compatible con la 0.9.0 y la 0.9.1:
//! `GET /hello` (sin autenticar), `POST /pair` {code, sender_id, sender_name} → {token}, `POST /message` y
//! `GET /reply/<id>`, estos dos firmados con HMAC-SHA256(token, "MÉTODO\nRUTA\nTIEMPO\nNONCE\nCUERPO").
//! El token no vuelve a viajar tras el emparejamiento, el reloj no puede diferir más de 2 minutos y cada nonce
//! vale una vez. El contenido va autenticado pero NO cifrado: no hay que mandar secretos por aquí.

use std::collections::{BTreeMap, HashMap};
use std::net::IpAddr;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use base64::Engine as _;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use hmac::{Hmac, Mac};
use rand::Rng;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::Sha256;

use crate::http::{Request, Transport, transport};
use crate::httpd::{Answer, Req, Server};
use crate::secret;
use crate::util::now_iso;

pub const PORT: u16 = 8791;
pub const MAX_TEXT: usize = 1000;
pub const MAX_TITLE: usize = 120;
const PROTO: u32 = 1;
const MAX_BODY: usize = 8192;
const MAX_INBOX: usize = 500;
const CLOCK_SKEW: f64 = 120.0;
const PAIR_SECONDS: f64 = 300.0;
const PAIR_MAX_TRIES: u32 = 5;
const RATE_PER_MIN: usize = 10;

pub const ADMIN: &str = "administracion";
pub const AUTH: &str = "autorizacion";
pub const DISCONNECT: &str = "desconexion";
pub const KINDS: [(&str, &str); 5] = [
    ("texto", "Mensaje de texto"),
    ("mantenimiento", "Aviso de mantenimiento"),
    (ADMIN, "Notificación de administración"),
    (AUTH, "Solicitud de autorización"),
    (DISCONNECT, "Desconexión programada"),
];
const PENDING: &str = "pendiente";

pub fn kind_label(kind: &str) -> &str {
    KINDS.iter().find(|(k, _)| *k == kind).map_or(kind, |(_, l)| l)
}

fn clock() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64())
}

fn random_hex(bytes: usize) -> String {
    let mut rng = rand::rng();
    (0..bytes).map(|_| format!("{:02x}", rng.random::<u8>())).collect()
}

fn cut(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

fn mac(token: &str, method: &str, path: &str, ts: &str, nonce: &str, body: &[u8]) -> Hmac<Sha256> {
    let mut m = Hmac::<Sha256>::new_from_slice(token.as_bytes()).expect("HMAC admite cualquier longitud");
    m.update(format!("{method}\n{path}\n{ts}\n{nonce}\n").as_bytes());
    m.update(body);
    m
}

pub fn sign(token: &str, method: &str, path: &str, ts: &str, nonce: &str, body: &[u8]) -> String {
    mac(token, method, path, ts, nonce, body).finalize().into_bytes().iter().map(|b| format!("{b:02x}")).collect()
}

fn unhex(s: &str) -> Option<Vec<u8>> {
    if !s.is_ascii() || !s.len().is_multiple_of(2) {
        return None;
    }
    (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).ok()).collect()
}

/// Solo red local: direcciones privadas, de enlace local o de este equipo.
pub fn peer_allowed(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(a) => a.is_private() || a.is_loopback() || a.is_link_local(),
        IpAddr::V6(a) => match a.to_ipv4_mapped() {
            Some(v4) => peer_allowed(v4.into()),
            None => a.is_loopback() || a.is_unique_local() || a.is_unicast_link_local(),
        },
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct Message {
    pub id: String,
    pub kind: String,
    pub title: String,
    pub text: String,
    pub sender_id: String,
    pub sender_name: String,
    pub at: String,
    /// Para las desconexiones programadas: cuándo.
    pub when: Option<String>,
    /// Para las solicitudes de autorización: pendiente, aceptada o rechazada.
    pub reply: Option<String>,
}

impl Message {
    pub fn new(kind: &str, title: &str, text: &str, when: Option<&str>) -> Result<Self, String> {
        if !KINDS.iter().any(|(k, _)| *k == kind) {
            return Err(format!("Tipo de aviso no válido: {}", cut(kind, 40)));
        }
        let (title, text) = (title.trim(), text.trim());
        if title.is_empty() && text.is_empty() {
            return Err("El aviso está vacío.".into());
        }
        if title.chars().count() > MAX_TITLE || text.chars().count() > MAX_TEXT {
            return Err(format!("Demasiado largo (título hasta {MAX_TITLE} caracteres y texto hasta {MAX_TEXT})."));
        }
        let when = when.filter(|w| !w.is_empty());
        if kind == DISCONNECT {
            let w = when.ok_or("Indica cuándo será la desconexión.")?;
            let ok = crate::util::parse_iso(w).is_some() || crate::util::parse_iso(&format!("{w}:00")).is_some();
            if !ok {
                return Err("La fecha de la desconexión no es válida.".into());
            }
        }
        Ok(Self {
            id: random_hex(16),
            kind: kind.into(),
            title: title.into(),
            text: text.into(),
            at: now_iso(),
            when: when.map(|w| cut(w, 30)),
            reply: (kind == AUTH).then(|| PENDING.into()),
            ..Default::default()
        })
    }
}

// ================================================================================ receptor
#[derive(Clone)]
struct Sender {
    name: String,
    token: String,
}

/// Cómo se guarda en el disco: el token solo cifrado con DPAPI.
#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
struct Saved {
    muted: bool,
    senders: BTreeMap<String, SavedSender>,
    inbox: Vec<Message>,
}
#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
struct SavedSender {
    name: String,
    token_enc: String,
}

struct Pairing {
    code: String,
    until: f64,
    tries: u32,
}

struct State {
    path: Option<PathBuf>,
    name: String,
    muted: bool,
    senders: BTreeMap<String, Sender>,
    inbox: Vec<Message>,
    pairing: Option<Pairing>,
    nonces: HashMap<String, f64>,
    rate: HashMap<String, Vec<f64>>,
}

type Denied = (u16, String);

fn deny<T>(code: u16, text: &str) -> Result<T, Denied> {
    Err((code, text.into()))
}

impl State {
    fn load(path: Option<PathBuf>, name: &str) -> Self {
        let saved: Saved = path
            .as_ref()
            .and_then(|p| std::fs::read_to_string(p).ok())
            .and_then(|t| serde_json::from_str(&t).ok())
            .unwrap_or_default();
        Self {
            path,
            name: cut(if name.trim().is_empty() { "WifiQuién" } else { name.trim() }, 60),
            muted: saved.muted,
            senders: saved
                .senders
                .into_iter()
                .filter_map(|(id, s)| Some((id, Sender { name: s.name, token: secret::unprotect(&s.token_enc).ok()? })))
                .collect(),
            inbox: saved.inbox,
            pairing: None,
            nonces: HashMap::new(),
            rate: HashMap::new(),
        }
    }

    fn save(&mut self) {
        let extra = self.inbox.len().saturating_sub(MAX_INBOX);
        self.inbox.drain(..extra);
        let Some(path) = &self.path else { return };
        let senders = self
            .senders
            .iter()
            // si el sistema no puede cifrar, el token no se guarda y habrá que emparejar otra vez
            .filter_map(|(id, s)| Some((id.clone(), SavedSender { name: s.name.clone(), token_enc: secret::protect(&s.token).ok()? })))
            .collect();
        let data = Saved { muted: self.muted, senders, inbox: self.inbox.clone() };
        let tmp = path.with_extension("tmp");
        if std::fs::write(&tmp, serde_json::to_string_pretty(&data).unwrap_or_default()).is_ok() {
            let _ = std::fs::rename(&tmp, path);
        }
    }

    fn pair(&mut self, code: &str, id: &str, name: &str, now: f64) -> Result<String, Denied> {
        let Some(p) = self.pairing.as_mut().filter(|p| now <= p.until) else {
            return deny(403, "No hay ningún código de emparejamiento activo en el receptor.");
        };
        let (a, b) = (code.trim().as_bytes(), p.code.as_bytes());
        let same = a.len() == b.len() && a.iter().zip(b).fold(0, |acc, (x, y)| acc | (x ^ y)) == 0;
        if !same {
            p.tries += 1;
            if p.tries >= PAIR_MAX_TRIES {
                self.pairing = None;
            }
            return deny(403, "Código incorrecto.");
        }
        let id = cut(id, 64);
        if id.is_empty() {
            return deny(400, "Falta el identificador del remitente.");
        }
        let mut raw = [0u8; 32];
        rand::rng().fill(&mut raw);
        let token = URL_SAFE_NO_PAD.encode(raw);
        let name = cut(if name.trim().is_empty() { "WifiQuién" } else { name.trim() }, 60);
        self.senders.insert(id, Sender { name, token: token.clone() });
        self.pairing = None; // cada código vale una vez
        self.save();
        Ok(token)
    }

    /// Comprueba la firma y devuelve (id, nombre) del remitente.
    fn verify(&mut self, r: &Req, now: f64) -> Result<(String, String), Denied> {
        let id = r.header("X-WQ-Sender").to_string();
        let Some(s) = self.senders.get(&id).cloned() else { return deny(403, "Remitente no emparejado.") };
        let (ts, nonce) = (r.header("X-WQ-Time"), r.header("X-WQ-Nonce"));
        match ts.parse::<f64>() {
            Ok(t) if (now - t).abs() <= CLOCK_SKEW => {}
            Ok(_) => return deny(403, "La hora de los dos equipos difiere demasiado."),
            Err(_) => return deny(403, "Hora no válida."),
        }
        if nonce.is_empty() || nonce.len() > 64 || self.nonces.contains_key(nonce) {
            return deny(403, "Petición repetida.");
        }
        let sig = unhex(r.header("X-WQ-Sig")).unwrap_or_default();
        if mac(&s.token, &r.method, &r.path, ts, nonce, &r.body).verify_slice(&sig).is_err() {
            return deny(403, "Firma no válida.");
        }
        self.nonces.retain(|_, t| now - *t < 2.0 * CLOCK_SKEW);
        self.nonces.insert(nonce.into(), now);
        Ok((id, s.name))
    }

    fn receive(&mut self, (id, name): (String, String), body: &[u8], now: f64) -> Result<Message, Denied> {
        if self.muted {
            return deny(403, "El receptor tiene activado «No molestar».");
        }
        let recent = self.rate.entry(id.clone()).or_default();
        recent.retain(|t| now - *t < 60.0);
        if recent.len() >= RATE_PER_MIN {
            return deny(429, "Demasiados avisos seguidos: espera un minuto.");
        }
        recent.push(now);
        let v: Value = serde_json::from_slice(body).map_err(|_| (400, "Aviso no válido.".to_string()))?;
        let s = |k: &str| v[k].as_str().unwrap_or("");
        let mut m = Message::new(s("kind"), s("title"), s("text"), v["when"].as_str()).map_err(|e| (400, e))?;
        if !s("id").is_empty() {
            m.id = cut(s("id"), 40);
        }
        (m.sender_id, m.sender_name) = (id, name);
        self.inbox.push(m.clone());
        self.save();
        Ok(m)
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct SenderView {
    pub id: String,
    pub name: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct AgentView {
    pub muted: bool,
    pub senders: Vec<SenderView>,
    /// Los más recientes primero.
    pub inbox: Vec<Message>,
    /// Código de emparejamiento activo y segundos que le quedan.
    pub code: Option<(String, u32)>,
}

/// El agente receptor. Se apaga al soltarlo.
pub struct Agent {
    state: Arc<Mutex<State>>,
    pub port: u16,
    _server: Option<Server>,
}

pub type OnMessage = Box<dyn Fn(&Message) + Send + Sync>;

impl Agent {
    /// `path`: dónde guardar emparejamientos y avisos. `on_message` se llama por cada aviso aceptado.
    pub fn start(path: Option<PathBuf>, name: &str, addr: (&str, u16), on_message: OnMessage) -> Result<Self, String> {
        let state = Arc::new(Mutex::new(State::load(path, name)));
        let shared = state.clone();
        let server = Server::start(addr, MAX_BODY, Arc::new(move |r| handle(&shared, r, &on_message)))
            .map_err(|e| format!("No se pudo abrir el puerto {}: {e}", addr.1))?;
        Ok(Self { state, port: server.port, _server: Some(server) })
    }

    /// Solo lee y cambia lo guardado (remitentes y avisos), sin abrir ningún puerto.
    pub fn offline(path: Option<PathBuf>) -> Self {
        Self { state: Arc::new(Mutex::new(State::load(path, "WifiQuién"))), port: 0, _server: None }
    }

    pub fn view(&self) -> AgentView {
        let s = self.state.lock().unwrap();
        let left = |p: &Pairing| (p.until - clock()).max(0.0) as u32;
        AgentView {
            muted: s.muted,
            senders: s.senders.iter().map(|(id, x)| SenderView { id: id.clone(), name: x.name.clone() }).collect(),
            inbox: s.inbox.iter().rev().take(100).cloned().collect(),
            code: s.pairing.as_ref().map(|p| (p.code.clone(), left(p))).filter(|(_, l)| *l > 0),
        }
    }

    pub fn start_pairing(&self) -> String {
        let code = format!("{:06}", rand::rng().random_range(0..1_000_000));
        self.state.lock().unwrap().pairing = Some(Pairing { code: code.clone(), until: clock() + PAIR_SECONDS, tries: 0 });
        code
    }

    pub fn set_name(&self, name: &str) {
        self.state.lock().unwrap().name = cut(if name.trim().is_empty() { "WifiQuién" } else { name.trim() }, 60);
    }

    pub fn set_muted(&self, on: bool) {
        let mut s = self.state.lock().unwrap();
        s.muted = on;
        s.save();
    }

    pub fn revoke(&self, id: &str) {
        let mut s = self.state.lock().unwrap();
        s.senders.remove(id);
        s.save();
    }

    /// Contesta a una solicitud de autorización pendiente.
    pub fn answer(&self, id: &str, accept: bool) -> bool {
        let mut s = self.state.lock().unwrap();
        let Some(m) = s.inbox.iter_mut().find(|m| m.id == id && m.reply.as_deref() == Some(PENDING)) else { return false };
        m.reply = Some(if accept { "aceptada" } else { "rechazada" }.into());
        s.save();
        true
    }
}

fn handle(state: &Mutex<State>, r: &Req, on_message: &OnMessage) -> Answer {
    if !peer_allowed(r.peer) {
        return (403, json!({"error": "solo red local"}));
    }
    let now = clock();
    let result = match (r.method.as_str(), r.path.as_str()) {
        ("GET", "/hello") => {
            let s = state.lock().unwrap();
            Ok(json!({
                "agent": "WifiQuien", "proto": PROTO, "version": crate::VERSION, "name": s.name, "accepting": !s.muted,
                "pairing": s.pairing.as_ref().is_some_and(|p| now < p.until),
            }))
        }
        ("POST", "/pair") => {
            let v: Value = serde_json::from_slice(&r.body).unwrap_or_default();
            let f = |k: &str| v[k].as_str().unwrap_or("");
            let mut s = state.lock().unwrap();
            let name = s.name.clone();
            s.pair(f("code"), f("sender_id"), f("sender_name"), now).map(|t| json!({"token": t, "name": name}))
        }
        ("POST", "/message") => {
            // el aviso se entrega sin tener bloqueado el estado: la aplicación puede consultar al agente
            let got = {
                let mut s = state.lock().unwrap();
                s.verify(r, now).and_then(|who| s.receive(who, &r.body, now))
            };
            got.map(|m| {
                on_message(&m);
                json!({"status": "entregado", "id": m.id})
            })
        }
        ("GET", p) if p.starts_with("/reply/") => {
            let mut s = state.lock().unwrap();
            s.verify(r, now).map_err(|(_, e)| (401, e)).map(|(id, _)| {
                let m = s.inbox.iter().rev().find(|m| m.id == p[7..] && m.sender_id == id);
                json!({"status": m.map_or("desconocido", |m| m.reply.as_deref().unwrap_or("sin_respuesta"))})
            })
        }
        _ => Err((404, "no existe".into())),
    };
    match result {
        Ok(v) => (200, v),
        Err((code, e)) => (code, json!({"error": e})),
    }
}

// =============================================================================== remitente
#[derive(Debug, Clone, Serialize)]
pub struct AgentInfo {
    pub name: String,
    pub version: String,
    pub accepting: bool,
    pub pairing: bool,
}

/// Lado del que envía.
pub struct Client {
    pub id: String,
    pub name: String,
    pub port: u16,
    transport: Transport,
}

impl Client {
    pub fn new(id: &str, name: &str, port: u16) -> Self {
        Self { id: id.into(), name: cut(name, 60), port, transport: transport(Duration::from_secs(5), false) }
    }

    fn call(&self, ip: &str, method: &'static str, path: &str, body: &str, token: Option<&str>) -> Result<Value, String> {
        let addr: IpAddr = ip.parse().map_err(|_| "La IP no es válida.")?;
        if !peer_allowed(addr) {
            return Err("Solo se pueden enviar avisos a aparatos de tu red local.".into());
        }
        let host = if addr.is_ipv6() { format!("[{addr}]") } else { addr.to_string() };
        let mut req = Request::new(method, format!("http://{host}:{}{path}", self.port)).header("Content-Type", "application/json");
        if let Some(t) = token {
            let (ts, nonce) = ((clock() as u64).to_string(), random_hex(12));
            req = req
                .header("X-WQ-Sender", &self.id)
                .header("X-WQ-Sig", sign(t, method, path, &ts, &nonce, body.as_bytes()))
                .header("X-WQ-Time", ts)
                .header("X-WQ-Nonce", nonce);
        }
        if method == "POST" {
            req.body = Some(body.into());
        }
        let r = (self.transport)(&req).map_err(|_| format!("No hay ningún agente WifiQuién escuchando en {ip}:{}.", self.port))?;
        let v: Value = serde_json::from_str(&r.body).unwrap_or_default();
        if r.status != 200 {
            return Err(v["error"].as_str().map_or_else(|| format!("El agente respondió {}.", r.status), |e| cut(e, 200)));
        }
        Ok(v)
    }

    pub fn hello(&self, ip: &str) -> Result<AgentInfo, String> {
        let v = self.call(ip, "GET", "/hello", "", None)?;
        if v["agent"] != "WifiQuien" {
            return Err("Lo que responde en ese puerto no es un agente WifiQuién.".into());
        }
        Ok(AgentInfo {
            name: cut(v["name"].as_str().unwrap_or(""), 60),
            version: cut(v["version"].as_str().unwrap_or(""), 20),
            accepting: v["accepting"] == true,
            pairing: v["pairing"] == true,
        })
    }

    /// Devuelve el token, que hay que guardar cifrado.
    pub fn pair(&self, ip: &str, code: &str) -> Result<String, String> {
        let body = json!({"code": code, "sender_id": self.id, "sender_name": self.name}).to_string();
        let v = self.call(ip, "POST", "/pair", &body, None)?;
        v["token"].as_str().filter(|t| !t.is_empty()).map(String::from).ok_or_else(|| "El agente no ha devuelto token.".into())
    }

    pub fn send(&self, ip: &str, token: &str, m: &Message) -> Result<(), String> {
        let body = json!({"id": m.id, "kind": m.kind, "title": m.title, "text": m.text, "when": m.when}).to_string();
        self.call(ip, "POST", "/message", &body, Some(token)).map(|_| ())
    }

    pub fn reply(&self, ip: &str, token: &str, msg_id: &str) -> Result<String, String> {
        let v = self.call(ip, "GET", &format!("/reply/{msg_id}"), "", Some(token))?;
        Ok(cut(v["status"].as_str().unwrap_or("desconocido"), 30))
    }
}

/// Identificador estable (aleatorio) y nombre de este equipo como remitente.
pub fn sender_identity(store: &crate::db::Store) -> (String, String) {
    let get = |k: &str| store.get_setting(k).ok().flatten().filter(|v| !v.is_empty());
    let id = get("messenger_sender_id").unwrap_or_else(|| {
        let id = random_hex(16);
        let _ = store.set_setting("messenger_sender_id", &id);
        id
    });
    let name = get("messenger_sender_name").or_else(|| dns_lookup::get_hostname().ok()).unwrap_or_else(|| "WifiQuién".into());
    (id, cut(&name, 60))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicUsize, Ordering};

    const LO: &str = "127.0.0.1";

    #[test]
    fn signature_matches_python() {
        // hmac.new(b"tok", b"POST\n/message\n1700000000\nabc\n{}", sha256).hexdigest()
        assert_eq!(sign("tok", "POST", "/message", "1700000000", "abc", b"{}"), SIGNED_BY_PYTHON);
    }
    const SIGNED_BY_PYTHON: &str = "3700204a0b48dd5737fe13c1dc915fb3e0da86175f3eb0ada41761d8f096ef5d";

    #[test]
    fn only_local_peers() {
        for (ip, ok) in [("192.168.50.4", true), ("10.0.0.1", true), ("127.0.0.1", true), ("fe80::1", true), ("fd00::1", true),
                         ("::ffff:192.168.1.1", true), ("8.8.8.8", false), ("2001:4860::1", false), ("::ffff:8.8.8.8", false)] {
            assert_eq!(peer_allowed(ip.parse().unwrap()), ok, "{ip}");
        }
        assert!(Client::new("a", "b", 1).hello("8.8.8.8").unwrap_err().contains("red local"));
    }

    #[test]
    fn validates_messages() {
        assert!(Message::new("raro", "a", "b", None).is_err() && Message::new("texto", " ", "", None).is_err());
        assert!(Message::new("texto", "", &"x".repeat(1001), None).is_err());
        assert!(Message::new(DISCONNECT, "a", "b", None).is_err() && Message::new(DISCONNECT, "a", "b", Some("luego")).is_err());
        assert!(Message::new(DISCONNECT, "a", "b", Some("2026-05-10T12:30")).is_ok());
    }

    #[test]
    fn whole_conversation() {
        let dir = std::env::temp_dir().join(format!("wq_agent_{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("agente.json");
        let count = Arc::new(AtomicUsize::new(0));
        let start = || {
            let c = count.clone();
            Agent::start(Some(path.clone()), "Portátil", (LO, 0), Box::new(move |_| { c.fetch_add(1, Ordering::SeqCst); })).unwrap()
        };
        let agent = start();
        let cli = Client::new("emisor", "Sobremesa", agent.port);
        assert!(cli.hello(LO).unwrap().accepting);
        assert!(cli.pair(LO, "000000").unwrap_err().contains("código"));
        let code = agent.start_pairing();
        let wrong = if code == "111111" { "222222" } else { "111111" };
        assert!(cli.pair(LO, wrong).unwrap_err().contains("incorrecto"));
        let token = cli.pair(LO, &code).unwrap();
        assert!(cli.pair(LO, &code).is_err(), "cada código vale una vez");

        let m = Message::new(AUTH, "¿Puedo?", "Ver la ñ", None).unwrap();
        cli.send(LO, &token, &m).unwrap();
        assert_eq!(count.load(Ordering::SeqCst), 1);
        assert_eq!(cli.reply(LO, &token, &m.id).unwrap(), "pendiente");
        assert!(agent.answer(&m.id, true) && !agent.answer(&m.id, false));
        assert_eq!(cli.reply(LO, &token, &m.id).unwrap(), "aceptada");
        assert!(cli.send(LO, "otro", &m).unwrap_err().contains("Firma"));
        assert!(Client::new("x", "x", agent.port).send(LO, &token, &m).unwrap_err().contains("emparejado"));

        agent.set_muted(true);
        assert!(cli.send(LO, &token, &m).unwrap_err().contains("No molestar"));
        agent.set_muted(false);
        for _ in 0..9 {
            cli.send(LO, &token, &m).unwrap();
        }
        assert!(cli.send(LO, &token, &m).unwrap_err().contains("Demasiados"));
        drop(agent);

        let raw = std::fs::read_to_string(&path).unwrap();
        assert!(!raw.contains(&token), "el token nunca se guarda en claro");
        if cfg!(windows) {
            let agent = start();
            assert_eq!((agent.view().senders.len(), agent.view().inbox.len()), (1, 10));
            agent.revoke("emisor");
            assert!(Client::new("emisor", "x", agent.port).send(LO, &token, &m).is_err());
        }
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn five_wrong_codes_cancel_pairing_and_replays_fail() {
        let mut s = State::load(None, "x");
        s.pairing = Some(Pairing { code: "123456".into(), until: 1000.0, tries: 0 });
        for _ in 0..5 {
            assert!(s.pair("000000", "a", "", 10.0).is_err());
        }
        assert!(s.pair("123456", "a", "", 10.0).is_err());
        s.senders.insert("a".into(), Sender { name: "A".into(), token: "t".into() });
        let req = |ts: &str, nonce: &str| Req {
            peer: LO.parse().unwrap(),
            method: "GET".into(),
            path: "/reply/1".into(),
            headers: vec![("X-WQ-Sender".into(), "a".into()), ("X-WQ-Time".into(), ts.into()), ("X-WQ-Nonce".into(), nonce.into()),
                          ("X-WQ-Sig".into(), sign("t", "GET", "/reply/1", ts, nonce, b""))],
            body: vec![],
        };
        assert!(s.verify(&req("1000", "n"), 1010.0).is_ok());
        assert!(s.verify(&req("1000", "n"), 1010.0).unwrap_err().1.contains("repetida"));
        assert!(s.verify(&req("1000", "m"), 1200.0).unwrap_err().1.contains("hora"));
        assert!(s.verify(&req("NaN", "z"), 1000.0).is_err());
    }
}
