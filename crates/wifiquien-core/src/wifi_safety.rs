//! Seguridad del wifi vista desde este equipo: redes gemelas, puntos de acceso (mesh/repetidores),
//! fuerza de la contraseña y código QR para invitados.
//!
//! - Red gemela: alguien crea una red con el mismo nombre que la tuya. Puede ser un repetidor tuyo
//!   recién puesto: por eso se pregunta, no se acusa.
//! - Contraseña: se evalúa aquí mismo, en memoria. No se guarda ni se envía a ningún sitio.

use std::collections::HashSet;
use std::sync::LazyLock;

use regex::Regex;
use serde::Serialize;

use crate::wifi::{Neighbor, WifiStatus};

#[derive(Debug, Clone, Serialize)]
pub struct TwinWarning {
    /// «riesgo» u «ojo»
    pub level: &'static str,
    pub bssid: Option<String>,
    pub title: &'static str,
    pub detail: String,
}

pub fn norm_auth(auth: Option<&str>) -> String {
    let a = auth.unwrap_or("").to_lowercase();
    if a.is_empty() {
        return a;
    }
    if a.contains("abierta") || a.contains("open") || ["--", "none", "ninguna"].contains(&a.as_str()) {
        "abierta".into()
    } else if a.contains("wpa3") || a.contains("sae") {
        "wpa3".into()
    } else if a.contains("wpa") || a.contains("rsn") {
        "wpa2".into()
    } else if a.contains("wep") {
        "wep".into()
    } else {
        a
    }
}

pub fn is_open(auth: Option<&str>) -> bool {
    norm_auth(auth) == "abierta"
}

/// Puntos de acceso que anuncian el nombre de tu red (sin contar al que estás conectado).
pub fn own_access_points(st: &WifiStatus) -> Vec<&Neighbor> {
    let Some(ssid) = st.ssid.as_ref().filter(|_| st.connected) else { return vec![] };
    st.neighbors.iter().filter(|n| &n.ssid == ssid && !(n.bssid.is_some() && n.bssid == st.bssid)).collect()
}

/// Busca redes con tu mismo nombre que no encajan. `known`: puntos de acceso que ya conoces.
pub fn evil_twins(st: &WifiStatus, known: &HashSet<String>) -> Vec<TwinWarning> {
    let mine = norm_auth(st.auth.as_deref());
    let mut out = vec![];
    for n in own_access_points(st) {
        let other = norm_auth(n.auth.as_deref());
        let b = n.bssid.clone().unwrap_or_else(|| "?".into());
        let both_wpa = ["wpa2", "wpa3"].contains(&mine.as_str()) && ["wpa2", "wpa3"].contains(&other.as_str());
        if is_open(n.auth.as_deref()) && mine != "abierta" {
            out.push(TwinWarning {
                level: "riesgo",
                bssid: n.bssid.clone(),
                title: "Red abierta con el nombre de tu wifi",
                detail: format!("El punto de acceso {b} anuncia «{}» sin contraseña. Tu red tiene contraseña, así que no es tuya: no te conectes a ella y avisa si aparece a menudo.", n.ssid),
            });
        } else if !mine.is_empty() && !other.is_empty() && other != mine && !both_wpa {
            out.push(TwinWarning {
                level: "riesgo",
                bssid: n.bssid.clone(),
                title: "Tu nombre de wifi con otra seguridad",
                detail: format!(
                    "{b} usa {} y tu red usa {}. Puede ser un engaño para que tus aparatos se conecten a otra red.",
                    n.auth.as_deref().unwrap_or("?"),
                    st.auth.as_deref().unwrap_or("?")
                ),
            });
        } else if !known.is_empty() && n.bssid.as_ref().is_some_and(|x| !known.contains(x)) {
            out.push(TwinWarning {
                level: "ojo",
                bssid: n.bssid.clone(),
                title: "Punto de acceso nuevo con tu nombre de wifi",
                detail: format!("{b} anuncia «{}» y no lo habías visto antes. Si acabas de poner un repetidor o un mesh, márcalo como tuyo; si no, vigílalo.", n.ssid),
            });
        }
    }
    out
}

/// Primera vez: se dan por buenos los puntos de acceso actuales de tu red con tu misma seguridad.
pub fn learn_bssids(st: &WifiStatus, known: &HashSet<String>) -> HashSet<String> {
    if !known.is_empty() || !st.connected {
        return known.clone();
    }
    let mut base: HashSet<String> = st.bssid.iter().cloned().collect();
    let mine = norm_auth(st.auth.as_deref());
    for n in own_access_points(st) {
        let theirs = norm_auth(n.auth.as_deref());
        if let Some(b) = &n.bssid
            && (mine.is_empty() || theirs.is_empty() || theirs == mine) {
                base.insert(b.clone());
            }
    }
    base
}

#[derive(Debug, Clone, Serialize)]
pub struct MeshInfo {
    pub current_bssid: Option<String>,
    pub current_signal: Option<u32>,
    pub points: Vec<Neighbor>,
    pub better: Option<Neighbor>,
    pub advice: String,
}

pub fn mesh_info(st: &WifiStatus, margin: u32) -> Option<MeshInfo> {
    if !st.connected {
        return None;
    }
    let others: Vec<Neighbor> = own_access_points(st).into_iter().cloned().collect();
    let better = st.signal.and_then(|cur| {
        others.iter().filter(|n| n.signal.is_some_and(|s| s >= cur + margin)).max_by_key(|n| n.signal).cloned()
    });
    let advice = if others.is_empty() {
        "Solo se ve un punto de acceso de tu red.".to_string()
    } else if let Some(b) = &better {
        format!(
            "Hay otro punto de acceso de tu red con mejor señal ({}% frente a {}%{}). Desconecta y vuelve a conectar el wifi para que el equipo se cambie; si pasa a menudo, acerca el repetidor o revisa el modo «roaming» del mesh.",
            b.signal.unwrap_or(0),
            st.signal.unwrap_or(0),
            b.band.as_ref().map(|x| format!(", {x}")).unwrap_or_default()
        )
    } else {
        format!(
            "Tu red tiene {} puntos de acceso (router, repetidores o bandas de 2,4 y 5 GHz). Estás en uno con buena señal comparada con los demás.",
            others.len() + 1
        )
    };
    Some(MeshInfo { current_bssid: st.bssid.clone(), current_signal: st.signal, points: others, better, advice })
}

// ------------------------------------------------------------------ contraseña
const COMMON: &[&str] = &[
    "12345678", "123456789", "1234567890", "87654321", "11111111", "00000000", "password", "password1",
    "passw0rd", "qwertyui", "qwerty123", "iloveyou", "abcd1234", "abc12345", "1q2w3e4r", "1qaz2wsx",
    "contraseña", "contrasena", "micasa", "micasa123", "wifi1234", "wifiwifi", "internet", "admin123",
    "administrador", "barcelona", "realmadrid", "princesa", "teamo123", "tequiero", "familia", "superman",
    "asdfghjk", "zxcvbnm1", "12341234", "123123123", "q1w2e3r4", "football", "baseball", "sunshine",
];
const SEQUENCES: &[&str] = &["abcdefghijklmnopqrstuvwxyz", "0123456789", "qwertyuiop", "asdfghjkl", "zxcvbnm"];
/// Atacante con varias tarjetas gráficas contra un handshake WPA2.
const GUESSES_PER_SECOND: f64 = 1e9;

#[derive(Debug, Clone, Serialize)]
pub struct PasswordCheck {
    /// 0 (muy débil) a 4 (muy fuerte)
    pub score: u8,
    pub label: &'static str,
    pub entropy_bits: f64,
    pub crack_time: String,
    pub issues: Vec<String>,
    pub valid_wpa: bool,
}

fn has_sequence(pw: &str, n: usize) -> bool {
    let low = pw.to_lowercase();
    SEQUENCES.iter().any(|seq| {
        let rev: String = seq.chars().rev().collect();
        [seq.to_string(), rev].iter().any(|s| {
            let c: Vec<char> = s.chars().collect();
            c.windows(n).any(|w| low.contains(&w.iter().collect::<String>()))
        })
    })
}

fn time_words(seconds: f64) -> String {
    if seconds < 1.0 {
        return "al instante".into();
    }
    let day = 86400.0;
    for (limit, div, unit) in [(60.0, 1.0, "segundos"), (3600.0, 60.0, "minutos"), (day, 3600.0, "horas"), (day * 365.0, day, "días"), (day * 365.0 * 100.0, day * 365.0, "años")] {
        if seconds < limit {
            return format!("unos {} {unit}", ((seconds / div) as u64).max(1));
        }
    }
    "siglos".into()
}

/// Evalúa una contraseña de wifi. No guarda nada.
pub fn check_password(pw: &str) -> PasswordCheck {
    static YEAR: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(19|20)\d\d").unwrap());
    static TRAIL_DIGITS: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\d+$").unwrap());
    let n = pw.chars().count();
    let valid = (8..=63).contains(&n);
    let mut issues: Vec<String> = vec![];
    if n < 8 {
        issues.push("WPA2/WPA3 exige al menos 8 caracteres.".into());
    }
    if n > 63 {
        issues.push("WPA2 admite como mucho 63 caracteres.".into());
    }
    let mut pool = 0u32;
    if pw.chars().any(|c| c.is_ascii_lowercase()) {
        pool += 26;
    }
    if pw.chars().any(|c| c.is_ascii_uppercase()) {
        pool += 26;
    }
    if pw.chars().any(|c| c.is_ascii_digit()) {
        pool += 10;
    }
    if pw.chars().any(|c| !c.is_ascii_alphanumeric()) {
        pool += 33;
    }
    let mut entropy = if pool > 0 { n as f64 * (pool as f64).log2() } else { 0.0 };
    let low = pw.to_lowercase();
    let stem = TRAIL_DIGITS.replace(&low, "").to_string();
    if COMMON.contains(&low.as_str()) || COMMON.contains(&stem.as_str()) {
        issues.push("Es una de las contraseñas más usadas: se prueba de las primeras.".into());
        entropy = entropy.min(10.0);
    }
    let chars: Vec<char> = pw.chars().collect();
    if chars.windows(3).any(|w| w[0] == w[1] && w[1] == w[2]) {
        issues.push("Tiene caracteres repetidos seguidos.".into());
        entropy *= 0.8;
    }
    if has_sequence(pw, 4) {
        issues.push("Tiene secuencias fáciles (abcd, 1234, qwerty…).".into());
        entropy *= 0.8;
    }
    if n > 0 && pw.chars().all(|c| c.is_ascii_digit()) {
        issues.push("Son solo números.".into());
    }
    if YEAR.is_match(pw) {
        issues.push("Parece contener un año (fecha de nacimiento, aniversario…).".into());
        entropy *= 0.9;
    }
    if n > 0 && pool <= 36 && n < 12 {
        issues.push("Mezcla mayúsculas, minúsculas, números y símbolos, o hazla más larga (12 o más).".into());
    }
    if n < 12 {
        // las contraseñas cortas suelen ser palabras con cambios (p4ssw0rd): el cálculo se pasa
        entropy = entropy.min(50.0);
        if !issues.iter().any(|i| i.contains("12 o más")) {
            issues.push("Con menos de 12 caracteres es mejorable: una frase de 4 o 5 palabras es más segura y más fácil de recordar.".into());
        }
    }
    let seconds = if entropy > 0.0 { 2f64.powf(entropy) / 2.0 / GUESSES_PER_SECOND } else { 0.0 };
    let (score, label) = if !valid || entropy < 28.0 {
        (0, "Muy débil")
    } else if entropy < 40.0 {
        (1, "Débil")
    } else if entropy < 60.0 {
        (2, "Aceptable")
    } else if entropy < 80.0 {
        (3, "Fuerte")
    } else {
        (4, "Muy fuerte")
    };
    if issues.is_empty() && score >= 3 {
        issues.push("Bien: larga y variada. Guárdala en un gestor de contraseñas.".into());
    }
    PasswordCheck {
        score,
        label,
        entropy_bits: crate::util::round_to(entropy, 1),
        crack_time: time_words(seconds),
        issues,
        valid_wpa: valid,
    }
}

// ------------------------------------------------------------------ QR para invitados
fn qr_escape(text: &str) -> String {
    text.chars().fold(String::new(), |mut s, c| {
        if "\\;,:\"".contains(c) {
            s.push('\\');
        }
        s.push(c);
        s
    })
}

/// Texto estándar que entienden las cámaras de Android e iPhone para unirse a un wifi.
pub fn wifi_qr_payload(ssid: &str, password: &str, auth: &str, hidden: bool) -> Result<String, String> {
    if ssid.is_empty() {
        return Err("falta el nombre de la red".into());
    }
    let kind = match norm_auth(Some(auth)).as_str() {
        "abierta" => "nopass",
        "wep" => "WEP",
        _ => "WPA",
    };
    if kind != "nopass" && password.is_empty() {
        return Err("falta la contraseña".into());
    }
    let mut parts = vec![format!("T:{kind}"), format!("S:{}", qr_escape(ssid))];
    if kind != "nopass" {
        parts.push(format!("P:{}", qr_escape(password)));
    }
    if hidden {
        parts.push("H:true".into());
    }
    Ok(format!("WIFI:{};;", parts.join(";")))
}

/// El QR como imagen SVG (se genera aquí, sin enviar nada a ningún sitio).
pub fn qr_svg(payload: &str) -> Result<String, String> {
    let code = qrcode::QrCode::new(payload.as_bytes()).map_err(|e| e.to_string())?;
    Ok(code
        .render::<qrcode::render::svg::Color>()
        .min_dimensions(240, 240)
        .quiet_zone(true)
        .dark_color(qrcode::render::svg::Color("#000000"))
        .light_color(qrcode::render::svg::Color("#ffffff"))
        .build())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn n(ssid: &str, bssid: &str, auth: &str, signal: u32) -> Neighbor {
        Neighbor { ssid: ssid.into(), channel: Some(6), band: Some("2,4 GHz".into()), signal: Some(signal), bssid: Some(bssid.into()), auth: Some(auth.into()) }
    }

    fn home() -> WifiStatus {
        WifiStatus {
            connected: true,
            ssid: Some("MiCasa".into()),
            bssid: Some("AA".into()),
            auth: Some("WPA2-Personal".into()),
            signal: Some(40),
            neighbors: vec![n("MiCasa", "AA", "WPA2-Personal", 40), n("MiCasa", "BB", "WPA3-Personal", 70), n("MiCasa", "CC", "Abierta", 50), n("Otra", "DD", "WPA2", 90)],
            ..Default::default()
        }
    }

    #[test]
    fn twins_and_learning() {
        let st = home();
        assert_eq!(own_access_points(&st).len(), 2);
        let w = evil_twins(&st, &HashSet::new());
        assert_eq!(w.len(), 1);
        assert_eq!(w[0].title, "Red abierta con el nombre de tu wifi");
        let learned = learn_bssids(&st, &HashSet::new());
        assert!(learned.contains("AA") && !learned.contains("BB") && !learned.contains("CC"));
        let w = evil_twins(&st, &learned);
        assert!(w.iter().any(|x| x.level == "ojo" && x.bssid.as_deref() == Some("BB")));
    }

    #[test]
    fn mesh() {
        let m = mesh_info(&home(), 20).unwrap();
        assert_eq!(m.better.unwrap().bssid.as_deref(), Some("BB"));
        assert!(mesh_info(&WifiStatus::default(), 20).is_none());
    }

    #[test]
    fn passwords() {
        let weak = check_password("12345678");
        assert_eq!(weak.score, 0);
        assert!(weak.issues.iter().any(|i| i.contains("más usadas")));
        assert!(!check_password("corta").valid_wpa);
        let strong = check_password("caballo-grapadora-Bateria-correcta-77!");
        assert!(strong.score >= 3, "{strong:?}");
        assert!(check_password("aaabbbcc").issues.iter().any(|i| i.contains("repetidos")));
        assert!(check_password("Hola2019xyz").issues.iter().any(|i| i.contains("año")));
    }

    #[test]
    fn qr() {
        assert_eq!(wifi_qr_payload("Mi;Casa", "a:b", "WPA2", false).unwrap(), "WIFI:T:WPA;S:Mi\\;Casa;P:a\\:b;;");
        assert_eq!(wifi_qr_payload("Libre", "", "Abierta", true).unwrap(), "WIFI:T:nopass;S:Libre;H:true;;");
        assert!(wifi_qr_payload("", "x", "WPA", false).is_err());
        assert!(wifi_qr_payload("x", "", "WPA", false).is_err());
        assert!(qr_svg("WIFI:T:WPA;S:x;P:y;;").unwrap().starts_with("<?xml"));
    }
}
