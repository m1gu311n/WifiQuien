//! Calidad del wifi: señal, banda, canal y redes vecinas que compiten por el canal.
//!
//! En Windows se lee con `netsh wlan` (sin permisos de administrador); en Linux con `nmcli`.
//! Todo es información que el sistema ya conoce de tu propia conexión.

use std::sync::LazyLock;
use std::time::Duration;

use regex::Regex;
use serde::Serialize;

use crate::net::{IS_WINDOWS, run};

/// Canales de 2,4 GHz que no se pisan entre sí.
pub const NON_OVERLAP_24: [u32; 3] = [1, 6, 11];

#[derive(Debug, Clone, PartialEq, Serialize, serde::Deserialize)]
pub struct Neighbor {
    pub ssid: String,
    pub channel: Option<u32>,
    pub band: Option<String>,
    /// 0-100
    pub signal: Option<u32>,
    pub bssid: Option<String>,
    /// Tipo de seguridad (WPA2-Personal, Abierta…)
    pub auth: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize)]
pub struct WifiStatus {
    pub connected: bool,
    pub ssid: Option<String>,
    pub bssid: Option<String>,
    pub band: Option<String>,
    pub channel: Option<u32>,
    pub signal: Option<u32>,
    pub radio: Option<String>,
    pub rx_mbps: Option<u32>,
    pub auth: Option<String>,
    pub cipher: Option<String>,
    pub neighbors: Vec<Neighbor>,
}

impl WifiStatus {
    /// Vecinos que usan tu mismo canal (los que más te estorban).
    pub fn same_channel(&self) -> Vec<&Neighbor> {
        let Some(ch) = self.channel else { return vec![] };
        self.neighbors.iter().filter(|n| n.channel == Some(ch) && Some(&n.ssid) != self.ssid.as_ref()).collect()
    }
}

pub fn band_from_channel(channel: Option<u32>) -> Option<String> {
    match channel? {
        1..=14 => Some("2,4 GHz".into()),
        32..=177 => Some("5 GHz".into()),
        178..=233 => Some("6 GHz".into()), // aproximado: 6 GHz usa numeración propia
        _ => None,
    }
}

pub fn signal_words(signal: Option<u32>) -> &'static str {
    match signal {
        None => "desconocida",
        Some(s) if s >= 75 => "excelente",
        Some(s) if s >= 50 => "buena",
        Some(s) if s >= 30 => "regular",
        Some(_) => "débil",
    }
}

fn val(line: &str) -> String {
    line.split_once(':').map(|(_, v)| v.trim().to_string()).unwrap_or_default()
}

fn first_int(text: &str) -> Option<u32> {
    static NUM: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\d+").unwrap());
    NUM.find(text)?.as_str().parse().ok()
}

fn key_of(line: &str) -> String {
    line.split_once(':').map(|(k, _)| k.trim().to_lowercase()).unwrap_or_default()
}

fn starts(key: &str, prefixes: &[&str]) -> bool {
    prefixes.iter().any(|p| key.starts_with(p))
}

/// Lee `netsh wlan show interfaces` (español o inglés).
pub fn parse_netsh_interfaces(text: &str) -> WifiStatus {
    let mut st = WifiStatus::default();
    for line in text.lines().filter(|l| l.contains(':')) {
        let key = key_of(line);
        if key == "ssid" {
            st.ssid = Some(val(line));
            st.connected = true;
        } else if ["bssid", "bssid de ap", "ap bssid"].contains(&key.as_str()) {
            st.bssid = Some(val(line).to_uppercase());
        } else if starts(&key, &["autenticaci", "authentication"]) {
            st.auth = Some(val(line));
        } else if starts(&key, &["cifrado", "cipher"]) {
            st.cipher = Some(val(line));
        } else if starts(&key, &["banda", "band"]) {
            st.band = Some(val(line));
        } else if starts(&key, &["canal", "channel"]) {
            st.channel = first_int(&val(line));
        } else if starts(&key, &["señal", "senal", "signal"]) {
            st.signal = first_int(&val(line));
        } else if starts(&key, &["tipo de radio", "radio type"]) {
            st.radio = Some(val(line));
        } else if key.contains("mbps") && (key.contains("recep") || key.contains("receive")) {
            st.rx_mbps = first_int(&val(line));
        }
    }
    if st.band.is_none() {
        st.band = band_from_channel(st.channel);
    }
    st
}

/// Lee `netsh wlan show networks mode=bssid`.
pub fn parse_netsh_networks(text: &str) -> Vec<Neighbor> {
    static SSID: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^SSID\s+\d+\s*:\s*(.*)").unwrap());
    static BSSID: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^BSSID\s+\d+\s*:\s*(.*)").unwrap());
    let mut out: Vec<Neighbor> = vec![];
    let mut ssid: Option<String> = None;
    let mut auth: Option<String> = None;
    let mut in_bssid = false;
    for raw in text.lines() {
        let line = raw.trim();
        if let Some(c) = SSID.captures(line) {
            ssid = Some(c[1].trim().to_string());
            auth = None;
            in_bssid = false;
            continue;
        }
        if let Some(c) = BSSID.captures(line) {
            let b = c[1].trim().to_uppercase();
            out.push(Neighbor {
                ssid: ssid.clone().filter(|s| !s.is_empty()).unwrap_or_else(|| "(oculta)".into()),
                channel: None,
                band: None,
                signal: None,
                bssid: (!b.is_empty()).then_some(b),
                auth: auth.clone(),
            });
            in_bssid = true;
            continue;
        }
        if !line.contains(':') {
            continue;
        }
        let key = key_of(line);
        if !in_bssid {
            if starts(&key, &["autenticaci", "authentication"]) {
                auth = Some(val(line));
            }
            continue;
        }
        let cur = out.last_mut().unwrap();
        if starts(&key, &["señal", "senal", "signal"]) {
            cur.signal = first_int(&val(line));
        } else if starts(&key, &["canal", "channel"]) {
            cur.channel = first_int(&val(line));
            cur.band = band_from_channel(cur.channel);
        } else if starts(&key, &["banda", "band"]) {
            cur.band = Some(val(line));
        }
    }
    out
}

/// nmcli -t separa con «:» y escapa los «:» de dentro (las BSSID) con una barra invertida.
fn split_nmcli(line: &str) -> Vec<String> {
    line.replace("\\:", "\u{0}").split(':').map(|p| p.replace('\u{0}', ":")).collect()
}

/// Lee `nmcli -t -f ACTIVE,SSID,CHAN,SIGNAL,FREQ,BSSID,SECURITY dev wifi` (Linux).
pub fn parse_nmcli(text: &str) -> Vec<Neighbor> {
    text.lines()
        .filter_map(|line| {
            let p = split_nmcli(line);
            if p.len() < 4 {
                return None;
            }
            let ch = first_int(&p[2]);
            Some(Neighbor {
                ssid: if p[1].is_empty() { "(oculta)".into() } else { p[1].clone() },
                channel: ch,
                band: band_from_channel(ch),
                signal: first_int(&p[3]),
                bssid: p.get(5).filter(|b| !b.is_empty()).map(|b| b.to_uppercase()),
                auth: p.get(6).map(|a| if a.is_empty() { "Abierta".into() } else { a.clone() }),
            })
        })
        .collect()
}

pub fn status() -> WifiStatus {
    let t = Duration::from_secs(10);
    if IS_WINDOWS {
        let mut st = parse_netsh_interfaces(&run(&["netsh", "wlan", "show", "interfaces"], t));
        if st.connected {
            st.neighbors = parse_netsh_networks(&run(&["netsh", "wlan", "show", "networks", "mode=bssid"], t));
        }
        return st;
    }
    let out = run(&["nmcli", "-t", "-f", "ACTIVE,SSID,CHAN,SIGNAL,FREQ,BSSID,SECURITY", "dev", "wifi"], t);
    let mut st = WifiStatus::default();
    for line in out.lines() {
        let p = split_nmcli(line);
        if p.len() >= 4 && (p[0] == "yes" || p[0] == "sí") {
            st.connected = true;
            st.ssid = Some(p[1].clone());
            st.channel = first_int(&p[2]);
            st.signal = first_int(&p[3]);
            st.band = band_from_channel(st.channel);
            st.bssid = p.get(5).filter(|b| !b.is_empty()).map(|b| b.to_uppercase());
            st.auth = p.get(6).map(|a| if a.is_empty() { "Abierta".into() } else { a.clone() });
        }
    }
    let bssid = st.bssid.clone();
    st.neighbors = parse_nmcli(&out).into_iter().filter(|n| !(n.bssid.is_some() && n.bssid == bssid)).collect();
    st
}

fn is_24(band: &Option<String>) -> bool {
    band.as_deref().is_some_and(|b| b.starts_with('2'))
}

/// De los canales 1, 6 y 11, el que menos vecinos tiene.
fn least_busy_24(neighbors: &[Neighbor]) -> u32 {
    *NON_OVERLAP_24
        .iter()
        .min_by_key(|ch| neighbors.iter().filter(|n| n.channel == Some(**ch)).count())
        .unwrap()
}

/// Consejos en lenguaje claro según lo que se ha medido.
pub fn advice(st: &WifiStatus) -> Vec<String> {
    if !st.connected {
        return vec!["No estás conectado por wifi (quizá vas por cable). La calidad del wifi solo se puede medir desde una conexión inalámbrica.".into()];
    }
    let mut tips = vec![];
    if let Some(s) = st.signal {
        tips.push(if s < 30 {
            format!("La señal es débil ({s}%). Acércate al router o ponlo en un sitio más despejado; las paredes y los electrodomésticos la cortan mucho.")
        } else if s < 50 {
            format!("La señal es regular ({s}%). Si notas cortes, prueba a acercarte al router o a usar un repetidor.")
        } else {
            format!("La señal es {} ({s}%).", signal_words(Some(s)))
        });
    }
    let same = st.same_channel();
    if is_24(&st.band) && !same.is_empty() {
        tips.push(format!(
            "Hay {} red(es) vecina(s) usando tu mismo canal ({}). Eso hace que el wifi vaya más lento. Entra en el panel del router → Wifi 2,4 GHz y prueba el canal {}.",
            same.len(),
            st.channel.unwrap_or(0),
            least_busy_24(&st.neighbors)
        ));
    } else if is_24(&st.band) && st.channel.is_some_and(|c| !NON_OVERLAP_24.contains(&c)) {
        tips.push(format!(
            "Estás en el canal {} de 2,4 GHz. Los canales que no se pisan son 1, 6 y 11; usar otro puede dar interferencias.",
            st.channel.unwrap()
        ));
    }
    if is_24(&st.band) && st.neighbors.iter().any(|n| n.band.as_deref().is_some_and(|b| b.starts_with('5'))) {
        tips.push("Estás en la banda de 2,4 GHz. Si tu router y tus aparatos admiten 5 GHz, esa banda suele ir más rápida y con menos interferencias cerca del router.".into());
    }
    tips
}

#[cfg(test)]
mod tests {
    use super::*;

    const IFACES_ES: &str = "    Nombre                 : Wi-Fi\n    Estado                 : conectado\n    SSID                   : MiCasa\n    AP BSSID               : aa:bb:cc:00:11:22\n    Tipo de radio          : 802.11ax\n    Autenticación          : WPA2-Personal\n    Cifrado                : CCMP\n    Banda                  : 2,4 GHz\n    Canal                  : 3\n    Velocidad de recepción (Mbps)  : 144\n    Señal                  : 42%\n";
    const NETWORKS: &str = "SSID 1 : MiCasa\n    Tipo de red             : Infraestructura\n    Autenticación           : WPA2-Personal\n    BSSID 1                 : aa:bb:cc:00:11:22\n         Señal             : 42%\n         Canal             : 3\n    BSSID 2                 : aa:bb:cc:00:11:33\n         Señal             : 80%\n         Canal             : 40\nSSID 2 : Vecino\n    Autenticación           : Abierta\n    BSSID 1                 : 11:22:33:44:55:66\n         Señal             : 30%\n         Canal             : 3\n";

    #[test]
    fn parses_netsh() {
        let st = parse_netsh_interfaces(IFACES_ES);
        assert!(st.connected);
        assert_eq!(st.ssid.as_deref(), Some("MiCasa"));
        assert_eq!(st.bssid.as_deref(), Some("AA:BB:CC:00:11:22"));
        assert_eq!((st.channel, st.signal, st.rx_mbps), (Some(3), Some(42), Some(144)));
        assert_eq!(st.cipher.as_deref(), Some("CCMP"));
        let n = parse_netsh_networks(NETWORKS);
        assert_eq!(n.len(), 3);
        assert_eq!(n[1].band.as_deref(), Some("5 GHz"));
        assert_eq!(n[2].auth.as_deref(), Some("Abierta"));
    }

    #[test]
    fn parses_nmcli() {
        let n = parse_nmcli("yes:MiCasa:6:70:2437 MHz:AA\\:BB\\:CC\\:00\\:11\\:22:WPA2\nno::11:20:2462 MHz:11\\:22\\:33\\:44\\:55\\:66:\n");
        assert_eq!(n.len(), 2);
        assert_eq!(n[0].bssid.as_deref(), Some("AA:BB:CC:00:11:22"));
        assert_eq!(n[1].ssid, "(oculta)");
        assert_eq!(n[1].auth.as_deref(), Some("Abierta"));
    }

    #[test]
    fn gives_advice() {
        let mut st = parse_netsh_interfaces(IFACES_ES);
        st.neighbors = parse_netsh_networks(NETWORKS);
        let tips = advice(&st);
        assert!(tips[0].contains("regular (42%)"));
        assert!(tips.iter().any(|t| t.contains("mismo canal (3)") && t.contains("canal 1")));
        assert!(tips.iter().any(|t| t.contains("5 GHz")));
        assert!(advice(&WifiStatus::default())[0].contains("No estás conectado"));
        assert_eq!(band_from_channel(Some(200)).as_deref(), Some("6 GHz"));
    }
}
