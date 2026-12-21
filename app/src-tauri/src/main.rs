// Sin ventana de consola en Windows en la versión publicada.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    // `WifiQuien.exe scan`, `WifiQuien.exe devices`…: línea de comandos, sin ventana.
    if let Some(code) = wifiquien_app::cli::try_run() {
        std::process::exit(code);
    }
    wifiquien_app::run();
}
