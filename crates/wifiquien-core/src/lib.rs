//! Núcleo de WifiQuién: todo lo que no es interfaz.
//!
//! Escanea solo la red local a la que está conectado el equipo, sin permisos de
//! administrador ni drivers de captura. Nada sale del ordenador.

pub mod classify;
pub mod db;
pub mod names;
pub mod net;
pub mod oui;
pub mod paths;
pub mod ports;
pub mod scanner;
pub mod util;

pub const VERSION: &str = env!("CARGO_PKG_VERSION");
