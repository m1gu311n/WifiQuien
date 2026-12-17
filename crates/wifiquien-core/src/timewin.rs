//! Franjas horarias para los bloqueos programados (las usan la aplicación y el gateway).
//!
//! Un horario tiene hora de inicio y fin («HH:MM»), días de la semana («L,M,X,J,V,S,D» o vacío =
//! todos) y, opcionalmente, fechas de inicio y fin («AAAA-MM-DD»). Si el fin es anterior al inicio, la
//! franja cruza la medianoche: el tramo de después de medianoche pertenece al día en que empezó.

use chrono::{Datelike, Duration, NaiveDate, NaiveDateTime, NaiveTime, Timelike};

pub const DAY_CODES: [&str; 7] = ["L", "M", "X", "J", "V", "S", "D"];
const DAY_SHORT: [&str; 7] = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"];

#[derive(Debug, Clone)]
pub struct Window {
    start: NaiveTime,
    end: NaiveTime,
    days: [bool; 7],
    from: Option<NaiveDate>,
    to: Option<NaiveDate>,
}

pub fn parse_hhmm(text: &str) -> Result<NaiveTime, String> {
    let t = text.trim();
    let bad = || format!("Hora no válida (usa HH:MM): «{t}»");
    if t.len() != 5 || !t.is_ascii() || t.as_bytes()[2] != b':' {
        return Err(bad());
    }
    let h: u32 = t[..2].parse().map_err(|_| bad())?;
    let m: u32 = t[3..].parse().map_err(|_| bad())?;
    NaiveTime::from_hms_opt(h, m, 0).ok_or_else(bad)
}

/// «L,M,X» → días marcados. Vacío = todos.
pub fn parse_days(text: &str) -> Result<[bool; 7], String> {
    let mut out = [false; 7];
    for part in text.to_uppercase().split([',', ' ']).filter(|p| !p.is_empty()) {
        let i = DAY_CODES
            .iter()
            .position(|d| *d == part)
            .ok_or_else(|| format!("Día no válido: «{part}» (usa L, M, X, J, V, S, D)"))?;
        out[i] = true;
    }
    Ok(if out.contains(&true) { out } else { [true; 7] })
}

fn parse_date(text: Option<&str>) -> Result<Option<NaiveDate>, String> {
    match text.map(str::trim).filter(|t| !t.is_empty()) {
        None => Ok(None),
        Some(t) => NaiveDate::parse_from_str(t, "%Y-%m-%d")
            .map(Some)
            .map_err(|_| format!("Fecha no válida (usa AAAA-MM-DD): «{t}»")),
    }
}

impl Window {
    pub fn new(start: &str, end: &str, days: &str, from: Option<&str>, to: Option<&str>) -> Result<Self, String> {
        let w = Self {
            start: parse_hhmm(start)?,
            end: parse_hhmm(end)?,
            days: parse_days(days)?,
            from: parse_date(from)?,
            to: parse_date(to)?,
        };
        if w.start == w.end {
            return Err("La hora de inicio y la de fin no pueden ser iguales.".into());
        }
        if matches!((w.from, w.to), (Some(f), Some(t)) if t < f) {
            return Err("La fecha de fin es anterior a la de inicio.".into());
        }
        Ok(w)
    }

    /// ¿La franja está activa en `now`?
    pub fn active(&self, now: NaiveDateTime) -> bool {
        let t = now.time();
        let (today, yesterday) = (now.date(), now.date() - Duration::days(1));
        let day = if self.start < self.end {
            (self.start <= t && t < self.end).then_some(today)
        } else if t >= self.start {
            Some(today)
        } else {
            (t < self.end).then_some(yesterday)
        };
        day.is_some_and(|d| {
            self.days[d.weekday().num_days_from_monday() as usize]
                && self.from.is_none_or(|f| d >= f)
                && self.to.is_none_or(|l| d <= l)
        })
    }

    /// Próximo momento en que cambia el estado, mirando hasta ocho días por delante.
    pub fn next_change(&self, now: NaiveDateTime) -> Option<NaiveDateTime> {
        let current = self.active(now);
        // el estado solo puede cambiar a la hora de inicio o a la de fin
        let (a, b) = (self.start.min(self.end), self.start.max(self.end));
        (0..=8)
            .flat_map(|i| {
                let d = now.date() + Duration::days(i);
                [d.and_time(a), d.and_time(b)]
            })
            .find(|t| *t > now && self.active(*t) != current)
    }
}

/// «lun 07:00».
pub fn short_when(t: NaiveDateTime) -> String {
    format!("{} {:02}:{:02}", DAY_SHORT[t.weekday().num_days_from_monday() as usize], t.hour(), t.minute())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(day: u32, h: u32, m: u32) -> NaiveDateTime {
        NaiveDate::from_ymd_opt(2026, 12, day).unwrap().and_hms_opt(h, m, 0).unwrap()
    }

    #[test]
    fn overnight() {
        let w = Window::new("22:00", "07:00", "L", None, None).unwrap(); // el 7 es lunes
        assert!(w.active(at(7, 23, 0)));
        assert!(w.active(at(8, 6, 0)));
        assert!(!w.active(at(7, 6, 0)), "ese tramo empezó el domingo");
        assert!(!w.active(at(7, 12, 0)));
        assert_eq!(w.next_change(at(7, 23, 0)), Some(at(8, 7, 0)));
        assert_eq!(w.next_change(at(8, 12, 0)), Some(at(14, 22, 0)));
    }

    #[test]
    fn dates_and_validation() {
        let d = at(7, 10, 0);
        assert!(!Window::new("09:00", "11:00", "", Some("2026-12-08"), None).unwrap().active(d));
        let w = Window::new("09:00", "11:00", "", None, Some("2026-12-07")).unwrap();
        assert!(w.active(d));
        assert_eq!(w.next_change(d), Some(at(7, 11, 0)));
        assert_eq!(w.next_change(at(7, 11, 0)), None, "ya ha terminado para siempre");
        assert_eq!(short_when(at(7, 7, 5)), "lun 07:05");
        for (a, b) in [("25:00", "07:00"), ("10:00", "10:00"), ("9:00", "10:00"), ("ñ:00", "10:00")] {
            assert!(Window::new(a, b, "", None, None).is_err(), "{a}-{b}");
        }
        assert!(parse_days("L,Q").is_err());
        assert!(Window::new("09:00", "11:00", "", Some("2026-12-09"), Some("2026-12-08")).is_err());
    }
}
