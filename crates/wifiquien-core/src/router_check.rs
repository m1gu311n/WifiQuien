//! Revisión del router: comprobaciones automáticas y checklist guiado.
//!
//! Solo se mira, nunca se entra: no se prueban contraseñas ni se cambia nada. Lo que no se puede
//! comprobar desde fuera (WPS, contraseña del panel, firmware) queda como tarea para el usuario.

use std::collections::HashSet;
use std::sync::LazyLock;
use std::time::Duration;

use regex::Regex;
use serde::{Deserialize, Serialize};

use crate::scanner::{default_gateway, scan_ports};
use crate::upnp::ssdp_server;
use crate::wifi;

pub const OK: &str = "ok";
pub const WARN: &str = "ojo";
pub const RISK: &str = "riesgo";
pub const MANUAL: &str = "manual";

pub const ROUTER_PORTS: [u16; 11] = [21, 22, 23, 53, 80, 443, 1900, 5000, 7547, 8080, 8443];

/// Nombres de wifi que vienen de fábrica (suelen ir con la contraseña de la pegatina).
static DEFAULT_SSID: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)^(movistar|miwifi|mifibra|vodafone|digifibra|digi[-_]|orange|lowi|jazztel|o2[-_]|masmovil|yoigo|pepephone|simyo|euskaltel|r[-_]|telecable|adamo|avatel|wlan_|tp-link_|tplink|netgear|asus_|huawei-|zte_|livebox|sfr|fritz!box|dlink|d-link|linksys|xiaomi_|mercusys)",
    )
    .unwrap()
});

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct WifiInfo {
    pub ssid: Option<String>,
    pub auth: Option<String>,
    pub cipher: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct RouterFacts {
    pub gateway: Option<String>,
    pub open_ports: Vec<u16>,
    pub upnp_server: Option<String>,
    pub wifi: WifiInfo,
}

#[derive(Debug, Clone, Serialize)]
pub struct Check {
    pub id: String,
    pub title: String,
    pub status: &'static str,
    pub detail: String,
    pub fix: String,
}

fn check(id: &str, title: &str, status: &'static str, detail: impl Into<String>, fix: &str) -> Check {
    Check { id: id.into(), title: title.into(), status, detail: detail.into(), fix: fix.into() }
}

pub fn gather(local_ip: Option<&str>) -> RouterFacts {
    let gw = default_gateway();
    let st = wifi::status();
    let wifi = WifiInfo { ssid: st.ssid.filter(|_| st.connected), auth: st.auth, cipher: st.cipher };
    let (ports, upnp) = match gw.as_deref() {
        Some(g) => std::thread::scope(|s| {
            let p = s.spawn(|| scan_ports(g, Some(&ROUTER_PORTS), Duration::from_millis(500)));
            let u = s.spawn(|| ssdp_server(g, local_ip, Duration::from_millis(2500)));
            (p.join().unwrap_or_default(), u.join().ok().flatten())
        }),
        None => (vec![], None),
    };
    RouterFacts { gateway: gw, open_ports: ports, upnp_server: upnp, wifi }
}

pub fn run_checks(f: &RouterFacts) -> Vec<Check> {
    let p: HashSet<u16> = f.open_ports.iter().copied().collect();
    let mut out = vec![];

    // 1. Cifrado del wifi
    match f.wifi.auth.as_deref() {
        None => out.push(check("cifrado", "Cifrado del wifi", MANUAL, "No estás conectado por wifi, así que no se puede ver qué cifrado usa.", "Entra en el panel del router → Wifi → Seguridad y elige WPA2 o WPA3.")),
        Some(a) if a.to_lowercase().contains("wpa3") => out.push(check("cifrado", "Cifrado del wifi", OK, format!("Tu wifi usa {a}: lo mejor que hay."), "")),
        Some(a) if a.to_lowercase().contains("wpa2") => out.push(check("cifrado", "Cifrado del wifi", OK, format!("Tu wifi usa {a}. Está bien."), "Si todos tus aparatos lo admiten, WPA3 es todavía más seguro.")),
        Some(a) => out.push(check("cifrado", "Cifrado del wifi", RISK, format!("Tu wifi usa «{a}», que es antiguo o no cifra. Cualquiera cerca podría ver lo que haces."), "Panel del router → Wifi → Seguridad: cambia a WPA2-Personal (AES) o WPA3.")),
    }

    // 2. Nombre de fábrica
    if let Some(ssid) = &f.wifi.ssid {
        if DEFAULT_SSID.is_match(ssid) {
            out.push(check("ssid", "Nombre y contraseña del wifi", WARN, format!("«{ssid}» parece el nombre de fábrica. Suele ir junto a la contraseña de la pegatina, que a veces se puede adivinar."), "Cambia el nombre y pon una contraseña larga tuya (3 o 4 palabras sueltas)."));
        } else {
            out.push(check("ssid", "Nombre y contraseña del wifi", OK, format!("«{ssid}» no es un nombre de fábrica. Asegúrate de que la contraseña tampoco lo sea."), ""));
        }
    }

    // 3. Telnet
    if p.contains(&23) {
        out.push(check("telnet", "Telnet", RISK, "El router tiene Telnet abierto: un acceso remoto viejo que envía todo sin cifrar.", "Panel del router → Administración / Acceso remoto: desactiva Telnet."));
    } else {
        out.push(check("telnet", "Telnet", OK, "Telnet está cerrado.", ""));
    }

    // 4. FTP
    if p.contains(&21) {
        out.push(check("ftp", "FTP", RISK, "El router comparte archivos por FTP, sin cifrar.", "Si no usas un disco USB en el router, desactiva el FTP. Si lo usas, ponle contraseña."));
    }

    // 5. Panel web
    let https = p.contains(&443) || p.contains(&8443);
    if p.contains(&80) && !https {
        out.push(check("panel", "Panel del router", WARN, "El panel de configuración solo funciona sin cifrar (http). Tu contraseña del router viaja a la vista dentro de tu red.", "Si el router lo permite, activa HTTPS para el panel. Entra solo desde tu red de casa."));
    } else if https {
        out.push(check("panel", "Panel del router", OK, "El panel de configuración admite conexión cifrada (https).", ""));
    }

    // 6. UPnP
    let named = f.upnp_server.as_deref().filter(|s| *s != "UPnP");
    if f.upnp_server.is_some() || p.contains(&1900) {
        let server = named.map(|s| format!(" ({s})")).unwrap_or_default();
        out.push(check("upnp", "UPnP", WARN, format!("UPnP está activado{server}. Es cómodo para consolas y videollamadas, pero deja que cualquier aparato de casa abra puertos hacia Internet sin preguntarte."), "Si no juegas online ni usas aplicaciones que lo necesiten, desactívalo en el panel."));
    } else {
        out.push(check("upnp", "UPnP", OK, "El router no anuncia UPnP.", ""));
    }

    // 7. Gestión remota del operador
    if p.contains(&7547) {
        out.push(check("tr069", "Gestión remota del operador", WARN, "El puerto 7547 (TR-069) está abierto: lo usa tu operadora para actualizar y configurar el router a distancia.", "Es normal en routers de operadora. Mantén el router actualizado."));
    }

    // 8-11. Lo que tiene que comprobar el usuario
    out.push(check("password", "Contraseña del panel", MANUAL, "Muchos routers vienen con usuario y contraseña de fábrica (admin/admin, 1234...).", "Entra en el panel (normalmente escribiendo la IP del router en el navegador) y cambia la contraseña de administrador por una larga y tuya."));
    out.push(check("wps", "WPS", MANUAL, "WPS deja conectarse pulsando un botón o con un PIN de 8 cifras que se puede romper.", "Panel del router → Wifi → WPS: desactívalo. Casi nadie lo necesita."));
    let fw = match named {
        Some(s) => format!("Un router sin actualizar puede tener fallos de seguridad conocidos. El router se presenta como: {s}."),
        None => "Un router sin actualizar puede tener fallos de seguridad conocidos.".into(),
    };
    out.push(check("firmware", "Firmware actualizado", MANUAL, fw, "Panel del router → Sistema / Actualización. Si es de tu operadora, suele actualizarse solo."));
    out.push(check("invitados", "Red de invitados", MANUAL, "Las visitas y los aparatos de domótica no deberían estar en la misma red que tus ordenadores.", "Activa la red de invitados en el panel y conecta ahí las visitas, bombillas y enchufes."));
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn facts(ports: &[u16], auth: Option<&str>, ssid: Option<&str>, upnp: Option<&str>) -> RouterFacts {
        RouterFacts {
            gateway: Some("192.168.1.1".into()),
            open_ports: ports.to_vec(),
            upnp_server: upnp.map(String::from),
            wifi: WifiInfo { ssid: ssid.map(String::from), auth: auth.map(String::from), cipher: None },
        }
    }

    fn status(c: &[Check], id: &str) -> Option<&'static str> {
        c.iter().find(|x| x.id == id).map(|x| x.status)
    }

    #[test]
    fn risky_router() {
        let c = run_checks(&facts(&[21, 23, 80, 7547], Some("WEP"), Some("MOVISTAR_1234"), Some("Linux UPnP/1.0 ZXHN")));
        assert_eq!(status(&c, "cifrado"), Some(RISK));
        assert_eq!(status(&c, "ssid"), Some(WARN));
        assert_eq!(status(&c, "telnet"), Some(RISK));
        assert_eq!(status(&c, "ftp"), Some(RISK));
        assert_eq!(status(&c, "panel"), Some(WARN));
        assert_eq!(status(&c, "upnp"), Some(WARN));
        assert_eq!(status(&c, "tr069"), Some(WARN));
        assert!(c.iter().find(|x| x.id == "firmware").unwrap().detail.contains("ZXHN"));
    }

    #[test]
    fn tidy_router() {
        let c = run_checks(&facts(&[53, 443], Some("WPA3-Personal"), Some("La de casa"), None));
        for id in ["cifrado", "ssid", "telnet", "panel", "upnp"] {
            assert_eq!(status(&c, id), Some(OK), "{id}");
        }
        assert_eq!(status(&c, "ftp"), None);
        assert_eq!(c.iter().filter(|x| x.status == MANUAL).count(), 4);
        assert_eq!(status(&run_checks(&facts(&[], None, None, None)), "cifrado"), Some(MANUAL));
    }
}
