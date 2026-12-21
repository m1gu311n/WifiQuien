//! Asistente con IA (opcional, desactivado por defecto).
//!
//! Convierte el diagnóstico en un RESUMEN ANÓNIMO (solo números y categorías: sin MAC, IP, nombres de red,
//! de aparatos ni de personas), la interfaz lo enseña tal cual y, solo si el usuario pulsa «Enviar», se manda
//! a la API de Claude (Anthropic) con SU clave para que lo explique en lenguaje sencillo.

use std::collections::HashSet;
use std::time::Duration;

use regex::{Regex, RegexBuilder};
use serde::Serialize;
use serde_json::{Value, json};

use crate::diagnostics::Diagnosis;
use crate::http::{Request, Response, Transport, transport};
use crate::performance::PerfReport;
use crate::wifi::WifiStatus;

pub const MODEL: &str = "claude-opus-5-5";
const URL: &str = "https://api.anthropic.com/v1/messages";
const MAX_TOKENS: u32 = 16000;

const SYSTEM: &str = "Eres el asistente de WifiQuién, una app que analiza la red de casa. Recibes un resumen ANÓNIMO de \
medidas reales (y de hipótesis que la app ha calculado). Explícalo en español sencillo para alguien sin conocimientos \
técnicos: qué está bien, qué puede fallar y qué puede probar, en orden de facilidad. Reglas: distingue siempre lo medido de \
lo que es una hipótesis; no inventes datos que no estén en el resumen; si faltan datos, dilo y explica cómo conseguirlos; no \
recomiendes nada que afecte a redes o aparatos ajenos ni técnicas de ataque; no califiques nada como ataque sin pruebas. \
Respuesta breve: como mucho unos 8 puntos o párrafos cortos.";

/// Etiquetas que la propia app pone a los aparatos: no identifican a nadie y el resumen las necesita.
const GENERIC: [&str; 27] = [
    "router", "este equipo", "equipo", "wifi", "wi-fi", "red", "internet", "móvil", "movil", "portátil", "portatil",
    "ordenador", "tele", "televisión", "impresora", "cámara", "camara", "tablet", "consola", "altavoz", "desconocido",
    "aparato", "dns", "ping", "fuente", "conexión", "señal",
];

/// Quita MAC, IP y cualquier texto sensible conocido (nombre de la red, de aparatos, de personas).
pub fn scrub(text: &str, secrets: &[String]) -> String {
    let re = |p: &str| Regex::new(p).unwrap();
    let out = re(r"\b[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}\b").replace_all(text, "[MAC]").into_owned();
    let out = re(r"\b\d{1,3}(\.\d{1,3}){3}\b").replace_all(&out, "[IP]").into_owned();
    let mut out = re(r"\b[0-9A-Fa-f]{1,4}(:[0-9A-Fa-f]{0,4}){2,7}").replace_all(&out, |c: &regex::Captures| {
        // las horas (12:30:00) no son direcciones
        let t = &c[0];
        if t.matches(':').count() == 2 && t.split(':').all(|p| p.len() == 2 && p.chars().all(|c| c.is_ascii_digit())) { t.to_string() } else { "[IP]".into() }
    }).into_owned();
    let names: HashSet<&str> = secrets
        .iter()
        .map(|s| s.trim())
        .filter(|s| s.chars().count() >= 3 && !GENERIC.contains(&s.to_lowercase().as_str()))
        .collect();
    let mut names: Vec<&str> = names.into_iter().collect();
    names.sort_by_key(|s| std::cmp::Reverse(s.len()));
    for s in names {
        // sin \b: el nombre puede empezar o acabar en un símbolo
        let Ok(r) = RegexBuilder::new(&format!(r"(^|\W){}($|\W)", regex::escape(s))).case_insensitive(true).build() else { continue };
        while let Some(c) = r.captures(&out) {
            let (a, b) = (c.get(1).unwrap().end(), c.get(2).unwrap().start());
            out.replace_range(a..b, "[nombre]");
        }
    }
    out
}

/// Lo que puede entrar en el resumen. Todo es opcional.
#[derive(Default)]
pub struct Facts<'a> {
    pub diagnosis: Option<&'a Diagnosis>,
    pub perf: Option<&'a PerfReport>,
    pub wifi: Option<&'a WifiStatus>,
    pub speed: Option<(Option<f64>, Option<f64>)>,
    pub devices_online: Option<usize>,
    pub contracted_down: Option<f64>,
}

fn f(v: Option<f64>, unit: &str, digits: usize) -> String {
    v.map_or_else(|| "sin dato".into(), |v| format!("{v:.digits$}{unit}"))
}

/// Texto anónimo que se enviaría: solo números y categorías, y además pasa por `scrub`.
pub fn build_summary(x: &Facts, secrets: &[String]) -> String {
    let mut l = vec!["Resumen anónimo de una red doméstica (medidas reales de la app WifiQuién):".to_string()];
    if let Some(p) = x.perf.filter(|p| p.samples > 0) {
        l.push(format!(
            "- Conexión (últimas horas): disponibilidad {}, latencia media {}, p95 {}, jitter {}, pérdida {}, latencia al router {}, cortes registrados {}.",
            f(p.availability_internet, " %", 1),
            f(p.latency_avg, " ms", 0),
            f(p.latency_p95, " ms", 0),
            f(p.jitter_avg, " ms", 0),
            f(p.loss_avg, " %", 1),
            f(p.router_avg, " ms", 0),
            p.events.len()
        ));
    }
    match x.wifi.filter(|w| w.connected) {
        Some(w) => l.push(format!(
            "- Wifi de este equipo: banda {}, canal {}, señal {}, velocidad de enlace {}, redes vecinas visibles {}.",
            w.band.as_deref().unwrap_or("sin dato"),
            w.channel.map_or("sin dato".into(), |c| c.to_string()),
            f(w.signal.map(f64::from), " %", 0),
            f(w.rx_mbps.map(f64::from), " Mbit/s", 0),
            w.neighbors.len()
        )),
        None => l.push("- Este equipo no está conectado por wifi (cable o sin datos de wifi).".into()),
    }
    if let Some((down, up)) = x.speed {
        l.push(format!("- Último test de velocidad: bajada {}, subida {}.", f(down, " Mbit/s", 1), f(up, " Mbit/s", 1)));
    }
    if let Some(c) = x.contracted_down.filter(|c| *c > 0.0) {
        l.push(format!("- Velocidad contratada indicada por el usuario: {c:.0} Mbit/s."));
    }
    if let Some(n) = x.devices_online {
        l.push(format!("- Aparatos conectados ahora: {n}."));
    }
    if let Some(d) = x.diagnosis {
        if !d.facts.is_empty() {
            l.push("Hechos medidos:".into());
            l.extend(d.facts.iter().take(15).map(|x| format!("  · {} (fuente: {})", x.text, x.source)));
        }
        if !d.hypotheses.is_empty() {
            l.push("Hipótesis calculadas por la app (no son hechos):".into());
            l.extend(d.hypotheses.iter().take(6).map(|h| format!("  · {} (confianza {:.0} %)", h.title, h.confidence * 100.0)));
        }
        if let Some(b) = d.bottleneck {
            l.push(format!("Tramo con más síntomas según la app: {b}."));
        }
    }
    l.push("Pregunta: explícame qué pasa con mi conexión y qué puedo probar.".into());
    scrub(&l.join("\n"), secrets)
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Reply {
    pub text: String,
    pub model: String,
    pub note: String,
}

fn parse(r: &Response) -> Result<Reply, String> {
    match r.status {
        200 => {}
        401 => return Err("La clave de la API no es válida.".into()),
        403 => return Err("La clave no tiene permiso para usar este modelo.".into()),
        429 => return Err("Límite de uso alcanzado. Prueba más tarde.".into()),
        s => {
            // el motivo que da la API ayuda (p. ej. sin saldo); nunca incluye la clave
            let v: Value = serde_json::from_str(&r.body).unwrap_or_default();
            let why: String = v["error"]["message"].as_str().unwrap_or("").chars().take(200).collect();
            return Err(if why.is_empty() { format!("Error del servicio ({s}). Prueba más tarde.") } else { format!("Error del servicio ({s}): {why}") });
        }
    }
    let v: Value = serde_json::from_str(&r.body).map_err(|_| "El servicio no ha respondido lo esperado.")?;
    let stop = v["stop_reason"].as_str().unwrap_or("");
    if stop == "refusal" {
        return Err("El modelo no ha querido responder a esta consulta.".into());
    }
    let text: Vec<&str> = v["content"].as_array().into_iter().flatten().filter(|b| b["type"] == "text").filter_map(|b| b["text"].as_str()).collect();
    let text = text.join("\n").trim().to_string();
    if text.is_empty() {
        return Err("Respuesta vacía.".into());
    }
    Ok(Reply {
        text,
        model: v["model"].as_str().unwrap_or(MODEL).into(),
        note: if stop == "max_tokens" { "Respuesta cortada por longitud.".into() } else { String::new() },
    })
}

fn explain_with(t: &Transport, summary: &str, key: &str) -> Result<Reply, String> {
    // fallbacks="default": si el modelo rechaza la petición por política, la API la repite en otro
    let body = json!({
        "model": MODEL, "max_tokens": MAX_TOKENS, "system": SYSTEM, "fallbacks": "default",
        "messages": [{"role": "user", "content": summary}],
    });
    let req = Request::new("POST", URL)
        .header("x-api-key", key)
        .header("anthropic-version", "2023-06-01")
        .header("anthropic-beta", "server-side-fallback-2026-07-01")
        .json(&body);
    parse(&t(&req).map_err(|_| "No se pudo conectar con la API. Revisa tu conexión a Internet.")?)
}

/// Envía el resumen, ya aprobado por el usuario, y devuelve la explicación.
pub fn explain(summary: &str, key: &str) -> Result<Reply, String> {
    explain_with(&transport(Duration::from_secs(120), false), summary, key)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;

    #[test]
    fn nothing_identifying_survives() {
        let secrets: Vec<String> = ["Casa_Ana", "Ana", "Móvil de Ana", "router", "TV", "(sala)", "C++"].map(String::from).into();
        let t = "Red Casa_Ana (ANA), Móvil de Ana y Ana en 192.168.50.7 / AA:BB:CC:11:22:33 / fe80::1:2 / 2001:db8::5; router, anaconda, (sala), C++. 12:30:00";
        let out = scrub(t, &secrets);
        for s in ["Casa_Ana", "ANA", "Móvil de", "192.168", "AA:BB", "fe80", "2001", "sala", "C++"] {
            assert!(!out.contains(s), "{s}: {out}");
        }
        assert!(out.contains("router") && out.contains("anaconda") && out.contains("12:30:00"), "{out}");
    }

    #[test]
    fn summary_has_only_numbers() {
        let w = WifiStatus { connected: true, ssid: Some("Casa_Ana".into()), band: Some("5 GHz".into()), channel: Some(36), signal: Some(70), ..Default::default() };
        let s = build_summary(&Facts { wifi: Some(&w), speed: Some((Some(93.25), None)), devices_online: Some(6), ..Default::default() }, &["Casa_Ana".into()]);
        assert!(!s.contains("Casa_Ana") && s.contains("canal 36") && s.contains("subida sin dato") && s.contains("ahora: 6"));
    }

    #[test]
    fn replies() {
        let t = |status: u16, body: &'static str| -> Transport {
            Arc::new(move |r: &Request| {
                assert!(r.url.starts_with("https://api.anthropic.com/") && r.headers.iter().any(|(k, v)| k == "x-api-key" && v == "k"));
                let b: Value = serde_json::from_str(r.body.as_ref().unwrap()).unwrap();
                assert_eq!((b["model"].as_str(), b["fallbacks"].as_str()), (Some(MODEL), Some("default")));
                Ok(Response { status, body: body.into(), ..Default::default() })
            })
        };
        let ok = explain_with(&t(200, r#"{"model":"m","stop_reason":"max_tokens","content":[{"type":"thinking"},{"type":"text","text":" Hola "}]}"#), "x", "k").unwrap();
        assert_eq!((ok.text.as_str(), ok.model.as_str(), ok.note.is_empty()), ("Hola", "m", false));
        assert!(explain_with(&t(200, r#"{"stop_reason":"refusal","content":[]}"#), "x", "k").unwrap_err().contains("no ha querido"));
        assert!(explain_with(&t(401, "{}"), "x", "k").unwrap_err().contains("clave"));
        assert!(explain_with(&t(400, r#"{"error":{"message":"credit"}}"#), "x", "k").unwrap_err().contains("credit"));
        let down: Transport = Arc::new(|_| Err("x".into()));
        assert!(explain_with(&down, "x", "k").unwrap_err().contains("conexión"));
    }
}
