// Sin ventana de consola en Windows en la versión publicada.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    wifiquien_app::run();
}
