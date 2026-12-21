//! Avisos entre equipos: el agente que los recibe y la pestaña Mensajes de cada aparato.

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, State};
use wifiquien_core::db::{SentMessage, Store, StoredDevice};
use wifiquien_core::messenger::{self, Agent, AgentInfo, AgentView, Client, Message, PORT};
use wifiquien_core::{paths, secret};

use crate::control::{Ctx, job};
use crate::{AppState, CmdResult, err};

// ------------------------------------------------------------------ receptor
fn received(app: &AppHandle, m: &Message) {
    let who = if m.sender_name.is_empty() { "WifiQuién" } else { &m.sender_name };
    let when = m.when.as_deref().map(|w| format!(" ({})", w.replace('T', " "))).unwrap_or_default();
    let sep = if m.title.is_empty() || m.text.is_empty() { "" } else { ": " };
    let body: String = format!("{}{sep}{}{when}", m.title, m.text).chars().take(250).collect();
    crate::notify(app, &format!("{} · {who}", messenger::kind_label(&m.kind)), &body);
    if m.kind == messenger::AUTH {
        crate::tray::show(app); // necesita una respuesta
    }
    let _ = app.emit("agent-message", m);
}

/// El agente es de este equipo: sus ajustes no cambian en el laboratorio.
fn real_store() -> CmdResult<Store> {
    Store::open(None).map_err(err)
}

pub fn start(app: &AppHandle) -> CmdResult<()> {
    let state = app.state::<AppState>();
    let mut agent = state.agent.lock().unwrap();
    if agent.is_some() {
        return Ok(());
    }
    let name = real_store()?.get_setting("agent_name").map_err(err)?.unwrap_or_default();
    let handle = app.clone();
    let path = paths::data_dir().join("agente.json");
    *agent = Some(Agent::start(Some(path), &name, ("0.0.0.0", PORT), Box::new(move |m| received(&handle, m)))?);
    Ok(())
}

fn with<T>(state: &AppState, f: impl FnOnce(&Agent) -> T) -> CmdResult<T> {
    state.agent.lock().unwrap().as_ref().map(f).ok_or_else(|| "Primero enciende el agente.".into())
}

/// `None` si el agente está apagado.
#[tauri::command]
pub fn agent_view(state: State<AppState>) -> Option<AgentView> {
    state.agent.lock().unwrap().as_ref().map(Agent::view)
}

#[tauri::command]
pub async fn agent_set(app: AppHandle, on: bool) -> CmdResult<()> {
    tauri::async_runtime::spawn_blocking(move || {
        if on {
            start(&app)?;
        } else {
            app.state::<AppState>().agent.lock().unwrap().take();
        }
        real_store()?.set_setting("agent_enabled", if on { "1" } else { "0" }).map_err(err)
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub fn agent_name(state: State<AppState>, name: String) -> CmdResult<()> {
    let name: String = name.trim().chars().take(60).collect();
    real_store()?.set_setting("agent_name", &name).map_err(err)?;
    let _ = with(&state, |a| a.set_name(&name));
    Ok(())
}

#[tauri::command]
pub fn agent_mute(state: State<AppState>, on: bool) -> CmdResult<()> {
    with(&state, |a| a.set_muted(on))
}

#[tauri::command]
pub fn agent_code(state: State<AppState>) -> CmdResult<String> {
    with(&state, Agent::start_pairing)
}

#[tauri::command]
pub fn agent_revoke(state: State<AppState>, id: String) -> CmdResult<()> {
    with(&state, |a| a.revoke(&id))
}

#[tauri::command]
pub fn agent_answer(state: State<AppState>, id: String, accept: bool) -> CmdResult<bool> {
    with(&state, |a| a.answer(&id, accept))
}

// ------------------------------------------------------------------ remitente
struct Target {
    device: StoredDevice,
    ip: String,
    /// MAC o, si no se conoce, la clave del aparato.
    id: String,
    client: Client,
}

impl Target {
    fn new(c: &Ctx, key: &str) -> CmdResult<Self> {
        let device = c.store.device(&c.net, key).map_err(err)?.ok_or("No encuentro ese aparato.")?;
        let (id, name) = messenger::sender_identity(&c.store);
        Ok(Self {
            ip: device.ip.clone().ok_or("Este aparato no tiene IP conocida.")?,
            id: device.mac.clone().unwrap_or_else(|| device.key.clone()).to_uppercase(),
            client: Client::new(&id, &name, PORT),
            device,
        })
    }

    fn token(&self, c: &Ctx) -> Option<String> {
        secret::unprotect(&c.setting(&format!("agent_token:{}", self.id))).ok()
    }

    fn need_token(&self, c: &Ctx) -> CmdResult<String> {
        self.token(c).ok_or_else(|| "Primero empareja este aparato con el código que muestra su agente.".into())
    }

    fn log(&self, c: &Ctx, op: &str, result: &str, detail: &str) {
        let _ = c.store.log_access(&c.net, &self.id, &self.device.display_name(), op, result, detail);
    }
}

#[derive(Serialize)]
pub struct MessageView {
    #[serde(flatten)]
    message: SentMessage,
    kind_label: String,
}

#[derive(Serialize)]
pub struct MessagesView {
    paired: bool,
    kinds: Vec<(&'static str, &'static str)>,
    history: Vec<MessageView>,
}

fn view(c: &Ctx, key: &str) -> CmdResult<MessagesView> {
    let d = c.store.device(&c.net, key).map_err(err)?.ok_or("No encuentro ese aparato.")?;
    let id = d.mac.unwrap_or(d.key).to_uppercase();
    Ok(MessagesView {
        paired: !c.setting(&format!("agent_token:{id}")).is_empty(),
        kinds: messenger::KINDS.to_vec(),
        history: c
            .store
            .messages(&c.net, &id, 100)
            .map_err(err)?
            .into_iter()
            .map(|message| MessageView { kind_label: messenger::kind_label(&message.kind).into(), message })
            .collect(),
    })
}

#[tauri::command]
pub async fn messages_view(app: AppHandle, key: String) -> CmdResult<MessagesView> {
    job(app, move |c| view(c, &key)).await
}

#[tauri::command]
pub async fn message_hello(app: AppHandle, key: String) -> CmdResult<AgentInfo> {
    job(app, move |c| {
        c.real()?;
        let t = Target::new(c, &key)?;
        t.client.hello(&t.ip)
    })
    .await
}

#[tauri::command]
pub async fn message_pair(app: AppHandle, key: String, code: String) -> CmdResult<MessagesView> {
    job(app, move |c| {
        c.real()?;
        let code = code.trim();
        if code.len() != 6 || !code.chars().all(|x| x.is_ascii_digit()) {
            return Err("El código tiene 6 cifras: lo muestra el receptor.".into());
        }
        let t = Target::new(c, &key)?;
        let token = secret::protect(&t.client.pair(&t.ip, code)?)?;
        c.store.set_setting(&format!("agent_token:{}", t.id), &token).map_err(err)?;
        t.log(c, "emparejar", "ok", "");
        view(c, &key)
    })
    .await
}

/// Envía el aviso. Los de administración y las desconexiones piden el PIN, si lo hay.
#[tauri::command]
pub async fn message_send(
    app: AppHandle,
    key: String,
    kind: String,
    title: String,
    text: String,
    when: Option<String>,
) -> CmdResult<MessagesView> {
    job(app, move |c| {
        c.real()?;
        if [messenger::ADMIN, messenger::DISCONNECT].contains(&kind.as_str()) {
            c.admin()?;
        }
        let when = when.filter(|_| kind == messenger::DISCONNECT);
        let m = Message::new(&kind, &title, &text, when.as_deref())?;
        let t = Target::new(c, &key)?;
        let token = t.need_token(c)?;
        let sent = t.client.send(&t.ip, &token, &m);
        let row = SentMessage {
            at: m.at.clone(),
            mac: t.id.clone(),
            name: Some(t.device.display_name()),
            msg_id: m.id.clone(),
            kind: m.kind.clone(),
            title: m.title.clone(),
            text: m.text.clone(),
            due: m.when.clone(),
            status: sent.as_ref().map_or_else(|e| format!("error: {e}"), |_| "entregado".into()),
        };
        c.store.add_message(&c.net, &row).map_err(err)?;
        match &sent {
            Ok(()) => t.log(c, "aviso", "ok", messenger::kind_label(&kind)),
            Err(e) => t.log(c, "aviso", "error", e),
        }
        sent.map_err(|e| format!("No se pudo entregar: {e}"))?;
        view(c, &key)
    })
    .await
}

/// Pregunta al receptor si ya ha contestado a una solicitud de autorización.
#[tauri::command]
pub async fn message_reply(app: AppHandle, key: String, id: String) -> CmdResult<MessagesView> {
    job(app, move |c| {
        c.real()?;
        let t = Target::new(c, &key)?;
        let status = t.client.reply(&t.ip, &t.need_token(c)?, &id)?;
        c.store.set_message_status(&c.net, &id, &status).map_err(err)?;
        view(c, &key)
    })
    .await
}
