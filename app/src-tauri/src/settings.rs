//! Configuración: arranque, PIN, MQTT, redes, privacidad, versiones, diagnóstico de la instalación y asistente.

use std::collections::BTreeMap;
use std::path::PathBuf;
use std::sync::Mutex;

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter, Manager, State};
use wifiquien_core::db::{KnownNetwork, SCHEMA_VERSION, Store, StoredDevice};
use wifiquien_core::updates::{self, Release};
use wifiquien_core::{adminauth, assistant, mqtt, oui, paths, secret, startup, wifi};

use crate::control::{Ctx, job};
use crate::{AppState, CmdResult, err, reports};

/// Lo que se recuerda entre un paso y el siguiente.
#[derive(Default)]
pub struct Pending {
    /// Instalador ya descargado y verificado.
    installer: Mutex<Option<PathBuf>>,
    /// Resumen que se ha enseñado al usuario: solo se envía este.
    summary: Mutex<Option<String>>,
}

#[derive(Serialize)]
pub struct SettingsView {
    startup: bool,
    startup_supported: bool,
    has_pin: bool,
    mqtt_password: bool,
    assistant_key: bool,
    installed: bool,
    has_vendors: bool,
    data_dir: String,
}

fn view(c: &Ctx) -> SettingsView {
    SettingsView {
        startup: startup::is_enabled(),
        startup_supported: cfg!(windows),
        has_pin: !c.setting(adminauth::SETTING).is_empty(),
        mqtt_password: !c.setting("mqtt_password").is_empty(),
        assistant_key: !c.setting("assistant_key").is_empty(),
        installed: updates::installed(),
        has_vendors: oui::has_database(),
        data_dir: paths::data_dir().display().to_string(),
    }
}

#[tauri::command]
pub async fn settings_view(app: AppHandle) -> CmdResult<SettingsView> {
    job(app, |c| Ok(view(c))).await
}

#[tauri::command]
pub fn startup_set(on: bool) -> CmdResult<()> {
    startup::set_enabled(on).map_err(|e| format!("No se pudo cambiar: {e}"))
}

#[tauri::command]
pub fn open_data_dir(app: AppHandle) -> CmdResult<()> {
    use tauri_plugin_opener::OpenerExt;
    app.opener().open_path(paths::data_dir().display().to_string(), None::<&str>).map_err(err)
}

/// Descarga la base de fabricantes del IEEE. Devuelve cuántos trae.
#[tauri::command]
pub async fn vendors_update() -> CmdResult<usize> {
    tauri::async_runtime::spawn_blocking(oui::update_database).await.map_err(err)?
}

/// `new` vacío quita el PIN.
#[tauri::command]
pub async fn pin_change(app: AppHandle, current: String, new: String) -> CmdResult<()> {
    job(app, move |c| {
        let new = Some(new.as_str()).filter(|n| !n.is_empty());
        c.state.admin.lock().unwrap().change(&c.store, new, &current)
    })
    .await
}

// ------------------------------------------------------------------ MQTT
#[derive(Deserialize)]
pub struct MqttForm {
    enabled: bool,
    host: String,
    port: u16,
    user: String,
    /// Vacía: se deja la que hubiera.
    password: String,
    tls: bool,
    discovery: bool,
}

fn mqtt_settings(c: &Ctx) -> mqtt::Settings {
    mqtt::Settings {
        host: c.setting("mqtt_host"),
        port: c.setting("mqtt_port").parse().unwrap_or(1883),
        username: c.setting("mqtt_user"),
        password: secret::unprotect(&c.setting("mqtt_password")).unwrap_or_default(),
        tls: c.setting("mqtt_tls") == "1",
        discovery: c.setting("mqtt_discovery") != "0",
    }
}

/// Guarda los datos del bróker y, si se pide, prueba la conexión.
#[tauri::command]
pub async fn mqtt_save(app: AppHandle, form: MqttForm, test: bool) -> CmdResult<()> {
    job(app, move |c| {
        let host = form.host.trim();
        if form.port == 0 {
            return Err("El puerto no es válido.".into());
        }
        if form.enabled && host.is_empty() {
            return Err("Falta la dirección del bróker.".into());
        }
        let before = c.setting("mqtt_host");
        let set = |k: &str, v: &str| c.store.set_setting(k, v).map_err(err);
        if !form.password.is_empty() {
            set("mqtt_password", &secret::protect(&form.password)?)?;
        } else if before != host && !c.setting("mqtt_password").is_empty() {
            // una contraseña solo se envía al bróker para el que se escribió
            return Err("Has cambiado la dirección: escribe también la contraseña.".into());
        }
        let flag = |b: bool| if b { "1" } else { "0" };
        set("mqtt_enabled", flag(form.enabled))?;
        set("mqtt_host", host)?;
        set("mqtt_port", &form.port.to_string())?;
        set("mqtt_user", form.user.trim())?;
        set("mqtt_tls", flag(form.tls))?;
        set("mqtt_discovery", flag(form.discovery))?;
        if test { mqtt::test_connection(&mqtt_settings(c)) } else { Ok(()) }
    })
    .await
}

/// Después de cada escaneo, si está activado. Va en su propio hilo: el bróker puede no contestar.
pub fn publish_mqtt(app: &AppHandle, found: &[StoredDevice]) {
    let (app, count) = (app.clone(), found.len());
    let new: Vec<StoredDevice> = found.iter().filter(|d| d.is_new).cloned().collect();
    std::thread::spawn(move || {
        let state = app.state::<AppState>();
        let Ok(c) = Ctx::new(&state) else { return };
        if c.lab || c.setting("mqtt_enabled") != "1" {
            return;
        }
        let s = mqtt_settings(&c);
        let people = (c.setting("people_presence") == "1").then(|| c.store.people(&c.net).unwrap_or_default());
        let msgs = mqtt::messages(&c.net, count, &new, people.as_deref(), s.discovery);
        if let Err(e) = mqtt::publish_all(&s, &msgs) {
            let _ = c.store.add_event(&c.net, "config", &format!("MQTT: no se pudo publicar ({e})"), "");
        }
    });
}

// ------------------------------------------------------------------ redes guardadas y privacidad
#[derive(Serialize)]
pub struct Networks {
    current: String,
    list: Vec<KnownNetwork>,
}

#[tauri::command]
pub async fn networks(app: AppHandle) -> CmdResult<Networks> {
    job(app, |c| Ok(Networks { current: c.net.clone(), list: c.store.known_networks().map_err(err)? })).await
}

#[tauri::command]
pub async fn network_rename(app: AppHandle, network: String, name: String) -> CmdResult<()> {
    job(app, move |c| c.store.rename_network(&network, &name).map_err(err)).await
}

/// Borra todo lo guardado de una red. No se puede deshacer: la interfaz lo confirma antes.
#[tauri::command]
pub async fn network_delete(app: AppHandle, network: String) -> CmdResult<()> {
    job(app, move |c| {
        c.admin()?;
        c.store.delete_network_data(&network).map_err(err)
    })
    .await
}

#[tauri::command]
pub async fn table_counts(app: AppHandle) -> CmdResult<BTreeMap<String, i64>> {
    job(app, |c| c.store.table_counts().map_err(err)).await
}

/// Guarda los días de retención y limpia ya. Devuelve cuántas filas se han resumido o borrado.
#[tauri::command]
pub async fn retention_apply(app: AppHandle, raw_days: u32, days: u32) -> CmdResult<usize> {
    job(app, move |c| {
        if !(1..=90).contains(&raw_days) || !(30..=3650).contains(&days) {
            return Err("El detalle va de 1 a 90 días y el historial de 30 a 3650.".into());
        }
        c.store.set_setting("retention_raw_days", &raw_days.to_string()).map_err(err)?;
        c.store.set_setting("retention_days", &days.to_string()).map_err(err)?;
        Ok(c.store.apply_retention(raw_days.into(), days.into()).map_err(err)?.values().sum())
    })
    .await
}

#[tauri::command]
pub async fn data_export(app: AppHandle, path: String) -> CmdResult<()> {
    job(app, move |c| {
        let text = serde_json::to_string_pretty(&c.store.export_all().map_err(err)?).map_err(err)?;
        std::fs::write(&path, text).map_err(|e| format!("No se pudo guardar: {e}"))
    })
    .await
}

// ------------------------------------------------------------------ diagnóstico de la instalación
fn on_path(cmd: &str) -> bool {
    let exts: &[&str] = if cfg!(windows) { &["exe", "com"] } else { &[""] };
    let Some(path) = std::env::var_os("PATH") else { return false };
    std::env::split_paths(&path).any(|d| exts.iter().any(|e| d.join(cmd).with_extension(e).is_file()))
}

#[tauri::command]
pub async fn install_diag(app: AppHandle) -> CmdResult<String> {
    job(app, |c| {
        let yes = |b: bool, y: &str, n: &str| if b { y.to_string() } else { n.to_string() };
        let mut l = vec![
            format!("WifiQuién {}", wifiquien_core::VERSION),
            format!(
                "Sistema: {} {} ({})",
                sysinfo::System::name().unwrap_or_else(|| std::env::consts::OS.into()),
                sysinfo::System::os_version().unwrap_or_default(),
                std::env::consts::ARCH
            ),
            format!("WebView: {}", tauri::webview_version().unwrap_or_else(|_| "no encontrado".into())),
            format!("Instalación: {}", yes(updates::installed(), "con instalador", "portátil")),
            format!("Carpeta de datos: {}", paths::data_dir().display()),
            format!("Esquema de la base de datos: {} (esperado {SCHEMA_VERSION})", c.setting("schema_version")),
            format!("Integridad de la base de datos: {}", c.store.integrity().map_err(err)?),
            format!("Cifrado de contraseñas (DPAPI): {}", yes(secret::protect("x").is_ok(), "disponible", "no disponible")),
            format!("Base de fabricantes: {}", yes(oui::has_database(), "cargada", "falta (descárgala en General)")),
            format!("Método de control: {}", c.adapter()?.name()),
        ];
        for cmd in ["ping", "arp", if cfg!(windows) { "netsh" } else { "ip" }] {
            l.push(format!("Orden del sistema «{cmd}»: {}", yes(on_path(cmd), "OK", "no encontrada")));
        }
        Ok(l.join("\n"))
    })
    .await
}

// ------------------------------------------------------------------ versiones
fn mark_checked(store: &Store) {
    let _ = store.set_setting("update_last", &wifiquien_core::util::now_iso());
}

#[tauri::command]
pub async fn update_check(app: AppHandle) -> CmdResult<Release> {
    tauri::async_runtime::spawn_blocking(move || {
        let r = updates::latest()?;
        mark_checked(&app.state::<AppState>().store.lock().unwrap());
        Ok(r)
    })
    .await
    .map_err(err)?
}

/// Descarga y comprueba el instalador. No instala nada: eso lo hace `update_install` cuando el usuario acepta.
#[tauri::command]
pub async fn update_download(app: AppHandle) -> CmdResult<Release> {
    tauri::async_runtime::spawn_blocking(move || {
        if !updates::installed() {
            return Err(updates::PORTABLE_STEPS.to_string());
        }
        let emitter = app.clone();
        let progress = move |done: u64, total: u64| {
            let _ = emitter.emit("update-progress", serde_json::json!({"done": done, "total": total}));
        };
        let (rel, path) = updates::prepare(&paths::data_dir().join("actualizaciones"), &progress)?;
        *app.state::<Pending>().installer.lock().unwrap() = path;
        Ok(rel)
    })
    .await
    .map_err(err)?
}

#[tauri::command]
pub fn update_install(app: AppHandle, pending: State<Pending>) -> CmdResult<()> {
    let path = pending.installer.lock().unwrap().take().ok_or("Primero hay que descargar la versión nueva.")?;
    updates::launch_installer(&path)?;
    app.exit(0);
    Ok(())
}

/// Aviso de versiones: solo si el usuario lo activó, y como mucho una vez al día.
pub fn daily_update_check(app: &AppHandle, c: &Ctx) {
    if c.setting("update_check") != "1" || !updates::due(Some(c.setting("update_last")).filter(|s| !s.is_empty()).as_deref(), crate::control::now()) {
        return;
    }
    mark_checked(&c.store);
    if let Ok(r) = updates::latest()
        && r.newer
        && c.setting("update_notified") != r.version
    {
        let _ = c.store.set_setting("update_notified", &r.version);
        crate::notify(app, "WifiQuién", &format!("Hay una versión nueva: {}. Mira Configuración → Preferencias.", r.version));
    }
}

// ------------------------------------------------------------------ asistente
/// `key` vacía borra la clave guardada.
#[tauri::command]
pub async fn assistant_key(app: AppHandle, key: String) -> CmdResult<()> {
    job(app, move |c| {
        let key = key.trim();
        let value = if key.is_empty() { String::new() } else { secret::protect(key)? };
        c.store.set_setting("assistant_key", &value).map_err(err)
    })
    .await
}

/// Prepara el resumen anónimo y lo devuelve para que el usuario lo lea. No envía nada.
#[tauri::command]
pub async fn assistant_prepare(app: AppHandle) -> CmdResult<String> {
    job(app.clone(), move |c| {
        c.real()?;
        let status = wifi::status();
        let (diagnosis, perf) = reports::diagnose(c, 24.0, Some(&status))?;
        let devices = c.store.devices_with_status(&c.net).map_err(err)?;
        let mut names: Vec<Option<String>> = vec![status.ssid.clone(), c.store.network_profile(&c.net).map_err(err)?.name];
        names.extend(status.neighbors.iter().map(|n| Some(n.ssid.clone())));
        for d in &devices {
            names.extend([d.alias.clone(), d.hostname.clone(), d.owner.clone(), d.room.clone()]);
        }
        names.push(Some(wifiquien_core::messenger::sender_identity(&c.store).1));
        let names: Vec<String> = names.into_iter().flatten().collect();
        let speed = c.store.speeds(&c.net, 1).map_err(err)?.into_iter().next();
        let text = assistant::build_summary(
            &assistant::Facts {
                diagnosis: Some(&diagnosis),
                perf: Some(&perf),
                wifi: Some(&status),
                speed: speed.map(|s| (s.down_mbps, s.up_mbps)),
                devices_online: Some(devices.iter().filter(|d| d.online).count()),
                contracted_down: reports::contracted(c),
            },
            &names,
        );
        *app.state::<Pending>().summary.lock().unwrap() = Some(text.clone());
        Ok(text)
    })
    .await
}

/// Envía exactamente el último resumen enseñado.
#[tauri::command]
pub async fn assistant_send(app: AppHandle) -> CmdResult<assistant::Reply> {
    job(app.clone(), move |c| {
        c.real()?;
        if c.setting("assistant_enabled") != "1" {
            return Err("Activa primero el asistente.".into());
        }
        let key = secret::unprotect(&c.setting("assistant_key")).map_err(|_| "Guarda primero tu clave de la API.")?;
        let text = app.state::<Pending>().summary.lock().unwrap().clone().ok_or("Prepara primero el resumen.")?;
        assistant::explain(&text, &key)
    })
    .await
}
