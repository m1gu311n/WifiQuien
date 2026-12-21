//! Fabricante de cada dispositivo a partir de su MAC (base OUI del IEEE).

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{OnceLock, RwLock};

use crate::paths::data_dir;

pub const IEEE_URL: &str = "https://standards-oui.ieee.org/oui/oui.csv";
pub const PRIVATE_LABEL: &str = "MAC privada (móvil o portátil)";
pub const UNKNOWN_LABEL: &str = "Desconocido";

/// La que descarga el usuario; tiene prioridad sobre la incluida en el instalador.
pub fn user_file() -> PathBuf {
    data_dir().join("oui.csv")
}

static BUNDLED: OnceLock<PathBuf> = OnceLock::new();
static TABLE: RwLock<Option<HashMap<String, String>>> = RwLock::new(None);

/// La app indica dónde está la base que va dentro del instalador.
pub fn set_bundled_file(path: PathBuf) {
    let _ = BUNDLED.set(path);
}

/// true si la MAC es aleatoria o local (bit «locally administered» activo).
///
/// iOS, Android y Windows usan MAC aleatorias por red, así que esos aparatos
/// no tienen fabricante consultable.
pub fn is_private_mac(mac: Option<&str>) -> bool {
    let Some(mac) = mac else { return false };
    let first = mac.replace('-', ":");
    let first = first.split(':').next().unwrap_or("");
    u8::from_str_radix(first, 16).map(|b| b & 0b10 != 0).unwrap_or(false)
}

pub fn parse_oui_csv(text: &str) -> HashMap<String, String> {
    let mut table = HashMap::new();
    let mut reader = csv::ReaderBuilder::new()
        .has_headers(false)
        .flexible(true)
        .from_reader(text.as_bytes());
    for row in reader.records().flatten() {
        if row.len() < 3 || &row[0] == "Registry" {
            continue;
        }
        let prefix = row[1].trim().to_uppercase();
        let name = row[2].trim();
        if prefix.len() == 6 && !name.is_empty() {
            table.insert(prefix, name.to_string());
        }
    }
    table
}

fn load() -> HashMap<String, String> {
    let mut candidates = vec![user_file()];
    if let Some(b) = BUNDLED.get() {
        candidates.push(b.clone());
    }
    for path in candidates {
        if let Ok(bytes) = std::fs::read(&path) {
            let table = parse_oui_csv(&String::from_utf8_lossy(&bytes));
            if !table.is_empty() {
                return table;
            }
        }
    }
    HashMap::new()
}

fn with_table<R>(f: impl FnOnce(&HashMap<String, String>) -> R) -> R {
    if let Some(t) = TABLE.read().unwrap().as_ref() {
        return f(t);
    }
    let mut w = TABLE.write().unwrap();
    let t = w.get_or_insert_with(load);
    f(t)
}

/// Descarga la base OUI del IEEE (pública) y devuelve cuántos fabricantes trae.
pub fn update_database() -> Result<usize, String> {
    let fail = |e: ureq::Error| format!("No se pudo descargar: {e}");
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .timeout_global(Some(std::time::Duration::from_secs(90)))
        .user_agent(format!("WifiQuien/{}", crate::VERSION))
        .build()
        .into();
    let mut r = agent.get(IEEE_URL).call().map_err(fail)?;
    let text = r.body_mut().with_config().limit(30_000_000).lossy_utf8(true).read_to_string().map_err(fail)?;
    let n = parse_oui_csv(&text).len();
    if n < 1000 {
        return Err("La descarga no parece una base de fabricantes válida.".into());
    }
    std::fs::write(user_file(), text).map_err(|e| e.to_string())?;
    reload();
    Ok(n)
}

/// Olvida la tabla cargada (tras descargar una base nueva).
pub fn reload() {
    *TABLE.write().unwrap() = None;
}

pub fn has_database() -> bool {
    with_table(|t| !t.is_empty())
}

pub fn vendor_in(mac: Option<&str>, table: &HashMap<String, String>) -> String {
    let Some(m) = mac else { return UNKNOWN_LABEL.into() };
    if is_private_mac(Some(m)) {
        return PRIVATE_LABEL.into();
    }
    let prefix: String = m.replace([':', '-'], "").to_uppercase().chars().take(6).collect();
    table.get(&prefix).cloned().unwrap_or_else(|| UNKNOWN_LABEL.into())
}

pub fn vendor(mac: Option<&str>) -> String {
    with_table(|t| vendor_in(mac, t))
}

#[cfg(test)]
mod tests {
    use super::*;

    const SAMPLE: &str = "Registry,Assignment,Organization Name,Organization Address\n\
        MA-L,286FB9,\"Ejemplo Redes, S.L.\",Calle Falsa 1\n\
        MA-L,38E2CA,Fabricante de Prueba,Otra calle\n";

    #[test]
    fn parses_csv_with_quotes() {
        let t = parse_oui_csv(SAMPLE);
        assert_eq!(t.len(), 2);
        assert_eq!(t["286FB9"], "Ejemplo Redes, S.L.");
    }

    #[test]
    fn vendor_lookup() {
        let t = parse_oui_csv(SAMPLE);
        assert_eq!(vendor_in(Some("28:6F:B9:00:11:22"), &t), "Ejemplo Redes, S.L.");
        assert_eq!(vendor_in(Some("00:00:5E:00:53:01"), &t), UNKNOWN_LABEL);
        assert_eq!(vendor_in(None, &t), UNKNOWN_LABEL);
        // 0x02 activa el bit «local»: MAC privada
        assert_eq!(vendor_in(Some("02:00:5E:00:53:01"), &t), PRIVATE_LABEL);
    }

    #[test]
    fn private_mac_detection() {
        assert!(is_private_mac(Some("DA:A1:19:00:00:01")));
        assert!(!is_private_mac(Some("00:1A:2B:3C:4D:5E")));
        assert!(!is_private_mac(Some("zz")));
        assert!(!is_private_mac(None));
    }
}
