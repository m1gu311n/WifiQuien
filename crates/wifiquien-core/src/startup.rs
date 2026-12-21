//! Abrir WifiQuién al iniciar Windows (solo para el usuario actual, sin permisos de administrador).
//!
//! Usa el mismo valor del registro que la 0.9.1, así que al actualizar no queda duplicado.

#[cfg(windows)]
mod imp {
    use winreg::RegKey;
    use winreg::enums::{HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE};

    const RUN_KEY: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
    const VALUE: &str = "WifiQuien";

    fn key(access: u32) -> std::io::Result<RegKey> {
        RegKey::predef(HKEY_CURRENT_USER).open_subkey_with_flags(RUN_KEY, access)
    }

    pub fn is_enabled() -> bool {
        key(KEY_READ).and_then(|k| k.get_value::<String, _>(VALUE)).is_ok()
    }

    pub fn set_enabled(on: bool) -> Result<(), String> {
        let k = key(KEY_SET_VALUE | KEY_READ).map_err(|e| e.to_string())?;
        if on {
            let exe = std::env::current_exe().map_err(|e| e.to_string())?;
            k.set_value(VALUE, &format!("\"{}\" --minimized", exe.display())).map_err(|e| e.to_string())
        } else if is_enabled() {
            k.delete_value(VALUE).map_err(|e| e.to_string())
        } else {
            Ok(())
        }
    }
}

#[cfg(not(windows))]
mod imp {
    pub fn is_enabled() -> bool {
        false
    }
    pub fn set_enabled(_: bool) -> Result<(), String> {
        Err("Solo está disponible en Windows.".into())
    }
}

pub use imp::{is_enabled, set_enabled};
