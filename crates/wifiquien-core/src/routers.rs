//! Adaptadores de router: qué puede hacer WifiQuién con cada marca, declarado con honestidad.
//!
//! Una capacidad solo se declara si existe un mecanismo estándar o documentado. Los paneles web de los
//! routers de operadora no tienen API: automatizarlos sería inventársela. Con ellos WifiQuién da una guía
//! y comprueba después si el aparato ha dejado de aparecer (ver `access`).
//!
//! Nunca se usan desautenticación wifi, ARP spoofing ni técnicas de interferencia.

use std::collections::BTreeSet;

use serde::Serialize;

use crate::gateway_client::GatewayClient;

// capacidades
pub const INFO: &str = "info";
pub const STATS: &str = "estadisticas";
pub const STATUS: &str = "estado";
pub const DISCOVERY: &str = "descubrimiento";
pub const ACCESS: &str = "control_acceso";
pub const PAUSE: &str = "pausa";
pub const RATE_LIMIT: &str = "limite_velocidad";
pub const DNS_FILTER: &str = "filtro_dns";
pub const REMOTE_SCHEDULES: &str = "horarios_remotos";
pub const DISCONNECT: &str = "desconexion";

pub const CAPABILITIES: [(&str, &str); 10] = [
    (INFO, "Información del router (modelo y fabricante)"),
    (STATS, "Consumo total de Internet"),
    (STATUS, "Estado de la conexión"),
    (DISCOVERY, "Lista de clientes del router"),
    (ACCESS, "Bloquear y desbloquear aparatos desde WifiQuién"),
    (PAUSE, "Pausar Internet de un aparato"),
    (RATE_LIMIT, "Limitar la velocidad de un aparato"),
    (DNS_FILTER, "Filtrar dominios (DNS)"),
    (REMOTE_SCHEDULES, "Horarios que se cumplen aunque WifiQuién esté cerrado"),
    (DISCONNECT, "Desconexión administrativa (expulsar sin bloquear)"),
];

// Ámbito de un bloqueo. NO son equivalentes: un filtro MAC del wifi no bloquea el cable.
pub const SCOPE_WIFI: &str = "wifi";
pub const SCOPE_INTERNET: &str = "internet";
pub const SCOPE_FULL: &str = "red_completa";
pub const SCOPE_PAUSE: &str = "pausa";

pub fn scope_label(scope: &str) -> &str {
    match scope {
        SCOPE_WIFI => "Sin wifi (filtro MAC del router; no afecta al cable)",
        SCOPE_INTERNET => "Sin Internet (sigue en la red local)",
        SCOPE_FULL => "Sin red (ni Internet ni el router/gateway)",
        SCOPE_PAUSE => "Pausa temporal de Internet",
        other => other,
    }
}

/// Un aparato sin Internet SIGUE apareciendo en el escaneo: solo estos ámbitos se verifican escaneando.
pub fn verify_by_scan(scope: &str) -> bool {
    matches!(scope, SCOPE_WIFI | SCOPE_FULL)
}

/// Lo que se sabe del router de esta red.
#[derive(Debug, Clone, Default)]
pub struct Environment {
    pub gateway: Option<String>,
    pub manufacturer: Option<String>,
    pub model: Option<String>,
    pub upnp_info: bool,
    pub wan_counters: bool,
    pub reachable: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct Guide {
    pub title: String,
    pub steps: Vec<String>,
    pub notes: Vec<String>,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Action {
    Block,
    Unblock,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct RouterClient {
    pub mac: String,
    pub ip: Option<String>,
    pub name: Option<String>,
    pub band: Option<String>,
}

/// Los errores son textos en español listos para mostrar.
pub type ApiResult<T> = Result<T, String>;

pub trait RouterAdapter: Send + Sync {
    fn name(&self) -> &str;
    fn env(&self) -> &Environment;

    /// Lo que hace un filtro MAC típico de router.
    fn default_scope(&self) -> &'static str {
        SCOPE_WIFI
    }
    /// `false` = hecho según la documentación, sin probar en un aparato real.
    fn tested(&self) -> bool {
        true
    }
    fn capabilities(&self) -> BTreeSet<&'static str> {
        base_capabilities(self.env())
    }
    fn supports(&self, cap: &str) -> bool {
        self.capabilities().contains(cap)
    }
    /// Ámbitos que se pueden aplicar de verdad (vacío si solo hay guía).
    fn scopes(&self) -> Vec<&'static str> {
        vec![]
    }
    /// Ámbitos que el usuario puede aplicar a mano en el panel siguiendo la guía.
    fn guided_scopes(&self) -> Vec<&'static str> {
        if self.supports(ACCESS) { vec![] } else { vec![SCOPE_WIFI] }
    }
    fn panel_url(&self) -> Option<String> {
        self.env().gateway.as_ref().map(|g| format!("http://{g}/"))
    }
    /// `minutes`: solo lo usa quien sabe caducar por su cuenta; si no, lo retira WifiQuién al vencer.
    fn block(&self, _mac: &str, _scope: &str, _minutes: Option<u32>, _name: &str) -> ApiResult<()> {
        Err(self.why_not())
    }
    fn unblock(&self, _mac: &str) -> ApiResult<()> {
        Err(self.why_not())
    }
    /// MAC cuya regla está cargada ahora mismo en el router.
    fn blocked(&self) -> ApiResult<Vec<String>> {
        Err(self.why_not())
    }
    fn disconnect(&self, _mac: &str) -> ApiResult<()> {
        Err("Tu router no ofrece una forma documentada de expulsar un aparato desde otro programa.".into())
    }
    fn clients(&self) -> ApiResult<Vec<RouterClient>> {
        Err("Tu router no ofrece una lista de clientes documentada: WifiQuién usa su propio escaneo.".into())
    }
    fn guide(&self, action: Action) -> Guide {
        generic_guide(self.env(), action)
    }
    /// Qué hace falta en el router para que funcione.
    fn setup_notes(&self) -> Vec<String> {
        vec![]
    }
    fn gateway(&self) -> Option<&GatewayClient> {
        None
    }
    fn why_not(&self) -> String {
        format!(
            "Tu router ({}) no ofrece una forma documentada de bloquear aparatos desde otro programa. Hazlo en su panel \
             o en la app de tu operadora; WifiQuién te guía y comprueba después si el aparato ha dejado de conectarse.",
            self.env().model.as_deref().unwrap_or(self.name())
        )
    }
}

pub fn base_capabilities(env: &Environment) -> BTreeSet<&'static str> {
    [(INFO, env.upnp_info), (STATS, env.wan_counters), (STATUS, env.reachable)]
        .into_iter()
        .filter_map(|(c, on)| on.then_some(c))
        .collect()
}

fn generic_guide(env: &Environment, action: Action) -> Guide {
    let panel = env.gateway.as_ref().map(|g| format!("http://{g}/")).unwrap_or_else(|| "la IP de tu router".into());
    let mut steps = vec![
        format!("Abre el panel del router en el navegador: {panel}."),
        "Entra con el usuario y la contraseña de administrador (vienen en la pegatina si nunca los cambiaste).".into(),
        "Busca un apartado llamado «Filtrado MAC», «Control de acceso», «Lista de acceso» o «Control parental».".into(),
    ];
    let title = match action {
        Action::Block => {
            steps.push("Añade la MAC del aparato a la lista de bloqueados (lista negra) y guarda.".into());
            steps.push("Vuelve a WifiQuién y pulsa «Ya lo he aplicado»: comprobaré si el aparato deja de aparecer.".into());
            "Cómo bloquear un aparato en tu router"
        }
        Action::Unblock => {
            steps.push("Quita la MAC de la lista de bloqueados y guarda.".into());
            steps.push("Vuelve a WifiQuién y pulsa «Ya lo he quitado».".into());
            "Cómo desbloquear un aparato en tu router"
        }
    };
    Guide {
        title: title.into(),
        steps,
        notes: vec![
            "Si tu router es de la operadora, el filtrado puede estar en su app (y no en el panel), o no existir en tu \
             versión de firmware."
                .into(),
            "El filtrado MAC es un control sencillo, no una barrera de seguridad: un aparato puede cambiar su MAC. Si \
             sospechas de un intruso, lo eficaz es cambiar la contraseña del wifi."
                .into(),
            "El filtro MAC del wifi NO bloquea el cable: un aparato conectado por Ethernet seguirá teniendo red. Algunos \
             routers aplican el filtro solo a una banda (2,4 o 5 GHz) o no a la red de invitados: revisa ambas."
                .into(),
        ],
    }
}

// ------------------------------------------------------------------ routers con guía
struct Brand {
    name: &'static str,
    words: &'static [&'static str],
    where_to_look: &'static str,
}

const BRANDS: &[Brand] = &[
    Brand {
        name: "ZTE",
        words: &["zte"],
        where_to_look: "En routers ZTE suele estar en «Red» (Network) → «WLAN» → «Control de acceso» / «Filtrado MAC» \
                        (Access Control List). El nombre exacto cambia según el modelo y el firmware.",
    },
    Brand {
        name: "TP-Link",
        words: &["tp-link", "tplink", "mercusys"],
        where_to_look: "En TP-Link suele estar en «Avanzado» → «Seguridad» → «Control de acceso», o en la app Tether/Deco \
                        → «Clientes» → «Bloquear».",
    },
    Brand {
        name: "ASUS",
        words: &["asus"],
        where_to_look: "En ASUS suele estar en «Inalámbrico» → «Filtro MAC inalámbrico», o en la app ASUS Router → \
                        «Dispositivos» → «Bloquear acceso a Internet».",
    },
    Brand {
        name: "Huawei",
        words: &["huawei"],
        where_to_look: "En Huawei suele estar en «Más funciones» → «Ajustes de seguridad» → «Filtro MAC», o en la app AI \
                        Life → «Dispositivos».",
    },
];

/// Router sin API: el bloqueo lo aplica el usuario siguiendo la guía de su marca.
pub struct GuidedAdapter {
    env: Environment,
    brand: Option<&'static Brand>,
}

impl GuidedAdapter {
    pub fn new(env: Environment) -> Self {
        let text = format!("{} {}", env.manufacturer.as_deref().unwrap_or(""), env.model.as_deref().unwrap_or("")).to_lowercase();
        let brand = BRANDS.iter().find(|b| b.words.iter().any(|w| text.contains(w)));
        Self { env, brand }
    }
}

impl RouterAdapter for GuidedAdapter {
    fn name(&self) -> &str {
        self.brand.map_or("Genérico", |b| b.name)
    }
    fn env(&self) -> &Environment {
        &self.env
    }
    fn guide(&self, action: Action) -> Guide {
        let mut g = generic_guide(&self.env, action);
        let Some(b) = self.brand else { return g };
        g.steps[2] = b.where_to_look.into();
        if b.name == "ZTE" {
            let mut notes: Vec<String> = vec![];
            if self.env.model.as_deref().unwrap_or("").contains("6640") {
                notes.push(
                    "ZTE F6640: su ficha técnica oficial incluye filtrado por MAC, pero ZTE no publica ninguna API (ni \
                     TR-064 ni otra) para manejarlo desde otro programa. Por eso WifiQuién no se conecta a su panel: te \
                     guía y comprueba el resultado."
                        .into(),
                );
                notes.push(
                    "Las versiones de operadora pueden traer menús recortados; si no ves el filtrado, búscalo en la app de \
                     tu operadora."
                        .into(),
                );
            }
            notes.push(
                "No hay documentación pública de los ZTE de operadora sobre filtrado MAC: puede que tu operadora lo haya \
                 ocultado. En ese caso, usa la app de la operadora o cambia la contraseña del wifi."
                    .into(),
            );
            g.notes.splice(0..0, notes);
        }
        g
    }
}

// ------------------------------------------------------------------ WifiQuién Gateway
/// Control real a través de WifiQuién Gateway (un Linux que hace de router). Solo afecta a los aparatos
/// cuyo tráfico pasa por él. Se verifica leyendo las reglas que tiene realmente cargadas, no escaneando.
pub struct GatewayAdapter {
    env: Environment,
    client: GatewayClient,
    /// Última respuesta de `/status`; sin ella no se promete nada.
    status: Option<serde_json::Value>,
}

impl GatewayAdapter {
    pub fn new(env: Environment, client: GatewayClient, status: Option<serde_json::Value>) -> Self {
        Self { env, client, status }
    }
    fn applied(r: serde_json::Value, fallback: &str) -> ApiResult<()> {
        if r["applied_ok"].as_bool() == Some(true) {
            return Ok(());
        }
        Err(r["detail"].as_str().filter(|d| !d.is_empty()).unwrap_or(fallback).to_string())
    }
}

impl RouterAdapter for GatewayAdapter {
    fn name(&self) -> &str {
        "WifiQuién Gateway"
    }
    fn env(&self) -> &Environment {
        &self.env
    }
    fn default_scope(&self) -> &'static str {
        SCOPE_INTERNET
    }
    fn capabilities(&self) -> BTreeSet<&'static str> {
        let mut caps = base_capabilities(&self.env);
        if let Some(st) = &self.status
            && st["problems"].as_array().is_none_or(|p| p.is_empty()) {
                caps.extend([ACCESS, PAUSE, RATE_LIMIT, REMOTE_SCHEDULES]);
                if st["dns_enabled"].as_bool() == Some(true) {
                    caps.insert(DNS_FILTER);
                }
            }
        caps
    }
    fn scopes(&self) -> Vec<&'static str> {
        if self.supports(ACCESS) { vec![SCOPE_INTERNET, SCOPE_FULL, SCOPE_PAUSE] } else { vec![] }
    }
    fn guided_scopes(&self) -> Vec<&'static str> {
        vec![]
    }
    fn block(&self, mac: &str, scope: &str, minutes: Option<u32>, name: &str) -> ApiResult<()> {
        Self::applied(self.client.block(mac, scope, minutes, name)?, "El gateway no pudo aplicar la regla.")
    }
    fn unblock(&self, mac: &str) -> ApiResult<()> {
        Self::applied(self.client.unblock(mac)?, "El gateway no pudo quitar la regla.")
    }
    fn blocked(&self) -> ApiResult<Vec<String>> {
        let rules = self.client.rules()?;
        let applied = rules["applied"].as_object().ok_or("El gateway no ha dicho qué reglas tiene cargadas.")?;
        Ok(applied
            .iter()
            .filter(|(_, scopes)| {
                scopes.as_array().is_some_and(|s| {
                    s.iter().filter_map(|x| x.as_str()).any(|x| [SCOPE_INTERNET, SCOPE_FULL, SCOPE_PAUSE].contains(&x))
                })
            })
            .map(|(mac, _)| mac.to_uppercase())
            .collect())
    }
    fn guide(&self, _: Action) -> Guide {
        Guide {
            title: "WifiQuién Gateway".into(),
            steps: vec!["El gateway aplica la regla directamente; no hay que hacer nada a mano.".into()],
            notes: vec![
                "Solo afecta a los aparatos cuyo tráfico pasa por el gateway.".into(),
                "Si el gateway no está disponible, las reglas guardadas en él siguen aplicándose.".into(),
            ],
        }
    }
    fn gateway(&self) -> Option<&GatewayClient> {
        Some(&self.client)
    }
    fn why_not(&self) -> String {
        "El gateway no responde o tiene problemas. Compruébalo en Router y gateway → Gateway y control.".into()
    }
}

// ------------------------------------------------------------------ operaciones de la ficha
#[derive(Debug, Clone, Serialize)]
pub struct Operation {
    pub id: &'static str,
    pub name: &'static str,
    pub what: &'static str,
    /// "disponible", "guiado" o "no_disponible"
    pub state: &'static str,
    pub how: String,
    pub scope: Option<&'static str>,
}

/// Las cuatro operaciones de control NO son intercambiables: se explican por separado.
pub fn operations(a: &dyn RouterAdapter) -> Vec<Operation> {
    const OPS: [(&str, &str, &str, Option<&str>); 4] = [
        (
            "bloqueo_wifi",
            "Bloqueo de asociación wifi",
            "El router rechaza que el aparato se conecte al wifi (filtro MAC). No afecta a un aparato por cable y dura \
             hasta que lo quites.",
            Some(SCOPE_WIFI),
        ),
        (
            "bloqueo_internet",
            "Bloqueo de acceso a Internet",
            "El aparato sigue en tu red (impresoras, el móvil…), pero no sale a Internet. Sigue apareciendo en el escaneo.",
            Some(SCOPE_INTERNET),
        ),
        (
            "bloqueo_lan",
            "Bloqueo de tráfico LAN",
            "Sin Internet ni acceso al router/gateway. Solo lo hace WifiQuién Gateway (nftables).",
            Some(SCOPE_FULL),
        ),
        (
            "desconexion",
            "Desconexión administrativa",
            "El punto de acceso echa al aparato una vez, por su API de administración. NO lo bloquea: puede volver a \
             conectarse en segundos. Útil para que coja otra banda o renueve su IP.",
            None,
        ),
    ];
    let (applied, guided) = (a.scopes(), a.guided_scopes());
    OPS.iter()
        .map(|&(id, name, what, scope)| {
            let (state, how) = match scope {
                None if a.supports(DISCONNECT) => ("disponible", format!("Por la API de {}.", a.name())),
                None => (
                    "no_disponible",
                    "Tu router no tiene una API documentada para expulsar un aparato. Alternativa: reinicia el wifi desde \
                     su panel o cambia la contraseña."
                        .into(),
                ),
                Some(s) if applied.contains(&s) => {
                    ("disponible", format!("WifiQuién lo aplica con {} y comprueba el resultado.", a.name()))
                }
                Some(s) if guided.contains(&s) => (
                    "guiado",
                    "Guiado: lo haces tú en el panel del router y WifiQuién comprueba después si ha funcionado.".into(),
                ),
                Some(SCOPE_FULL) => (
                    "no_disponible",
                    "Necesita WifiQuién Gateway (un equipo Linux entre tus aparatos y el router).".into(),
                ),
                Some(_) => (
                    "no_disponible",
                    "No disponible con tu router. Alternativas: WifiQuién Gateway, OpenWrt o el control parental de su app."
                        .into(),
                ),
            };
            Operation { id, name, what, state, how, scope }
        })
        .collect()
}

#[cfg(test)]
pub mod tests {
    use super::*;
    use std::sync::Mutex;

    pub fn env(vendor: &str, model: &str) -> Environment {
        let some = |s: &str| (!s.is_empty()).then(|| s.to_string());
        Environment { gateway: Some("192.168.50.1".into()), manufacturer: some(vendor), model: some(model), ..Default::default() }
    }

    /// Router de pruebas que bloquea Internet (sin red).
    #[derive(Default)]
    pub struct FakeRouter {
        pub env: Environment,
        pub list: Mutex<BTreeSet<String>>,
        pub ignores: bool,
        pub offline: std::sync::atomic::AtomicBool,
    }
    impl FakeRouter {
        fn up(&self) -> ApiResult<()> {
            if self.offline.load(std::sync::atomic::Ordering::Relaxed) { Err("sin respuesta".into()) } else { Ok(()) }
        }
        pub fn has(&self, mac: &str) -> bool {
            self.list.lock().unwrap().contains(mac)
        }
    }
    impl RouterAdapter for FakeRouter {
        fn name(&self) -> &str {
            "Router de pruebas"
        }
        fn env(&self) -> &Environment {
            &self.env
        }
        fn default_scope(&self) -> &'static str {
            SCOPE_INTERNET
        }
        fn capabilities(&self) -> BTreeSet<&'static str> {
            [ACCESS].into()
        }
        fn scopes(&self) -> Vec<&'static str> {
            vec![SCOPE_INTERNET, SCOPE_PAUSE]
        }
        fn block(&self, mac: &str, _: &str, _: Option<u32>, _: &str) -> ApiResult<()> {
            self.up()?;
            if !self.ignores {
                self.list.lock().unwrap().insert(mac.into());
            }
            Ok(())
        }
        fn unblock(&self, mac: &str) -> ApiResult<()> {
            self.up()?;
            self.list.lock().unwrap().remove(mac);
            Ok(())
        }
        fn blocked(&self) -> ApiResult<Vec<String>> {
            self.up()?;
            Ok(self.list.lock().unwrap().iter().cloned().collect())
        }
    }

    #[test]
    fn guided_brands() {
        let zte = GuidedAdapter::new(env("ZTE", "ZXHN F6640"));
        assert_eq!(zte.name(), "ZTE");
        assert!(!zte.supports(ACCESS) && zte.scopes().is_empty());
        let g = zte.guide(Action::Block);
        assert!(g.notes[0].contains("F6640") && g.notes[0].contains("API"));
        assert!(g.notes.iter().any(|n| n.contains("NO bloquea el cable")));
        assert!(g.steps[2].contains("ZTE"));
        assert_eq!(GuidedAdapter::new(env("Mercusys", "")).name(), "TP-Link");
        let generic = GuidedAdapter::new(env("", ""));
        assert_eq!(generic.name(), "Genérico");
        assert!(generic.guide(Action::Unblock).title.contains("desbloquear"));
        assert!(generic.disconnect("AA:BB:CC:00:00:01").is_err() && generic.blocked().is_err());
    }

    #[test]
    fn four_operations() {
        let ops = operations(&GuidedAdapter::new(env("", "")));
        let states: Vec<_> = ops.iter().map(|o| o.state).collect();
        assert_eq!(states, ["guiado", "no_disponible", "no_disponible", "no_disponible"]);
        let ops = operations(&FakeRouter::default());
        assert_eq!(ops[0].state, "no_disponible", "con API propia no se mezcla con la guía");
        assert_eq!(ops[1].state, "disponible");
    }
}
