//! Puertos comunes y qué significa que estén abiertos, en español claro.

use serde::Serialize;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Risk {
    Ok,
    Ojo,
    Riesgo,
}

#[derive(Debug, Clone, Serialize)]
pub struct PortInfo {
    pub port: u16,
    pub service: String,
    pub explanation: String,
    pub risk: Risk,
}

/// puerto, servicio, explicación, riesgo
pub const COMMON_PORTS: &[(u16, &str, &str, Risk)] = &[
    (21, "FTP", "Compartir archivos sin cifrar. Las contraseñas viajan a la vista.", Risk::Riesgo),
    (22, "SSH", "Acceso remoto seguro por consola. Normal en servidores y Raspberry Pi.", Risk::Ok),
    (23, "Telnet", "Acceso remoto viejo e inseguro: todo viaja sin cifrar. Conviene desactivarlo.", Risk::Riesgo),
    (53, "DNS", "Traduce nombres de webs a IPs. Normal en el router.", Risk::Ok),
    (80, "HTTP", "Página web sin cifrar. Suele ser el panel de un router, cámara o impresora.", Risk::Ojo),
    (139, "NetBIOS", "Compartir archivos de Windows (versión antigua).", Risk::Ojo),
    (443, "HTTPS", "Página web cifrada. Normal en routers y NAS.", Risk::Ok),
    (445, "SMB", "Carpetas compartidas de Windows. Bien en casa, peligroso si se abre a Internet.", Risk::Ojo),
    (515, "LPD", "Cola de impresión. Típico de impresoras.", Risk::Ok),
    (554, "RTSP", "Vídeo en directo. Típico de cámaras IP: revisa que tenga contraseña.", Risk::Ojo),
    (631, "IPP", "Impresión por red. Típico de impresoras.", Risk::Ok),
    (1883, "MQTT", "Mensajes de domótica sin cifrar (bombillas, sensores).", Risk::Ojo),
    (3389, "RDP", "Escritorio remoto de Windows. Nunca debe estar abierto a Internet.", Risk::Ojo),
    (5000, "UPnP / NAS", "Panel de NAS o servicio UPnP.", Risk::Ojo),
    (5900, "VNC", "Control remoto de pantalla. Muchas veces sin contraseña fuerte.", Risk::Riesgo),
    (8008, "Chromecast", "Servicio de Chromecast o Google TV.", Risk::Ok),
    (8080, "HTTP alternativo", "Panel web alternativo, a menudo de cámaras o routers.", Risk::Ojo),
    (8443, "HTTPS alternativo", "Panel web cifrado alternativo.", Risk::Ok),
    (9100, "Impresión RAW", "Impresión directa. Típico de impresoras.", Risk::Ok),
    (62078, "iPhone sync", "Sincronización de iPhone/iPad con iTunes. Normal en Apple.", Risk::Ok),
];

pub fn common_port_numbers() -> Vec<u16> {
    COMMON_PORTS.iter().map(|p| p.0).collect()
}

pub fn explain(port: u16) -> PortInfo {
    match COMMON_PORTS.iter().find(|p| p.0 == port) {
        Some(&(port, service, explanation, risk)) => PortInfo {
            port,
            service: service.into(),
            explanation: explanation.into(),
            risk,
        },
        None => PortInfo {
            port,
            service: format!("Puerto {port}"),
            explanation: "Servicio no reconocido.".into(),
            risk: Risk::Ojo,
        },
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn known_and_unknown_ports() {
        assert_eq!(explain(23).risk, Risk::Riesgo);
        assert_eq!(explain(443).service, "HTTPS");
        let other = explain(4242);
        assert_eq!(other.service, "Puerto 4242");
        assert_eq!(other.risk, Risk::Ojo);
        assert_eq!(common_port_numbers().len(), 20);
    }
}
