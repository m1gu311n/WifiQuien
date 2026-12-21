//! Nuevas versiones: aviso opcional y actualización desde la propia app.
//!
//! - El aviso (desactivado por defecto) pregunta a GitHub, como mucho una vez al día, por la última versión.
//! - «Actualizar ahora» descarga el instalador oficial y `SHA256SUMS.txt`, solo desde las descargas del
//!   repositorio, y comprueba el SHA256. Si no coincide, lo borra y no instala nada.
//!
//! Límite: el SHA256 comprueba que el archivo es el publicado, pero los ejecutables no están firmados.

use std::collections::HashMap;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::Duration;

use chrono::NaiveDateTime;
use serde::Serialize;
use sha2::{Digest, Sha256};
use ureq::ResponseExt;

use crate::util::parse_iso;

pub const REPO: &str = "m1gu311n/WifiQuien";
pub const RELEASES_PAGE: &str = "https://github.com/m1gu311n/WifiQuien/releases";
const API: &str = "https://api.github.com/repos/m1gu311n/WifiQuien/releases/latest";
const DOWNLOADS: &str = "https://github.com/m1gu311n/WifiQuien/releases/download/";
const HOSTS: [&str; 3] = ["github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"];
const MAX_SIZE: u64 = 300 * 1024 * 1024;
const SUMS: &str = "SHA256SUMS.txt";

pub fn parse_version(text: &str) -> Vec<u32> {
    let start = text.find(|c: char| c.is_ascii_digit()).unwrap_or(text.len());
    let end = text[start..].find(|c: char| !c.is_ascii_digit() && c != '.').map_or(text.len(), |i| start + i);
    let mut v: Vec<u32> = text[start..end].split('.').map_while(|p| p.parse().ok()).collect();
    while v.last() == Some(&0) {
        v.pop();
    }
    v
}

pub fn is_newer(remote: &str, local: &str) -> bool {
    parse_version(remote) > parse_version(local)
}

#[derive(Debug, Clone)]
pub struct Asset {
    pub name: String,
    pub url: String,
    pub size: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct Release {
    pub version: String,
    pub newer: bool,
    pub url: String,
    pub notes: String,
    #[serde(skip)]
    pub assets: HashMap<String, Asset>,
}

impl Release {
    fn installer(&self) -> Option<&Asset> {
        self.assets.get(&format!("WifiQuien-{}-instalador.exe", self.version))
    }
}

fn agent(total: Duration) -> ureq::Agent {
    ureq::Agent::config_builder()
        .timeout_connect(Some(Duration::from_secs(10)))
        .timeout_recv_response(Some(Duration::from_secs(30)))
        .timeout_global(Some(total))
        .https_only(true)
        .user_agent(format!("WifiQuien/{}", crate::VERSION))
        .build()
        .into()
}

fn get_text(url: &str) -> Result<String, String> {
    let mut r = agent(Duration::from_secs(15))
        .get(url)
        .header("Accept", "application/vnd.github+json")
        .call()
        .map_err(|e| format!("No se pudo consultar GitHub: {e}"))?;
    r.body_mut().with_config().limit(2_000_000).lossy_utf8(true).read_to_string().map_err(|e| e.to_string())
}

pub fn parse_release(body: &str, local: &str) -> Result<Release, String> {
    let v: serde_json::Value = serde_json::from_str(body).map_err(|_| "GitHub no ha respondido lo esperado.")?;
    let tag = v["tag_name"].as_str().filter(|t| !parse_version(t).is_empty()).ok_or("GitHub no ha devuelto número de versión.")?;
    let version = tag.trim_start_matches('v').to_string();
    let mut assets = HashMap::new();
    for a in v["assets"].as_array().into_iter().flatten() {
        let (name, url) = (a["name"].as_str().unwrap_or(""), a["browser_download_url"].as_str().unwrap_or(""));
        // nunca descargar de otro sitio
        if url.starts_with(DOWNLOADS) {
            assets.insert(name.to_string(), Asset { name: name.into(), url: url.into(), size: a["size"].as_u64().unwrap_or(0) });
        }
    }
    let url = v["html_url"].as_str().filter(|u| u.starts_with(&format!("https://github.com/{REPO}/"))).unwrap_or(RELEASES_PAGE);
    Ok(Release {
        newer: is_newer(&version, local),
        version,
        url: url.into(),
        notes: v["body"].as_str().unwrap_or("").chars().take(4000).collect(),
        assets,
    })
}

pub fn latest() -> Result<Release, String> {
    parse_release(&get_text(API)?, crate::VERSION)
}

/// ¿Ha pasado un día desde la última comprobación?
pub fn due(last: Option<&str>, now: NaiveDateTime) -> bool {
    last.and_then(parse_iso).is_none_or(|l| now - l >= chrono::Duration::days(1))
}

pub fn parse_sums(text: &str) -> HashMap<String, String> {
    text.lines()
        .filter_map(|l| {
            let (hash, name) = l.trim().split_once(char::is_whitespace)?;
            let name = name.trim().trim_start_matches('*').rsplit(['/', '\\']).next()?;
            (hash.len() == 64 && hash.chars().all(|c| c.is_ascii_hexdigit())).then(|| (name.to_string(), hash.to_lowercase()))
        })
        .collect()
}

pub fn sha256_file(path: &Path) -> std::io::Result<String> {
    let mut f = std::fs::File::open(path)?;
    let mut h = Sha256::new();
    std::io::copy(&mut f, &mut h)?;
    Ok(h.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// Comprueba el archivo contra la lista publicada. Si no coincide, lo borra.
pub fn verify(path: &Path, sums: &str) -> Result<(), String> {
    let name = path.file_name().unwrap_or_default().to_string_lossy().into_owned();
    let expected = parse_sums(sums).remove(&name).ok_or_else(|| {
        let _ = std::fs::remove_file(path);
        format!("{name} no aparece en {SUMS}: no se instala.")
    })?;
    if sha256_file(path).map_err(|e| e.to_string())? != expected {
        let _ = std::fs::remove_file(path);
        return Err("El SHA256 del instalador no coincide con el publicado: se ha borrado y no se instala.".into());
    }
    Ok(())
}

fn download(asset: &Asset, dir: &Path, progress: &dyn Fn(u64, u64)) -> Result<PathBuf, String> {
    if !asset.url.starts_with(DOWNLOADS) {
        return Err("El archivo no viene de las descargas oficiales del repositorio.".into());
    }
    if asset.size > MAX_SIZE {
        return Err("El archivo es demasiado grande.".into());
    }
    std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let mut r = agent(Duration::from_secs(1800)).get(&asset.url).call().map_err(|e| format!("No se pudo descargar: {e}"))?;
    let host = r.get_uri().host().unwrap_or("").to_string();
    if !HOSTS.contains(&host.as_str()) {
        return Err(format!("Descarga desde un sitio no permitido: {host}"));
    }
    let dest = dir.join(&asset.name);
    let tmp = dir.join(format!("{}.part", asset.name));
    let result = (|| {
        let mut f = std::fs::File::create(&tmp)?;
        let mut body = r.body_mut().with_config().limit(MAX_SIZE).reader();
        let (mut buf, mut done) = (vec![0u8; 256 * 1024], 0u64);
        loop {
            let n = body.read(&mut buf)?;
            if n == 0 {
                return Ok(());
            }
            std::io::Write::write_all(&mut f, &buf[..n])?;
            done += n as u64;
            progress(done, asset.size);
        }
    })();
    if let Err(e) = result.and_then(|_: ()| std::fs::rename(&tmp, &dest)) {
        let _: std::io::Result<()> = std::fs::remove_file(&tmp);
        return Err(format!("La descarga no se ha completado: {}", e as std::io::Error));
    }
    Ok(dest)
}

/// Busca la última versión y, si es más nueva, descarga y verifica su instalador.
pub fn prepare(dir: &Path, progress: &dyn Fn(u64, u64)) -> Result<(Release, Option<PathBuf>), String> {
    let rel = latest()?;
    if !rel.newer {
        return Ok((rel, None));
    }
    let (Some(inst), Some(sums)) = (rel.installer(), rel.assets.get(SUMS)) else {
        return Err(format!("La versión {} no trae instalador o {SUMS}: actualiza a mano desde la página de versiones.", rel.version));
    };
    let sums = get_text(&sums.url)?;
    let path = download(inst, dir, progress)?;
    verify(&path, &sums)?;
    Ok((rel, Some(path)))
}

/// `true` si esta copia se puso con el instalador (hay un desinstalador al lado). Si no, es portátil.
pub fn installed() -> bool {
    let Some(dir) = std::env::current_exe().ok().and_then(|p| p.parent().map(Path::to_path_buf)) else { return false };
    cfg!(windows)
        && std::fs::read_dir(dir).into_iter().flatten().flatten().any(|e| {
            let n = e.file_name().to_string_lossy().to_lowercase();
            n.starts_with("unins") && n.ends_with(".exe")
        })
}

pub const PORTABLE_STEPS: &str = "Estás usando la versión portátil: descarga el nuevo WifiQuien.exe desde la página de \
versiones y sustituye el que tienes. Tus datos no se pierden.";

/// Lanza el instalador en silencio: cierra WifiQuién si sigue abierto y lo vuelve a abrir al acabar.
pub fn launch_installer(path: &Path) -> Result<(), String> {
    if !cfg!(windows) {
        return Err("La instalación automática solo está disponible en Windows.".into());
    }
    let mut c = std::process::Command::new(path);
    c.args(["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/RELANZAR=1"]);
    if let Some(dir) = path.parent() {
        c.current_dir(dir);
    }
    c.spawn().map(|_| ()).map_err(|e| format!("No se pudo iniciar el instalador: {e}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn versions() {
        assert!(is_newer("v0.9.3", "0.9.1") && is_newer("0.10.0", "0.9.9") && is_newer("1.0", "0.9.3"));
        assert!(!is_newer("v0.9.3", "0.9.3") && !is_newer("0.9.3.0", "0.9.3") && !is_newer("basura", "0.9.3"));
        let now = parse_iso("2026-05-10T12:00:00").unwrap();
        assert!(due(None, now) && due(Some("2026-05-09T11:00:00"), now) && !due(Some("2026-05-10T11:00:00"), now));
    }

    #[test]
    fn only_official_downloads() {
        let body = format!(
            r#"{{"tag_name":"v9.9.9","html_url":"https://evil.example/x","assets":[
            {{"name":"WifiQuien-9.9.9-instalador.exe","browser_download_url":"{DOWNLOADS}v9.9.9/WifiQuien-9.9.9-instalador.exe","size":5}},
            {{"name":"SHA256SUMS.txt","browser_download_url":"https://evil.example/SHA256SUMS.txt","size":5}}]}}"#
        );
        let r = parse_release(&body, "0.9.3").unwrap();
        assert!(r.newer && r.installer().is_some() && !r.assets.contains_key(SUMS));
        assert_eq!(r.url, RELEASES_PAGE);
        assert!(parse_release("{}", "0.9.3").is_err());
        let bad = Asset { name: "x.exe".into(), url: "https://evil.example/x.exe".into(), size: 1 };
        assert!(download(&bad, Path::new("."), &|_, _| ()).is_err());
    }

    #[test]
    fn wrong_hash_is_deleted() {
        let dir = std::env::temp_dir().join(format!("wq_upd_{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let f = dir.join("x.exe");
        std::fs::write(&f, b"abc").unwrap();
        let good = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
        verify(&f, &format!("{} *dist/x.exe\r\n", good.to_uppercase())).unwrap();
        assert!(verify(&f, &format!("{}  x.exe", "0".repeat(64))).is_err());
        assert!(!f.exists());
        let _ = std::fs::remove_dir_all(dir);
    }
}
