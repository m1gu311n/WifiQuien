//! Aprender: temario de redes por niveles (básico y avanzado) con tu propia red como ejemplo, tests, casos
//! prácticos, ejercicios que se corrigen solos, prácticas guiadas, laboratorio y certificado.
//!
//! El texto de las fichas, las preguntas y los casos está en `data/learn.json` (el mismo de la 0.9.1). Las fichas
//! que usan datos de tu red llevan marcadores ⟦nombre⟧ que se rellenan aquí.

pub mod certificate;
pub mod exercises;
pub mod lab;
pub mod pcap;
pub mod practice;
pub mod rng;
pub mod subnet;
pub mod teacher;

use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::sync::LazyLock;

use serde::{Deserialize, Serialize};

use crate::db::Store;
use rng::Rng;
use subnet::{ip4s, Net4};

// ------------------------------------------------------------------------------------------- contenido

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Module {
    pub code: String,
    pub name: String,
    pub level: String,
}

#[derive(Clone, Debug, Deserialize)]
struct CardTpl {
    title: String,
    module: String,
    body: String,
    command: String,
    hint: String,
    dynamic: bool,
}

#[derive(Clone, Debug, Serialize)]
pub struct Card {
    pub title: String,
    pub module: String,
    pub body: String,
    pub command: String,
    pub hint: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Question {
    pub module: String,
    pub text: String,
    pub options: Vec<String>,
    pub correct: usize,
    pub why: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Case {
    pub id: String,
    pub module: String,
    pub title: String,
    pub situation: String,
    pub options: Vec<String>,
    pub correct: usize,
    pub explanation: String,
    pub fix: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Term {
    pub term: String,
    pub text: String,
    pub level: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Topic {
    pub id: String,
    pub icon: String,
    pub name: String,
    pub summary: String,
    pub lessons: Vec<String>,
    pub modules: Vec<String>,
    pub needs_lab: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ExerciseSet {
    pub name: String,
    pub kinds: Vec<String>,
}

#[derive(Debug, Deserialize)]
struct Content {
    modules: Vec<Module>,
    cards: Vec<CardTpl>,
    bank: Vec<Question>,
    cases: Vec<Case>,
    glossary: Vec<Term>,
    commands: Vec<[String; 4]>,
    topics: Vec<Topic>,
    kinds: BTreeMap<String, String>,
    exercise_sets: BTreeMap<String, Vec<ExerciseSet>>,
}

static CONTENT: LazyLock<Content> =
    LazyLock::new(|| serde_json::from_str(include_str!("../../data/learn.json")).expect("learn.json no es válido"));

/// Niveles en orden: código y nombre para la interfaz.
pub const LEVELS: [(&str, &str); 2] = [("SMR", "Básico"), ("ASIR", "Avanzado")];
/// Aciertos que hacen falta para dar un tema por superado.
pub const PASS_RATIO: f64 = 0.8;
pub const TOPIC_QUIZ_COUNT: usize = 6;

pub fn modules() -> &'static [Module] {
    &CONTENT.modules
}

fn module_level(code: &str) -> &str {
    CONTENT.modules.iter().find(|m| m.code == code).map(|m| m.level.as_str()).unwrap_or("")
}

/// «Básico» o «Avanzado» según el módulo.
pub fn level_label(module: &str) -> &'static str {
    let lvl = module_level(module);
    LEVELS.iter().find(|(c, _)| *c == lvl).map(|(_, l)| *l).unwrap_or("")
}

fn keep(module: &str, level: Option<&str>, only: Option<&str>) -> bool {
    only.is_none_or(|m| m == module) && level.is_none_or(|l| module_level(module) == l)
}

pub fn topics() -> &'static [Topic] {
    &CONTENT.topics
}

pub fn kinds() -> &'static BTreeMap<String, String> {
    &CONTENT.kinds
}

pub fn exercise_sets(level: &str) -> Vec<ExerciseSet> {
    CONTENT.exercise_sets.get(level).cloned().unwrap_or_default()
}

pub fn cases(level: Option<&str>, module: Option<&str>) -> Vec<Case> {
    CONTENT.cases.iter().filter(|c| keep(&c.module, level, module)).cloned().collect()
}

pub fn bank_size() -> usize {
    CONTENT.bank.len()
}

/// Glosario con búsqueda, ordenado alfabéticamente.
pub fn glossary(query: &str) -> Vec<Term> {
    let q = query.trim().to_lowercase();
    let mut out: Vec<Term> = CONTENT
        .glossary
        .iter()
        .filter(|t| q.is_empty() || t.term.to_lowercase().contains(&q) || t.text.to_lowercase().contains(&q))
        .cloned()
        .collect();
    out.sort_by_key(|t| t.term.to_lowercase());
    out
}

/// Chuleta de comandos: tarea, Windows, Linux, Cisco IOS.
pub fn commands(query: &str) -> Vec<[String; 4]> {
    let q = query.trim().to_lowercase();
    CONTENT.commands.iter().filter(|r| q.is_empty() || r.iter().any(|c| c.to_lowercase().contains(&q))).cloned().collect()
}

// ------------------------------------------------------------------------------------- contexto y fichas

/// Lo que se sabe de la red del usuario, para poner ejemplos reales y corregir las prácticas.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct LearnContext {
    pub network: Option<String>,
    pub local_ip: Option<String>,
    pub local_mac: Option<String>,
    pub gateway_ip: Option<String>,
    pub gateway_mac: Option<String>,
    pub gateway_vendor: Option<String>,
    pub dns_servers: Vec<String>,
    pub ipv6_own: Vec<String>,
    pub wifi_band: Option<String>,
    pub wifi_channel: Option<u32>,
    pub device_count: usize,
}

impl LearnContext {
    pub fn net(&self) -> Option<Net4> {
        self.network.as_deref().and_then(|n| subnet::parse_net(n).ok())
    }
}

fn code(t: &str) -> String {
    format!("<code>{t}</code>")
}

fn table(head: &[&str], rows: &[Vec<String>]) -> String {
    let th: String = head.iter().map(|h| format!("<th align='left'>{h}</th>")).collect();
    let body: String =
        rows.iter().map(|r| format!("<tr>{}</tr>", r.iter().map(|c| format!("<td>{c}</td>")).collect::<String>())).collect();
    format!("<table cellpadding='4' cellspacing='0' border='1' style='border-collapse:collapse'><tr>{th}</tr>{body}</table>")
}

/// La ficha «Subnetting con tu propia red», que es casi todo cálculo.
fn subnet_card(ip: u32, net: Net4) -> String {
    let info = subnet::info_of(ip, net.prefix);
    let subs = if net.prefix <= 28 { net.subnets(net.prefix + 2) } else { vec![net] };
    let rows: Vec<Vec<String>> = subs
        .iter()
        .take(4)
        .map(|s| {
            vec![code(&s.to_string()), code(&ip4s(s.addr + 1)), code(&ip4s(s.broadcast() - 1)),
                 code(&ip4s(s.broadcast())), (s.size() - 2).to_string()]
        })
        .collect();
    let split = if subs.len() > 1 {
        format!(
            "<p>Si <b>tomas prestados 2 bits</b> de la parte de equipo (/{}) tu red se divide en 4 subredes de {} \
             equipos:</p>{}",
            info.prefix + 2,
            subs[0].size() - 2,
            table(&["Subred", "Primer equipo", "Último equipo", "Broadcast", "Equipos"], &rows)
        )
    } else {
        String::new()
    };
    format!(
        "<p>Tu equipo es {}/{}. En binario:</p><p>{} (IP)<br>{} (máscara {})</p><p>Los <b>{}</b> primeros bits son la \
         red ({}) y los <b>{}</b> últimos, el equipo ({}). Haciendo un <b>AND</b> entre IP y máscara sale la red {}; \
         poniendo a 1 los bits de equipo, el broadcast {}. Wildcard: {}.</p>{split}<p>Fórmulas: subredes = \
         2<sup>bits prestados</sup>; equipos por subred = 2<sup>bits de equipo</sup> − 2. Practica en <b>ASIR → \
         Subnetting</b>, que genera ejercicios nuevos y los corrige.</p>",
        code(&info.ip), info.prefix, code(&info.ip_bits), code(&info.mask_bits), info.netmask, info.prefix,
        code(&info.net_bits), 32 - info.prefix, code(if info.host_bits.is_empty() { "—" } else { &info.host_bits }),
        code(&info.network), code(&info.broadcast), code(&info.wildcard),
    )
}

fn card_vars(ctx: &LearnContext) -> Vec<(&'static str, String)> {
    // Nivel básico: ejemplos por defecto si aún no hay escaneo
    let ip = ctx.local_ip.clone().unwrap_or_else(|| "192.168.1.130".into());
    let gw = ctx.gateway_ip.clone().unwrap_or_else(|| "192.168.1.1".into());
    let octets: Vec<u32> = ip.split('.').filter_map(|x| x.parse().ok()).collect();
    let o = if octets.len() == 4 { octets } else { vec![192, 168, 1, 130] };
    let mac = ctx.local_mac.clone().unwrap_or_else(|| "00:1A:2B:3C:4D:5E".into());
    let mac0: String = mac.chars().take(2).collect();
    let mac0_dec = u32::from_str_radix(&mac0, 16).unwrap_or(0);
    let sum: Vec<String> =
        [128, 64, 32, 16, 8, 4, 2, 1].iter().filter(|v| o[0] & **v != 0).map(|v| v.to_string()).collect();
    let gwv = match &ctx.gateway_vendor {
        Some(v) => format!(" Tu router ({}) es de <b>{v}</b>.", code(&gw)),
        None => format!(" Tu router es {}.", code(&gw)),
    };
    // Nivel avanzado
    let net = ctx.net().unwrap_or(Net4 { addr: 0xC0A8_0100, prefix: 24 });
    let ip_adv = ctx.local_ip.as_deref().and_then(|x| subnet::ip4(x).ok()).unwrap_or(
        if net.size() > 131 { net.addr + 130 } else { net.addr + 1 },
    );
    let gw_adv = ctx.gateway_ip.clone().unwrap_or_else(|| ip4s(net.addr + 1));
    let eui_p = ctx
        .local_mac
        .as_deref()
        .and_then(|m| subnet::eui64_link_local(m).ok().map(|e| (m, e)))
        .map(|(m, e)| format!("<p>Con tu MAC ({}), la dirección EUI-64 de enlace local sería {}.</p>", code(m), code(&e)))
        .unwrap_or_default();
    let own6 = ctx.ipv6_own.iter().take(3).map(|a| code(a)).collect::<Vec<_>>().join(", ");
    let dns = ctx.dns_servers.iter().map(|a| code(a)).collect::<Vec<_>>().join(", ");
    vec![
        ("gwv", gwv),
        ("eui_p", eui_p),
        ("own6_p", if own6.is_empty() { String::new() } else { format!("<p>Tu equipo tiene ahora: {own6}.</p>") }),
        ("dns_p", if dns.is_empty() { String::new() } else { format!("<p>Tu equipo pregunta a: {dns}.</p>") }),
        ("ip_bits", o.iter().map(|x| format!("{x:08b}")).collect::<Vec<_>>().join(".")),
        ("o0_sum", format!("{} = {}", o[0], sum.join(" + "))),
        ("mac0_dec", mac0_dec.to_string()),
        ("mac0_bin", format!("{mac0_dec:08b}")),
        ("mac0", mac0),
        ("klass", subnet::historic_class(&ip).unwrap_or("C").to_string()),
        ("band", ctx.wifi_band.clone().unwrap_or_else(|| "2,4 o 5 GHz".into())),
        ("mac", mac),
        ("net", net.to_string()),
        ("ip", ip),
        ("gw_adv", gw_adv),
        ("gw", gw),
        ("subnet_card", subnet_card(ip_adv, net)),
    ]
}

fn fill(text: &str, vars: &[(&str, String)], advanced: bool) -> String {
    let mut out = text.to_string();
    for (k, v) in vars {
        let key = match *k {
            "gw_adv" if advanced => "gw",
            "gw" if advanced => continue,
            "gw_adv" => continue,
            k => k,
        };
        out = out.replace(&format!("⟦{key}⟧"), v);
    }
    out
}

/// Fichas del temario (las de nivel básico y después las de nivel avanzado), con tus datos donde hace falta.
pub fn cards(ctx: &LearnContext, level: Option<&str>, module: Option<&str>) -> Vec<Card> {
    let vars = card_vars(ctx);
    CONTENT
        .cards
        .iter()
        .filter(|c| keep(&c.module, level, module))
        .map(|c| {
            let adv = module_level(&c.module) == "ASIR";
            let f = |t: &str| if c.dynamic { fill(t, &vars, adv) } else { t.to_string() };
            Card { title: c.title.clone(), module: c.module.clone(), body: f(&c.body), command: f(&c.command), hint: f(&c.hint) }
        })
        .collect()
}

/// Las lecciones de un tema, en orden.
pub fn lessons(topic: &Topic, ctx: &LearnContext) -> Vec<Card> {
    let all = cards(ctx, None, None);
    topic.lessons.iter().filter_map(|t| all.iter().find(|c| &c.title == t).cloned()).collect()
}

// --------------------------------------------------------------------------------------------- tests

/// Pregunta con las opciones barajadas (la correcta no está siempre en el mismo sitio).
fn shuffled(q: &Question, rng: &mut Rng) -> Question {
    let mut order: Vec<usize> = (0..q.options.len()).collect();
    rng.shuffle(&mut order);
    Question {
        module: q.module.clone(),
        text: q.text.clone(),
        options: order.iter().map(|i| q.options[*i].clone()).collect(),
        correct: order.iter().position(|i| *i == q.correct).unwrap_or(0),
        why: q.why.clone(),
    }
}

/// Test al azar del nivel y módulo pedidos.
pub fn quiz(level: Option<&str>, module: Option<&str>, count: usize, seed: Option<u64>) -> Vec<Question> {
    let mut rng = seed.map(Rng::new).unwrap_or_else(Rng::random_seed);
    let pool: Vec<Question> = CONTENT.bank.iter().filter(|q| keep(&q.module, level, module)).cloned().collect();
    rng.sample(&pool, count).iter().map(|q| shuffled(q, &mut rng)).collect()
}

/// Preguntas del test de un tema, de los módulos que lo alimentan.
pub fn topic_quiz(topic: &Topic, seed: Option<u64>) -> Vec<Question> {
    let mut rng = seed.map(Rng::new).unwrap_or_else(Rng::random_seed);
    let mut seen = HashSet::new();
    let mut pool: Vec<Question> = topic
        .modules
        .iter()
        .flat_map(|m| CONTENT.bank.iter().filter(move |q| &q.module == m))
        .filter(|q| seen.insert(q.text.clone()))
        .cloned()
        .collect();
    rng.shuffle(&mut pool);
    pool.truncate(TOPIC_QUIZ_COUNT);
    pool.iter().map(|q| shuffled(q, &mut rng)).collect()
}

pub fn passed(correct: usize, total: usize) -> bool {
    total > 0 && correct as f64 / total as f64 >= PASS_RATIO
}

// ---------------------------------------------------------------------------------- progreso (ajustes)

const KEY_TOPICS: &str = "learn_topics_done";
const KEY_LAB: &str = "learn_lab_done";
const KEY_NAME: &str = "learn_cert_name";

#[derive(Clone, Debug, Default, Serialize)]
pub struct Progress {
    pub done: BTreeSet<String>,
    pub lab_done: bool,
    pub topics_done: usize,
    pub topics_total: usize,
    /// Cada tema vale lo mismo; la práctica de laboratorio cuenta como un paso más.
    pub percent: u32,
    pub complete: bool,
}

pub fn load_progress(store: &Store) -> Progress {
    let raw = store.get_setting(KEY_TOPICS).ok().flatten().unwrap_or_else(|| "[]".into());
    let done: BTreeSet<String> = serde_json::from_str::<Vec<String>>(&raw)
        .unwrap_or_default()
        .into_iter()
        .filter(|d| CONTENT.topics.iter().any(|t| &t.id == d))
        .collect();
    let lab_done = store.get_setting(KEY_LAB).ok().flatten().as_deref() == Some("1");
    let total = CONTENT.topics.len();
    let n = done.len();
    let percent = (((n + lab_done as usize) * 100) as f64 / (total + 1) as f64).round_ties_even() as u32;
    Progress { done, lab_done, topics_done: n, topics_total: total, percent, complete: n == total && lab_done }
}

pub fn mark_topic_done(store: &Store, topic_id: &str) -> crate::db::Result<()> {
    if !CONTENT.topics.iter().any(|t| t.id == topic_id) {
        return Ok(());
    }
    let mut p = load_progress(store);
    p.done.insert(topic_id.into());
    store.set_setting(KEY_TOPICS, &serde_json::to_string(&p.done).unwrap())
}

pub fn mark_lab_done(store: &Store) -> crate::db::Result<()> {
    store.set_setting(KEY_LAB, "1")
}

pub fn reset_progress(store: &Store) -> crate::db::Result<()> {
    store.set_setting(KEY_TOPICS, "[]")?;
    store.set_setting(KEY_LAB, "0")
}

pub fn saved_name(store: &Store) -> String {
    store.get_setting(KEY_NAME).ok().flatten().unwrap_or_default()
}

pub fn save_name(store: &Store, name: &str) -> crate::db::Result<()> {
    store.set_setting(KEY_NAME, &clean_name(name))
}

/// Espacios normalizados y como mucho 80 caracteres.
pub fn clean_name(name: &str) -> String {
    name.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(80).collect()
}

pub fn html_escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;").replace('\'', "&#x27;")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn contenido_completo() {
        assert_eq!(CONTENT.cards.len(), 46);
        assert_eq!(CONTENT.bank.len(), 98);
        assert_eq!(CONTENT.cases.len(), 20);
        assert_eq!(topics().len(), 7);
        for t in topics() {
            assert_eq!(lessons(t, &LearnContext::default()).len(), t.lessons.len(), "{}", t.id);
        }
    }

    #[test]
    fn fichas_sin_marcadores_y_con_tus_datos() {
        let ctx = LearnContext {
            network: Some("10.0.5.0/24".into()),
            local_ip: Some("10.0.5.23".into()),
            local_mac: Some("02:11:22:33:44:55".into()),
            gateway_ip: Some("10.0.5.1".into()),
            gateway_vendor: Some("Marca".into()),
            dns_servers: vec!["9.9.9.9".into()],
            ..Default::default()
        };
        for ctx in [LearnContext::default(), ctx.clone()] {
            for c in cards(&ctx, None, None) {
                for t in [&c.body, &c.command, &c.hint] {
                    assert!(!t.contains('⟦'), "{}: {t}", c.title);
                }
            }
        }
        let all = cards(&ctx, None, None);
        let get = |t: &str| all.iter().find(|c| c.title == t).unwrap().body.clone();
        assert!(get("Binario, decimal y hexadecimal").contains("00001010.00000000.00000101.00010111"));
        assert!(get("Dispositivos de red").contains("<b>Marca</b>"));
        assert!(get("Subnetting con tu propia red").contains("10.0.5.64/26"));
        assert!(get("DNS a fondo: zonas y registros").contains("9.9.9.9"));
        assert!(get("IPv6 para administradores").contains("fe80::11:22ff:fe33:4455"));
        assert_eq!(cards(&ctx, Some("SMR"), None).len() + cards(&ctx, Some("ASIR"), None).len(), 46);
    }

    #[test]
    fn tests_y_progreso() {
        let q = quiz(None, Some("RL"), 5, Some(3));
        assert_eq!(q.len(), 5);
        assert!(q.iter().all(|x| x.module == "RL" && x.correct < x.options.len()));
        let t = &topics()[0];
        assert_eq!(topic_quiz(t, Some(1)).len(), TOPIC_QUIZ_COUNT);
        assert!(passed(5, 6) && !passed(4, 6));

        let store = Store::in_memory().unwrap();
        assert_eq!(load_progress(&store).percent, 0);
        for t in topics() {
            mark_topic_done(&store, &t.id).unwrap();
        }
        mark_topic_done(&store, "inventado").unwrap();
        let p = load_progress(&store);
        assert_eq!((p.topics_done, p.complete, p.percent), (7, false, 88));
        mark_lab_done(&store).unwrap();
        assert!(load_progress(&store).complete);
        reset_progress(&store).unwrap();
        assert_eq!(load_progress(&store).topics_done, 0);
        save_name(&store, "  Ana   Pérez ").unwrap();
        assert_eq!(saved_name(&store), "Ana Pérez");
    }
}
