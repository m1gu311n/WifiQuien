//! `wifiquien.com`: la línea de comandos de WifiQuién en la consola.
//!
//! `WifiQuien.exe` es una aplicación de ventana, y cmd/PowerShell no esperan a esas: el símbolo del sistema
//! volvería antes de que acabe la orden y se perdería su código de salida. Este lanzador sí es de consola:
//! arranca `WifiQuien.exe` con los mismos argumentos y la misma consola, espera y devuelve su código.
//! Como en cmd `.com` va antes que `.exe`, escribir `wifiquien devices` en la carpeta de la app lo usa a él.

use std::path::PathBuf;
use std::process::{Command, ExitCode};

fn main() -> ExitCode {
    let mut args: Vec<std::ffi::OsString> = std::env::args_os().skip(1).collect();
    // Como `py -m wifiquien` en la 0.9.1: sin orden, escanea (la ventana se abre con `wifiquien gui`).
    if args.is_empty() {
        args.push("scan".into());
    }
    let Some(app) = app_path() else {
        eprintln!("Error: no encuentro WifiQuien.exe junto a este lanzador.");
        return ExitCode::from(1);
    };
    ignore_ctrl_c(); // Ctrl+C lo atiende WifiQuien.exe (para y resume, o «Cancelado.»); aquí solo se espera
    match Command::new(&app).args(&args).env("WIFIQUIEN_CONSOLE", "1").status() {
        Ok(status) => ExitCode::from(status.code().unwrap_or(1).clamp(0, 255) as u8),
        Err(e) => {
            eprintln!("Error: no se pudo abrir {}: {e}", app.display());
            ExitCode::from(1)
        }
    }
}

fn app_path() -> Option<PathBuf> {
    let dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    ["WifiQuien.exe", "wifiquien.exe"].iter().map(|n| dir.join(n)).find(|p| p.is_file())
}

#[cfg(windows)]
fn ignore_ctrl_c() {
    unsafe extern "system" fn wait(_: u32) -> i32 {
        1 // «ya está atendido»: el lanzador sigue esperando a que WifiQuien.exe termine
    }
    unsafe extern "system" {
        fn SetConsoleCtrlHandler(handler: Option<unsafe extern "system" fn(u32) -> i32>, add: i32) -> i32;
    }
    // Un manejador propio (no `SetConsoleCtrlHandler(NULL, TRUE)`, que heredaría el hijo y le quitaría Ctrl+C).
    // SAFETY: registra una función sin estado que vive todo el programa.
    unsafe {
        SetConsoleCtrlHandler(Some(wait), 1);
    }
}

#[cfg(not(windows))]
fn ignore_ctrl_c() {}
