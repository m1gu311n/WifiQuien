//! Práctica guiada: una ficha de laboratorio que se corrige sola con los datos de tu red.
//!
//! El alumno busca cada dato con los comandos del sistema (ipconfig, arp, ping…) y lo escribe. WifiQuién lo
//! compara con lo que ha medido él y explica la respuesta. Al final se puede guardar la hoja en HTML.

use std::collections::HashMap;
use std::sync::LazyLock;

use regex::Regex;
use serde::{Deserialize, Serialize};

use super::{html_escape, subnet, LearnContext};

#[derive(Clone, Debug, Serialize)]
pub struct Step {
    pub id: &'static str,
    pub question: &'static str,
    pub command: &'static str,
    pub hint: &'static str,
}

/// Una fila corregida (de una práctica o de una hoja de ejercicios).
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ResultRow {
    pub id: String,
    pub question: String,
    pub command: String,
    pub answer: String,
    /// Respuesta correcta (None si no se sabe: falta un escaneo).
    pub expected: Option<String>,
    /// None = no se puede comprobar.
    pub ok: Option<bool>,
}

fn win(w: &'static str, l: &'static str) -> &'static str {
    if cfg!(windows) { w } else { l }
}

fn st(id: &'static str, question: &'static str, command: &'static str, hint: &'static str) -> Step {
    Step { id, question, command, hint }
}

/// Práctica de nivel básico: datos de tu red.
pub fn steps() -> Vec<Step> {
    let ipconfig = win("ipconfig /all", "ip addr");
    vec![
        st("ip", "¿Cuál es la dirección IPv4 de tu equipo?", ipconfig,
           "Busca «Dirección IPv4» en el adaptador que está conectado."),
        st("mask", "¿Qué máscara de subred tiene tu red? (vale 255.255.255.0 o /24)", ipconfig,
           "Busca «Máscara de subred»."),
        st("gateway", "¿Cuál es la IP de tu puerta de enlace (el router)?", win("route print -4", "ip route"),
           "En la línea 0.0.0.0, la columna «Puerta de enlace»."),
        st("gwmac", "¿Cuál es la MAC de tu router?", win("arp -a", "ip neigh"),
           "Busca la IP del router en la tabla ARP: la columna de al lado es su MAC."),
        st("vendor", "¿Qué fabricante hizo tu router? (míralo por los 3 primeros bytes de su MAC)",
           "https://www.wireshark.org/tools/oui-lookup.html",
           "Busca los 3 primeros bytes de la MAC del router en una base de datos OUI."),
        st("hosts", "¿Cuántos aparatos caben como máximo en tu subred?", ipconfig,
           "Con /24 quedan 8 bits para aparatos: 2⁸ = 256, menos la dirección de red y la de broadcast."),
        st("broadcast", "¿Cuál es la dirección de broadcast de tu red?", ipconfig,
           "Es la última dirección de la subred (todos los bits de aparato a 1)."),
        st("count", "¿Cuántos dispositivos ha encontrado WifiQuién en tu red ahora mismo?", "WifiQuién",
           "Mira el número grande de la pantalla de Dispositivos."),
        st("dns", "¿A qué servidor DNS pregunta tu equipo? (escribe uno)", ipconfig, "Busca «Servidores DNS»."),
        st("channel", "¿En qué canal va tu wifi?", win("netsh wlan show interfaces", "nmcli dev wifi"), "Busca «Canal»."),
        st("private", "Tu IP, ¿es privada o pública?", ipconfig,
           "Las que empiezan por 10., 172.16-31. o 192.168. son privadas."),
    ]
}

/// Práctica de nivel avanzado: cálculo binario, subredes e IPv6 con los datos de tu red.
pub fn advanced_steps() -> Vec<Step> {
    let ipconfig = win("ipconfig /all", "ip addr");
    vec![
        st("a_red", "¿Cuál es la dirección de red de tu subred? (AND entre tu IP y tu máscara)", ipconfig,
           "Pon a 0 los bits de equipo de tu IP."),
        st("a_maskbin", "Escribe tu máscara en binario (32 bits; los puntos son opcionales)", ipconfig,
           "Tantos 1 como el prefijo y el resto 0."),
        st("a_wildcard", "¿Cuál es la wildcard de tu red?", ipconfig, "255.255.255.255 menos la máscara, octeto a octeto."),
        st("a_subhosts", "Si divides tu red en 4 subredes iguales, ¿cuántos equipos caben en cada una?", ipconfig,
           "4 subredes = 2 bits prestados: 2^(bits de equipo − 2) − 2."),
        st("a_gwin", "¿Está tu puerta de enlace dentro de tu subred? (sí / no)", win("route print -4", "ip route"),
           "Calcula la red de la puerta de enlace con tu máscara y compárala con la tuya."),
        st("a_class", "¿De qué clase histórica es tu IP? (A, B o C)", ipconfig,
           "A: 1–127, B: 128–191, C: 192–223 en el primer octeto. CIDR la dejó obsoleta, pero se pregunta."),
        st("a_eui64", "¿Qué dirección de enlace local IPv6 tendría tu equipo con EUI-64?", win("getmac /v", "ip link"),
           "fe80:: + tu MAC partida en dos con ff:fe en medio y el bit 0x02 del primer byte invertido."),
        st("a_v6local", "¿Por qué prefijo empiezan todas las direcciones IPv6 de enlace local?",
           win("netsh interface ipv6 show addresses", "ip -6 addr"), "Mira tus direcciones IPv6: hay una que siempre está."),
    ]
}

/// La respuesta correcta con los datos medidos (None si falta un escaneo).
pub fn expected(id: &str, c: &LearnContext) -> Option<String> {
    let net = c.net();
    let ip = c.local_ip.as_deref().and_then(|x| subnet::ip4(x).ok());
    match id {
        "ip" => c.local_ip.clone(),
        "mask" => net.map(|n| n.prefix.to_string()),
        "gateway" => c.gateway_ip.clone(),
        "gwmac" => c.gateway_mac.clone(),
        "vendor" => c.gateway_vendor.clone(),
        "hosts" => net.map(|n| (n.size() - 2).to_string()),
        "broadcast" => net.map(|n| subnet::ip4s(n.broadcast())),
        "count" => (c.device_count > 0).then(|| c.device_count.to_string()),
        "dns" => (!c.dns_servers.is_empty()).then(|| c.dns_servers.join(" o ")),
        "channel" => c.wifi_channel.filter(|ch| *ch > 0).map(|ch| ch.to_string()),
        "private" => ip.map(|i| if subnet::is_private_v4(i) { "privada" } else { "pública" }.into()),
        "a_red" => net.map(|n| subnet::ip4s(n.addr)),
        "a_maskbin" => net.map(|n| n.netmask().octets().iter().map(|b| format!("{b:08b}")).collect::<Vec<_>>().join(".")),
        "a_wildcard" => net.map(|n| n.hostmask().to_string()),
        "a_subhosts" => net.filter(|n| n.prefix <= 28).map(|n| ((1u64 << (32 - n.prefix as u32 - 2)) - 2).to_string()),
        "a_gwin" => {
            let gw = c.gateway_ip.as_deref().and_then(|x| subnet::ip4(x).ok())?;
            Some(if net?.contains(gw) { "sí" } else { "no" }.into())
        }
        "a_class" => ip.map(|i| match i >> 24 {
            0..=127 => "A",
            128..=191 => "B",
            _ => "C",
        }
        .into()),
        "a_eui64" => c.local_mac.as_deref().and_then(|m| subnet::eui64_link_local(m).ok()),
        "a_v6local" => Some("fe80".into()),
        _ => None,
    }
}

static NUM: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\d+").unwrap());
static V6_TAIL: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(::)?(/\d+)?$").unwrap());

fn norm(s: &str) -> String {
    s.trim().to_lowercase().chars().filter(|c| !c.is_whitespace()).collect()
}

fn same(a: &str, b: &str) -> bool {
    norm(a) == norm(b)
}

fn same_number(a: &str, b: &str) -> bool {
    let clean = a.replace(['.', ','], "");
    NUM.find(&clean).and_then(|m| m.as_str().parse::<u64>().ok()).is_some_and(|v| Some(v) == b.parse().ok())
}

fn same_ip(a: &str, b: &str) -> bool {
    matches!((a.trim().parse::<std::net::IpAddr>(), b.parse::<std::net::IpAddr>()), (Ok(x), Ok(y)) if x == y)
}

fn compare(id: &str, a: &str, b: &str) -> bool {
    match id {
        "gwmac" => {
            let clean = |s: &str| s.to_lowercase().chars().filter(|c| c.is_ascii_hexdigit()).collect::<String>();
            clean(a) == clean(b) && clean(a).len() == 12
        }
        "vendor" => {
            let first = b.split_whitespace().next().map(norm).unwrap_or_default();
            !first.is_empty() && norm(a).contains(&first)
        }
        "hosts" | "count" | "channel" | "a_subhosts" => same_number(a, b),
        "mask" => {
            let t = a.trim().trim_start_matches('/');
            subnet::prefix_of(t).is_ok_and(|p| Some(p) == b.parse().ok())
        }
        "dns" => b.split(" o ").any(|x| same(a, x)),
        "a_red" | "a_wildcard" | "a_eui64" => same_ip(a, b),
        "a_maskbin" => {
            let bits = |s: &str| s.chars().filter(|c| *c == '0' || *c == '1').collect::<String>();
            bits(a) == bits(b)
        }
        "a_gwin" => norm(a).replace('í', "i") == norm(b).replace('í', "i"),
        "a_v6local" => V6_TAIL.replace(&norm(a), "").trim_end_matches(':') == norm(b),
        _ => same(a, b),
    }
}

/// Corrige las respuestas (`id → respuesta`) de los pasos dados.
pub fn grade(steps: &[Step], answers: &HashMap<String, String>, ctx: &LearnContext) -> Vec<ResultRow> {
    steps
        .iter()
        .map(|s| {
            let answer = answers.get(s.id).cloned().unwrap_or_default();
            let exp = expected(s.id, ctx);
            let ok = match &exp {
                None => None,
                Some(_) if answer.trim().is_empty() => Some(false),
                Some(e) => Some(compare(s.id, &answer, e)),
            };
            ResultRow {
                id: s.id.into(),
                question: s.question.into(),
                command: s.command.into(),
                answer,
                expected: exp,
                ok,
            }
        })
        .collect()
}

/// (aciertos, preguntas que se pueden comprobar)
pub fn score(rows: &[ResultRow]) -> (usize, usize) {
    let graded: Vec<&ResultRow> = rows.iter().filter(|r| r.ok.is_some()).collect();
    (graded.iter().filter(|r| r.ok == Some(true)).count(), graded.len())
}

/// Hoja de la práctica en HTML, para entregarla.
pub fn worksheet_html(rows: &[ResultRow], student: &str, network: &str) -> String {
    let (good, total) = score(rows);
    let body: String = rows
        .iter()
        .enumerate()
        .map(|(i, r)| {
            let (mark, color) = match r.ok {
                Some(true) => ("Bien", "#0f8f87"),
                Some(false) => ("Mal", "#c93c3c"),
                None => ("Sin corregir", "#5b6b7a"),
            };
            let dash = |s: &str| if s.is_empty() { "—".to_string() } else { html_escape(s) };
            format!(
                "<tr><td>{}</td><td>{}<br><span class='muted'>Comando: <code>{}</code></span></td><td class='mono'>{}</td>\
                 <td class='mono'>{}</td><td style='color:{color}; font-weight:bold'>{mark}</td></tr>",
                i + 1, html_escape(&r.question), html_escape(&r.command), dash(&r.answer),
                dash(r.expected.as_deref().unwrap_or("")),
            )
        })
        .collect();
    let when = chrono::Local::now().format("%d/%m/%Y %H:%M");
    let student = if student.trim().is_empty() { "________________".into() } else { html_escape(student) };
    format!(
        r#"<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<title>Práctica de redes — WifiQuién</title>
<style>
 body {{ font-family: 'Segoe UI', Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color:#1a2430 }}
 h1 {{ color:#0f8f87 }} .muted {{ color:#6b7a89; font-size:.9em }}
 table {{ border-collapse: collapse; width: 100% }} th, td {{ text-align:left; padding:.5rem; border-bottom:1px solid #e3e8ee; vertical-align: top }}
 th {{ background:#eef3f6 }} .mono {{ font-family: Consolas, monospace }}
</style></head><body>
<h1>Práctica: conoce tu red</h1>
<p>Alumno/a: <b>{student}</b> · Red {network} · {when}</p>
<p><b>Nota: {good} de {total}</b> preguntas comprobables.</p>
<table><tr><th>#</th><th>Pregunta</th><th>Respuesta</th><th>Valor medido</th><th>Resultado</th></tr>{body}</table>
<p class="muted">Corregido automáticamente por WifiQuién {version} con los datos reales de la red.</p>
</body></html>"#,
        network = html_escape(network),
        version = crate::VERSION,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ctx() -> LearnContext {
        LearnContext {
            network: Some("192.168.50.0/24".into()),
            local_ip: Some("192.168.50.10".into()),
            local_mac: Some("02:1A:B0:00:00:10".into()),
            gateway_ip: Some("192.168.50.1".into()),
            gateway_mac: Some("A4:2B:B0:11:22:01".into()),
            gateway_vendor: Some("TP-Link Systems".into()),
            dns_servers: vec!["192.168.50.1".into(), "1.1.1.1".into()],
            wifi_channel: Some(6),
            device_count: 8,
            ..Default::default()
        }
    }

    #[test]
    fn corrige_con_la_red_medida() {
        let answers: HashMap<String, String> = [
            ("ip", "192.168.50.10"), ("mask", "255.255.255.0"), ("gateway", "192.168.50.1"),
            ("gwmac", "a4-2b-b0-11-22-01"), ("vendor", "tp-link"), ("hosts", "254 aparatos"),
            ("broadcast", "192.168.50.255"), ("count", "8"), ("dns", "1.1.1.1"), ("channel", "canal 6"),
            ("private", "Privada"),
        ]
        .iter()
        .map(|(a, b)| (a.to_string(), b.to_string()))
        .collect();
        let rows = grade(&steps(), &answers, &ctx());
        assert!(rows.iter().all(|r| r.ok == Some(true)), "{rows:?}");
        assert_eq!(score(&rows), (11, 11));

        let adv: HashMap<String, String> = [
            ("a_red", "192.168.50.0"), ("a_maskbin", "11111111 11111111 11111111 00000000"),
            ("a_wildcard", "0.0.0.255"), ("a_subhosts", "62"), ("a_gwin", "si"), ("a_class", "c"),
            ("a_eui64", "fe80::1a:b0ff:fe00:10"), ("a_v6local", "fe80::/10"),
        ]
        .iter()
        .map(|(a, b)| (a.to_string(), b.to_string()))
        .collect();
        let rows = grade(&advanced_steps(), &adv, &ctx());
        assert!(rows.iter().all(|r| r.ok == Some(true)), "{rows:?}");
    }

    #[test]
    fn sin_escaneo_no_se_puede_corregir() {
        let rows = grade(&steps(), &HashMap::new(), &LearnContext::default());
        assert!(rows.iter().all(|r| r.ok.is_none()));
        let html = worksheet_html(&rows, "<Ana>", "red");
        assert!(html.contains("&lt;Ana&gt;") && html.contains("Nota: 0 de 0"));
    }
}
