//! Calidad de la línea: pérdida de paquetes, jitter y prueba de saturación (bufferbloat).
//!
//! - Pérdida: de N pings, cuántos no vuelven. Con más de un 1-2 % las videollamadas y los juegos
//!   van a tirones aunque la velocidad sea buena.
//! - Jitter: cuánto varía el tiempo de respuesta de un ping al siguiente (media de las diferencias).
//! - Bufferbloat: cuánto sube la latencia cuando la línea está llena (descargando).
//!
//! AVISO DE PRIVACIDAD: los pings van a 1.1.1.1 (Cloudflare) y la prueba de saturación descarga
//! datos de relleno de speed.cloudflare.com. Solo se hace cuando el usuario lo pide.

use std::time::{Duration, Instant};

use serde::Serialize;

use crate::util::{mean, median, round_to};

pub const INTERNET_TARGET: &str = "1.1.1.1";

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct LineQuality {
    pub sent: usize,
    pub received: usize,
    pub avg_ms: Option<f64>,
    pub jitter_ms: Option<f64>,
    pub min_ms: Option<f64>,
    pub max_ms: Option<f64>,
    pub loss_pct: f64,
}

/// Resume una serie de pings (None = no volvió).
pub fn summarize(samples: &[Option<f64>]) -> LineQuality {
    let good: Vec<f64> = samples.iter().flatten().copied().collect();
    let jitter = (good.len() >= 2).then(|| {
        let diffs: Vec<f64> = good.windows(2).map(|w| (w[1] - w[0]).abs()).collect();
        round_to(mean(&diffs).unwrap_or(0.0), 1)
    });
    let sent = samples.len();
    LineQuality {
        sent,
        received: good.len(),
        avg_ms: mean(&good).map(|v| round_to(v, 1)),
        jitter_ms: jitter,
        min_ms: good.iter().copied().reduce(f64::min).map(|v| round_to(v, 1)),
        max_ms: good.iter().copied().reduce(f64::max).map(|v| round_to(v, 1)),
        loss_pct: if sent == 0 { 0.0 } else { round_to(100.0 * (sent - good.len()) as f64 / sent as f64, 1) },
    }
}

pub fn measure(target: &str, count: usize, interval: Duration, ping: &dyn Fn(&str, u64) -> Option<f64>) -> LineQuality {
    let mut samples = Vec::with_capacity(count);
    for i in 0..count {
        samples.push(ping(target, 1000));
        if i + 1 < count && !interval.is_zero() {
            std::thread::sleep(interval);
        }
    }
    summarize(&samples)
}

/// (nivel, texto) para mostrar al usuario.
pub fn quality_words(q: &LineQuality) -> (&'static str, &'static str) {
    if q.received == 0 {
        return ("riesgo", "No ha vuelto ningún ping: no hay conexión con Internet.");
    }
    let jit = q.jitter_ms.unwrap_or(0.0);
    if q.loss_pct >= 5.0 || jit >= 50.0 {
        return (
            "riesgo",
            "Línea inestable: se pierden paquetes o la respuesta varía mucho. Las videollamadas y los juegos irán a tirones.",
        );
    }
    if q.loss_pct >= 1.0 || jit >= 20.0 {
        return (
            "ojo",
            "Aceptable, pero con alguna pérdida o variación. Si va por wifi, prueba por cable para saber si el problema es el wifi o la línea.",
        );
    }
    ("ok", "Línea estable: sin pérdidas y con poca variación.")
}

#[derive(Debug, Clone, Serialize)]
pub struct BloatResult {
    pub idle_ms: Option<f64>,
    pub loaded_ms: Option<f64>,
    pub down_mbps: Option<f64>,
    pub loaded_loss_pct: f64,
    pub increase_ms: Option<f64>,
    pub grade: &'static str,
    pub grade_text: &'static str,
}

/// Nota de A+ a F según cuánto sube la latencia con la línea llena.
pub fn bloat_grade(increase_ms: Option<f64>) -> &'static str {
    let Some(inc) = increase_ms else { return "?" };
    for (limit, grade) in [(5.0, "A+"), (30.0, "A"), (60.0, "B"), (200.0, "C"), (400.0, "D")] {
        if inc < limit {
            return grade;
        }
    }
    "F"
}

pub fn grade_text(grade: &str) -> &'static str {
    match grade {
        "A+" => "Excelente: la latencia casi no sube aunque la línea esté llena.",
        "A" => "Muy bien: descargar no afecta a las videollamadas ni a los juegos.",
        "B" => "Bien: se nota un poco cuando alguien descarga.",
        "C" => "Regular: mientras alguien descarga, las videollamadas y los juegos van peor. Si tu router tiene «QoS» o «SQM», actívalo.",
        "D" => "Mal: con descargas la conexión se vuelve muy lenta para todo lo demás. Activa QoS/SQM en el router o pide a la operadora un router mejor.",
        "F" => "Muy mal: la latencia se dispara con la línea llena (bufferbloat grave).",
        _ => "No se pudo medir.",
    }
}

pub fn bloat_result(idle_ms: Option<f64>, loaded: &[Option<f64>], down_mbps: Option<f64>) -> BloatResult {
    let q = summarize(loaded);
    let good: Vec<f64> = loaded.iter().flatten().copied().collect();
    let loaded_ms = median(&good).map(|v| round_to(v, 1));
    let increase = match (idle_ms, loaded_ms) {
        (Some(i), Some(l)) => Some(round_to((l - i).max(0.0), 1)),
        _ => None,
    };
    let grade = bloat_grade(increase);
    BloatResult {
        idle_ms,
        loaded_ms,
        down_mbps,
        loaded_loss_pct: q.loss_pct,
        increase_ms: increase,
        grade,
        grade_text: grade_text(grade),
    }
}

/// Mide la latencia en reposo y mientras se descarga a toda velocidad.
pub fn bufferbloat_test(progress: &(dyn Fn(u32, u32) + Sync), seconds: f64) -> BloatResult {
    let ping = |t: &str, ms: u64| crate::scanner::ping_ms(t, ms);
    progress(5, 100);
    let idle = measure(INTERNET_TARGET, 6, Duration::from_millis(150), &ping);
    progress(25, 100);
    std::thread::scope(|s| {
        let load = s.spawn(|| crate::speedtest::download_mbps(Duration::from_secs_f64(seconds), None));
        std::thread::sleep(Duration::from_secs_f64((seconds / 4.0).min(2.0))); // que la línea se llene
        let mut loaded = Vec::new();
        let start = Instant::now();
        while !load.is_finished() && start.elapsed().as_secs_f64() < seconds + 5.0 {
            loaded.push(ping(INTERNET_TARGET, 1500));
            let pct = 25 + (70.0 * start.elapsed().as_secs_f64() / seconds) as u32;
            progress(pct.min(95), 100);
            std::thread::sleep(Duration::from_millis(300));
        }
        let down = load.join().ok().flatten();
        progress(100, 100);
        bloat_result(idle.avg_ms, &loaded, down)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn summary_numbers() {
        let q = summarize(&[Some(10.0), None, Some(14.0), Some(12.0)]);
        assert_eq!(q.sent, 4);
        assert_eq!(q.received, 3);
        assert_eq!(q.avg_ms, Some(12.0));
        assert_eq!(q.jitter_ms, Some(3.0));
        assert_eq!(q.loss_pct, 25.0);
        assert_eq!((q.min_ms, q.max_ms), (Some(10.0), Some(14.0)));
        let empty = summarize(&[]);
        assert_eq!((empty.loss_pct, empty.avg_ms), (0.0, None));
    }

    #[test]
    fn words() {
        assert_eq!(quality_words(&summarize(&[None, None])).0, "riesgo");
        assert_eq!(quality_words(&summarize(&[Some(10.0); 10])).0, "ok");
        assert_eq!(quality_words(&summarize(&[Some(10.0), Some(40.0), Some(10.0)])).0, "ojo");
    }

    #[test]
    fn grades() {
        assert_eq!(bloat_grade(Some(2.0)), "A+");
        assert_eq!(bloat_grade(Some(45.0)), "B");
        assert_eq!(bloat_grade(Some(500.0)), "F");
        assert_eq!(bloat_grade(None), "?");
        let r = bloat_result(Some(10.0), &[Some(40.0), Some(50.0), None], Some(300.0));
        assert_eq!(r.loaded_ms, Some(45.0));
        assert_eq!(r.increase_ms, Some(35.0));
        assert_eq!(r.grade, "B");
    }

    #[test]
    fn fake_ping_measure() {
        let ping = |_: &str, _: u64| Some(5.0);
        let q = measure("x", 3, Duration::ZERO, &ping);
        assert_eq!(q.received, 3);
    }
}
