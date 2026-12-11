//! Adivina qué tipo de aparato es cada dispositivo.
//!
//! Usa, por orden de fiabilidad: si es el router o este equipo, los puertos abiertos
//! (si se han revisado), el nombre en la red y el fabricante. El usuario siempre
//! puede corregirlo a mano.

use std::collections::HashSet;
use std::sync::LazyLock;

use regex::Regex;

use crate::oui;

/// id, icono, nombre
pub const TYPES: &[(&str, &str, &str)] = &[
    ("router", "📡", "Router"),
    ("pc", "💻", "Ordenador"),
    ("movil", "📱", "Móvil"),
    ("tablet", "📱", "Tablet"),
    ("tv", "📺", "Tele / streaming"),
    ("consola", "🎮", "Consola"),
    ("impresora", "🖨️", "Impresora"),
    ("altavoz", "🔊", "Altavoz / asistente"),
    ("camara", "📷", "Cámara"),
    ("nas", "💾", "NAS / servidor"),
    ("domotica", "💡", "Domótica"),
    ("desconocido", "❓", "Desconocido"),
];

fn entry(type_id: Option<&str>) -> &'static (&'static str, &'static str, &'static str) {
    let id = type_id.unwrap_or("desconocido");
    TYPES.iter().find(|t| t.0 == id).unwrap_or(&TYPES[TYPES.len() - 1])
}

pub fn icon(type_id: Option<&str>) -> &'static str {
    entry(type_id).1
}

pub fn label(type_id: Option<&str>) -> &'static str {
    entry(type_id).2
}

const PORT_RULES: &[(&[u16], &str)] = &[
    (&[9100, 631, 515], "impresora"),
    (&[62078], "movil"),
    (&[8008, 8009], "tv"),
    (&[554], "camara"),
    (&[3389], "pc"),
    (&[5000, 5001], "nas"),
    (&[1883], "domotica"),
];

fn compile(rules: &[(&str, &'static str)]) -> Vec<(Regex, &'static str)> {
    rules.iter().map(|(p, t)| (Regex::new(p).expect("regla válida"), *t)).collect()
}

static NAME_RULES: LazyLock<Vec<(Regex, &'static str)>> = LazyLock::new(|| {
    compile(&[
        (r"ipad|tablet|\btab\b|galaxy-?tab", "tablet"),
        (r"iphone|android|galaxy|pixel|redmi|xiaomi|oneplus|huawei|honor|oppo|vivo|motorola|moto-|realme|poco|phone|movil|m[oó]vil", "movil"),
        (r"playstation|\bps[345]\b|ps[345]-|xbox|nintendo|switch", "consola"),
        (r"printer|impresora|epson|brother|canon|\bhp[-_]|officejet|laserjet|deskjet", "impresora"),
        (r"chromecast|appletv|apple-tv|bravia|firetv|fire-tv|roku|shield|smart-?tv|\btv\b|-tv|tv-|webos|tizen", "tv"),
        (r"echo|alexa|sonos|homepod|google-?home|nest-?(mini|audio|hub)", "altavoz"),
        (r"cam\b|camera|camara|c[aá]mara|ipcam|doorbell|\bring\b|hikvision|reolink|ezviz", "camara"),
        (r"\bnas\b|synology|diskstation|qnap|truenas|unraid|raspberry|raspberrypi|\bpi\d?\b", "nas"),
        (r"\besp[-_]|espressif|tasmota|shelly|tuya|\bhue\b|bulb|bombilla|enchufe|\bplug\b|sonoff|wled", "domotica"),
        (r"macbook|imac|laptop|portatil|port[aá]til|desktop|\bpc\b|-pc|pc-|thinkpad|surface|windows|ubuntu|debian|fedora|msi|lenovo|dell", "pc"),
    ])
});

static VENDOR_RULES: LazyLock<Vec<(Regex, &'static str)>> = LazyLock::new(|| {
    compile(&[
        (r"espressif|tuya|shelly|signify|philips lighting|sonoff|itead|lifx|wiz connected", "domotica"),
        (r"sony interactive|nintendo", "consola"),
        (r"synology|qnap|western digital|raspberry pi", "nas"),
        (r"hikvision|dahua|reolink|ezviz|ring llc|axis communications|wyze", "camara"),
        (r"seiko epson|brother industries|canon|lexmark|kyocera|xerox|ricoh", "impresora"),
        (r"roku|vizio|hisense|tcl|skyworth|amlogic", "tv"),
        (r"sonos|amazon technologies|bose", "altavoz"),
        (r"xiaomi|oneplus|oppo|vivo mobile|huawei device|motorola mobility|honor device|realme", "movil"),
        (r"intel corporate|micro-star|giga-byte|asustek|asrock|liteon|azurewave|dell|lenovo|acer|realtek|framework", "pc"),
        (r"zte|huawei technologies|sagemcom|arcadyan|askey|technicolor|mitrastar|zyxel|avm|ubiquiti|mikrotik", "router"),
    ])
});

fn matches(rules: &[(Regex, &'static str)], text: Option<&str>) -> Option<&'static str> {
    let low = text?.to_lowercase();
    rules.iter().find(|(re, _)| re.is_match(&low)).map(|(_, t)| *t)
}

pub fn classify(
    vendor: Option<&str>,
    hostname: Option<&str>,
    mac: Option<&str>,
    ports: Option<&[u16]>,
    is_gateway: bool,
    is_self: bool,
) -> &'static str {
    if is_gateway {
        return "router";
    }
    if is_self {
        return "pc";
    }
    let open: HashSet<u16> = ports.unwrap_or(&[]).iter().copied().collect();
    for (wanted, type_id) in PORT_RULES {
        if wanted.iter().any(|p| open.contains(p)) {
            return type_id;
        }
    }
    if open.contains(&139) && open.contains(&445) {
        return "pc";
    }
    if let Some(t) = matches(&NAME_RULES, hostname) {
        return t;
    }
    if let Some(t) = matches(&VENDOR_RULES, vendor)
        && t != "router" {
            return t;
        }
    if oui::is_private_mac(mac) {
        return "movil"; // lo más habitual: móviles con MAC aleatoria
    }
    "desconocido"
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gateway_and_self_win() {
        assert_eq!(classify(None, Some("iphone"), None, None, true, false), "router");
        assert_eq!(classify(None, Some("iphone"), None, None, false, true), "pc");
    }

    #[test]
    fn ports_then_name_then_vendor() {
        assert_eq!(classify(None, Some("iphone"), None, Some(&[9100]), false, false), "impresora");
        assert_eq!(classify(None, None, None, Some(&[139, 445]), false, false), "pc");
        assert_eq!(classify(None, Some("Galaxy-Tab-S9"), None, None, false, false), "tablet");
        assert_eq!(classify(None, Some("salon-tv"), None, None, false, false), "tv");
        assert_eq!(classify(Some("Espressif Inc."), None, None, None, false, false), "domotica");
    }

    #[test]
    fn router_vendor_is_not_enough() {
        assert_eq!(classify(Some("ZTE Corporation"), None, Some("00:1A:2B:3C:4D:5E"), None, false, false), "desconocido");
    }

    #[test]
    fn private_mac_means_phone() {
        assert_eq!(classify(None, None, Some("DA:A1:19:00:00:01"), None, false, false), "movil");
    }

    #[test]
    fn labels() {
        assert_eq!(label(Some("camara")), "Cámara");
        assert_eq!(label(Some("no-existe")), "Desconocido");
        assert_eq!(icon(None), "❓");
    }
}
