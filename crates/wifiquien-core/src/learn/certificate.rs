//! Certificado de WifiQuién: acredita que la persona ha completado la ruta de aprendizaje de redes.
//!
//! Es un HTML autónomo, imprimible a PDF, con el nombre, la fecha, los temas superados y un código de verificación.
//! El código es solo un resumen de los datos del propio certificado (nombre + fecha + versión); no identifica a nadie
//! ni se envía a ningún sitio. No es un título oficial.

use sha2::{Digest, Sha256};

use super::{clean_name, html_escape, Topic};

pub const TITLE: &str = "Conocimientos en Redes y su mantenimiento";

pub fn verification_code(name: &str, day: &str) -> String {
    let raw = format!("WifiQuien|{}|{day}|{}", name.trim().to_lowercase(), crate::VERSION);
    let digest = Sha256::digest(raw.as_bytes());
    digest.iter().map(|b| format!("{b:02x}")).collect::<String>()[..12].to_uppercase()
}

/// El HTML completo del certificado. `day` en formato AAAA-MM-DD (por defecto, hoy).
pub fn html_certificate(name: &str, day: Option<&str>, topics: &[Topic]) -> String {
    let clean = clean_name(name);
    let name = html_escape(if clean.is_empty() { "—" } else { &clean });
    let today = chrono::Local::now().format("%Y-%m-%d").to_string();
    let day = day.unwrap_or(&today);
    let code = verification_code(&name, day);
    let cell = |t: Option<&Topic>| {
        let text = t.map(|t| format!("{} &nbsp;{}", t.icon, html_escape(&t.name))).unwrap_or_default();
        format!("<td style='padding:5px 10px; font-size:15px; color:#111c2e'>{text}</td>")
    };
    let rows: String =
        topics.chunks(2).map(|pair| format!("<tr>{}{}</tr>", cell(pair.first()), cell(pair.get(1)))).collect();
    format!(
        r#"<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Certificado WifiQuién — {name}</title>
<style>@page {{ size: A4 landscape; margin: 1.2cm; }} body {{ margin: 0; background: #ffffff; }}
@media print {{ .noprint {{ display: none; }} }}</style></head>
<body>
<table width="1000" align="center" cellspacing="0" cellpadding="0"
       style="border:3px solid #06b6d4; background:#ffffff;">
 <tr><td style="padding:48px 56px; font-family:'Segoe UI',Arial,sans-serif; color:#0d1524;">
  <table width="100%" cellspacing="0" cellpadding="0"><tr>
    <td style="font-size:20px; font-weight:bold; color:#0891b2;">● &nbsp;WifiQuién</td>
    <td align="right" style="font-size:13px; color:#5a6b80;">Certificado de aprovechamiento</td>
  </tr></table>
  <p style="font-size:40px; font-weight:bold; margin:26px 0 2px; color:#0d1524;">Certificado de aprovechamiento</p>
  <p style="font-size:17px; color:#5a6b80; margin:0 0 28px;">{title}</p>
  <p style="font-size:15px; color:#5a6b80; margin:0 0 4px;">Se expide a</p>
  <table cellspacing="0" cellpadding="0"><tr><td
     style="font-size:34px; font-weight:bold; color:#111c2e; border-bottom:2px solid #06b6d4; padding-bottom:8px;">
     {name}</td></tr></table>
  <p style="font-size:16px; line-height:1.6; color:#0d1524; margin:24px 0 8px;">
    Por haber completado la <b>ruta de aprendizaje de redes</b> de WifiQuién, demostrando conocimientos sobre el
    funcionamiento, la configuración, la seguridad y el mantenimiento de redes de datos, incluida la práctica en el
    laboratorio de red simulada. Temas superados:</p>
  <table width="100%" cellspacing="0" cellpadding="0" style="margin:6px 0 14px;">{rows}</table>
  <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:34px;"><tr>
    <td valign="bottom" style="font-size:13px; color:#5a6b80;">
      ____________________________<br>WifiQuién · herramienta educativa</td>
    <td align="right" valign="bottom" style="font-size:13px; color:#5a6b80;">
      Fecha: <b style="color:#0d1524;">{day}</b><br>
      Versión: <b style="color:#0d1524;">{version}</b><br>
      Código de verificación: <b style="color:#0d1524; font-family:Consolas,monospace;">{code}</b></td>
  </tr></table>
  <p style="margin-top:18px; font-size:11px; color:#8a98a8;">Certificado emitido localmente por la aplicación
    WifiQuién. No constituye un título ni una certificación oficial.</p>
 </td></tr>
</table>
</body></html>"#,
        title = html_escape(TITLE),
        day = html_escape(day),
        version = crate::VERSION,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn certificado() {
        let html = html_certificate("  Ana  <Pérez> ", Some("2026-12-12"), super::super::topics());
        assert!(html.contains("Ana &lt;Pérez&gt;"));
        assert!(html.contains("Direccionamiento IP y subredes"));
        let code = verification_code("Ana &lt;Pérez&gt;", "2026-12-12");
        assert_eq!(code.len(), 12);
        assert!(html.contains(&code));
        assert_ne!(code, verification_code("Eva", "2026-12-12"));
    }
}
