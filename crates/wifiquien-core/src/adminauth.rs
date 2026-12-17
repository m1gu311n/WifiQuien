//! PIN de administración para las acciones que afectan a otros aparatos (igual que en la 0.9.1).
//!
//! - El PIN nunca se guarda: solo un hash PBKDF2-HMAC-SHA256 con sal aleatoria y 200 000 iteraciones.
//! - Al acertar, la sesión queda desbloqueada cinco minutos.
//! - Cinco fallos seguidos bloquean el PIN 60 segundos.

use std::time::{Duration, Instant};

use crate::db::Store;

pub const ITERATIONS: u32 = 200_000;
pub const SETTING: &str = "admin_pin_hash";
const UNLOCK: Duration = Duration::from_secs(300);
const LOCKOUT: Duration = Duration::from_secs(60);
const MAX_FAILS: u32 = 5;

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn unhex(s: &str) -> Option<Vec<u8>> {
    if !s.is_ascii() || !s.len().is_multiple_of(2) {
        return None;
    }
    (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).ok()).collect()
}

fn derive(pin: &str, salt: &[u8], iterations: u32) -> [u8; 32] {
    pbkdf2::pbkdf2_hmac_array::<sha2::Sha256, 32>(pin.as_bytes(), salt, iterations)
}

pub fn hash_pin(pin: &str, iterations: u32) -> Result<String, String> {
    if !(4..=32).contains(&pin.chars().count()) {
        return Err("El PIN debe tener entre 4 y 32 caracteres.".into());
    }
    let salt: [u8; 16] = rand::random();
    Ok(format!("pbkdf2_sha256${iterations}${}${}", hex(&salt), hex(&derive(pin, &salt, iterations))))
}

pub fn verify_pin(pin: &str, stored: &str) -> bool {
    let p: Vec<&str> = stored.split('$').collect();
    let ["pbkdf2_sha256", it, salt, digest] = p[..] else { return false };
    let (Ok(it), Some(salt), Some(want)) = (it.parse(), unhex(salt), unhex(digest)) else { return false };
    let got = derive(pin, &salt, it);
    // comparación en tiempo constante
    want.len() == got.len() && want.iter().zip(got).fold(0u8, |acc, (a, b)| acc | (a ^ b)) == 0
}

/// Estado en memoria del desbloqueo.
#[derive(Default)]
pub struct AdminSession {
    until: Option<Instant>,
    fails: u32,
    locked_until: Option<Instant>,
}

fn stored(store: &Store) -> String {
    store.get_setting(SETTING).ok().flatten().unwrap_or_default()
}

impl AdminSession {
    pub fn has_pin(&self, store: &Store) -> bool {
        !stored(store).is_empty()
    }

    pub fn unlocked(&self, store: &Store) -> bool {
        !self.has_pin(store) || self.until.is_some_and(|t| Instant::now() < t)
    }

    /// `Ok(true)` si el PIN es correcto. Error si hay que esperar por demasiados fallos.
    pub fn unlock(&mut self, store: &Store, pin: &str) -> Result<bool, String> {
        if !self.has_pin(store) {
            return Ok(true);
        }
        let now = Instant::now();
        if let Some(t) = self.locked_until.filter(|t| now < *t) {
            return Err(format!("Demasiados intentos. Espera {} s.", (t - now).as_secs() + 1));
        }
        if verify_pin(pin, &stored(store)) {
            self.fails = 0;
            self.until = Some(now + UNLOCK);
            return Ok(true);
        }
        self.fails += 1;
        if self.fails >= MAX_FAILS {
            self.fails = 0;
            self.locked_until = Some(now + LOCKOUT);
        }
        Ok(false)
    }

    pub fn lock(&mut self) {
        self.until = None;
    }

    /// Pone, cambia o (con `None`) quita el PIN. Si ya hay uno, hace falta el actual.
    pub fn change(&mut self, store: &Store, new: Option<&str>, current: &str) -> Result<(), String> {
        if self.has_pin(store) && !self.unlock(store, current)? {
            return Err("El PIN actual no es correcto.".into());
        }
        let value = new.map(|p| hash_pin(p, ITERATIONS)).transpose()?.unwrap_or_default();
        store.set_setting(SETTING, &value).map_err(|e| e.to_string())?;
        self.lock();
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hash_compatible_and_secret() {
        let h = hash_pin("2468", 1000).unwrap();
        assert!(!h.contains("2468") && verify_pin("2468", &h) && !verify_pin("2469", &h));
        assert!(hash_pin("123", 1).is_err());
        assert!(!verify_pin("x", "") && !verify_pin("x", "pbkdf2_sha256$a$b$c"));
        // calculado con hashlib.pbkdf2_hmac de Python: los PIN de la 0.9.1 siguen valiendo
        assert!(verify_pin("2468", "pbkdf2_sha256$1000$00112233445566778899aabbccddeeff$23ad2daa4e59be477bd7ef0eb0dc22c3e4f52a97976a7824b1a17a910ff6bc66"));
    }

    #[test]
    fn lockout_after_five_failures() {
        let s = Store::in_memory().unwrap();
        let mut a = AdminSession::default();
        assert!(a.unlocked(&s));
        s.set_setting(SETTING, &hash_pin("2468", 1000).unwrap()).unwrap();
        assert!(!a.unlocked(&s));
        assert!(a.unlock(&s, "2468").unwrap() && a.unlocked(&s));
        a.lock();
        for _ in 0..5 {
            assert_eq!(a.unlock(&s, "mal"), Ok(false));
        }
        assert!(a.unlock(&s, "2468").is_err(), "bloqueado aunque sea el correcto");
    }
}
