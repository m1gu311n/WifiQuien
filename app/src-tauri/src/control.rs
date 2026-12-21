//! Control de acceso, horarios, router y gateway.
//!
//! Hablar con un router puede tardar segundos: estos comandos trabajan fuera del hilo de la ventana y con su
//! propia conexión a la base de datos, para no dejar esperando al resto de la aplicación.

use std::collections::HashMap;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use tauri::{AppHandle, Emitter, Manager};
use wifiquien_core::access::{self, Precheck};
use wifiquien_core::alerts::{self as A, Alert, AlertCenter, NewAlert};
use wifiquien_core::db::{AccessLog, AccessRule, Schedule, Store};
use wifiquien_core::gateway_client::{GatewayClient, UsageReading, parse_usage, usage_metrics, validate_url};
use wifiquien_core::router_apis::{self, ApiOptions, Login};
use wifiquien_core::router_check::{self, Check, RouterFacts};
use wifiquien_core::router_info::{self, RouterInfo};
use wifiquien_core::routers::{self, Action, Environment, GatewayAdapter, Guide, GuidedAdapter, Operation, RouterAdapter, RouterClient};
use wifiquien_core::{schedules, secret};

use crate::{AppState, CmdResult, err, gateway_ip, network};

/// La interfaz reconoce este texto, pide el PIN y repite la acción.
const PIN_REQUIRED: &str = "PIN_REQUIRED";
const LAB: &str = "No disponible en modo laboratorio: la red es inventada. Vuelve a tu red real para usarlo.";
const STATUS_MAX_AGE: Duration = Duration::from_secs(55);

/// Lo último que ha dicho el gateway.
#[derive(Default)]
pub struct GatewayState {
    network: String,
    asked: Option<Instant>,
    status: Option<Value>,
    error: Option<String>,
    usage: Option<(Instant, Vec<UsageReading>)>,
    /// MAC → (bajada, subida) en bit/s del último minuto.
    live: HashMap<String, (f64, f64)>,
}

pub(crate) struct Ctx<'a> {
    pub state: &'a AppState,
    pub store: Store,
    pub net: String,
    pub lab: bool,
}

pub(crate) async fn job<T: Send + 'static>(app: AppHandle, f: impl FnOnce(&Ctx) -> CmdResult<T> + Send + 'static) -> CmdResult<T> {
    tauri::async_runtime::spawn_blocking(move || f(&Ctx::new(&app.state::<AppState>())?)).await.map_err(err)?
}

pub(crate) fn now() -> chrono::NaiveDateTime {
    chrono::Local::now().naive_local()
}

impl<'a> Ctx<'a> {
    pub fn new(state: &'a AppState) -> CmdResult<Self> {
        let path = state.store.lock().unwrap().path.clone();
        let lab = *state.lab.lock().unwrap();
        Ok(Self { state, store: Store::open(Some(&path)).map_err(err)?, net: network(state)?, lab })
    }

    pub fn setting(&self, key: &str) -> String {
        self.store.get_setting(key).ok().flatten().unwrap_or_default()
    }

    /// Las acciones sobre otros aparatos piden el PIN de administración, si el usuario lo ha puesto.
    pub fn admin(&self) -> CmdResult<()> {
        if self.state.admin.lock().unwrap().unlocked(&self.store) { Ok(()) } else { Err(PIN_REQUIRED.into()) }
    }

    pub fn real(&self) -> CmdResult<()> {
        if self.lab { Err(LAB.into()) } else { Ok(()) }
    }

    fn backend(&self) -> CmdResult<String> {
        let b = self.store.network_profile(&self.net).map_err(err)?.control_backend;
        // en el laboratorio solo existe el router guiado
        Ok(b.filter(|b| !self.lab && router_apis::BACKENDS.iter().any(|(id, _)| id == b)).unwrap_or_else(|| "router".into()))
    }

    pub fn router_cache(&self) -> Option<RouterCache> {
        let c: RouterCache = serde_json::from_str(&self.setting("router_cache")).ok()?;
        // la caché de la 0.9.1 no decía de qué red era: vale si el router es el mismo
        let same = match &c.network {
            Some(n) => *n == self.net,
            None => c.facts.gateway.is_some() && c.facts.gateway == gateway_ip(self.state, &self.net),
        };
        (same && !self.lab).then_some(c)
    }

    fn env(&self) -> Environment {
        let info = self.router_cache().map(|c| c.info).unwrap_or_default();
        let gateway = gateway_ip(self.state, &self.net);
        Environment {
            upnp_info: info.manufacturer.is_some() || info.model_name.is_some(),
            wan_counters: self.state.traffic.lock().unwrap().router_prev.is_some(),
            reachable: gateway.is_some(),
            model: info.summary(),
            manufacturer: info.manufacturer,
            gateway,
        }
    }

    fn login(&self, backend: &str) -> (Login, ApiOptions) {
        let enc = self.setting(&format!("{backend}_pass:{}", self.net));
        let login = Login {
            user: self.setting(&format!("{backend}_user:{}", self.net)),
            password: secret::unprotect(&enc).unwrap_or_default(),
        };
        (login, serde_json::from_str(&self.setting(&format!("{backend}_opts:{}", self.net))).unwrap_or_default())
    }

    fn gateway_client(&self) -> CmdResult<GatewayClient> {
        let url = self.store.network_profile(&self.net).map_err(err)?.gateway_url.unwrap_or_default();
        let enc = self.setting(&format!("gateway_token:{}", self.net));
        if url.is_empty() || enc.is_empty() {
            return Err("Falta la dirección o el token del gateway.".into());
        }
        GatewayClient::new(&url, &secret::unprotect(&enc)?)
    }

    /// Estado del gateway, preguntado hace menos de un minuto.
    fn gateway_status(&self, client: &CmdResult<GatewayClient>, force: bool) -> (Option<Value>, Option<String>) {
        {
            let g = self.state.gateway.lock().unwrap();
            if !force && g.network == self.net && g.asked.is_some_and(|t| t.elapsed() < STATUS_MAX_AGE) {
                return (g.status.clone(), g.error.clone());
            }
        }
        let (status, error) = match client.as_ref().map_err(Clone::clone).and_then(|c| c.status()) {
            Ok(s) => (Some(s), None),
            Err(e) => (None, Some(e)),
        };
        let mut g = self.state.gateway.lock().unwrap();
        if g.network != self.net {
            *g = GatewayState { network: self.net.clone(), ..Default::default() };
        }
        (g.asked, g.status, g.error) = (Some(Instant::now()), status.clone(), error.clone());
        (status, error)
    }

    /// El adaptador del método de control elegido para esta red.
    pub fn adapter(&self) -> CmdResult<Box<dyn RouterAdapter>> {
        let (env, backend) = (self.env(), self.backend()?);
        if backend == "gateway" {
            let client = self.gateway_client();
            let (status, _) = self.gateway_status(&client, false);
            return Ok(match client {
                Ok(c) => Box::new(GatewayAdapter::new(env, c, status)),
                Err(_) => Box::new(GuidedAdapter::new(env)),
            });
        }
        if router_apis::is_api(&backend) {
            let (login, opts) = self.login(&backend);
            let rules = self.store.access_rules(&self.net).map_err(err)?.into_iter().map(|r| r.mac);
            let sched = self.store.schedules(&self.net).map_err(err)?.into_iter().map(|s| s.mac);
            if let Some(a) = router_apis::build(&backend, env.clone(), login, opts, rules.chain(sched).collect()) {
                return Ok(a);
            }
        }
        Ok(Box::new(GuidedAdapter::new(env)))
    }

    fn own_macs(&self) -> Vec<String> {
        self.state.local.lock().unwrap().as_ref().and_then(|l| l.mac.clone()).into_iter().collect()
    }

    fn precheck(&self, key: &str, a: &dyn RouterAdapter) -> CmdResult<Precheck> {
        access::precheck(&self.store, &self.net, key, a, &self.own_macs())
    }

    fn device_mac(&self, key: &str, a: &dyn RouterAdapter) -> CmdResult<(String, String)> {
        let d = self.store.device(&self.net, key).map_err(err)?.ok_or("No encuentro ese aparato.")?;
        let mac = d.mac.as_deref().and_then(access::normalize_mac).ok_or("No se conoce la MAC de este aparato.")?;
        if d.is_self || self.own_macs().contains(&mac) || d.is_gateway || a.env().gateway == d.ip && d.ip.is_some() {
            return Err("Este equipo y el router están protegidos.".into());
        }
        Ok((mac, d.display_name()))
    }
}

// ------------------------------------------------------------------ vista general
#[derive(Serialize)]
struct Labeled {
    id: String,
    label: String,
    ok: bool,
}

#[derive(Serialize)]
struct AdapterView {
    name: String,
    tested: bool,
    automatic: bool,
    is_gateway: bool,
    panel_url: Option<String>,
    default_scope: &'static str,
    caps: Vec<Labeled>,
    scopes: Vec<Labeled>,
}

impl AdapterView {
    fn new(a: &dyn RouterAdapter) -> Self {
        let caps = a.capabilities();
        let scopes = if a.scopes().is_empty() { a.guided_scopes() } else { a.scopes() };
        Self {
            name: a.name().into(),
            tested: a.tested(),
            automatic: a.supports(routers::ACCESS),
            is_gateway: a.gateway().is_some(),
            panel_url: a.panel_url(),
            default_scope: a.default_scope(),
            caps: routers::CAPABILITIES
                .iter()
                .map(|(id, label)| Labeled { id: id.to_string(), label: label.to_string(), ok: caps.contains(id) })
                .collect(),
            scopes: scopes.iter().map(|s| Labeled { id: s.to_string(), label: routers::scope_label(s).into(), ok: true }).collect(),
        }
    }
}

#[derive(Serialize)]
struct RuleView {
    #[serde(flatten)]
    rule: AccessRule,
    status_label: String,
    scope_label: String,
}

#[derive(Serialize)]
struct ScheduleView {
    #[serde(flatten)]
    schedule: Schedule,
    scope_label: String,
    text: String,
    action_label: String,
}

#[derive(Serialize)]
pub struct ControlView {
    adapter: AdapterView,
    model: Option<String>,
    rules: Vec<RuleView>,
    log: Vec<AccessLog>,
    schedules: Vec<ScheduleView>,
    where_enforced: &'static str,
}

#[tauri::command]
pub async fn control_view(app: AppHandle) -> CmdResult<ControlView> {
    job(app, |c| {
        let a = c.adapter()?;
        let t = now();
        Ok(ControlView {
            adapter: AdapterView::new(&*a),
            model: a.env().model.clone(),
            rules: c
                .store
                .access_rules(&c.net)
                .map_err(err)?
                .into_iter()
                .map(|rule| RuleView {
                    status_label: access::status_label(&rule.status).into(),
                    scope_label: routers::scope_label(rule.scope.as_deref().unwrap_or(routers::SCOPE_WIFI)).into(),
                    rule,
                })
                .collect(),
            log: c.store.access_log(&c.net, 100).map_err(err)?,
            schedules: c
                .store
                .schedules(&c.net)
                .map_err(err)?
                .into_iter()
                .map(|s| ScheduleView {
                    scope_label: routers::scope_label(&s.kind).into(),
                    text: schedules::describe(&s, t),
                    action_label: schedules::action_label(s.last_action.as_deref()).into(),
                    schedule: s,
                })
                .collect(),
            where_enforced: schedules::where_enforced(&*a),
        })
    })
    .await
}

// ------------------------------------------------------------------ bloqueos
#[derive(Serialize)]
pub struct PrecheckView {
    #[serde(flatten)]
    pre: Precheck,
    name: String,
    adapter: AdapterView,
    guide: Guide,
}

#[tauri::command]
pub async fn control_precheck(app: AppHandle, key: String) -> CmdResult<PrecheckView> {
    job(app, move |c| {
        let a = c.adapter()?;
        let pre = c.precheck(&key, &*a)?;
        Ok(PrecheckView {
            name: pre.device.as_ref().map(|d| d.display_name()).unwrap_or_default(),
            pre,
            adapter: AdapterView::new(&*a),
            guide: a.guide(Action::Block),
        })
    })
    .await
}

#[tauri::command]
pub async fn control_block(
    app: AppHandle,
    key: String,
    reason: String,
    scope: Option<String>,
    minutes: Option<u32>,
) -> CmdResult<String> {
    job(app, move |c| {
        c.admin()?;
        let a = c.adapter()?;
        let pre = c.precheck(&key, &*a)?;
        let status = access::request_block(&c.store, &c.net, &pre, &*a, &reason, scope.as_deref(), minutes, now())?;
        if let Some(d) = &pre.device {
            let mac = d.mac.clone().unwrap_or_default();
            let _ = AlertCenter::new(&c.store).raise(&c.net, NewAlert {
                category: A::CAT_ACCESS,
                severity: A::INFO,
                title: format!("Bloqueo registrado: {}", d.display_name()),
                detail: Some(format!("MAC {mac}")),
                reason: (!reason.trim().is_empty()).then(|| reason.trim().to_string()),
                advice: Some(access::status_label(status).into()),
                device_key: Some(d.key.clone()),
                dedup: Some(format!("access:req:{mac}:{}", wifiquien_core::util::now_iso())),
                ..Default::default()
            });
        }
        Ok(status.to_string())
    })
    .await
}

/// `true` si ya está retirado; `false` si falta quitarlo a mano o el router no lo confirma.
#[tauri::command]
pub async fn control_unblock(app: AppHandle, mac: String) -> CmdResult<bool> {
    job(app, move |c| {
        c.admin()?;
        access::request_unblock(&c.store, &c.net, &mac, &*c.adapter()?)
    })
    .await
}

#[tauri::command]
pub async fn control_applied(app: AppHandle, mac: String) -> CmdResult<()> {
    job(app, move |c| access::confirm_applied(&c.store, &c.net, &mac)).await
}

#[tauri::command]
pub async fn control_removed(app: AppHandle, mac: String) -> CmdResult<()> {
    job(app, move |c| {
        c.admin()?;
        access::confirm_removed(&c.store, &c.net, &mac)
    })
    .await
}

#[tauri::command]
pub async fn control_guide(app: AppHandle, unblock: bool) -> CmdResult<Guide> {
    job(app, move |c| Ok(c.adapter()?.guide(if unblock { Action::Unblock } else { Action::Block }))).await
}

#[derive(Serialize)]
pub struct Lists {
    black: String,
    white: String,
}

#[tauri::command]
pub async fn control_lists(app: AppHandle) -> CmdResult<Lists> {
    job(app, |c| {
        Ok(Lists {
            black: access::blocklist_text(&c.store.access_rules(&c.net).map_err(err)?),
            white: access::allowlist_text(&c.store.devices(&c.net).map_err(err)?),
        })
    })
    .await
}

/// Comprueba los bloqueos y crea una alerta por cada uno que cambie de estado.
fn verify(c: &Ctx) -> CmdResult<Vec<Alert>> {
    if c.store.access_rules(&c.net).map_err(err)?.is_empty() {
        return Ok(vec![]);
    }
    let a = c.adapter()?;
    let changes = access::verify(&c.store, &c.net, Some(&*a), now())?;
    let center = AlertCenter::new(&c.store);
    let mut out = vec![];
    for ch in changes {
        let bad = [access::STILL_SEEN, access::FAILED].contains(&ch.status);
        let alert = center.raise(&c.net, NewAlert {
            category: A::CAT_ACCESS,
            severity: if bad { A::MEDIUM } else { A::INFO },
            title: format!("{}: {}", ch.name, access::status_label(ch.status)),
            detail: Some(format!("MAC {}", ch.mac)),
            reason: Some("Comprobado después de aplicar el bloqueo.".into()),
            advice: Some(
                if bad {
                    "El bloqueo no está funcionando: revisa el filtro del router o cambia la contraseña del wifi."
                } else {
                    "No hace falta hacer nada."
                }
                .into(),
            ),
            dedup: Some(format!("access:{}:{}", ch.mac, ch.status)),
            ..Default::default()
        });
        out.extend(alert.map_err(err)?);
    }
    Ok(out)
}

#[tauri::command]
pub async fn control_verify(app: AppHandle) -> CmdResult<usize> {
    job(app, |c| Ok(verify(c)?.len())).await
}

/// Después de cada escaneo (sin tener bloqueada la base de datos de la ventana).
pub fn after_scan(state: &AppState) -> Vec<Alert> {
    Ctx::new(state).and_then(|c| {
        c.store.ensure_network(&c.net).map_err(err)?;
        verify(&c)
    })
    .unwrap_or_default()
}

/// `kbit` vacío quita el límite. Solo con WifiQuién Gateway.
#[tauri::command]
pub async fn control_limit(app: AppHandle, key: String, kbit: Option<u32>) -> CmdResult<()> {
    job(app, move |c| {
        c.admin()?;
        if kbit.is_some_and(|k| !(64..=1_000_000).contains(&k)) {
            return Err("El límite va de 64 a 1 000 000 kbit/s.".into());
        }
        let a = c.adapter()?;
        let gw = a
            .gateway()
            .filter(|_| a.supports(routers::RATE_LIMIT))
            .ok_or("Limitar la velocidad solo es posible con WifiQuién Gateway conectado.")?;
        let (mac, name) = c.device_mac(&key, &*a)?;
        let r = gw.limit(&mac, kbit, &name)?;
        let ok = r["applied_ok"].as_bool() == Some(true);
        let what = kbit.map_or("Límite quitado.".into(), |k| format!("Límite de {k} kbit/s."));
        let detail = if ok { what } else { r["detail"].as_str().unwrap_or("El gateway no pudo aplicarlo.").to_string() };
        c.store.log_access(&c.net, &mac, &name, "limite", if ok { "aplicado" } else { "error" }, &detail).map_err(err)?;
        if ok { Ok(()) } else { Err(detail) }
    })
    .await
}

// ------------------------------------------------------------------ ficha del aparato
#[derive(Serialize)]
pub struct DeviceControl {
    adapter: AdapterView,
    operations: Vec<Operation>,
    protected: bool,
}

#[tauri::command]
pub async fn device_control(app: AppHandle, key: String) -> CmdResult<DeviceControl> {
    job(app, move |c| {
        let a = c.adapter()?;
        Ok(DeviceControl {
            protected: c.device_mac(&key, &*a).is_err(),
            operations: routers::operations(&*a),
            adapter: AdapterView::new(&*a),
        })
    })
    .await
}

/// Desconexión administrativa por la API del propio router. No bloquea: puede volver a conectarse.
#[tauri::command]
pub async fn device_disconnect(app: AppHandle, key: String) -> CmdResult<()> {
    job(app, move |c| {
        c.real()?;
        c.admin()?;
        let a = c.adapter()?;
        let (mac, name) = c.device_mac(&key, &*a)?;
        let r = a.disconnect(&mac);
        let (result, detail) = match &r {
            Ok(()) => ("ok", a.name()),
            Err(e) => ("error", e.as_str()),
        };
        c.store.log_access(&c.net, &mac, &name, "desconexion", result, detail).map_err(err)?;
        r
    })
    .await
}

#[tauri::command]
pub async fn router_clients(app: AppHandle) -> CmdResult<Vec<RouterClient>> {
    job(app, |c| {
        c.real()?;
        c.adapter()?.clients()
    })
    .await
}

// ------------------------------------------------------------------ horarios
#[derive(Deserialize)]
pub struct NewSchedule {
    key: String,
    name: String,
    kind: String,
    start: String,
    end: String,
    days: String,
    date_from: Option<String>,
    date_to: Option<String>,
}

#[tauri::command]
pub async fn schedule_add(app: AppHandle, schedule: NewSchedule) -> CmdResult<()> {
    let handle = app.clone();
    job(app, move |c| {
        c.admin()?;
        let a = c.adapter()?;
        let (mac, device) = c.device_mac(&schedule.key, &*a)?;
        let date = |d: Option<String>| d.map(|x| x.trim().to_string()).filter(|x| !x.is_empty());
        let name = schedule.name.trim();
        schedules::create(&c.store, &c.net, &*a, Schedule {
            mac,
            name: if name.is_empty() { device } else { name.into() },
            kind: schedule.kind,
            start_time: schedule.start.trim().into(),
            end_time: schedule.end.trim().into(),
            days: schedule.days,
            date_from: date(schedule.date_from),
            date_to: date(schedule.date_to),
            ..Default::default()
        })?;
        run_schedules(&handle, c); // por si la franja ya ha empezado
        Ok(())
    })
    .await
}

#[tauri::command]
pub async fn schedule_enable(app: AppHandle, id: i64, on: bool) -> CmdResult<()> {
    let handle = app.clone();
    job(app, move |c| {
        c.admin()?;
        schedules::set_enabled(&c.store, &c.net, &*c.adapter()?, id, on, now())?;
        run_schedules(&handle, c);
        Ok(())
    })
    .await
}

#[tauri::command]
pub async fn schedule_delete(app: AppHandle, id: i64) -> CmdResult<()> {
    job(app, move |c| {
        c.admin()?;
        schedules::delete(&c.store, &c.net, &*c.adapter()?, id, now())
    })
    .await
}

/// Aplica horarios y vencimientos, y avisa de lo que haya pasado.
fn run_schedules(app: &AppHandle, c: &Ctx) {
    use tauri_plugin_notification::NotificationExt;
    if c.lab {
        return;
    }
    let notes = c
        .adapter()
        .and_then(|a| schedules::tick(&c.store, &c.net, &*a, now()))
        .unwrap_or_else(|e| vec![schedules::Notice { level: "error", text: format!("Error en los horarios: {e}") }]);
    for n in &notes {
        let _ = c.store.add_event(&c.net, "bloqueo", &n.text, "");
        let _ = app.notification().builder().title("Control de acceso").body(&n.text).show();
    }
    if !notes.is_empty() {
        let _ = app.emit("control-changed", ());
    }
}

/// Cada minuto, desde la vigilancia en segundo plano.
pub fn tick(app: &AppHandle) {
    let state = app.state::<AppState>();
    let Ok(c) = Ctx::new(&state) else { return };
    if c.lab {
        return;
    }
    run_schedules(app, &c);
    poll_usage(&c);
}

/// Consumo por aparato, si el gateway lo mide: guarda lo transferido desde la lectura anterior.
fn poll_usage(c: &Ctx) {
    if c.backend().ok().as_deref() != Some("gateway") {
        return;
    }
    let client = c.gateway_client();
    let (status, _) = c.gateway_status(&client, false);
    if !status.is_some_and(|s| s["accounting"].as_bool() == Some(true)) {
        return;
    }
    let Some(cur) = client.ok().and_then(|cl| cl.usage().ok()).map(|v| parse_usage(&v)) else { return };
    let t = Instant::now();
    let prev = c.state.gateway.lock().unwrap().usage.replace((t, cur.clone()));
    let Some((t0, prev)) = prev else { return };
    let rows = usage_metrics(&prev, &cur, (t - t0).as_secs_f64());
    let mut live: HashMap<String, (f64, f64)> = HashMap::new();
    for r in &rows {
        let e = live.entry(r.device_key.clone()).or_default();
        match r.metric.as_str() {
            "bajada_aparato" => e.0 = r.value.unwrap_or(0.0),
            "subida_aparato" => e.1 = r.value.unwrap_or(0.0),
            _ => {}
        }
    }
    c.state.gateway.lock().unwrap().live = live;
    let _ = c.store.add_metrics(&c.net, &rows);
}

#[derive(Serialize)]
pub struct UsageRow {
    key: Option<String>,
    name: String,
    mac: String,
    down: i64,
    up: i64,
    live_down: Option<f64>,
    live_up: Option<f64>,
}

/// Consumo por aparato medido por el gateway. Vacío si no hay gateway: un PC normal no puede saberlo.
#[tauri::command]
pub async fn device_usage(app: AppHandle, hours: f64) -> CmdResult<Vec<UsageRow>> {
    job(app, move |c| {
        let devices = c.store.devices(&c.net).map_err(err)?;
        let live = {
            let g = c.state.gateway.lock().unwrap();
            if g.network == c.net { g.live.clone() } else { HashMap::new() }
        };
        let mut rows: Vec<UsageRow> = c
            .store
            .device_totals(&c.net, hours)
            .map_err(err)?
            .into_iter()
            .map(|(mac, (down, up))| {
                let d = devices.iter().find(|d| d.mac.as_deref().is_some_and(|m| m.eq_ignore_ascii_case(&mac)));
                UsageRow {
                    key: d.map(|d| d.key.clone()),
                    name: d.map_or_else(|| mac.clone(), |d| d.display_name()),
                    live_down: live.get(&mac).map(|v| v.0),
                    live_up: live.get(&mac).map(|v| v.1),
                    mac,
                    down,
                    up,
                }
            })
            .collect();
        rows.sort_by_key(|r| std::cmp::Reverse(r.down + r.up));
        Ok(rows)
    })
    .await
}

// ------------------------------------------------------------------ gateway y método de control
#[derive(Serialize)]
pub struct GatewayView {
    backend: String,
    backends: Vec<Labeled>,
    adapter: AdapterView,
    url: String,
    has_token: bool,
    status: Option<Value>,
    error: Option<String>,
    user: String,
    has_password: bool,
    options: ApiOptions,
    notes: Vec<String>,
    dns: Vec<String>,
    lab: bool,
}

fn gateway_view_of(c: &Ctx, force: bool) -> CmdResult<GatewayView> {
    let backend = c.backend()?;
    let mut v = GatewayView {
        backends: router_apis::BACKENDS.iter().map(|(id, l)| Labeled { id: id.to_string(), label: l.to_string(), ok: true }).collect(),
        adapter: AdapterView::new(&GuidedAdapter::new(c.env())),
        url: c.store.network_profile(&c.net).map_err(err)?.gateway_url.unwrap_or_default(),
        has_token: !c.setting(&format!("gateway_token:{}", c.net)).is_empty(),
        status: None,
        error: None,
        user: String::new(),
        has_password: false,
        options: ApiOptions::default(),
        notes: vec![],
        dns: vec![],
        lab: c.lab,
        backend,
    };
    if v.backend == "gateway" {
        let client = c.gateway_client();
        (v.status, v.error) = c.gateway_status(&client, force);
        if let (Ok(cl), Some(_)) = (&client, &v.status) {
            let rules = cl.rules().unwrap_or_default();
            v.dns = rules["dns_blocklist"].as_array().into_iter().flatten().filter_map(|d| d.as_str().map(String::from)).collect();
        }
    } else if router_apis::is_api(&v.backend) {
        let (login, options) = c.login(&v.backend);
        (v.user, v.has_password, v.options) = (login.user, !login.password.is_empty(), options);
    }
    let a = c.adapter()?;
    v.notes = a.setup_notes();
    v.adapter = AdapterView::new(&*a);
    Ok(v)
}

#[tauri::command]
pub async fn gateway_view(app: AppHandle, force: bool) -> CmdResult<GatewayView> {
    job(app, move |c| gateway_view_of(c, force)).await
}

#[tauri::command]
pub async fn control_set_backend(app: AppHandle, backend: String) -> CmdResult<GatewayView> {
    job(app, move |c| {
        c.real()?;
        c.admin()?;
        if !router_apis::BACKENDS.iter().any(|(id, _)| *id == backend) {
            return Err("Método de control no válido.".into());
        }
        c.store.set_control_backend(&c.net, &backend).map_err(err)?;
        gateway_view_of(c, true)
    })
    .await
}

/// Guarda dirección y token (cifrado) y prueba la conexión. `token` vacío deja el que hubiera.
#[tauri::command]
pub async fn gateway_save(app: AppHandle, url: String, token: String) -> CmdResult<GatewayView> {
    job(app, move |c| {
        c.real()?;
        c.admin()?;
        let url = validate_url(&url)?;
        let old = c.store.network_profile(&c.net).map_err(err)?.gateway_url;
        let key = format!("gateway_token:{}", c.net);
        if !token.trim().is_empty() {
            c.store.set_setting(&key, &secret::protect(token.trim())?).map_err(err)?;
        } else if old.is_some_and(|o| o != url) {
            // un token solo se envía al gateway para el que se escribió
            return Err("Has cambiado la dirección: escribe también el token de ese gateway.".into());
        }
        c.store.set_gateway_url(&c.net, &url).map_err(err)?;
        c.store.set_control_backend(&c.net, "gateway").map_err(err)?;
        gateway_view_of(c, true)
    })
    .await
}

#[derive(Serialize)]
pub struct ApiTest {
    view: GatewayView,
    rules: Option<usize>,
    error: Option<String>,
}

/// Guarda usuario, contraseña (cifrada) y opciones del router con API, y prueba la conexión.
#[tauri::command]
pub async fn router_api_save(
    app: AppHandle,
    backend: String,
    user: String,
    password: String,
    mut options: ApiOptions,
) -> CmdResult<ApiTest> {
    job(app, move |c| {
        c.real()?;
        c.admin()?;
        if !router_apis::is_api(&backend) {
            return Err("Ese método de control no usa credenciales del router.".into());
        }
        options.url = options.url.trim().into();
        if !options.url.is_empty() {
            options.url = validate_url(&options.url)?;
        }
        let (_, before) = c.login(&backend);
        let pass_key = format!("{backend}_pass:{}", c.net);
        if !password.is_empty() {
            c.store.set_setting(&pass_key, &secret::protect(&password)?).map_err(err)?;
        } else if before.url != options.url && !c.setting(&pass_key).is_empty() {
            return Err("Has cambiado la dirección: escribe también la contraseña.".into());
        }
        c.store.set_setting(&format!("{backend}_user:{}", c.net), user.trim()).map_err(err)?;
        c.store.set_setting(&format!("{backend}_opts:{}", c.net), &json!(options).to_string()).map_err(err)?;
        c.store.set_control_backend(&c.net, &backend).map_err(err)?;
        let a = c.adapter()?;
        let tested = if a.supports(routers::ACCESS) { a.blocked() } else { Err("Faltan el usuario o la contraseña.".into()) };
        Ok(ApiTest {
            view: gateway_view_of(c, true)?,
            rules: tested.as_ref().ok().map(Vec::len),
            error: tested.err(),
        })
    })
    .await
}

/// Envía al gateway la lista completa de dominios filtrados. Devuelve cuántos ha aceptado.
#[tauri::command]
pub async fn gateway_dns(app: AppHandle, domains: Vec<String>) -> CmdResult<i64> {
    job(app, move |c| {
        c.real()?;
        c.admin()?;
        let a = c.adapter()?;
        let gw = a
            .gateway()
            .filter(|_| a.supports(routers::DNS_FILTER))
            .ok_or("El gateway no está conectado o no tiene el filtro DNS configurado (--dnsmasq-file).")?;
        let r = gw.set_dns(&domains)?;
        if r["applied_ok"].as_bool() != Some(true) {
            return Err(r["detail"].as_str().unwrap_or("El gateway no pudo aplicar el filtro.").into());
        }
        Ok(r["domains"].as_i64().unwrap_or(0))
    })
    .await
}

// ------------------------------------------------------------------ revisión del router
#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
pub(crate) struct RouterCache {
    pub facts: RouterFacts,
    pub info: RouterInfo,
    at: String,
    network: Option<String>,
}

#[derive(Serialize)]
pub struct RouterView {
    reviewed_at: Option<String>,
    model: Option<String>,
    advice: String,
    info: RouterInfo,
    serial: Option<String>,
    /// "router" (lo anuncia él), "manual" o vacío
    serial_source: &'static str,
    checks: Vec<Check>,
    done: Vec<String>,
    panel_url: Option<String>,
}

fn router_view_of(c: &Ctx) -> RouterView {
    let cache = c.router_cache();
    let reviewed_at = cache.as_ref().map(|x| x.at.clone());
    let checks = cache.as_ref().map(|x| router_check::run_checks(&x.facts)).unwrap_or_default();
    let info = cache.map(|x| x.info).unwrap_or_default();
    let manual = c.setting(&format!("router_serial:{}", c.net));
    let (serial, serial_source) = match &info.serial_number {
        Some(s) => (Some(s.clone()), "router"),
        None if !manual.is_empty() => (Some(manual), "manual"),
        None => (None, ""),
    };
    RouterView {
        advice: if reviewed_at.is_some() { router_info::advice(&info) } else { String::new() },
        reviewed_at,
        model: info.summary(),
        info,
        serial,
        serial_source,
        checks,
        done: serde_json::from_str(&c.setting("router_done")).unwrap_or_default(),
        panel_url: gateway_ip(c.state, &c.net).map(|g| format!("http://{g}/")),
    }
}

#[tauri::command]
pub async fn router_view(app: AppHandle) -> CmdResult<RouterView> {
    job(app, |c| Ok(router_view_of(c))).await
}

/// Solo lectura: no se prueban contraseñas ni se cambia nada.
#[tauri::command]
pub async fn router_review(app: AppHandle) -> CmdResult<RouterView> {
    job(app, |c| {
        c.real()?;
        let ip = c.state.local.lock().unwrap().as_ref().map(|l| l.ip.clone());
        let facts = router_check::gather(ip.as_deref());
        let info = router_info::gather(facts.gateway.as_deref(), ip.as_deref());
        if let Some(gw) = &facts.gateway
            && let Some(d) = c.store.devices(&c.net).map_err(err)?.into_iter().find(|d| d.ip.as_ref() == Some(gw)) {
                c.store.set_ports(&c.net, &d.key, &facts.open_ports).map_err(err)?;
            }
        let cache = RouterCache { facts, info, at: wifiquien_core::util::now_iso(), network: Some(c.net.clone()) };
        c.store.set_setting("router_cache", &serde_json::to_string(&cache).map_err(err)?).map_err(err)?;
        Ok(router_view_of(c))
    })
    .await
}

/// Número de serie escrito a mano (vacío para borrarlo).
#[tauri::command]
pub async fn router_set_serial(app: AppHandle, value: String) -> CmdResult<RouterView> {
    job(app, move |c| {
        let clean = router_info::clean_serial(&value);
        if clean.is_none() && !value.trim().is_empty() {
            return Err("Eso no parece un número de serie.".into());
        }
        c.store.set_setting(&format!("router_serial:{}", c.net), &clean.unwrap_or_default()).map_err(err)?;
        Ok(router_view_of(c))
    })
    .await
}

// ------------------------------------------------------------------ PIN de administración
#[tauri::command]
pub async fn admin_unlock(app: AppHandle, pin: String) -> CmdResult<bool> {
    job(app, move |c| c.state.admin.lock().unwrap().unlock(&c.store, &pin)).await
}
