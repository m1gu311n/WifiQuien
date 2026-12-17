//! Guardar secretos (token del gateway, contraseña del router…) sin dejarlos en texto plano.
//!
//! En Windows se cifran con DPAPI: solo tu usuario de Windows en este equipo puede descifrarlos.
//! Es el mismo formato que usaba la 0.9.1, así que lo ya guardado sigue valiendo.

use base64::Engine;
use base64::engine::general_purpose::STANDARD;

const PREFIX: &str = "dpapi:";

#[cfg(windows)]
mod imp {
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::Foundation::LocalFree;
    use windows_sys::Win32::Security::Cryptography::{
        CRYPT_INTEGER_BLOB, CRYPTPROTECT_UI_FORBIDDEN, CryptProtectData, CryptUnprotectData,
    };

    fn run(data: &[u8], protect: bool) -> Option<Vec<u8>> {
        let input = CRYPT_INTEGER_BLOB { cbData: u32::try_from(data.len()).ok()?, pbData: data.as_ptr().cast_mut() };
        let mut out = CRYPT_INTEGER_BLOB { cbData: 0, pbData: null_mut() };
        let desc: Vec<u16> = "WifiQuien\0".encode_utf16().collect();
        // SAFETY: `input` apunta a `data`, que vive toda la llamada y la API no modifica; `out` lo
        // reserva Windows y se libera con LocalFree justo después de copiarlo.
        unsafe {
            let ok = if protect {
                CryptProtectData(&input, desc.as_ptr(), null(), null(), null(), CRYPTPROTECT_UI_FORBIDDEN, &mut out)
            } else {
                CryptUnprotectData(&input, null_mut(), null(), null(), null(), CRYPTPROTECT_UI_FORBIDDEN, &mut out)
            };
            if ok == 0 || out.pbData.is_null() {
                return None;
            }
            let v = std::slice::from_raw_parts(out.pbData, out.cbData as usize).to_vec();
            LocalFree(out.pbData.cast());
            Some(v)
        }
    }

    pub fn protect(data: &[u8]) -> Option<Vec<u8>> {
        run(data, true)
    }
    pub fn unprotect(data: &[u8]) -> Option<Vec<u8>> {
        run(data, false)
    }
}

#[cfg(not(windows))]
mod imp {
    pub fn protect(_: &[u8]) -> Option<Vec<u8>> {
        None
    }
    pub fn unprotect(_: &[u8]) -> Option<Vec<u8>> {
        None
    }
}

/// Cifra el texto. Si este sistema no puede, devuelve un error: nunca se guarda en claro.
pub fn protect(text: &str) -> Result<String, String> {
    let raw = imp::protect(text.as_bytes())
        .ok_or("No se puede guardar cifrado en este sistema, así que no se ha guardado.")?;
    Ok(format!("{PREFIX}{}", STANDARD.encode(raw)))
}

pub fn unprotect(token: &str) -> Result<String, String> {
    let b64 = token.strip_prefix(PREFIX).ok_or("Secreto no válido.")?;
    let raw = STANDARD.decode(b64).map_err(|_| "Secreto no válido.")?;
    let plain = imp::unprotect(&raw).ok_or("No se pudo descifrar (¿otro usuario u otro equipo?).")?;
    String::from_utf8(plain).map_err(|_| "Secreto no válido.".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trip_or_refuse() {
        match protect("contraseña de prueba") {
            Ok(t) => {
                assert!(t.starts_with(PREFIX) && !t.contains("prueba"));
                assert_eq!(unprotect(&t).unwrap(), "contraseña de prueba");
            }
            Err(e) if cfg!(windows) => panic!("{e}"),
            Err(_) => {}
        }
        assert!(unprotect("texto en claro").is_err());
        assert!(unprotect("dpapi:AAAA").is_err());
    }
}
