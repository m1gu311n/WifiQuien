//! Núcleo de WifiQuién: todo lo que no es interfaz.
//!
//! Escanea solo la red local a la que está conectado el equipo, sin permisos de
//! administrador ni drivers de captura. Nada sale del ordenador.

pub mod access;
pub mod adminauth;
pub mod alerts;
pub mod analytics;
pub mod anomaly;
pub mod audit;
pub mod classify;
pub mod db;
pub mod device_intel;
pub mod dhcp;
pub mod dns_bench;
pub mod dns_check;
pub mod gateway_client;
pub mod host_security;
pub mod http;
pub mod intrusion;
pub mod ipv6;
pub mod learn;
pub mod linequality;
pub mod monitor;
pub mod names;
pub mod net;
pub mod netdiag;
pub mod oui;
pub mod paths;
pub mod performance;
pub mod ports;
pub mod reservations;
pub mod router_apis;
pub mod router_check;
pub mod router_info;
pub mod routers;
pub mod scanner;
pub mod schedules;
pub mod secret;
pub mod security;
pub mod speedtest;
pub mod timewin;
pub mod traffic;
pub mod upnp;
pub mod util;
pub mod wifi;
pub mod wifi_optimizer;
pub mod wifi_safety;

pub const VERSION: &str = env!("CARGO_PKG_VERSION");
