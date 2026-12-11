//! Utilidades pequeñas y compartidas.

use chrono::{Local, NaiveDateTime};

/// Fecha y hora local en formato ISO sin fracciones, igual que guardaba la versión en Python.
pub fn now_iso() -> String {
    Local::now().naive_local().format("%Y-%m-%dT%H:%M:%S").to_string()
}

pub fn parse_iso(iso: &str) -> Option<NaiveDateTime> {
    NaiveDateTime::parse_from_str(iso, "%Y-%m-%dT%H:%M:%S")
        .or_else(|_| NaiveDateTime::parse_from_str(iso, "%Y-%m-%dT%H:%M:%S%.f"))
        .or_else(|_| NaiveDateTime::parse_from_str(iso, "%Y-%m-%d %H:%M:%S"))
        .ok()
}

/// «hace 5 minutos», «hace 2 días»… a partir de una fecha ISO.
pub fn ago(iso: &str, now: Option<NaiveDateTime>) -> String {
    let Some(then) = parse_iso(iso) else { return "alguna vez".into() };
    let now = now.unwrap_or_else(|| Local::now().naive_local());
    let secs = (now - then).num_seconds();
    let plural = |n: i64, word: &str| format!("hace {n} {word}{}", if n != 1 { "s" } else { "" });
    match secs {
        s if s < 0 => "ahora mismo".into(),
        s if s < 60 => "hace un momento".into(),
        s if s < 3600 => plural(s / 60, "minuto"),
        s if s < 86400 => plural(s / 3600, "hora"),
        s => plural(s / 86400, "día"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ago_texts() {
        let now = parse_iso("2026-01-10T12:00:00");
        assert_eq!(ago("2026-01-10T11:59:30", now), "hace un momento");
        assert_eq!(ago("2026-01-10T11:59:00", now), "hace 1 minuto");
        assert_eq!(ago("2026-01-10T09:00:00", now), "hace 3 horas");
        assert_eq!(ago("2026-01-08T12:00:00", now), "hace 2 días");
        assert_eq!(ago("2026-01-10T12:00:05", now), "ahora mismo");
        assert_eq!(ago("basura", now), "alguna vez");
    }
}
