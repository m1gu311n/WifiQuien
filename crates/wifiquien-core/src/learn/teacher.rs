//! Modo profesor: recoger y corregir las prácticas de varios alumnos.
//!
//! El alumno exporta su práctica a un archivo .json y el profesor importa todos los archivos: ve las notas, qué
//! preguntas fallan más y puede exportarlo todo a CSV. El formato es el mismo de la 0.9.1, así que valen los
//! archivos de alumnos que aún usen esa versión.
//!
//! La huella (SHA-256) solo detecta archivos dañados o editados a mano por error: no es una firma.

use std::collections::BTreeMap;
use std::path::Path;

use serde::Serialize;
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};

use super::practice::ResultRow;

pub const FORMAT: &str = "wifiquien-practica";
pub const VERSION: u32 = 1;

/// El JSON tal como lo escribe Python con `sort_keys=True, ensure_ascii=False` (para que la huella coincida).
pub fn py_json(v: &Value) -> String {
    let mut out = String::new();
    write_py(v, &mut out);
    out
}

fn write_py(v: &Value, out: &mut String) {
    match v {
        Value::Null => out.push_str("null"),
        Value::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        Value::Number(n) => out.push_str(&n.to_string()),
        Value::String(s) => {
            out.push('"');
            for c in s.chars() {
                match c {
                    '"' => out.push_str("\\\""),
                    '\\' => out.push_str("\\\\"),
                    '\n' => out.push_str("\\n"),
                    '\r' => out.push_str("\\r"),
                    '\t' => out.push_str("\\t"),
                    '\u{8}' => out.push_str("\\b"),
                    '\u{c}' => out.push_str("\\f"),
                    c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
                    c => out.push(c),
                }
            }
            out.push('"');
        }
        Value::Array(a) => {
            out.push('[');
            for (i, x) in a.iter().enumerate() {
                if i > 0 {
                    out.push_str(", ");
                }
                write_py(x, out);
            }
            out.push(']');
        }
        Value::Object(m) => {
            out.push('{');
            let mut keys: Vec<&String> = m.keys().collect();
            keys.sort();
            for (i, k) in keys.iter().enumerate() {
                if i > 0 {
                    out.push_str(", ");
                }
                write_py(&Value::String((*k).clone()), out);
                out.push_str(": ");
                write_py(&m[*k], out);
            }
            out.push('}');
        }
    }
}

fn fingerprint(payload: &Value) -> String {
    let digest = Sha256::digest(py_json(payload).as_bytes());
    digest.iter().map(|b| format!("{b:02x}")).collect()
}

fn cut(s: &str, n: usize) -> String {
    s.trim().chars().take(n).collect()
}

/// El archivo que el alumno entrega.
pub fn export_results(rows: &[ResultRow], student: &str, group: &str, network: &str) -> Value {
    let items: Vec<Value> = rows
        .iter()
        .map(|r| json!({"id": r.id, "question": r.question, "answer": r.answer, "expected": r.expected, "ok": r.ok}))
        .collect();
    let good = rows.iter().filter(|r| r.ok == Some(true)).count();
    let total = rows.iter().filter(|r| r.ok.is_some()).count();
    let mut payload = json!({
        "format": FORMAT, "version": VERSION, "student": cut(student, 80), "group": cut(group, 40),
        "date": chrono::Local::now().format("%Y-%m-%dT%H:%M:%S").to_string(), "network": network,
        "results": items, "score": [good, total],
    });
    let fp = fingerprint(&payload);
    payload["fingerprint"] = Value::String(fp);
    payload
}

pub fn save(payload: &Value, path: &Path) -> std::io::Result<()> {
    std::fs::write(path, serde_json::to_string_pretty(payload).unwrap_or_default())
}

#[derive(Clone, Debug, Serialize)]
pub struct Answer {
    pub answer: String,
    pub ok: Option<bool>,
}

#[derive(Clone, Debug, Serialize)]
pub struct Submission {
    pub file: String,
    pub student: String,
    pub group: String,
    pub date: String,
    pub ok: usize,
    pub total: usize,
    pub answers: BTreeMap<String, Answer>,
    /// Texto de cada pregunta, para las estadísticas.
    pub questions: BTreeMap<String, String>,
    /// Orden de las preguntas en el archivo.
    pub order: Vec<String>,
    pub intact: bool,
    pub grade10: Option<f64>,
}

pub fn parse(name: &str, text: &str) -> Result<Submission, String> {
    let data: Value = serde_json::from_str(text).map_err(|_| format!("{name}: no es un archivo JSON válido"))?;
    let mut obj: Map<String, Value> = match data {
        Value::Object(m) if m.get("format").and_then(Value::as_str) == Some(FORMAT) => m,
        _ => return Err(format!("{name}: no es una práctica de WifiQuién")),
    };
    let fp = obj.remove("fingerprint");
    let intact = fp.as_ref().and_then(Value::as_str) == Some(fingerprint(&Value::Object(obj.clone())).as_str());
    let text_of = |k: &str| match obj.get(k) {
        Some(Value::String(s)) if !s.is_empty() => s.clone(),
        _ => String::new(),
    };
    let results = obj.get("results").and_then(Value::as_array).cloned().unwrap_or_default();
    let mut answers = BTreeMap::new();
    let mut questions = BTreeMap::new();
    let mut order = Vec::new();
    for r in &results {
        let id = r.get("id").and_then(Value::as_str).unwrap_or("").to_string();
        let ok = r.get("ok").and_then(Value::as_bool);
        let answer = r.get("answer").and_then(Value::as_str).unwrap_or("").to_string();
        questions.insert(id.clone(), r.get("question").and_then(Value::as_str).unwrap_or(&id).to_string());
        order.push(id.clone());
        answers.insert(id, Answer { answer, ok });
    }
    let ok = results.iter().filter(|r| r.get("ok").and_then(Value::as_bool) == Some(true)).count();
    let total = results.iter().filter(|r| r.get("ok").is_some_and(|v| !v.is_null())).count();
    let student = text_of("student");
    Ok(Submission {
        file: name.into(),
        student: if student.is_empty() { "(sin nombre)".into() } else { student },
        group: text_of("group"),
        date: text_of("date"),
        ok,
        total,
        answers,
        questions,
        order,
        intact,
        grade10: (total > 0).then(|| (100.0 * ok as f64 / total as f64).round() / 10.0),
    })
}

pub fn load(path: &Path) -> Result<Submission, String> {
    let name = path.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
    let text = std::fs::read_to_string(path).map_err(|e| format!("{name}: {e}"))?;
    parse(&name, &text)
}

/// Carga varios archivos: las entregas (ordenadas por grupo y nombre) y los errores.
pub fn load_many(paths: &[impl AsRef<Path>]) -> (Vec<Submission>, Vec<String>) {
    let (mut subs, mut errors) = (Vec::new(), Vec::new());
    for p in paths {
        match load(p.as_ref()) {
            Ok(s) => subs.push(s),
            Err(e) => errors.push(e),
        }
    }
    subs.sort_by_key(|s| (s.group.to_lowercase(), s.student.to_lowercase()));
    (subs, errors)
}

#[derive(Clone, Debug, Serialize)]
pub struct QuestionStat {
    pub id: String,
    pub question: String,
    pub right: usize,
    pub answered: usize,
}

/// Por pregunta: aciertos y respondidas, de la más fallada a la menos.
pub fn question_stats(subs: &[Submission]) -> Vec<QuestionStat> {
    let mut stats: BTreeMap<String, QuestionStat> = BTreeMap::new();
    for s in subs {
        for (id, a) in &s.answers {
            let Some(ok) = a.ok else { continue };
            let st = stats.entry(id.clone()).or_insert_with(|| QuestionStat {
                id: id.clone(),
                question: s.questions.get(id).cloned().unwrap_or_else(|| id.clone()),
                right: 0,
                answered: 0,
            });
            st.answered += 1;
            st.right += ok as usize;
        }
    }
    let mut out: Vec<QuestionStat> = stats.into_values().collect();
    let ratio = |s: &QuestionStat| if s.answered > 0 { s.right as f64 / s.answered as f64 } else { 1.0 };
    out.sort_by(|a, b| ratio(a).total_cmp(&ratio(b)).then(a.id.cmp(&b.id)));
    out
}

/// Todas las preguntas que aparecen, en el orden de las entregas.
pub fn question_ids(subs: &[Submission]) -> Vec<String> {
    let mut ids: Vec<String> = Vec::new();
    for s in subs {
        for id in &s.order {
            if !ids.contains(id) {
                ids.push(id.clone());
            }
        }
    }
    ids
}

/// Notas en CSV (separado por «;» y con BOM, para Excel).
pub fn export_csv(subs: &[Submission], path: &Path) -> Result<(), String> {
    let ids = question_ids(subs);
    let mut w = csv::WriterBuilder::new().delimiter(b';').from_writer(vec![0xEF, 0xBB, 0xBF]);
    let mut head: Vec<String> =
        ["Alumno/a", "Grupo", "Fecha", "Aciertos", "Preguntas", "Nota (0-10)", "Archivo íntegro"].map(String::from).to_vec();
    head.extend(ids.iter().cloned());
    w.write_record(&head).map_err(|e| e.to_string())?;
    for s in subs {
        let mut row = vec![
            s.student.clone(),
            s.group.clone(),
            s.date.clone(),
            s.ok.to_string(),
            s.total.to_string(),
            s.grade10.map(|g| format!("{g:?}").replace('.', ",")).unwrap_or_default(),
            if s.intact { "Sí" } else { "No" }.into(),
        ];
        for id in &ids {
            row.push(match s.answers.get(id).and_then(|a| a.ok) {
                Some(true) => "Bien".into(),
                Some(false) => "Mal".into(),
                None => String::new(),
            });
        }
        w.write_record(&row).map_err(|e| e.to_string())?;
    }
    let bytes = w.into_inner().map_err(|e| e.to_string())?;
    std::fs::write(path, bytes).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(id: &str, ok: Option<bool>) -> ResultRow {
        ResultRow { id: id.into(), question: format!("¿{id}?"), command: "c".into(), answer: "x".into(),
                    expected: Some("y".into()), ok }
    }

    #[test]
    fn huella_igual_que_python() {
        // Calculado con la 0.9.1: json.dumps({...}, sort_keys=True, ensure_ascii=False)
        let v = json!({"b": [1, 2], "a": "ñ\"\n", "c": null, "d": true});
        assert_eq!(py_json(&v), "{\"a\": \"ñ\\\"\\n\", \"b\": [1, 2], \"c\": null, \"d\": true}");
    }

    #[test]
    fn lee_archivos_de_la_091() {
        // Exportado con teacher.export_results de la versión en Python
        let text = r#"{"format": "wifiquien-practica", "version": 1, "student": "Ana Ñúñez", "group": "1º \"A\"", "date": "2026-12-12T02:33:28", "network": "192.168.50.0/24", "results": [{"id": "ip", "question": "¿Cuál es la dirección IPv4 de tu equipo?", "answer": "192.168.50.10", "expected": "192.168.50.10", "ok": true}, {"id": "mask", "question": "¿Qué máscara de subred tiene tu red? (vale 255.255.255.0 o /24)", "answer": "/24", "expected": "24", "ok": true}, {"id": "gateway", "question": "¿Cuál es la IP de tu puerta de enlace (el router)?", "answer": "10.0.0.1", "expected": "192.168.50.1", "ok": false}, {"id": "gwmac", "question": "¿Cuál es la MAC de tu router?", "answer": "", "expected": null, "ok": null}, {"id": "vendor", "question": "¿Qué fabricante hizo tu router? (míralo por los 3 primeros bytes de su MAC)", "answer": "x", "expected": null, "ok": null}], "score": [2, 3], "fingerprint": "621b472afda3241f8556fce7b7dcd556bb74dec779ae4ae89c8f6a5e12c68350"}"#;
        let s = parse("ana.json", text).unwrap();
        assert!(s.intact, "la huella de la 0.9.1 tiene que cuadrar");
        assert_eq!((s.ok, s.total, s.group.as_str()), (2, 3, "1º \"A\""));
    }

    #[test]
    fn exporta_e_importa() {
        let payload = export_results(&[row("ip", Some(true)), row("mask", Some(false)), row("dns", None)], " Ana ", "1A", "r");
        let text = serde_json::to_string_pretty(&payload).unwrap();
        let s = parse("ana.json", &text).unwrap();
        assert!(s.intact);
        assert_eq!((s.student.as_str(), s.ok, s.total, s.grade10), ("Ana", 1, 2, Some(5.0)));
        let tampered = text.replace("\"Ana\"", "\"Eva\"");
        assert!(!parse("eva.json", &tampered).unwrap().intact);
        assert!(parse("x.json", "{\"format\": \"otra\"}").is_err());

        let stats = question_stats(std::slice::from_ref(&s));
        assert_eq!(stats[0].id, "mask");
        let dir = std::env::temp_dir().join(format!("wq-teacher-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("notas.csv");
        export_csv(&[s], &path).unwrap();
        let csv = std::fs::read_to_string(&path).unwrap();
        assert!(csv.contains("Ana;1A;") && csv.contains(";5,0;Sí;Bien;Mal;"));
        let _ = std::fs::remove_dir_all(dir);
    }
}
