//! Test de velocidad opcional (bajada, subida y latencia).
//!
//! AVISO DE PRIVACIDAD: para medir la velocidad hay que descargar y subir datos a un servidor
//! de Internet. Se usa el de Cloudflare (speed.cloudflare.com), el mismo que usa su web de test.
//! Cloudflare verá tu IP pública, como cualquier web. No se envía ningún dato tuyo: solo bytes de
//! relleno. Solo se ejecuta cuando pulsas el botón.

use std::io::Read;
use std::net::{TcpStream, ToSocketAddrs};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

use serde::Serialize;

use crate::util::{median, round_to};

pub const BASE: &str = "https://speed.cloudflare.com";
const HOST: &str = "speed.cloudflare.com";
/// Conexiones a la vez, como hacen los test de velocidad de verdad.
const STREAMS: usize = 4;

#[derive(Debug, Clone, Serialize)]
pub struct SpeedTest {
    pub down_mbps: Option<f64>,
    pub up_mbps: Option<f64>,
    pub ping_ms: Option<f64>,
    pub words: &'static str,
}

pub fn user_agent() -> String {
    format!("WifiQuien/{}", crate::VERSION)
}

pub fn mbps(nbytes: u64, seconds: f64) -> f64 {
    if seconds > 0.0 { (nbytes as f64 * 8.0 / 1_000_000.0) / seconds } else { 0.0 }
}

pub fn speed_words(down: Option<f64>) -> &'static str {
    match down {
        None => "sin medir",
        Some(d) if d >= 300.0 => "muy rápida: puedes con todo a la vez",
        Some(d) if d >= 100.0 => "rápida: varias películas en 4K a la vez",
        Some(d) if d >= 30.0 => "buena: vídeo en HD y videollamadas sin problema",
        Some(d) if d >= 10.0 => "justa: vídeo en HD para una o dos personas",
        Some(_) => "lenta: el vídeo puede ir a trompicones",
    }
}

pub fn agent(timeout: Duration) -> ureq::Agent {
    ureq::Agent::config_builder()
        .timeout_global(Some(timeout))
        .user_agent(user_agent())
        .http_status_as_error(true)
        .build()
        .into()
}

/// Tiempo de abrir una conexión TCP con el servidor (una ida y vuelta).
fn latency(samples: usize) -> Option<f64> {
    let addr = (HOST, 443).to_socket_addrs().ok()?.next()?;
    let times: Vec<f64> = (0..samples)
        .filter_map(|_| {
            let start = Instant::now();
            TcpStream::connect_timeout(&addr, Duration::from_secs(3)).ok()?;
            Some(start.elapsed().as_secs_f64() * 1000.0)
        })
        .collect();
    median(&times).map(|m| round_to(m, 1))
}

/// Lanza STREAMS hilos que llaman a `worker(fin, contador)` y devuelve los Mbps totales.
fn parallel(
    worker: fn(Instant, &AtomicU64),
    seconds: Duration,
    progress: Option<&(dyn Fn() + Sync)>,
) -> Option<f64> {
    let total = AtomicU64::new(0);
    let start = Instant::now();
    let deadline = start + seconds;
    std::thread::scope(|s| {
        let handles: Vec<_> = (0..STREAMS).map(|_| s.spawn(|| worker(deadline, &total))).collect();
        while handles.iter().any(|h| !h.is_finished()) && Instant::now() < deadline + Duration::from_secs(5) {
            std::thread::sleep(Duration::from_millis(500));
            if let Some(p) = progress {
                p();
            }
        }
    });
    let elapsed = Instant::now().min(deadline) - start;
    let bytes = total.load(Ordering::SeqCst);
    (bytes > 0).then(|| round_to(mbps(bytes, elapsed.as_secs_f64()), 1))
}

fn download_worker(deadline: Instant, total: &AtomicU64) {
    let agent = agent(Duration::from_secs(20));
    let mut buf = vec![0u8; 1 << 16];
    while Instant::now() < deadline {
        let Ok(mut resp) = agent.get(format!("{BASE}/__down?bytes=25000000")).call() else { return };
        let mut reader = resp.body_mut().as_reader();
        while Instant::now() < deadline {
            match reader.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    total.fetch_add(n as u64, Ordering::SeqCst);
                }
            }
        }
    }
}

fn upload_worker(deadline: Instant, total: &AtomicU64) {
    let agent = agent(Duration::from_secs(20));
    let payload: Vec<u8> = (0..2_000_000u32).map(|i| (i.wrapping_mul(2_654_435_761) >> 24) as u8).collect();
    while Instant::now() < deadline {
        let sent = agent
            .post(format!("{BASE}/__up"))
            .header("Content-Type", "application/octet-stream")
            .send(&payload[..]);
        if sent.is_err() {
            return;
        }
        if Instant::now() <= deadline + Duration::from_secs(1) {
            total.fetch_add(payload.len() as u64, Ordering::SeqCst);
        }
    }
}

pub fn download_mbps(seconds: Duration, progress: Option<&(dyn Fn() + Sync)>) -> Option<f64> {
    parallel(download_worker, seconds, progress)
}

pub fn upload_mbps(seconds: Duration, progress: Option<&(dyn Fn() + Sync)>) -> Option<f64> {
    parallel(upload_worker, seconds, progress)
}

/// Mide latencia, bajada y subida. `progress(hecho, total)` va de 0 a 100.
pub fn run_test(progress: &(dyn Fn(u32, u32) + Sync), seconds: f64) -> Result<SpeedTest, String> {
    let step = AtomicU64::new(0);
    let tick = |base: u32| {
        let s = step.fetch_add(1, Ordering::SeqCst).min(14) as u32;
        progress(base + s * 3, 100);
    };
    progress(2, 100);
    let ping = latency(6);
    progress(10, 100);
    let down = download_mbps(Duration::from_secs_f64(seconds), Some(&|| tick(10)));
    progress(55, 100);
    step.store(0, Ordering::SeqCst);
    let up = upload_mbps(Duration::from_secs_f64(seconds), Some(&|| tick(55)));
    progress(100, 100);
    if down.is_none() && up.is_none() {
        return Err("No se ha podido conectar con el servidor del test. ¿Tienes Internet?".into());
    }
    Ok(SpeedTest { down_mbps: down, up_mbps: up, ping_ms: ping, words: speed_words(down) })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn math_and_words() {
        assert_eq!(mbps(1_000_000, 1.0), 8.0);
        assert_eq!(mbps(5, 0.0), 0.0);
        assert!(speed_words(Some(500.0)).starts_with("muy rápida"));
        assert!(speed_words(Some(5.0)).starts_with("lenta"));
        assert_eq!(speed_words(None), "sin medir");
    }
}
