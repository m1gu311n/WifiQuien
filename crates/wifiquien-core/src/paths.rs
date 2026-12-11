//! Carpeta de datos del usuario (base de datos y base de fabricantes descargada).
//!
//! Es la misma carpeta que usaba la versión en Python, para que la 0.9.3 encuentre
//! los datos de la 0.9.1 sin convertir nada.

use std::path::PathBuf;

pub fn data_dir() -> PathBuf {
    let base = if cfg!(windows) {
        std::env::var_os("LOCALAPPDATA")
            .map(PathBuf::from)
            .unwrap_or_else(|| home().join("AppData").join("Local"))
            .join("WifiQuien")
    } else {
        std::env::var_os("XDG_DATA_HOME")
            .map(PathBuf::from)
            .unwrap_or_else(|| home().join(".local").join("share"))
            .join("wifiquien")
    };
    let _ = std::fs::create_dir_all(&base);
    base
}

fn home() -> PathBuf {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" })
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."))
}
