//! WifiQuién Gateway: control real de acceso para el tráfico que pasa por un equipo Linux que hace de
//! router. Solo puede controlar el tráfico que lo atraviesa. Nunca usa desautenticación wifi, ARP spoofing
//! ni ninguna técnica de interferencia.
//!
//! Uso:
//!   wifiquien-gateway init   [--state-dir DIR] [--protect MAC ...]
//!   wifiquien-gateway serve  [--state-dir DIR] [--listen IP] [--port N] [--backend nftables|simulacion]
//!                            [--lan-if IFACE] [--dnsmasq-file RUTA]
//!   wifiquien-gateway check  [--backend …]
//!   wifiquien-gateway token  [--state-dir DIR]

mod backends;
mod server;
mod state;

// Compartidos con el núcleo de la aplicación sin arrastrar sus dependencias (SQLite, TLS…).
#[allow(dead_code)]
#[path = "../../wifiquien-core/src/httpd.rs"]
mod httpd;
#[allow(dead_code)]
#[path = "../../wifiquien-core/src/timewin.rs"]
mod timewin;

use std::path::PathBuf;
use std::process::ExitCode;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use clap::{Parser, ValueEnum};

mod log {
    fn line(level: &str, msg: &str) {
        eprintln!("{} {level} {msg}", chrono::Local::now().format("%Y-%m-%d %H:%M:%S"));
    }
    pub fn info(msg: &str) {
        line("INFO", msg);
    }
    pub fn warn(msg: &str) {
        line("WARNING", msg);
    }
    pub fn error(msg: &str) {
        line("ERROR", msg);
    }
}

#[derive(Clone, Copy, ValueEnum)]
enum Command {
    Init,
    Serve,
    Check,
    Token,
}

#[derive(Clone, Copy, ValueEnum)]
enum BackendName {
    Nftables,
    Simulacion,
}

#[derive(Parser)]
#[command(name = "wifiquien-gateway", version, about = "WifiQuién Gateway: control real de acceso para el tráfico que pasa por este equipo Linux")]
struct Args {
    /// init: prepara el estado y el token · serve: arranca la API · check: comprueba el sistema · token: muestra el token
    #[arg(value_enum)]
    command: Command,
    /// Carpeta del estado y del token
    #[arg(long, default_value_os_t = default_dir())]
    state_dir: PathBuf,
    /// IP en la que escuchar (la de la LAN del gateway)
    #[arg(long, default_value = "127.0.0.1")]
    listen: String,
    #[arg(long, default_value_t = 8787)]
    port: u16,
    #[arg(long, value_enum, default_value = "nftables")]
    backend: BackendName,
    /// Interfaz LAN (p. ej. br-lan); necesaria para medir el consumo por aparato
    #[arg(long, default_value = "")]
    lan_if: String,
    /// Archivo de dnsmasq para el filtro de dominios (vacío = sin filtro DNS)
    #[arg(long, default_value = "")]
    dnsmasq_file: String,
    /// MAC que nunca se pueden bloquear
    #[arg(long, num_args = 0.., value_name = "MAC")]
    protect: Vec<String>,
}

fn default_dir() -> PathBuf {
    if cfg!(target_os = "linux") {
        return PathBuf::from("/var/lib/wifiquien-gateway");
    }
    let home = std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE")).unwrap_or_default();
    PathBuf::from(home).join(".wifiquien-gateway")
}

fn run(args: Args) -> Result<u8, String> {
    let cfg = backends::NetConfig::new(&args.lan_if, &args.dnsmasq_file);
    let name = match args.backend {
        BackendName::Nftables => "nftables",
        BackendName::Simulacion => "simulacion",
    };
    let mut backend = backends::make(name, cfg).ok_or("backend desconocido")?;
    let state_path = args.state_dir.join("estado.json");

    match args.command {
        Command::Init => {
            let mut st = state::State::open(&state_path)?;
            for m in &args.protect {
                st.protected.insert(state::norm_mac(m).map_err(|e| e.to_string())?);
            }
            st.save()?;
            server::load_or_create_token(&args.state_dir)?;
            println!(
                "Estado en {}. Token guardado en {} (cópialo en WifiQuién).",
                args.state_dir.display(),
                args.state_dir.join("token").display()
            );
            Ok(0)
        }
        Command::Token => {
            println!("{}", server::load_or_create_token(&args.state_dir)?);
            Ok(0)
        }
        Command::Check => {
            let problems = backend.check();
            for p in &problems {
                println!("✗ {p}");
            }
            println!("{}", if problems.is_empty() { "Listo." } else { "Corrige lo anterior antes de usar el gateway." });
            Ok(u8::from(!problems.is_empty()))
        }
        Command::Serve => {
            for p in backend.check() {
                log::warn(&p);
            }
            let st = state::State::open(&state_path)?;
            let accounting = backend.setup_accounting();
            if !accounting.is_empty() {
                log::warn(&accounting);
            }
            let mut gw = server::Gateway::new(st, backend);
            gw.accounting_problem = accounting;
            gw.reconcile(true); // reaplica lo guardado al arrancar
            let gw = Arc::new(Mutex::new(gw));
            let token = server::load_or_create_token(&args.state_dir)?;
            let _srv = server::serve(gw.clone(), token, &args.listen, args.port)
                .map_err(|e| format!("No se puede escuchar en {}:{}: {e}", args.listen, args.port))?;
            log::info(&format!("Escuchando en http://{}:{} (backend {name})", args.listen, args.port));
            // cada 30 s: caducan las pausas, empiezan y acaban los horarios, y se repone lo que alguien borre
            loop {
                std::thread::sleep(Duration::from_secs(30));
                gw.lock().unwrap_or_else(|e| e.into_inner()).reconcile(false);
            }
        }
    }
}

fn main() -> ExitCode {
    match run(Args::parse()) {
        Ok(code) => ExitCode::from(code),
        Err(e) => {
            eprintln!("Error: {e}");
            ExitCode::FAILURE
        }
    }
}
