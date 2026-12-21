//! Diagnóstico de la conexión: separa HECHOS (lo medido) de HIPÓTESIS (lo que podría explicarlo).
//!
//! Un hecho siempre cita su fuente. Una hipótesis lleva la evidencia que la apoya, una confianza y cómo
//! comprobarla. Nunca se presenta una hipótesis como hecho.
//!
//! El «cuello de botella» recorre el camino este equipo → wifi → router → proveedor → DNS y señala en qué
//! tramo están los síntomas.

use serde::Serialize;

use crate::performance::PerfReport;

#[derive(Debug, Clone, Serialize)]
pub struct Fact {
    pub text: String,
    pub source: &'static str,
}

#[derive(Debug, Clone, Serialize)]
pub struct Hypothesis {
    pub title: &'static str,
    pub confidence: f64,
    pub evidence: Vec<String>,
    pub how_to_check: &'static str,
    pub against: Vec<&'static str>,
}

#[derive(Debug, Clone, Serialize, Default)]
pub struct Diagnosis {
    pub summary: String,
    pub facts: Vec<Fact>,
    pub hypotheses: Vec<Hypothesis>,
    pub bottleneck: Option<&'static str>,
    pub bottleneck_reason: String,
}

#[derive(Default)]
pub struct Input<'a> {
    pub perf: Option<&'a PerfReport>,
    /// Señal del wifi de este equipo; `None` si va por cable.
    pub wifi_signal: Option<u32>,
    pub down_mbps: Option<f64>,
    pub contracted_down: Option<f64>,
    pub devices_online: Option<usize>,
    pub traffic_down_bps: Option<f64>,
}

#[derive(Default)]
struct Segment {
    score: f64,
    why: Vec<String>,
}

const PING: &str = "Ping periódico";

fn confidence(score: f64) -> f64 {
    crate::util::round_to((0.3 + score * 0.12).min(0.85), 2)
}

pub fn diagnose(i: &Input) -> Diagnosis {
    let mut facts = vec![];
    let mut fact = |text: String, source: &'static str| facts.push(Fact { text, source });
    let (mut wifi, mut router, mut isp, mut dns) = (Segment::default(), Segment::default(), Segment::default(), Segment::default());

    if let Some(p) = i.perf.filter(|p| p.samples > 0) {
        if let Some(a) = p.availability_internet {
            fact(format!("Disponibilidad de Internet: {a} % de {} comprobaciones", p.samples), PING);
        }
        if let Some(a) = p.availability_local {
            fact(format!("El router respondió en el {a} % de las comprobaciones"), PING);
        }
        if let Some(v) = p.latency_avg {
            fact(format!("Latencia media a Internet {v} ms (p95 {} ms)", p.latency_p95.unwrap_or(v)), PING);
        }
        if let Some(v) = p.router_avg {
            fact(format!("Latencia media al router {v} ms"), PING);
            if v > 20.0 {
                router.score += 1.0;
                wifi.score += 1.0;
                wifi.why.push(format!("el router tarda {v} ms en responder (normal < 10 ms)"));
            }
        }
        if let Some(v) = p.jitter_avg {
            fact(format!("Jitter medio {v} ms"), PING);
        }
        if let Some(v) = p.loss_avg {
            fact(format!("Pérdida media {v} %"), PING);
        }
        for e in &p.events {
            let until = e.end.as_deref().map(|x| format!(" hasta {}", x.replace('T', " "))).unwrap_or_default();
            fact(format!("{} desde {}{until}: {}", e.label, e.start.replace('T', " "), e.detail), PING);
        }
        let count = |s: &str| p.events.iter().filter(|e| e.scope == s).count();
        let (local, provider) = (count("local"), count("proveedor"));
        if local > 0 {
            wifi.score += local as f64;
            router.score += local as f64 * 0.7;
            router.why.push(format!("{local} cortes en los que ni el router respondía"));
        }
        if provider > 0 {
            isp.score += provider as f64;
            isp.why.push(format!("{provider} problemas con el router respondiendo bien"));
        }
        if let Some(f) = p.dns_fail_pct {
            let avg = p.dns_avg.map_or("sin datos".into(), |v| format!("{v} ms"));
            fact(format!("DNS: {f} % sin respuesta, media {avg}"), "Prueba activa");
            if f > 10.0 || p.dns_avg.unwrap_or(0.0) > 200.0 {
                dns.score += 2.0;
                dns.why.push("los servidores DNS fallan o tardan mucho".into());
            }
        }
    }
    if let Some(s) = i.wifi_signal {
        fact(format!("Señal wifi de este equipo: {s} %"), "Tarjeta de red de este equipo");
        if s < 45 {
            wifi.score += 2.0;
            wifi.why.push(format!("la señal wifi es baja ({s} %)"));
        }
    }
    let contracted = i.contracted_down.filter(|c| *c > 0.0);
    if let Some(d) = i.down_mbps {
        fact(format!("Último test de velocidad: {d} Mbit/s de bajada"), "Test de velocidad");
        if let Some(c) = contracted {
            let pct = (100.0 * d / c).round();
            fact(format!("Eso es el {pct} % de lo contratado ({c} Mbit/s)"), "Cálculo");
            if pct < 50.0 {
                isp.score += 1.0;
                wifi.score += 1.0;
                isp.why.push(format!("la velocidad medida es el {pct} % de la contratada"));
            }
        }
    }
    if let Some(n) = i.devices_online {
        fact(format!("{n} aparatos conectados en el último escaneo"), "Escaneo ARP/ping");
    }
    let now_mbps = i.traffic_down_bps.map(|b| (b / 1e5).round() / 10.0);
    if let Some(m) = now_mbps {
        fact(format!("Bajada total ahora: {m} Mbit/s"), "Router (UPnP)");
    }

    let mut hyps = vec![];
    if wifi.score >= 2.0 {
        let evidence = if wifi.why.is_empty() { vec!["varias medidas locales malas".into()] } else { wifi.why.clone() };
        hyps.push(Hypothesis {
            title: "El problema está en el wifi de este equipo",
            confidence: confidence(wifi.score),
            evidence,
            how_to_check: "Conecta este equipo por cable o acércate al router y repite la prueba: si mejora, es la cobertura wifi.",
            against: vec![],
        });
    }
    if router.score >= 1.5 {
        let evidence = if router.why.is_empty() { wifi.why.clone() } else { router.why.clone() };
        hyps.push(Hypothesis {
            title: "El router se satura o se cuelga",
            confidence: confidence(router.score),
            evidence,
            how_to_check: "Reinícialo y mira si los cortes vuelven. Si tiene muchos años, valora cambiarlo.",
            against: vec!["podría ser solo la cobertura wifi de este equipo"],
        });
    }
    if isp.score >= 1.0 {
        hyps.push(Hypothesis {
            title: "El problema viene del proveedor de Internet",
            confidence: confidence(isp.score),
            evidence: isp.why.clone(),
            how_to_check: "Genera el expediente para la operadora (Conexión) y llámales con las fechas.",
            against: vec!["si alguien descargaba mucho en esos momentos, la línea podía estar llena"],
        });
    }
    if dns.score >= 2.0 {
        hyps.push(Hypothesis {
            title: "Los servidores DNS van mal",
            confidence: confidence(dns.score),
            evidence: dns.why.clone(),
            how_to_check: "Compara servidores en Conexión → Rendimiento y cambia a uno más rápido en el router.",
            against: vec![],
        });
    }
    if let Some((m, c)) = now_mbps.zip(contracted).filter(|(m, c)| *m > 0.8 * c) {
        hyps.push(Hypothesis {
            title: "La línea está llena por descargas de algún aparato",
            confidence: 0.6,
            evidence: vec![format!("bajada actual {m} Mbit/s, cerca de lo contratado ({c} Mbit/s)")],
            how_to_check: "Mira qué aparatos están conectados y pausa las descargas grandes.",
            against: vec![],
        });
    }
    hyps.sort_by(|a, b| b.confidence.total_cmp(&a.confidence));

    let measured = i.perf.is_some_and(|p| p.samples > 0) || i.wifi_signal.is_some() || i.down_mbps.is_some();
    let summary = if !measured {
        "No hay medidas suficientes para diagnosticar. Activa la vigilancia de la conexión un rato.".into()
    } else if let Some(h) = hyps.first() {
        format!("Lo más probable: {} (confianza {:.0} %). Es una hipótesis.", h.title.to_lowercase(), h.confidence * 100.0)
    } else {
        "Las medidas no muestran problemas.".into()
    };
    // a igualdad de síntomas, el tramo más cercano a este equipo
    let mut best = ("Este equipo / su wifi", &wifi);
    for s in [("Router o red local", &router), ("Proveedor de Internet", &isp), ("Servidores DNS", &dns)] {
        if s.1.score > best.1.score {
            best = s;
        }
    }
    let found = best.1.score >= 1.5;
    Diagnosis {
        summary,
        facts,
        hypotheses: hyps,
        bottleneck: found.then_some(best.0),
        bottleneck_reason: if found { best.1.why.join("; ") } else { String::new() },
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::db::LatencySample;
    use crate::performance::analyze;

    fn samples(f: impl Fn(usize) -> (Option<f64>, Option<f64>)) -> Vec<LatencySample> {
        (0..30)
            .map(|i| {
                let (r, n) = f(i);
                LatencySample { at: format!("2026-05-10T12:{i:02}:00"), router_ms: r, internet_ms: n, loss_pct: Some(0.0), jitter_ms: Some(1.0) }
            })
            .collect()
    }

    #[test]
    fn blames_the_right_segment() {
        assert!(diagnose(&Input::default()).summary.contains("No hay medidas"));
        let ok = analyze(&samples(|_| (Some(2.0), Some(15.0))), &[]);
        let d = diagnose(&Input { perf: Some(&ok), wifi_signal: Some(80), ..Default::default() });
        assert!(d.hypotheses.is_empty() && d.bottleneck.is_none() && d.facts.len() >= 5);

        let isp = analyze(&samples(|i| (Some(2.0), if i == 5 || i == 12 { None } else { Some(15.0) })), &[]);
        let d = diagnose(&Input { perf: Some(&isp), ..Default::default() });
        assert_eq!(d.bottleneck, Some("Proveedor de Internet"));

        let d = diagnose(&Input { wifi_signal: Some(30), down_mbps: Some(50.0), contracted_down: Some(300.0), ..Default::default() });
        assert_eq!(d.bottleneck, Some("Este equipo / su wifi"));
        assert!(d.hypotheses[0].confidence >= d.hypotheses.last().unwrap().confidence);
        assert!(d.hypotheses.iter().all(|h| !h.evidence.is_empty() && h.confidence <= 0.85));
    }
}
