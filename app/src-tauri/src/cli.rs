//! Línea de comandos de WifiQuién, dentro del mismo ejecutable que la ventana.
//!
//! `WifiQuien.exe` sin nada (o con `--minimized`, o `gui`) abre la ventana; con una orden
//! (`WifiQuien.exe devices`, `WifiQuien.exe seguridad`…) trabaja en la consola y termina.
//! Mensajes, órdenes y códigos de salida son los de la 0.9.1 (`py -m wifiquien`).

use std::io::Write;
use std::net::{IpAddr, Ipv4Addr};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use clap::{Parser, Subcommand};
use wifiquien_core::alerts::{self, AlertCenter};
use wifiquien_core::audit::{self, AuditInput};
use wifiquien_core::db::{Store, StoredDevice, minutes_between};
use wifiquien_core::learn::{pcap, subnet};
use wifiquien_core::net::{self, LocalNetwork};
use wifiquien_core::ports::{self, Risk};
use wifiquien_core::report::{self, ReportInput};
use wifiquien_core::util::{ago, iso_hours_ago, round_to};
use wifiquien_core::{
    classify, dhcp, dns_check, host_security, ipv6, linequality, messenger, monitor, netdiag, oui, paths, privacy,
    router_check, router_info, scanner, security, speedtest, traffic, updates, upnp, wifi,
};

const NOTICE: &str = "Aviso: WifiQuién solo escanea la red a la que está conectado este equipo.\n\
Úsalo solo en redes tuyas o con permiso de su dueño. Es una herramienta para mirar, no para entrar.";
const NOT_FOUND: &str = "No encuentro ese dispositivo. Usa la IP o la MAC que sale en `wifiquien devices`.";

#[derive(Parser)]
#[command(name = "WifiQuién", bin_name = "wifiquien", version, about = "WifiQuién: mira quién está en tu wifi.")]
struct Cli {
    #[arg(long, hide = true)]
    db: Option<PathBuf>,
    #[command(subcommand)]
    cmd: Option<Cmd>,
}

#[derive(Subcommand)]
enum Cmd {
    /// Escanea tu red (por defecto)
    Scan {
        /// Salida en JSON
        #[arg(long)]
        json: bool,
    },
    /// Lista los dispositivos guardados
    Devices,
    /// Pone nombre a un dispositivo
    Rename {
        /// IP o MAC
        device: String,
        #[arg(required = true, num_args = 1..)]
        name: Vec<String>,
    },
    /// Marca un dispositivo como conocido
    Known {
        /// IP o MAC
        device: String,
        /// Marcarlo como desconocido
        #[arg(long)]
        unset: bool,
    },
    /// Revisa los puertos comunes de un equipo de tu red
    Ports { ip: String },
    /// Exporta los dispositivos a CSV
    Export { file: PathBuf },
    /// Descarga la base de fabricantes del IEEE
    UpdateOui,
    /// Revisa la seguridad de tu router
    Router,
    /// Historial de aparatos que entran y salen
    History {
        #[arg(long, default_value_t = 30)]
        limit: i64,
    },
    /// Calidad del wifi: señal, banda, canal y redes vecinas
    Wifi,
    /// Cortes de Internet y de la red
    Cortes {
        /// Comprobar la conexión ahora (hace ping a 1.1.1.1)
        #[arg(long)]
        check: bool,
        #[arg(long, default_value_t = 30)]
        limit: i64,
    },
    /// Puertos que tus aparatos han abierto hacia Internet (UPnP)
    PuertosInternet,
    /// Busca señales de suplantación del router y MAC duplicadas
    Seguridad,
    /// Enciende un equipo de tu red (Wake-on-LAN)
    Wol {
        /// MAC del equipo a despertar
        mac: String,
    },
    /// Guarda un informe de tu red (.html o .pdf)
    Informe {
        /// Archivo .html o .pdf a crear
        file: PathBuf,
    },
    /// ¿Hay más de un servidor DHCP en tu red?
    Dhcp,
    /// Comprueba tu DNS (servidores, secuestro, redirección de errores)
    Dns,
    /// Test de velocidad (usa speed.cloudflare.com)
    Velocidad {
        #[arg(long, hide = true)]
        json: bool,
    },
    /// Direcciones IPv6 de este equipo y vecinos
    Ipv6,
    /// Quién ha llegado y quién se ha ido desde hace X horas
    Comparar {
        #[arg(long, default_value_t = 24.0)]
        horas: f64,
    },
    /// Alertas sin revisar del detector de intrusos y de seguridad
    Alertas {
        /// Incluir las ya revisadas
        #[arg(long)]
        todas: bool,
        /// Marcar todas como revisadas
        #[arg(long)]
        revisar: bool,
        #[arg(long, default_value_t = 50)]
        limit: i64,
    },
    /// Auditoría de seguridad con puntuación (solo lectura)
    Auditoria,
    /// Velocidad actual de Internet (router) y de este equipo
    Trafico {
        #[arg(long, default_value_t = 10)]
        segundos: u64,
    },
    /// Seguridad de este equipo: cortafuegos, puertos en escucha y carpetas compartidas
    Equipo,
    /// Pérdida de paquetes y jitter (pings a 1.1.1.1)
    Calidad {
        /// Además, prueba de saturación (bufferbloat)
        #[arg(long)]
        saturacion: bool,
    },
    /// Explica en español una captura de Wireshark (.pcap/.pcapng)
    Pcap {
        archivo: PathBuf,
        /// Paquetes a mostrar (por defecto 30)
        #[arg(long, default_value_t = 30)]
        limite: usize,
    },
    /// Calculadora de subredes (IPv4/IPv6) y VLSM, sin tocar la red
    Subred {
        /// 192.168.1.130/26, 10.0.0.0 255.255.0.0 entre comillas o una IPv6
        red: String,
        /// Divide la red en subredes de ese prefijo
        #[arg(long, value_name = "PREFIJO")]
        dividir: Option<u8>,
        /// Reparte la red con VLSM
        #[arg(long, num_args = 1.., value_name = "NOMBRE:EQUIPOS")]
        vlsm: Vec<String>,
    },
    /// Ping (una vez o continuo) con pérdida, latencia y jitter
    Ping {
        destino: String,
        /// De 1 a 500 (por defecto 4)
        #[arg(long, default_value_t = 4)]
        veces: u32,
        /// Segundos entre pings, de 0,5 a 60
        #[arg(long, default_value_t = 1.0)]
        intervalo: f64,
    },
    /// Traceroute: saltos hasta un destino
    Traza {
        destino: String,
        /// Máximo de saltos (hasta 30)
        #[arg(long, default_value_t = 15)]
        saltos: u32,
    },
    /// Resolución DNS de un nombre o nombre de una IP
    Resolver { nombre: String },
    /// Prueba de conexión TCP a un aparato de tu red
    Tcp { ip: String, puerto: u16 },
    /// Recibir avisos de otros equipos WifiQuién de tu red (voluntario)
    Agente {
        /// Nombre con el que te ven
        #[arg(long)]
        nombre: Option<String>,
        #[arg(long, default_value_t = messenger::PORT)]
        puerto: u16,
        /// Dirección local donde escuchar
        #[arg(long, default_value = "0.0.0.0")]
        escucha: String,
        /// No mostrar código de emparejamiento
        #[arg(long)]
        sin_codigo: bool,
        /// Ver remitentes emparejados y últimos avisos
        #[arg(long)]
        lista: bool,
        /// Quitar un remitente
        #[arg(long, value_name = "ID")]
        revocar: Option<String>,
    },
    /// Buscar e instalar la última versión (verifica SHA256)
    Actualizar {
        /// No preguntar antes de instalar
        #[arg(long)]
        si: bool,
    },
    /// Abre la ventana
    Gui {
        /// Arrancar en la bandeja del sistema
        #[arg(long)]
        minimized: bool,
    },
}

// ------------------------------------------------------------------------------------- arranque

/// Si los argumentos piden una orden, la ejecuta y devuelve el código de salida.
/// `None` = hay que abrir la ventana.
pub fn try_run() -> Option<i32> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.is_empty() || args.iter().all(|a| a == "--minimized") {
        return None;
    }
    let cli = match Cli::try_parse() {
        Ok(c) => c,
        Err(e) => {
            attach_console();
            e.exit();
        }
    };
    if matches!(cli.cmd, Some(Cmd::Gui { .. })) {
        return None; // la ventana ya mira --minimized en los argumentos
    }
    attach_console();
    install_ctrl_c();
    Some(run(cli))
}

/// La versión publicada no tiene consola propia (es una aplicación de ventana): se engancha a la de quien la
/// llamó, para escribir en ella y recibir Ctrl+C. Si la salida ya iba a un archivo o a otro programa, se respeta.
#[cfg(windows)]
fn attach_console() {
    unsafe extern "system" {
        fn AttachConsole(pid: u32) -> i32;
        fn GetStdHandle(which: u32) -> isize;
        fn SetStdHandle(which: u32, handle: isize) -> i32;
    }
    const ATTACH_PARENT_PROCESS: u32 = u32::MAX;
    const STD: [u32; 3] = [-10i32 as u32, -11i32 as u32, -12i32 as u32]; // entrada, salida, errores
    // SAFETY: llamadas a la API de consola de Windows con valores, sin punteros.
    unsafe {
        let before = STD.map(|id| GetStdHandle(id));
        if AttachConsole(ATTACH_PARENT_PROCESS) != 0 {
            for (id, h) in STD.into_iter().zip(before) {
                if h != 0 && h != -1 {
                    SetStdHandle(id, h);
                }
            }
        }
    }
}

#[cfg(not(windows))]
fn attach_console() {}

/// Ctrl+C: las órdenes que van en bucle (ping, agente) paran y resumen; las demás terminan con 130.
static LOOPING: AtomicBool = AtomicBool::new(false);
static STOP: AtomicBool = AtomicBool::new(false);

fn install_ctrl_c() {
    let _ = ctrlc::set_handler(|| {
        if LOOPING.load(Ordering::SeqCst) {
            STOP.store(true, Ordering::SeqCst);
        } else {
            println!("\nCancelado.");
            std::process::exit(130);
        }
    });
}

/// Espera troceada para poder parar con Ctrl+C.
fn sleep_unless_stopped(d: Duration) {
    let end = std::time::Instant::now() + d;
    while !STOP.load(Ordering::SeqCst) && std::time::Instant::now() < end {
        std::thread::sleep(Duration::from_millis(50).min(end - std::time::Instant::now()));
    }
}

fn run(cli: Cli) -> i32 {
    if let Some(dir) = std::env::current_exe().ok().and_then(|p| p.parent().map(Path::to_path_buf)) {
        oui::set_bundled_file(dir.join("data").join("oui.csv"));
    }
    let mut store = match Store::open(cli.db.as_deref()) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("Error: No puedo abrir la base de datos: {e}");
            return 1;
        }
    };
    let cmd = cli.cmd.unwrap_or(Cmd::Scan { json: false });
    if !matches!(cmd, Cmd::UpdateOui) && store.get_setting("notice_shown").ok().flatten().is_none() {
        println!("{NOTICE}\n");
        let _ = store.set_setting("notice_shown", "1");
    }
    match dispatch(cmd, &mut store) {
        Ok(code) => code,
        Err(e) => {
            eprintln!("Error: {e}");
            1
        }
    }
}

type Res = Result<i32, String>;

fn e<E: std::fmt::Display>(x: E) -> String {
    x.to_string()
}

fn dispatch(cmd: Cmd, store: &mut Store) -> Res {
    match cmd {
        Cmd::Scan { json } => cmd_scan(store, json),
        Cmd::Devices => cmd_devices(store),
        Cmd::Rename { device, name } => {
            if store.rename(&network()?, &device, &name.join(" ")).map_err(e)? {
                println!("Nombre guardado.");
                return Ok(0);
            }
            println!("{NOT_FOUND}");
            Ok(1)
        }
        Cmd::Known { device, unset } => {
            if store.set_known(&network()?, &device, !unset).map_err(e)? {
                println!("{}", if unset { "Marcado como desconocido." } else { "Marcado como conocido." });
                return Ok(0);
            }
            println!("{NOT_FOUND}");
            Ok(1)
        }
        Cmd::Ports { ip } => cmd_ports(store, &ip),
        Cmd::Export { file } => {
            let n = crate::devices::write_devices_csv(&store.devices(&network()?).map_err(e)?, &file)?;
            println!("Exportados {n} dispositivos a {}", file.display());
            Ok(0)
        }
        Cmd::UpdateOui => {
            println!("Descargando la base de fabricantes del IEEE ({})...", oui::IEEE_URL);
            println!("Listo: {} fabricantes.", oui::update_database()?);
            Ok(0)
        }
        Cmd::Router => cmd_router(store),
        Cmd::History { limit } => cmd_history(store, limit),
        Cmd::Wifi => cmd_wifi(),
        Cmd::Cortes { check, limit } => cmd_cortes(store, check, limit),
        Cmd::PuertosInternet => cmd_puertos_internet(),
        Cmd::Seguridad => cmd_seguridad(store),
        Cmd::Wol { mac } => match netdiag::wake(&mac) {
            Ok(()) => {
                println!(
                    "Paquete de encendido enviado a {mac}. Si el equipo tiene Wake-on-LAN activado y va por cable, \
                     debería encenderse en unos segundos."
                );
                Ok(0)
            }
            Err(err) => {
                eprintln!("No se pudo enviar: {err}");
                Ok(1)
            }
        },
        Cmd::Informe { file } => cmd_informe(store, &file),
        Cmd::Dhcp => {
            let local = net::detect()?;
            println!("Preguntando quién reparte las IPs (se envía un DHCPDISCOVER; no se acepta ninguna oferta)...");
            let offers = dhcp::discover(&local.ip, local.mac.as_deref(), Duration::from_secs(4))?;
            for o in &offers {
                println!(
                    "  Servidor {}: ofrece {}, router {}, DNS {}",
                    o.server,
                    o.offered_ip.as_deref().unwrap_or("None"),
                    o.router.as_deref().unwrap_or("None"),
                    if o.dns.is_empty() { "—".to_string() } else { o.dns.join(", ") }
                );
            }
            let (level, text) = dhcp::verdict(&offers, scanner::default_gateway().as_deref());
            print_levels(&[(level, text)]);
            Ok(0)
        }
        Cmd::Dns => {
            let rep = dns_check::check(&dns_check::resolve, dns_check::system_servers());
            print_levels(&dns_check::verdict(&rep, scanner::default_gateway().as_deref()));
            Ok(0)
        }
        Cmd::Velocidad { json } => {
            println!("Test de velocidad con speed.cloudflare.com (Cloudflare verá tu IP pública). Unos 20 segundos...");
            let bar = |d: u32, t: u32| {
                if !json {
                    progress("Midiendo", d as usize, t as usize)
                }
            };
            let r = speedtest::run_test(&bar, 10.0)?;
            store.record_speed(&network()?, r.down_mbps, r.up_mbps, r.ping_ms).map_err(e)?;
            println!("Bajada {} Mbps · Subida {} Mbps · Latencia {} ms", py(r.down_mbps), py(r.up_mbps), py(r.ping_ms));
            println!("Tu conexión es {}.", speedtest::speed_words(r.down_mbps));
            Ok(0)
        }
        Cmd::Ipv6 => {
            let info = ipv6::gather(true);
            println!(
                "Este equipo {}",
                if info.has_global { "tiene IPv6 pública." } else { "solo tiene IPv6 de enlace local (fe80::)." }
            );
            for a in &info.own {
                println!("  {a}");
            }
            if !info.neighbors.is_empty() {
                println!("\nVecinos IPv6:");
                for (mac, addrs) in &info.neighbors {
                    println!("  {mac}  {}", addrs.join(", "));
                }
            }
            Ok(0)
        }
        Cmd::Comparar { horas } => cmd_comparar(store, horas),
        Cmd::Alertas { todas, revisar, limit } => cmd_alertas(store, todas, revisar, limit),
        Cmd::Auditoria => cmd_auditoria(store),
        Cmd::Trafico { segundos } => cmd_trafico(store, segundos),
        Cmd::Equipo => {
            let rep = host_security::gather(None);
            for err in &rep.errors {
                println!("Aviso: {err}");
            }
            for f in host_security::findings(&rep) {
                let mark = if f.passed { "OK ".to_string() } else { format!("[{}]", f.severity) };
                println!("{mark} {}: {}", f.title, f.detail);
                if !f.advice.is_empty() && !f.passed {
                    println!("      Qué hacer: {}", f.advice);
                }
            }
            let mut open: Vec<u16> = rep.listeners.iter().filter(|x| x.everywhere()).map(|x| x.port).collect();
            open.sort_unstable();
            open.dedup();
            let list = open.iter().map(u16::to_string).collect::<Vec<_>>().join(", ");
            println!("Puertos en escucha para toda la red: {}", if list.is_empty() { "ninguno" } else { &list });
            Ok(0)
        }
        Cmd::Calidad { saturacion } => {
            println!("Aviso: se envían 20 pings a 1.1.1.1 (Cloudflare).");
            let q = linequality::measure(
                linequality::INTERNET_TARGET,
                20,
                Duration::from_millis(200),
                &scanner::ping_ms,
            );
            println!("Pérdida: {} % · media {} ms · jitter {} ms", py(Some(q.loss_pct)), py(q.avg_ms), py(q.jitter_ms));
            println!("{}", linequality::quality_words(&q).1);
            if saturacion {
                println!("Prueba de saturación: se descargan datos de relleno de speed.cloudflare.com unos 10 segundos…");
                let r = linequality::bufferbloat_test(&|_, _| {}, 10.0);
                println!(
                    "Nota {}: en reposo {} ms, con la línea llena {} ms (+{} ms). {}",
                    r.grade,
                    py(r.idle_ms),
                    py(r.loaded_ms),
                    py(r.increase_ms),
                    r.grade_text
                );
            }
            Ok(0)
        }
        Cmd::Pcap { archivo, limite } => {
            let cap = match pcap::read_file(&archivo) {
                Ok(c) => c,
                Err(err) => {
                    println!("No se pudo abrir: {err}");
                    return Ok(1);
                }
            };
            let st = &cap.stats;
            let protos: Vec<String> = st.protocols.iter().take(8).map(|(p, n)| format!("{p} ({n})")).collect();
            println!("{} paquetes en {} s. Protocolos: {}", st.packets, py(Some(st.duration)), protos.join(", "));
            for p in cap.packets.iter().take(limite) {
                println!(
                    "{:>5} {:>9.3}s {:>17} -> {:<17} {:<8} {}",
                    p.number, p.time, p.src, p.dst, p.protocol, p.summary
                );
            }
            Ok(0)
        }
        Cmd::Subred { red, dividir, vlsm } => cmd_subred(&red, dividir, &vlsm),
        Cmd::Ping { destino, veces, intervalo } => cmd_ping(&destino, veces, intervalo),
        Cmd::Traza { destino, saltos } => {
            let host = netdiag::valid_target(&destino)?;
            let res = match netdiag::traceroute(&host, saltos.clamp(1, netdiag::TRACE_MAX_HOPS), 1000) {
                Ok(r) if r.error.is_empty() => r,
                Ok(r) => {
                    println!("{}", r.error);
                    return Ok(1);
                }
                Err(err) => {
                    println!("{err}");
                    return Ok(1);
                }
            };
            for h in &res.hops {
                let times: Vec<String> = h.times_ms.iter().map(|x| format!("{} ms", g(Some(*x)))).collect();
                let times = if times.is_empty() { "*".to_string() } else { times.join(", ") };
                println!("  {:>2}  {:<40} {times}", h.n, h.ip.as_deref().unwrap_or("*"));
            }
            println!(
                "{} al destino en {} saltos ({:.1} s)",
                if res.reached { "Llega" } else { "No llega" },
                res.hops.len(),
                res.elapsed
            );
            Ok(if res.reached { 0 } else { 1 })
        }
        Cmd::Resolver { nombre } => {
            let q = netdiag::valid_target(&nombre)?;
            let r = if q.parse::<IpAddr>().is_ok() { netdiag::reverse(&q) } else { netdiag::resolve(&q) }?;
            let what = if r.answers.is_empty() { r.error.clone() } else { r.answers.join(", ") };
            println!("{}: {what} ({:.0} ms)", r.query, r.elapsed * 1000.0);
            Ok(if r.answers.is_empty() { 1 } else { 0 })
        }
        Cmd::Tcp { ip, puerto } => {
            let local_net = net::detect().ok().map(|l| l.network.to_string());
            let r = match netdiag::tcp_check(&ip, puerto, local_net.as_deref(), 2.0) {
                Ok(r) => r,
                Err(err) => {
                    println!("{err}");
                    return Ok(2);
                }
            };
            let ms = r.ms.map(|m| format!(" {} ms", g(Some(m)))).unwrap_or_default();
            let err = if r.error.is_empty() { String::new() } else { format!(" · {}", r.error) };
            println!("{}:{} → {}{ms}{err}", r.target, r.port, r.state);
            Ok(if r.state == "abierto" { 0 } else { 1 })
        }
        Cmd::Agente { nombre, puerto, escucha, sin_codigo, lista, revocar } => {
            cmd_agente(nombre, puerto, &escucha, sin_codigo, lista, revocar)
        }
        Cmd::Actualizar { si } => cmd_actualizar(si),
        Cmd::Gui { .. } => Ok(0), // no llega aquí: la abre try_run
    }
}

// ------------------------------------------------------------------------------------- utilidades

fn network() -> Result<String, String> {
    Ok(net::detect()?.network.to_string())
}

/// Número como lo escribía la 0.9.1 (sin ceros de sobra); «—» si no hay dato.
fn g(v: Option<f64>) -> String {
    match v {
        Some(x) => format!("{}", round_to(x, 3)),
        None => "—".into(),
    }
}

/// Número tal cual lo imprimía Python en la 0.9.1: «1.0», «12.5», «None».
fn py(v: Option<f64>) -> String {
    match v {
        None => "None".into(),
        Some(x) if x.is_finite() && x.fract() == 0.0 => format!("{x:.1}"),
        Some(x) => format!("{x}"),
    }
}

fn progress(label: &str, done: usize, total: usize) {
    if total == 0 {
        return;
    }
    let width = 30;
    let filled = width * done / total;
    if done != total && done > 0 && filled == width * (done - 1) / total {
        return; // solo redibujar cuando avanza la barra
    }
    print!("\r{label} [{}{}] {done}/{total}", "#".repeat(filled), ".".repeat(width - filled));
    let _ = std::io::stdout().flush();
    if done == total {
        println!();
    }
}

fn table(rows: &[Vec<String>], headers: &[&str]) -> String {
    let len = |s: &str| s.chars().count();
    let widths: Vec<usize> =
        (0..headers.len()).map(|i| rows.iter().map(|r| len(&r[i])).chain([len(headers[i])]).max().unwrap_or(0)).collect();
    let pad = |s: &str, w: usize| format!("{s}{}", " ".repeat(w.saturating_sub(len(s))));
    let mut out = vec![
        headers.iter().zip(&widths).map(|(h, w)| pad(h, *w)).collect::<Vec<_>>().join("  "),
        widths.iter().map(|w| "-".repeat(*w)).collect::<Vec<_>>().join("  "),
    ];
    for r in rows {
        out.push(r.iter().zip(&widths).map(|(c, w)| pad(c, *w)).collect::<Vec<_>>().join("  "));
    }
    out.join("\n")
}

fn print_levels<S: AsRef<str>>(items: &[(&str, S)]) {
    for (level, text) in items {
        let mark = match *level {
            "ok" => "[ BIEN ]",
            "ojo" => "[REVISA]",
            "riesgo" => "[RIESGO]",
            "manual" => "[  ??  ]",
            _ => "[    ]",
        };
        println!("{mark} {}", text.as_ref());
    }
}

fn when(iso: &str) -> String {
    iso.replace('T', " ").chars().take(16).collect()
}

fn ip_key(ip: Option<&str>) -> u32 {
    ip.and_then(|i| i.parse::<Ipv4Addr>().ok()).map(u32::from).unwrap_or(0)
}

fn type_label(d: &StoredDevice) -> &'static str {
    classify::label(Some(&d.device_type()))
}

// ------------------------------------------------------------------------------------- órdenes

fn cmd_scan(store: &mut Store, json: bool) -> Res {
    let local = net::detect()?;
    let network = local.network.to_string();
    if !oui::has_database() {
        println!("Consejo: ejecuta `wifiquien update-oui` para ver el fabricante de cada aparato.\n");
    }
    println!("Red: {network}  ·  Este equipo: {}", local.ip);
    let bar = |d: usize, t: usize| progress("Escaneando", d, t);
    let found = scanner::scan(&local, if json { None } else { Some(&bar) });
    let mut stored = store.record_scan(&network, &found).map_err(e)?;
    if json {
        println!("{}", serde_json::to_string_pretty(&stored).map_err(e)?);
        return Ok(0);
    }
    let new = stored.iter().filter(|d| d.is_new).count();
    println!(
        "\nHay {} dispositivos en tu wifi{}",
        stored.len(),
        if new > 0 { format!(", {new} nuevo(s).") } else { ".".into() }
    );
    stored.sort_by_key(|d| ip_key(d.ip.as_deref()));
    let rows: Vec<Vec<String>> = stored
        .iter()
        .map(|d| {
            let estado = if d.is_new { "NUEVO" } else if d.known { "Conocido" } else { "Desconocido" };
            vec![
                d.ip.clone().unwrap_or_default(),
                type_label(d).into(),
                d.display_name(),
                d.vendor.clone().unwrap_or_default(),
                d.mac.clone().unwrap_or_default(),
                estado.into(),
            ]
        })
        .collect();
    println!("{}", table(&rows, &["IP", "Tipo", "Nombre", "Fabricante", "MAC", "Estado"]));
    if new > 0 {
        println!("\nSi no reconoces un aparato nuevo, cambia la contraseña del wifi.");
        println!("Para marcarlo como tuyo: wifiquien known <IP o MAC>");
    }
    Ok(0)
}

fn cmd_devices(store: &Store) -> Res {
    let devs = store.devices(&network()?).map_err(e)?;
    if devs.is_empty() {
        println!("Todavía no hay dispositivos guardados. Ejecuta `wifiquien scan`.");
        return Ok(0);
    }
    let rows: Vec<Vec<String>> = devs
        .iter()
        .map(|d| {
            vec![
                d.ip.clone().unwrap_or_default(),
                type_label(d).into(),
                d.display_name(),
                d.vendor.clone().unwrap_or_default(),
                d.mac.clone().unwrap_or_default(),
                if d.known { "Sí" } else { "No" }.into(),
                d.last_seen.clone(),
            ]
        })
        .collect();
    println!("{}", table(&rows, &["IP", "Tipo", "Nombre", "Fabricante", "MAC", "Conocido", "Visto"]));
    Ok(0)
}

fn cmd_ports(store: &Store, ip: &str) -> Res {
    let local = net::detect()?;
    let Ok(addr) = ip.parse::<Ipv4Addr>() else {
        println!("Esa IP no es válida.");
        return Ok(1);
    };
    if !local.network.contains(addr) {
        println!("Solo se pueden revisar equipos de tu red ({}).", local.network);
        return Ok(1);
    }
    println!("Revisando puertos comunes de {ip}...");
    let open = scanner::scan_ports(ip, None, Duration::from_millis(500));
    store.set_ports(&local.network.to_string(), ip, &open).map_err(e)?;
    if open.is_empty() {
        println!("No hay puertos comunes abiertos. Bien.");
        return Ok(0);
    }
    for p in open {
        let info = ports::explain(p);
        let icon = match info.risk {
            Risk::Ok => "  ",
            Risk::Ojo => "! ",
            Risk::Riesgo => "!!",
        };
        println!("{icon} {p:>5}  {}: {}", info.service, info.explanation);
    }
    Ok(0)
}

fn cmd_router(store: &Store) -> Res {
    let local = net::detect()?;
    println!("Revisando tu router (sin tocar nada)...\n");
    let facts = router_check::gather(Some(&local.ip));
    let Some(gw) = facts.gateway.clone() else {
        println!("No encuentro tu router.");
        return Ok(1);
    };
    store.set_ports(&local.network.to_string(), &gw, &facts.open_ports).map_err(e)?;
    let info = router_info::gather(Some(&gw), Some(&local.ip));
    println!("Modelo: {}\n", info.summary().unwrap_or_else(|| "sin identificar".into()));
    for c in router_check::run_checks(&facts) {
        let mark = match c.status {
            "ok" => "[ BIEN ]",
            "ojo" => "[REVISA]",
            "riesgo" => "[RIESGO]",
            _ => "[ TÚ   ]",
        };
        println!("{mark} {}: {}", c.title, c.detail);
        if !c.fix.is_empty() {
            println!("          → {}", c.fix);
        }
    }
    Ok(0)
}

fn cmd_history(store: &Store, limit: i64) -> Res {
    let events = store.events(&network()?, limit).map_err(e)?;
    if events.is_empty() {
        println!("Todavía no hay cambios. Aparecerán a partir del segundo escaneo.");
        return Ok(0);
    }
    let rows: Vec<Vec<String>> = events
        .iter()
        .map(|ev| {
            let what = if ev.kind == "nuevo" { "NUEVO".to_string() } else { ev.kind.clone() };
            vec![when(&ev.at), what, ev.name.clone(), ev.ip.clone().unwrap_or_default()]
        })
        .collect();
    println!("{}", table(&rows, &["Cuándo", "Qué", "Aparato", "IP"]));
    Ok(0)
}

fn cmd_wifi() -> Res {
    let st = wifi::status();
    if !st.connected {
        for tip in wifi::advice(&st) {
            println!("{tip}");
        }
        return Ok(0);
    }
    println!("Red: {}", st.ssid.as_deref().unwrap_or("None"));
    let opt = |v: Option<String>| v.unwrap_or_else(|| "—".into());
    println!(
        "Señal: {} ({}%)  ·  Banda: {}  ·  Canal: {}{}",
        wifi::signal_words(st.signal),
        st.signal.map(|s| s.to_string()).unwrap_or_else(|| "None".into()),
        opt(st.band.clone()),
        opt(st.channel.map(|c| c.to_string())),
        st.rx_mbps.map(|r| format!("  ·  Enlace: {r} Mbps")).unwrap_or_default()
    );
    println!("Redes vecinas: {} ({} en tu mismo canal)", st.neighbors.len(), st.same_channel().len());
    let tips = wifi::advice(&st);
    if !tips.is_empty() {
        println!("\nConsejos:");
        for tip in tips {
            println!("  - {tip}");
        }
    }
    Ok(0)
}

fn cmd_cortes(store: &Store, check: bool, limit: i64) -> Res {
    let network = network()?;
    if check {
        println!("Aviso: para comprobar Internet se envía un ping a 1.1.1.1 (Cloudflare).");
        let state = monitor::check(None);
        println!("{}", state.text);
        if let Some(notice) = store.record_connectivity(&network, state.status).map_err(e)? {
            println!("{notice}");
        }
        return Ok(0);
    }
    let outs = store.outages(&network, limit).map_err(e)?;
    if outs.is_empty() {
        println!("No hay cortes apuntados. Usa `wifiquien cortes --check` para comprobar la conexión ahora.");
        return Ok(0);
    }
    let rows: Vec<Vec<String>> = outs
        .iter()
        .map(|o| {
            let que = if o.scope == "internet" { "Internet" } else { "la red" };
            let dur = match &o.ended_at {
                None => format!("sigue ({})", ago(&o.started_at, None)),
                Some(end) => minutes_between(&o.started_at, end),
            };
            vec![when(&o.started_at), que.into(), dur]
        })
        .collect();
    println!("{}", table(&rows, &["Empezó", "Qué se cortó", "Duró / sigue"]));
    Ok(0)
}

fn cmd_puertos_internet() -> Res {
    let local = net::detect()?;
    println!("Preguntando al router por los puertos abiertos hacia Internet (UPnP)...");
    let mappings = match upnp::list_mappings(Some(&local.ip), 64) {
        Ok(m) => m,
        Err(err) => {
            println!("{err}");
            return Ok(1);
        }
    };
    if mappings.is_empty() {
        println!("No hay puertos abiertos hacia Internet por UPnP. Bien.");
        return Ok(0);
    }
    let rows: Vec<Vec<String>> = mappings
        .iter()
        .map(|m| {
            vec![
                m.external_port.to_string(),
                m.protocol.clone(),
                format!("{}:{}", m.internal_client, m.internal_port),
                m.description.clone(),
            ]
        })
        .collect();
    println!("{}", table(&rows, &["Puerto ext.", "Prot.", "Aparato", "Descripción"]));
    let risky = upnp::risky(&mappings);
    if !risky.is_empty() {
        println!("\nOjo con estos puertos abiertos hacia Internet:");
        for m in &risky {
            let name = if m.description.is_empty() { "sin nombre" } else { &m.description };
            println!("  - {} → {}:{} ({name})", m.external_port, m.internal_client, m.internal_port);
        }
        println!("Si no sabes qué programa los abrió, considera desactivar UPnP en el router.");
    }
    Ok(0)
}

fn cmd_seguridad(store: &Store) -> Res {
    let network = network()?;
    let devices = store.devices(&network).map_err(e)?;
    if devices.is_empty() {
        println!("No hay dispositivos guardados. Ejecuta `wifiquien scan` primero.");
        return Ok(0);
    }
    let issues = security::check_and_record(store, &network, &devices).map_err(e)?;
    if issues.is_empty() {
        println!("Sin alertas de seguridad. Buena señal.");
    }
    for i in &issues {
        println!("{} {}", if i.level == "riesgo" { "[RIESGO]" } else { "[REVISA]" }, i.detail);
    }
    Ok(if issues.iter().any(|i| i.level == "riesgo") { 2 } else { 0 })
}

fn cmd_informe(store: &Store, file: &Path) -> Res {
    let network = network()?;
    let devices = store.devices(&network).map_err(e)?;
    if devices.is_empty() {
        println!("No hay dispositivos guardados. Ejecuta `wifiquien scan` primero.");
        return Ok(1);
    }
    let private = store.get_setting("report_private").ok().flatten().as_deref() == Some("1");
    let html = report::build(&ReportInput {
        network: network.clone(),
        devices: if private { privacy::anonymize_devices(&devices) } else { devices },
        security: Some(store.sec_alerts(&network, 10).map_err(e)?),
        outages: Some(store.outages(&network, 50).map_err(e)?),
        speed: store.speeds(&network, 1).map_err(e)?.into_iter().next(),
        private,
        ..Default::default()
    });
    let pdf = file.extension().is_some_and(|x| x.eq_ignore_ascii_case("pdf"));
    if pdf {
        // WebView2 solo imprime en rutas completas.
        crate::pdf_without_window(html, std::path::absolute(file).map_err(e)?)?;
    } else {
        std::fs::write(file, html).map_err(e)?;
    }
    println!("Informe guardado en {}.", file.display());
    Ok(0)
}

fn cmd_comparar(store: &Store, horas: f64) -> Res {
    let net = network()?;
    let (Some(old), Some(last)) = (store.scan_near(&net, horas).map_err(e)?, store.last_scan(&net).map_err(e)?) else {
        println!("Hacen falta al menos dos escaneos para comparar.");
        return Ok(0);
    };
    if old.id == last.id {
        println!("Hacen falta al menos dos escaneos para comparar.");
        return Ok(0);
    }
    let d = store.diff(&net, old.id, last.id).map_err(e)?;
    println!("Desde {} hasta {}:", when(&old.at), when(&last.at));
    for (title, items) in [("Han llegado", &d.added), ("Se han ido", &d.removed)] {
        println!("\n{title} ({}):", items.len());
        for x in items {
            println!(
                "  {:15} {} · {}",
                x.ip.as_deref().unwrap_or(""),
                x.display_name(),
                x.vendor.as_deref().unwrap_or("")
            );
        }
    }
    println!("\n{} aparatos siguen igual.", d.stayed);
    Ok(0)
}

fn cmd_alertas(store: &Store, todas: bool, revisar: bool, limit: i64) -> Res {
    let center = AlertCenter::new(store);
    let net = network()?;
    if revisar {
        println!("{} alerta(s) marcadas como revisadas.", center.mark_all_reviewed(&net).map_err(e)?);
        return Ok(0);
    }
    let rows = center.list(&net, !todas, None, None, limit).map_err(e)?;
    if rows.is_empty() {
        println!("{}", if todas { "No hay alertas." } else { "No hay alertas sin revisar." });
        return Ok(0);
    }
    let category =
        |c: &str| alerts::CATEGORIES.iter().find(|(id, _)| *id == c).map(|(_, l)| l.to_string()).unwrap_or(c.into());
    let table_rows: Vec<Vec<String>> = rows
        .iter()
        .map(|a| {
            vec![
                when(&a.at),
                a.severity_label.into(),
                category(&a.category),
                a.title.clone(),
                if a.reviewed { "sí" } else { "no" }.into(),
            ]
        })
        .collect();
    println!("{}", table(&table_rows, &["Cuándo", "Gravedad", "Categoría", "Alerta", "Revisada"]));
    Ok(0)
}

/// Las mismas comprobaciones y la misma nota que la pestaña Seguridad de la ventana.
fn cmd_auditoria(store: &Store) -> Res {
    let local = net::detect()?;
    let network = local.network.to_string();
    println!("Auditando tu red (solo lectura, tarda unos segundos)...\n");
    let devices = store.devices_with_status(&network).map_err(e)?;
    let ip = local.ip.as_str();
    let (facts, upnp_res, offers, dns_rep, host) = std::thread::scope(|s| {
        let facts = s.spawn(move || router_check::gather(Some(ip)));
        let up = s.spawn(move || upnp::list_mappings(Some(ip), 64));
        let dh = s.spawn(|| dhcp::discover(&local.ip, local.mac.as_deref(), Duration::from_secs(4)));
        let dn = s.spawn(|| dns_check::check(&dns_check::resolve, dns_check::system_servers()));
        let ho = s.spawn(|| host_security::gather(Some(&devices)));
        (
            facts.join().unwrap_or_default(),
            up.join().unwrap_or_else(|_| Err("fallo interno".into())),
            dh.join().unwrap_or_else(|_| Err("fallo interno".into())),
            dn.join().unwrap_or_default(),
            ho.join().unwrap_or_default(),
        )
    });
    let checks = router_check::run_checks(&facts);
    let risky = upnp::risky(&upnp_res.unwrap_or_default());
    let dhcp_verdict = match offers {
        Ok(o) => {
            let v = dhcp::verdict(&o, facts.gateway.as_deref());
            (v.0.to_string(), v.1)
        }
        Err(err) => ("manual".to_string(), err),
    };
    let dns_lines = dns_check::verdict(&dns_rep, facts.gateway.as_deref());
    let unknown: Vec<StoredDevice> = devices
        .iter()
        .filter(|d| d.online && !d.known && !d.trusted() && !d.is_self && !d.is_gateway)
        .cloned()
        .collect();
    let cleared = store.get_setting(&format!("alerts_cleared:{network}")).ok().flatten().unwrap_or_default();
    let cutoff = iso_hours_ago(24.0 * 7.0);
    let sec: Vec<_> =
        store.sec_alerts(&network, 50).map_err(e)?.into_iter().filter(|a| a.at >= cutoff && a.at > cleared).collect();
    let manual_done = serde_json::from_str(&store.get_setting("router_done").ok().flatten().unwrap_or_else(|| "[]".into()))
        .unwrap_or_default();
    let res = audit::run(AuditInput {
        router_checks: &checks,
        wifi_auth: facts.wifi.auth.as_deref(),
        router_model: facts.upnp_server.as_deref().filter(|s| *s != "UPnP"),
        upnp_risky: &risky,
        dhcp: Some((dhcp_verdict.0.as_str(), dhcp_verdict.1.as_str())),
        dns: &dns_lines,
        security_alerts: &sec,
        unknown_devices: &unknown,
        manual_done,
        statuses: store.risk_statuses(&network).map_err(e)?,
        extra: host_security::findings(&host),
    });
    store.record_audit(&network, res.score, &serde_json::to_value(&res.findings).map_err(e)?).map_err(e)?;
    println!("Puntuación: {}/100 ({})\n", res.score, res.grade);
    for f in res.risks() {
        println!("[{:^11}] {}: {}", f.severity_label.to_uppercase(), f.title, f.detail);
        if !f.advice.is_empty() {
            println!("              → {}", f.advice);
        }
    }
    for f in res.unverified() {
        println!("[ POR MIRAR ] {}: {}", f.title, f.advice);
    }
    println!("\n{} comprobaciones correctas.", res.passed().len());
    Ok(0)
}

fn cmd_trafico(store: &Store, segundos: u64) -> Res {
    let local: LocalNetwork = net::detect()?;
    let mut rc = traffic::RouterCounters::new(Some(local.ip.clone()));
    let (a_local, a_router) = (traffic::read_local(local.mac.as_deref()), rc.read());
    println!("Midiendo durante {segundos} s (solo lectura: contadores del router por UPnP y de este equipo)...");
    std::thread::sleep(Duration::from_secs(segundos.max(1)));
    let (b_local, b_router) = (traffic::read_local(local.mac.as_deref()), rc.read());
    let router_err = rc.error.clone();
    for (name, scope, a, b, err) in [
        ("Toda la casa (router)", traffic::INTERNET, a_router, b_router, router_err),
        ("Este equipo", traffic::LOCAL, a_local, b_local, None),
    ] {
        match traffic::delta(a, b) {
            Some(d) => {
                println!("{name}: ↓ {}  ↑ {}", traffic::human_rate(Some(d.down_bps)), traffic::human_rate(Some(d.up_bps)));
                store.record_traffic(&local.network.to_string(), scope, d.rx, d.tx, d.seconds).map_err(e)?;
            }
            None => println!("{name}: sin datos{}", err.map(|x| format!(" ({x})")).unwrap_or_default()),
        }
    }
    println!("El consumo de cada aparato no se mide: el router no lo ofrece por una vía estándar.");
    Ok(0)
}

fn cmd_subred(red: &str, dividir: Option<u8>, vlsm: &[String]) -> Res {
    let fail = |msg: String| {
        eprintln!("Error: {msg}");
        Ok(1)
    };
    if !vlsm.is_empty() {
        let mut needs: Vec<(String, u64)> = vec![];
        for item in vlsm {
            let (name, hosts) = item.rsplit_once(':').unwrap_or(("", item));
            let Ok(hosts) = hosts.parse::<u64>() else {
                return fail(format!("«{item}»: usa nombre:equipos, por ejemplo Ventas:28"));
            };
            let name = if name.is_empty() { format!("Subred {}", needs.len() + 1) } else { name.to_string() };
            needs.push((name, hosts));
        }
        let plan = match subnet::vlsm(red, &needs) {
            Ok(p) => p,
            Err(err) => return fail(err),
        };
        println!("VLSM sobre {}:", plan.base);
        for r in &plan.rows {
            println!(
                "  {:<18} {:>5} equipos  {}/{:<3} {} - {}  broadcast {}  (caben {})",
                r.name, r.needed, r.network, r.prefix, r.first, r.last, r.broadcast, r.capacity
            );
        }
        println!("  Libre: {}", if plan.free.is_empty() { "nada".to_string() } else { plan.free.join(", ") });
        return Ok(0);
    }
    if red.contains(':') && !red.contains('.') {
        let i6 = match subnet::ipv6_info(red) {
            Ok(i) => i,
            Err(err) => return fail(err),
        };
        println!("Comprimida: {}", i6.compressed);
        println!("Expandida:  {}", i6.exploded);
        println!("Tipo:       {}", i6.kind);
        if let Some(n) = &i6.network {
            println!("Red:        {n}");
        }
        return Ok(0);
    }
    let i = match subnet::ipv4_info(red) {
        Ok(i) => i,
        Err(err) => return fail(err),
    };
    println!("Red:          {}/{}", i.network, i.prefix);
    println!("Máscara:      {}", i.netmask);
    println!("Wildcard:     {}", i.wildcard);
    println!("Broadcast:    {}", i.broadcast);
    println!("Equipos:      {} - {} ({})", i.first, i.last, i.hosts);
    println!("Tipo:         {} (clase histórica {})", i.kind, i.klass);
    println!("IP binario:   {}", i.ip_bits);
    println!("Máscara bin.: {}", i.mask_bits);
    if let Some(p) = dividir {
        let subs = match subnet::split(&format!("{}/{}", i.network, i.prefix), p) {
            Ok(s) => s,
            Err(err) => return fail(err),
        };
        println!("Dividida en /{p}: {} subredes", subs.len());
        for (n, s) in subs.iter().take(64).enumerate() {
            println!("  {:>3}. {}  broadcast {}", n + 1, s.network, s.broadcast);
        }
        if subs.len() > 64 {
            println!("  … y {} más", subs.len() - 64);
        }
    }
    Ok(0)
}

fn cmd_ping(destino: &str, veces: u32, intervalo: f64) -> Res {
    let host = netdiag::valid_target(destino)?;
    let count = veces.clamp(1, netdiag::PING_MAX_COUNT);
    let interval = intervalo.clamp(netdiag::PING_MIN_INTERVAL, netdiag::PING_MAX_INTERVAL);
    println!("Ping a {host}: {count} veces cada {} s (Ctrl+C para parar)", g(Some(interval)));
    LOOPING.store(true, Ordering::SeqCst);
    let mut results = vec![];
    for i in 0..count {
        if STOP.load(Ordering::SeqCst) {
            break;
        }
        let r = netdiag::ping_once(&host, 1000)?;
        if r.ok {
            println!("  {} ms", g(r.ms));
        } else {
            println!("  {}", r.error);
        }
        results.push(r);
        if i + 1 < count {
            sleep_unless_stopped(Duration::from_secs_f64(interval));
        }
    }
    let st = netdiag::stats(&results);
    println!(
        "{}/{} respuestas · pérdida {} % · min {} / media {} / max {} ms · jitter {} ms",
        st.received,
        st.sent,
        g(Some(st.loss_pct)),
        g(st.min_ms),
        g(st.avg_ms),
        g(st.max_ms),
        g(st.jitter_ms)
    );
    Ok(if st.received > 0 { 0 } else { 1 })
}

fn cmd_agente(
    nombre: Option<String>,
    puerto: u16,
    escucha: &str,
    sin_codigo: bool,
    lista: bool,
    revocar: Option<String>,
) -> Res {
    let path = Some(paths::data_dir().join("agente.json"));
    if let Some(id) = revocar {
        messenger::Agent::offline(path).revoke(&id);
        println!("Revocado.");
        return Ok(0);
    }
    if lista {
        let view = messenger::Agent::offline(path).view();
        for s in &view.senders {
            println!("{}  {}", s.id, s.name);
        }
        for m in view.inbox.iter().take(20).rev() {
            let what = if m.title.is_empty() { &m.text } else { &m.title };
            println!("{} · {} · {} · {what}", m.at, m.sender_name, m.kind);
        }
        return Ok(0);
    }
    let (tx, rx) = std::sync::mpsc::channel::<messenger::Message>();
    let tx = std::sync::Mutex::new(tx);
    let name = nombre.unwrap_or_else(|| "WifiQuién".into());
    let agent = messenger::Agent::start(
        path,
        &name,
        (escucha, puerto),
        Box::new(move |m| {
            let _ = tx.lock().unwrap().send(m.clone());
        }),
    )?;
    println!("Agente WifiQuién escuchando en el puerto {} (solo acepta peticiones de la red local).", agent.port);
    if !sin_codigo {
        println!("Código de emparejamiento: {} (vale 5 minutos y una sola vez)", agent.start_pairing());
    }
    println!("Ctrl+C para parar. Usa --lista para ver remitentes y --revocar ID para quitar uno.");
    LOOPING.store(true, Ordering::SeqCst);
    while !STOP.load(Ordering::SeqCst) {
        let Ok(m) = rx.recv_timeout(Duration::from_millis(200)) else { continue };
        let when = m.when.as_deref().map(|w| format!(" (cuándo: {w})")).unwrap_or_default();
        println!("\n[{}] {} de {}: {} {}{when}", m.at, messenger::kind_label(&m.kind), m.sender_name, m.title, m.text);
        if m.kind == messenger::AUTH {
            let ans = ask("¿Lo autorizas? [s/N] ");
            agent.answer(&m.id, matches!(ans.as_str(), "s" | "si" | "sí" | "y" | "yes"));
        }
    }
    Ok(0)
}

fn ask(question: &str) -> String {
    print!("{question}");
    let _ = std::io::stdout().flush();
    let mut line = String::new();
    let _ = std::io::stdin().read_line(&mut line);
    line.trim().to_lowercase()
}

fn cmd_actualizar(si: bool) -> Res {
    let rel = updates::latest()?;
    if !rel.newer {
        println!("Tienes la última versión ({}).", rel.version);
        return Ok(0);
    }
    println!("Hay una versión nueva: {}.", rel.version);
    if !updates::installed() {
        println!("{}", updates::PORTABLE_STEPS);
        return Ok(0);
    }
    if !si && !matches!(ask("¿Descargar e instalar ahora? [s/N] ").as_str(), "s" | "si" | "sí") {
        return Ok(0);
    }
    let (_, path) = updates::prepare(&paths::data_dir().join("actualizaciones"), &|done, _| {
        print!("\r  {} MB", done / 1_000_000);
        let _ = std::io::stdout().flush();
    })?;
    let Some(path) = path else {
        println!("\nTienes la última versión.");
        return Ok(0);
    };
    println!("\nSHA256 verificado. Lanzando el instalador…");
    updates::launch_installer(&path)?;
    Ok(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_like_091() {
        let c = Cli::try_parse_from(["wifiquien", "rename", "192.168.50.20", "móvil", "de", "Ana"]).unwrap();
        assert!(matches!(c.cmd, Some(Cmd::Rename { ref name, .. }) if name.join(" ") == "móvil de Ana"));
        let c = Cli::try_parse_from(["wifiquien", "subred", "10.0.0.0/16", "--vlsm", "Ventas:28", "Taller:60"]).unwrap();
        assert!(matches!(c.cmd, Some(Cmd::Subred { ref vlsm, .. }) if vlsm.len() == 2));
        let c = Cli::try_parse_from(["wifiquien", "agente", "--sin-codigo", "--puerto", "9000"]).unwrap();
        assert!(matches!(c.cmd, Some(Cmd::Agente { sin_codigo: true, puerto: 9000, .. })));
        assert!(matches!(Cli::try_parse_from(["wifiquien", "update-oui"]).unwrap().cmd, Some(Cmd::UpdateOui)));
        assert!(matches!(Cli::try_parse_from(["wifiquien", "puertos-internet"]).unwrap().cmd, Some(Cmd::PuertosInternet)));
        assert!(Cli::try_parse_from(["wifiquien", "--db", "x.db"]).unwrap().cmd.is_none());
        assert!(Cli::try_parse_from(["wifiquien", "noexiste"]).is_err());
        assert!(Cli::try_parse_from(["wifiquien", "rename", "x"]).is_err());
    }

    #[test]
    fn table_and_numbers() {
        let t = table(&[vec!["192.168.50.20".into(), "Móvil".into()]], &["IP", "Tipo"]);
        assert_eq!(t, "IP             Tipo \n-------------  -----\n192.168.50.20  Móvil");
        assert_eq!(g(Some(12.0)), "12");
        assert_eq!(g(Some(12.3456)), "12.346");
        assert_eq!(g(None), "—");
        assert_eq!(py(Some(1.0)), "1.0");
        assert_eq!(py(Some(12.25)), "12.25");
        assert_eq!(py(None), "None");
        assert_eq!(when("2026-12-21T10:30:15"), "2026-12-21 10:30");
    }
}
