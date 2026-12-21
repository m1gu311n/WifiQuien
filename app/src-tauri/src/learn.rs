//! Aprender: temario, tests, casos, ejercicios, prácticas guiadas, calculadoras, capturas, profesor,
//! certificado y modo laboratorio (red simulada en una base de datos aparte).

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager, State};
use wifiquien_core::db::Store;
use wifiquien_core::learn::exercises::{self, Exercise};
use wifiquien_core::learn::practice::{self, ResultRow, Step};
use wifiquien_core::learn::subnet::{self, Ipv4Info, Ipv6Info, SubnetRow, VlsmPlan};
use wifiquien_core::learn::teacher::{self, QuestionStat, Submission};
use wifiquien_core::learn::{
    self, certificate, lab, pcap, Card, Case, ExerciseSet, LearnContext, Module, Progress, Question, Term, Topic,
};
use wifiquien_core::{dns_check, oui, util, wifi};

use crate::{AppState, CmdResult, err, network};

// ------------------------------------------------------------------------------------------ contexto

/// DNS y wifi tardan un poco en leerse: se guardan un minuto.
type Facts = (Vec<String>, Option<String>, Option<u32>);
static SYSTEM: Mutex<Option<(Instant, Facts)>> = Mutex::new(None);

fn system_facts() -> Facts {
    let mut cache = SYSTEM.lock().unwrap();
    if let Some((_, facts)) = cache.as_ref().filter(|(at, _)| at.elapsed() < Duration::from_secs(60)) {
        return facts.clone();
    }
    let dns = dns_check::system_servers();
    let w = wifi::status();
    let (band, ch) = if w.connected { (w.band, w.channel) } else { (None, None) };
    *cache = Some((Instant::now(), (dns.clone(), band.clone(), ch)));
    (dns, band, ch)
}

/// Lo que se sabe de tu red, para los ejemplos de las fichas y para corregir las prácticas.
pub(crate) fn learn_context(state: &AppState) -> LearnContext {
    let lab_on = *state.lab.lock().unwrap();
    let (dns_servers, wifi_band, wifi_channel) = if lab_on { (vec![lab::GATEWAY_IP.into()], None, None) } else { system_facts() };
    let mut ctx = LearnContext { dns_servers, wifi_band, wifi_channel, ..Default::default() };
    if !lab_on {
        ctx.ipv6_own = crate::devices::own_ipv6(state);
    }
    let Ok(net) = network(state) else { return ctx };
    if let Some(local) = state.local.lock().unwrap().as_ref() {
        ctx.network = Some(local.network.to_string());
        ctx.local_ip = Some(local.ip.clone());
        ctx.local_mac = local.mac.clone();
    }
    let devices = state.store.lock().unwrap().devices(&net).unwrap_or_default();
    if let Some(gw) = devices.iter().find(|d| d.is_gateway) {
        ctx.gateway_ip = gw.ip.clone();
        ctx.gateway_mac = gw.mac.clone();
        ctx.gateway_vendor = gw.vendor.clone().filter(|v| v != oui::UNKNOWN_LABEL);
    }
    // aparatos del último escaneo: los vistos hasta dos minutos antes del más reciente
    let times: Vec<_> = devices.iter().filter_map(|d| util::parse_iso(&d.last_seen)).collect();
    if let Some(last) = times.iter().max() {
        ctx.device_count = times.iter().filter(|t| (*last - **t).num_seconds() <= 120).count();
    }
    ctx
}

// ------------------------------------------------------------------------------------------ temario

#[derive(Serialize)]
pub struct Overview {
    levels: Vec<(&'static str, &'static str)>,
    modules: Vec<Module>,
    topics: Vec<Topic>,
    kinds: HashMap<String, String>,
    exercise_sets: HashMap<String, Vec<ExerciseSet>>,
    bank_size: usize,
    lab_script: Vec<&'static str>,
}

#[tauri::command]
pub fn learn_overview() -> Overview {
    Overview {
        levels: learn::LEVELS.to_vec(),
        modules: learn::modules().to_vec(),
        topics: learn::topics().to_vec(),
        kinds: learn::kinds().clone().into_iter().collect(),
        exercise_sets: learn::LEVELS.iter().map(|(c, _)| (c.to_string(), learn::exercise_sets(c))).collect(),
        bank_size: learn::bank_size(),
        lab_script: lab::SCRIPT.to_vec(),
    }
}

#[tauri::command]
pub async fn learn_cards(app: AppHandle, level: Option<String>, module: Option<String>) -> CmdResult<Vec<Card>> {
    tauri::async_runtime::spawn_blocking(move || {
        let ctx = learn_context(&app.state::<AppState>());
        learn::cards(&ctx, level.as_deref(), module.as_deref())
    })
    .await
    .map_err(err)
}

#[tauri::command]
pub async fn learn_lessons(app: AppHandle, topic: String) -> CmdResult<Vec<Card>> {
    tauri::async_runtime::spawn_blocking(move || {
        let t = learn::topics().iter().find(|t| t.id == topic).ok_or("Tema desconocido")?;
        Ok(learn::lessons(t, &learn_context(&app.state::<AppState>())))
    })
    .await
    .map_err(err)?
}

// --------------------------------------------------------------------------------- ruta y progreso

/// El progreso se guarda siempre en la base de datos real, aunque estés en el laboratorio.
fn with_real_store<T>(state: &AppState, f: impl FnOnce(&Store) -> T) -> CmdResult<T> {
    if *state.lab.lock().unwrap() {
        let real = Store::open(None).map_err(err)?;
        Ok(f(&real))
    } else {
        Ok(f(&state.store.lock().unwrap()))
    }
}

#[tauri::command]
pub fn learn_progress(state: State<AppState>) -> CmdResult<Progress> {
    with_real_store(&state, learn::load_progress)
}

#[tauri::command]
pub fn learn_topic_quiz(topic: String) -> CmdResult<Vec<Question>> {
    let t = learn::topics().iter().find(|t| t.id == topic).ok_or("Tema desconocido")?;
    Ok(learn::topic_quiz(t, None))
}

/// Apunta el resultado del test de un tema: si llega al 80 %, el tema queda superado.
#[tauri::command]
pub fn learn_topic_result(state: State<AppState>, topic: String, score: usize, total: usize) -> CmdResult<Progress> {
    with_real_store(&state, |s| {
        if learn::passed(score, total) {
            learn::mark_topic_done(s, &topic).map_err(err)?;
        }
        Ok(learn::load_progress(s))
    })?
}

#[tauri::command]
pub fn learn_reset_progress(state: State<AppState>) -> CmdResult<Progress> {
    with_real_store(&state, |s| {
        learn::reset_progress(s).map_err(err)?;
        Ok(learn::load_progress(s))
    })?
}

#[tauri::command]
pub fn learn_cert_name(state: State<AppState>) -> CmdResult<String> {
    with_real_store(&state, learn::saved_name)
}

/// Guarda el certificado (HTML listo para imprimir como PDF) en `path`.
#[tauri::command]
pub fn learn_save_certificate(state: State<AppState>, name: String, path: String) -> CmdResult<String> {
    let progress = with_real_store(&state, learn::load_progress)?;
    if !progress.complete {
        return Err("Completa todos los temas y la práctica de laboratorio para desbloquearlo.".into());
    }
    if learn::clean_name(&name).is_empty() {
        return Err("Escribe el nombre que saldrá en el certificado.".into());
    }
    with_real_store(&state, |s| learn::save_name(s, &name)).map(|_| ())?;
    let mut path = PathBuf::from(path);
    if !matches!(path.extension().and_then(|e| e.to_str()), Some("html" | "htm")) {
        path.set_extension("html");
    }
    std::fs::write(&path, certificate::html_certificate(&name, None, learn::topics())).map_err(err)?;
    Ok(path.to_string_lossy().into())
}

// ------------------------------------------------------------------------------ material y tests

#[tauri::command]
pub fn learn_quiz(level: Option<String>, module: Option<String>, count: usize) -> Vec<Question> {
    learn::quiz(level.as_deref(), module.as_deref(), count, None)
}

#[tauri::command]
pub fn learn_cases(level: Option<String>, module: Option<String>) -> Vec<Case> {
    learn::cases(level.as_deref(), module.as_deref())
}

#[tauri::command]
pub fn learn_glossary(query: String) -> Vec<Term> {
    learn::glossary(&query)
}

#[tauri::command]
pub fn learn_commands(query: String) -> Vec<[String; 4]> {
    learn::commands(&query)
}

// ------------------------------------------------------------------------------------- ejercicios

#[tauri::command]
pub fn learn_exam(seed: u64, kinds: Vec<String>, count: usize) -> CmdResult<Vec<Exercise>> {
    exercises::exam(seed, &kinds, count.clamp(3, 30))
}

#[tauri::command]
pub fn learn_grade_exam(exercises: Vec<Exercise>, answers: HashMap<String, String>) -> Vec<ResultRow> {
    exercises
        .iter()
        .map(|e| {
            let g = exercises::grade(e, answers.get(&e.id).map(String::as_str).unwrap_or(""));
            ResultRow {
                id: g.id,
                question: g.question,
                command: "Cálculo a mano".into(),
                answer: g.answer,
                expected: Some(g.expected),
                ok: Some(g.ok),
            }
        })
        .collect()
}

// ------------------------------------------------------------------------------- prácticas guiadas

fn steps_of(level: &str) -> Vec<Step> {
    if level == "ASIR" { practice::advanced_steps() } else { practice::steps() }
}

#[tauri::command]
pub fn practice_steps(level: String) -> Vec<Step> {
    steps_of(&level)
}

#[derive(Serialize)]
pub struct PracticeResult {
    rows: Vec<ResultRow>,
    good: usize,
    total: usize,
    network: String,
}

#[tauri::command]
pub async fn practice_grade(app: AppHandle, level: String, answers: HashMap<String, String>) -> CmdResult<PracticeResult> {
    tauri::async_runtime::spawn_blocking(move || {
        let ctx = learn_context(&app.state::<AppState>());
        let rows = practice::grade(&steps_of(&level), &answers, &ctx);
        let (good, total) = practice::score(&rows);
        PracticeResult { rows, good, total, network: ctx.network.unwrap_or_default() }
    })
    .await
    .map_err(err)
}

#[tauri::command]
pub fn save_worksheet(rows: Vec<ResultRow>, student: String, network: String, path: String) -> CmdResult<()> {
    std::fs::write(path, practice::worksheet_html(&rows, &student, &network)).map_err(err)
}

#[tauri::command]
pub fn export_for_teacher(rows: Vec<ResultRow>, student: String, network: String, path: String) -> CmdResult<()> {
    if student.trim().is_empty() {
        return Err("Escribe tu nombre para que tu profesor/a sepa de quién es.".into());
    }
    teacher::save(&teacher::export_results(&rows, &student, "", &network), std::path::Path::new(&path)).map_err(err)
}

// ------------------------------------------------------------------------------------ modo profesor

#[derive(Serialize)]
pub struct TeacherImport {
    subs: Vec<Submission>,
    errors: Vec<String>,
    stats: Vec<QuestionStat>,
}

#[tauri::command]
pub async fn teacher_import(paths: Vec<String>) -> CmdResult<TeacherImport> {
    tauri::async_runtime::spawn_blocking(move || {
        let (subs, errors) = teacher::load_many(&paths);
        let stats = teacher::question_stats(&subs);
        TeacherImport { subs, errors, stats }
    })
    .await
    .map_err(err)
}

#[tauri::command]
pub fn teacher_export_csv(paths: Vec<String>, path: String) -> CmdResult<()> {
    let (subs, _) = teacher::load_many(&paths);
    teacher::export_csv(&subs, std::path::Path::new(&path))
}

// ------------------------------------------------------------------------------------- calculadoras

#[tauri::command]
pub fn calc_ipv4(text: String) -> CmdResult<Ipv4Info> {
    subnet::ipv4_info(&text)
}

#[tauri::command]
pub fn calc_split(network: String, prefix: u8) -> CmdResult<Vec<SubnetRow>> {
    subnet::split(&network, prefix)
}

#[derive(Deserialize)]
pub struct Need {
    name: String,
    hosts: u64,
}

#[tauri::command]
pub fn calc_vlsm(base: String, needs: Vec<Need>) -> CmdResult<VlsmPlan> {
    let needs: Vec<(String, u64)> = needs.into_iter().map(|n| (n.name, n.hosts)).collect();
    subnet::vlsm(&base, &needs)
}

#[derive(Serialize)]
pub struct V6Result {
    /// Si se escribió una MAC: su dirección de enlace local EUI-64.
    eui64: Option<String>,
    info: Ipv6Info,
}

#[tauri::command]
pub fn calc_ipv6(text: String) -> CmdResult<V6Result> {
    let t = text.trim();
    let hex: String = t.chars().filter(|c| c.is_ascii_hexdigit()).collect();
    let looks_mac = hex.len() == 12 && (t.len() == 12 || t.len() == 17) && !t.contains("::");
    if looks_mac {
        let ll = subnet::eui64_link_local(t)?;
        return Ok(V6Result { info: subnet::ipv6_info(&ll)?, eui64: Some(ll) });
    }
    Ok(V6Result { eui64: None, info: subnet::ipv6_info(t)? })
}

#[tauri::command]
pub fn my_network_facts(app: AppHandle) -> LearnContext {
    learn_context(&app.state::<AppState>())
}

// ------------------------------------------------------------------------------------------ capturas

#[tauri::command]
pub async fn pcap_open(path: String) -> CmdResult<pcap::Capture> {
    tauri::async_runtime::spawn_blocking(move || pcap::read_file(std::path::Path::new(&path)))
        .await
        .map_err(err)?
}

// ---------------------------------------------------------------------------------------- laboratorio

#[derive(Serialize)]
pub struct LabState {
    on: bool,
    step: usize,
    script: Vec<&'static str>,
}

fn lab_step(state: &AppState) -> usize {
    state.store.lock().unwrap().get_setting("lab_step").ok().flatten().and_then(|s| s.parse().ok()).unwrap_or(0)
}

#[tauri::command]
pub fn lab_state(state: State<AppState>) -> LabState {
    let on = *state.lab.lock().unwrap();
    LabState { on, step: if on { lab_step(&state) } else { 0 }, script: lab::SCRIPT.to_vec() }
}

/// Cambia la base de datos activa (la real o la del laboratorio) y olvida lo que se sabía de la otra.
fn switch_store(state: &AppState, lab_on: bool, wipe: bool) -> CmdResult<()> {
    let prefs: Vec<(String, String)> = {
        let s = state.store.lock().unwrap();
        ["theme", "language"].iter().filter_map(|k| s.get_setting(k).ok().flatten().map(|v| (k.to_string(), v))).collect()
    };
    let mut store = state.store.lock().unwrap();
    // primero se suelta la base de datos que estaba abierta
    *store = Store::in_memory().map_err(err)?;
    if wipe {
        let _ = std::fs::remove_file(lab::db_path());
    }
    *store = if lab_on { Store::open(Some(&lab::db_path())) } else { Store::open(None) }.map_err(err)?;
    // el tema y el idioma se llevan de una base a otra: lo que se cambie en el laboratorio se queda al salir
    for (k, v) in &prefs {
        store.set_setting(k, v).map_err(err)?;
    }
    drop(store);
    *state.lab.lock().unwrap() = lab_on;
    *state.local.lock().unwrap() = None;
    *state.audit.lock().unwrap() = None;
    *state.conn.lock().unwrap() = None;
    Ok(())
}

#[tauri::command]
pub fn lab_enter(state: State<AppState>) -> CmdResult<()> {
    if !*state.lab.lock().unwrap() {
        switch_store(&state, true, false)?;
    }
    Ok(())
}

#[tauri::command]
pub fn lab_exit(state: State<AppState>) -> CmdResult<()> {
    if *state.lab.lock().unwrap() {
        switch_store(&state, false, false)?;
    }
    Ok(())
}

#[tauri::command]
pub fn lab_reset(state: State<AppState>) -> CmdResult<()> {
    if *state.lab.lock().unwrap() {
        switch_store(&state, true, true)?;
    }
    Ok(())
}

/// En el laboratorio, un «escaneo» avanza un paso del guion. Al completarlo cuenta para el certificado.
pub(crate) fn lab_scan(state: &AppState) -> CmdResult<(wifiquien_core::net::LocalNetwork, Vec<wifiquien_core::scanner::Device>)> {
    let step = lab_step(state);
    state.store.lock().unwrap().set_setting("lab_step", &(step + 1).to_string()).map_err(err)?;
    if step + 1 >= lab::SCRIPT.len() {
        let real = Store::open(None).map_err(err)?;
        learn::mark_lab_done(&real).map_err(err)?;
    }
    Ok((lab::local_network(), lab::devices_for_step(step)))
}
