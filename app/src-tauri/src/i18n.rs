//! Traducción de lo poco que sale de Rust sin pasar por la interfaz: el menú del icono junto al reloj y las
//! notificaciones. Usa el mismo catálogo que la interfaz (app/src/lib/i18n.json) y las mismas reglas: texto exacto en
//! español, o un patrón con {} (cualquier cosa) o {n} (un número). Lo que no está en el catálogo sale en español.

use std::collections::HashMap;
use std::sync::{LazyLock, RwLock};

use serde::Deserialize;

#[derive(Deserialize)]
struct File {
    catalogs: HashMap<String, HashMap<String, String>>,
}

struct Pattern {
    pieces: Vec<String>,
    num: Vec<bool>,
    out: String,
}

#[derive(Default)]
struct Catalog {
    exact: HashMap<String, String>,
    patterns: Vec<Pattern>,
}

static FILE: LazyLock<File> = LazyLock::new(|| serde_json::from_str(include_str!("../../src/lib/i18n.json")).expect("i18n.json"));
static CURRENT: LazyLock<RwLock<(String, Catalog)>> = LazyLock::new(|| RwLock::new(("es".into(), Catalog::default())));

fn build(lang: &str) -> Catalog {
    let mut c = Catalog::default();
    for (k, v) in FILE.catalogs.get(lang).into_iter().flatten() {
        if !k.contains('{') {
            c.exact.insert(k.clone(), v.clone());
            continue;
        }
        let (mut pieces, mut num, mut rest) = (vec![], vec![], k.as_str());
        loop {
            let (at, len, n) = match (rest.find("{}"), rest.find("{n}")) {
                (Some(a), Some(b)) if b < a => (b, 3, true),
                (Some(a), _) => (a, 2, false),
                (None, Some(b)) => (b, 3, true),
                (None, None) => break,
            };
            pieces.push(rest[..at].to_string());
            num.push(n);
            rest = &rest[at + len..];
        }
        pieces.push(rest.to_string());
        c.patterns.push(Pattern { pieces, num, out: v.clone() });
    }
    c.patterns.sort_by_key(|p| std::cmp::Reverse(p.pieces.iter().map(String::len).sum::<usize>()));
    c
}

/// Cambia el idioma («es», «en», «ca»…). Un código desconocido deja el español.
pub fn set(lang: &str) {
    let lang = if FILE.catalogs.contains_key(lang) { lang } else { "es" };
    let mut cur = CURRENT.write().unwrap();
    if cur.0 != lang {
        *cur = (lang.to_string(), build(lang));
    }
}

fn is_number(s: &str) -> bool {
    let s = s.trim().trim_start_matches(['-', '+', '−']);
    !s.is_empty() && s.chars().all(|c| c.is_ascii_digit() || c == '.' || c == ',')
}

fn captures<'a>(p: &Pattern, s: &'a str) -> Option<Vec<&'a str>> {
    let mut rest = s.strip_prefix(p.pieces[0].as_str())?;
    let mut caps = vec![];
    let last = p.pieces.len() - 1;
    for (i, lit) in p.pieces.iter().enumerate().skip(1) {
        let at = if i == last {
            rest.strip_suffix(lit.as_str())?.len()
        } else {
            let first = rest.chars().next()?.len_utf8();
            if lit.is_empty() {
                return None;
            }
            rest[first..].find(lit.as_str())? + first
        };
        if at == 0 || (p.num[i - 1] && !is_number(&rest[..at])) {
            return None;
        }
        caps.push(&rest[..at]);
        rest = &rest[at + lit.len()..];
    }
    Some(caps)
}

fn fill(c: &Catalog, out: &str, caps: &[&str]) -> String {
    let (mut s, mut next, mut rest) = (String::new(), 0, out);
    while let Some(open) = rest.find('{') {
        let Some(close) = rest[open..].find('}').map(|x| x + open) else { break };
        let inner = &rest[open + 1..close];
        let idx = if inner.is_empty() {
            next += 1;
            Some(next - 1)
        } else {
            inner.parse().ok()
        };
        s.push_str(&rest[..open]);
        match idx.and_then(|i| caps.get(i)) {
            Some(cap) => s.push_str(c.exact.get(cap.trim()).map_or(*cap, String::as_str)),
            None => s.push_str(&rest[open..=close]),
        }
        rest = &rest[close + 1..];
    }
    s.push_str(rest);
    s
}

fn lookup(c: &Catalog, core: &str) -> Option<String> {
    if let Some(hit) = c.exact.get(core) {
        return Some(hit.clone());
    }
    c.patterns.iter().find_map(|p| captures(p, core).map(|caps| fill(c, &p.out, &caps)))
}

/// El texto en el idioma elegido, o tal cual si no hay traducción.
pub fn t(s: &str) -> String {
    let cur = CURRENT.read().unwrap();
    if cur.0 == "es" {
        return s.to_string();
    }
    let core = s.trim();
    match lookup(&cur.1, core) {
        Some(tr) => {
            let start = s.len() - s.trim_start().len();
            format!("{}{tr}{}", &s[..start], &s[start + core.len()..])
        }
        None => s.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_patterns_and_fallback() {
        set("en");
        assert_eq!(t("Escanear ahora"), "Scan now");
        assert_eq!(t("Abrir WifiQuién"), "Open WifiQuién");
        assert_eq!(t("3 aparatos · 1 sin identificar"), "3 devices · 1 unidentified");
        assert_eq!(t("Internet: sin Internet · 2 alertas"), "Internet: no Internet · 2 alerts");
        assert_eq!(t("Texto que no está en el catálogo"), "Texto que no está en el catálogo");
        set("xx");
        assert_eq!(t("Escanear ahora"), "Escanear ahora");
        // el catálogo de la interfaz se carga entero y los patrones están bien escritos
        set("en");
        let cur = CURRENT.read().unwrap();
        assert!(cur.1.exact.len() > 1500);
        for p in &cur.1.patterns {
            let holes = p.pieces.len() - 1;
            let used = p.out.matches("{}").count();
            assert!(used <= holes, "patrón con más huecos en la traducción: {}", p.out);
        }
    }
}
