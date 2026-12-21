//! Backends del gateway: convierten las reglas en configuración real del sistema.
//!
//! IMPORTANTE: el gateway solo controla el tráfico que lo ATRAVIESA. Funciona si este equipo Linux hace de
//! router (los aparatos lo usan como puerta de enlace) o está en medio del camino (puente). Un programa en
//! un PC normal de la red no puede bloquear a los demás aparatos: su tráfico no pasa por él.
//!
//! - `Nftables`: genera una tabla `inet wifiquien` y la carga de forma atómica con `nft -f -` (requiere
//!   root). Bloqueo de Internet = descartar en la cadena forward lo que entra por la interfaz LAN con esa
//!   MAC de origen. Red completa = además, descartar en la cadena input (no puede usar ni el DNS ni el DHCP
//!   del gateway). Límite de velocidad = la conexión se marca (ct mark) y se descartan los paquetes que
//!   superan la tasa (límite combinado de bajada y subida, por vigilancia simple).
//! - Filtro DNS con dnsmasq: escribe un archivo `address=/dominio/0.0.0.0` y recarga dnsmasq. Solo afecta a
//!   los aparatos que usen el gateway como servidor DNS; quien use otro DNS (o DNS cifrado) no queda filtrado.
//! - Consumo por aparato: una tabla aparte (`inet wifiquien_acct`) que NO se borra al reaplicar reglas, con
//!   dos conjuntos dinámicos con contador por IP. La IP se traduce a MAC con `ip neigh`. Requiere `--lan-if`.
//! - `DryRun` («simulacion»): no toca el sistema; guarda lo que habría ejecutado. Para pruebas y para revisar.

use std::collections::{BTreeMap, BTreeSet};
use std::io::Write;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use serde_json::{Value, json};

use crate::state::{Effective, SCOPE_FULL, SCOPE_INTERNET, SCOPE_PAUSE};

pub const TABLE: &str = "wifiquien";
pub const ACCT_TABLE: &str = "wifiquien_acct";

#[derive(Debug, Clone)]
pub struct ApplyResult {
    pub ok: bool,
    pub detail: String,
}

impl ApplyResult {
    fn new(ok: bool, detail: impl Into<String>) -> Self {
        Self { ok, detail: detail.into() }
    }
}

#[derive(Debug, Clone)]
pub struct NetConfig {
    /// p. ej. br-lan o eth1 (vacío = cualquier interfaz).
    pub lan_if: String,
    /// p. ej. /etc/dnsmasq.d/wifiquien-bloqueos.conf (vacío = sin filtro DNS).
    pub dnsmasq_file: String,
    pub dnsmasq_reload: Vec<String>,
}

impl NetConfig {
    pub fn new(lan_if: &str, dnsmasq_file: &str) -> Self {
        Self {
            lan_if: lan_if.into(),
            dnsmasq_file: dnsmasq_file.into(),
            dnsmasq_reload: ["systemctl", "restart", "dnsmasq"].map(String::from).to_vec(),
        }
    }
}

pub type Applied = BTreeMap<String, BTreeSet<String>>;

pub fn build_nft(effective: &BTreeMap<String, Effective>, cfg: &NetConfig) -> String {
    let lan = if cfg.lan_if.is_empty() { String::new() } else { format!("iifname \"{}\" ", cfg.lan_if) };
    let (mut fwd, mut inp) = (vec![], vec![]);
    for (i, (mac, r)) in effective.iter().enumerate() {
        let mac_l = mac.to_lowercase();
        let scope = r.scope.as_deref();
        if let Some(s @ (SCOPE_INTERNET | SCOPE_PAUSE | SCOPE_FULL)) = scope {
            fwd.push(format!("{lan}ether saddr {mac_l} drop comment \"wq:{s}\""));
            if s == SCOPE_FULL {
                inp.push(format!("{lan}ether saddr {mac_l} drop comment \"wq:{s}\""));
            }
        }
        if let (Some(kbit), None) = (r.rate_kbit.filter(|k| *k > 0), scope) {
            let mark = 0x5700 + i + 1;
            let kbytes = (kbit / 8).max(1);
            fwd.push(format!("{lan}ether saddr {mac_l} ct mark set {mark:#x} comment \"wq:marca\""));
            fwd.push(format!("ct mark {mark:#x} limit rate over {kbytes} kbytes/second drop comment \"wq:limite\""));
        }
    }
    let body = |v: &[String]| v.iter().map(|x| format!("\t\t{x}\n")).collect::<String>();
    format!(
        "table inet {TABLE} {{}}\ndelete table inet {TABLE}\ntable inet {TABLE} {{\n\
         \tchain forward {{\n\t\ttype filter hook forward priority -10; policy accept;\n{}\t}}\n\
         \tchain input {{\n\t\ttype filter hook input priority -10; policy accept;\n{}\t}}\n}}\n",
        body(&fwd),
        body(&inp)
    )
}

/// Tabla de contadores por IP. Se crea una vez y se conserva (sus contadores no se pierden al reaplicar).
pub fn build_accounting(cfg: &NetConfig) -> String {
    if cfg.lan_if.is_empty() {
        return String::new();
    }
    let lan = &cfg.lan_if;
    format!(
        "table inet {ACCT_TABLE} {{\n\
         \tset up4 {{ type ipv4_addr; size 4096; flags dynamic; }}\n\
         \tset down4 {{ type ipv4_addr; size 4096; flags dynamic; }}\n\
         \tchain forward {{ type filter hook forward priority 10; policy accept; }}\n\
         }}\n\
         flush chain inet {ACCT_TABLE} forward\n\
         add rule inet {ACCT_TABLE} forward iifname \"{lan}\" update @up4 {{ ip saddr counter }}\n\
         add rule inet {ACCT_TABLE} forward oifname \"{lan}\" update @down4 {{ ip daddr counter }}\n"
    )
}

/// `nft -j list set …` → {IP: bytes}.
pub fn parse_set_counters(json_text: &str) -> BTreeMap<String, u64> {
    let mut out = BTreeMap::new();
    let Ok(data) = serde_json::from_str::<Value>(json_text) else { return out };
    for item in data["nftables"].as_array().into_iter().flatten() {
        for el in item["set"]["elem"].as_array().into_iter().flatten() {
            let e = if el.get("elem").is_some() { &el["elem"] } else { el };
            if let Some(ip) = e["val"].as_str() {
                out.insert(ip.to_string(), e["counter"]["bytes"].as_u64().unwrap_or(0));
            }
        }
    }
    out
}

/// `ip -j neigh show` → {IP: MAC}.
pub fn parse_neigh(json_text: &str) -> BTreeMap<String, String> {
    let rows: Vec<Value> = serde_json::from_str(json_text).unwrap_or_default();
    rows.iter()
        .filter_map(|r| Some((r["dst"].as_str()?.to_string(), r["lladdr"].as_str()?.to_uppercase())))
        .filter(|(d, l)| !d.is_empty() && !l.is_empty())
        .collect()
}

pub fn merge_usage(
    up: &BTreeMap<String, u64>,
    down: &BTreeMap<String, u64>,
    neigh: &BTreeMap<String, String>,
) -> Vec<Value> {
    let ips: BTreeSet<&String> = up.keys().chain(down.keys()).collect();
    ips.into_iter()
        .map(|ip| {
            json!({"ip": ip, "mac": neigh.get(ip), "up_bytes": up.get(ip).copied().unwrap_or(0),
                   "down_bytes": down.get(ip).copied().unwrap_or(0)})
        })
        .collect()
}

pub fn build_dnsmasq(domains: &[String]) -> String {
    let mut lines = vec!["# Generado por WifiQuién Gateway. No lo edites a mano: se reescribe.".to_string()];
    for d in domains {
        lines.push(format!("address=/{d}/0.0.0.0"));
        lines.push(format!("address=/{d}/::"));
    }
    lines.join("\n") + "\n"
}

/// Lee la tabla cargada (salida de `nft list table`) → {MAC: {ámbitos}}. Sirve para VERIFICAR.
pub fn parse_applied(nft_text: &str) -> Applied {
    let mut out = Applied::new();
    for line in nft_text.lines() {
        let Some(i) = line.find("ether saddr ") else { continue };
        let mac = line[i + 12..].get(..17).unwrap_or("");
        let Some(j) = line[i..].find("comment \"wq:") else { continue };
        let rest = &line[i + j + 12..];
        let scope: String = rest.chars().take_while(|c| c.is_ascii_lowercase() || *c == '_').collect();
        let mac_ok = mac.len() == 17 && mac.chars().all(|c| c.is_ascii_hexdigit() || c == ':');
        if mac_ok && !scope.is_empty() && rest[scope.len()..].starts_with('"') {
            out.entry(mac.to_uppercase()).or_default().insert(scope);
        }
    }
    out
}

pub trait Backend: Send {
    fn name(&self) -> &'static str;
    fn cfg(&self) -> &NetConfig;
    fn apply(&mut self, effective: &BTreeMap<String, Effective>, dns_blocklist: &[String]) -> ApplyResult;
    fn applied(&self) -> Applied;
    /// Problemas que impiden funcionar (lista vacía = listo).
    fn check(&self) -> Vec<String> {
        vec![]
    }
    /// Prepara los contadores por aparato. Devuelve un problema o cadena vacía.
    fn setup_accounting(&mut self) -> String {
        if self.cfg().lan_if.is_empty() {
            "Sin --lan-if no se puede medir el consumo por aparato.".into()
        } else {
            String::new()
        }
    }
    /// [{ip, mac, up_bytes, down_bytes}] acumulado desde que arrancó el gateway.
    fn usage(&self) -> Vec<Value> {
        vec![]
    }
    /// Solo el backend de simulación: para que las pruebas miren lo que «cargó».
    #[cfg(test)]
    fn as_dry(&mut self) -> Option<&mut DryRun> {
        None
    }
}

pub fn make(name: &str, cfg: NetConfig) -> Option<Box<dyn Backend>> {
    match name {
        "nftables" => Some(Box::new(Nftables { cfg })),
        "simulacion" => Some(Box::new(DryRun::new(cfg))),
        _ => None,
    }
}

pub struct DryRun {
    cfg: NetConfig,
    pub last_script: String,
    pub last_dns: String,
    pub applies: usize,
    /// Solo pruebas: lo que devolvería el sistema.
    pub fake_usage: Vec<Value>,
}

impl DryRun {
    pub fn new(cfg: NetConfig) -> Self {
        Self { cfg, last_script: String::new(), last_dns: String::new(), applies: 0, fake_usage: vec![] }
    }
}

impl Backend for DryRun {
    fn name(&self) -> &'static str {
        "simulacion"
    }
    fn cfg(&self) -> &NetConfig {
        &self.cfg
    }
    fn apply(&mut self, effective: &BTreeMap<String, Effective>, dns: &[String]) -> ApplyResult {
        self.last_script = build_nft(effective, &self.cfg);
        self.last_dns = if self.cfg.dnsmasq_file.is_empty() { String::new() } else { build_dnsmasq(dns) };
        self.applies += 1;
        ApplyResult::new(true, "Simulación: no se ha cambiado nada en el sistema.")
    }
    fn applied(&self) -> Applied {
        parse_applied(&self.last_script)
    }
    fn usage(&self) -> Vec<Value> {
        self.fake_usage.clone()
    }
    #[cfg(test)]
    fn as_dry(&mut self) -> Option<&mut DryRun> {
        Some(self)
    }
}

/// Resultado de una orden: (código, salida, errores). Código -1 si no arrancó o tardó demasiado.
fn run(argv: &[&str], input: Option<&str>, timeout: Duration) -> (i32, String, String) {
    let Some((prog, args)) = argv.split_first() else { return (-1, String::new(), String::new()) };
    let child = Command::new(prog)
        .args(args)
        .stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() })
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn();
    let mut child = match child {
        Ok(c) => c,
        Err(e) => return (-1, String::new(), format!("no se pudo ejecutar «{prog}»: {e}")),
    };
    if let (Some(text), Some(mut stdin)) = (input, child.stdin.take()) {
        let _ = stdin.write_all(text.as_bytes());
    }
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) if start.elapsed() < timeout => std::thread::sleep(Duration::from_millis(20)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return (-1, String::new(), format!("«{prog}» no respondió a tiempo"));
            }
        }
    }
    match child.wait_with_output() {
        Ok(o) => (
            o.status.code().unwrap_or(-1),
            String::from_utf8_lossy(&o.stdout).into_owned(),
            String::from_utf8_lossy(&o.stderr).into_owned(),
        ),
        Err(e) => (-1, String::new(), e.to_string()),
    }
}

fn short(text: &str, n: usize) -> String {
    text.trim().chars().take(n).collect()
}

fn in_path(prog: &str) -> bool {
    std::env::var_os("PATH")
        .is_some_and(|p| std::env::split_paths(&p).any(|d| d.join(prog).is_file()))
}

/// UID efectivo, leído de /proc (sin depender de libc).
fn effective_uid() -> Option<u32> {
    let status = std::fs::read_to_string("/proc/self/status").ok()?;
    let line = status.lines().find(|l| l.starts_with("Uid:"))?;
    line.split_whitespace().nth(2)?.parse().ok()
}

pub struct Nftables {
    cfg: NetConfig,
}

impl Backend for Nftables {
    fn name(&self) -> &'static str {
        "nftables"
    }
    fn cfg(&self) -> &NetConfig {
        &self.cfg
    }

    fn check(&self) -> Vec<String> {
        let mut problems = vec![];
        if !cfg!(target_os = "linux") {
            problems.push("El backend nftables solo funciona en Linux.".to_string());
        }
        if !in_path("nft") {
            problems.push("No se encuentra la orden «nft» (instala el paquete nftables).".into());
        }
        if effective_uid().is_some_and(|u| u != 0) {
            problems.push("Hay que ejecutar el gateway como root (o con CAP_NET_ADMIN).".into());
        }
        if let Ok(fwd) = std::fs::read_to_string("/proc/sys/net/ipv4/ip_forward")
            && fwd.trim() != "1"
        {
            problems.push(
                "El reenvío IP está desactivado (net.ipv4.ip_forward=0): este equipo no está haciendo de \
                 router, así que no pasa tráfico de otros aparatos por él."
                    .into(),
            );
        }
        problems
    }

    fn apply(&mut self, effective: &BTreeMap<String, Effective>, dns: &[String]) -> ApplyResult {
        let script = build_nft(effective, &self.cfg);
        let (code, _, err) = run(&["nft", "-f", "-"], Some(&script), Duration::from_secs(20));
        if code != 0 {
            return ApplyResult::new(false, format!("nft devolvió un error: {}", short(&err, 400)));
        }
        if !self.cfg.dnsmasq_file.is_empty() {
            let text = build_dnsmasq(dns);
            let path = std::path::Path::new(&self.cfg.dnsmasq_file);
            if std::fs::read_to_string(path).ok().as_deref() != Some(text.as_str()) {
                if let Err(e) = std::fs::write(path, &text) {
                    return ApplyResult::new(false, format!("Reglas cargadas, pero no se pudo escribir {}: {e}", path.display()));
                }
                let argv: Vec<&str> = self.cfg.dnsmasq_reload.iter().map(String::as_str).collect();
                let (code, _, err) = run(&argv, None, Duration::from_secs(30));
                if code != 0 {
                    return ApplyResult::new(
                        false,
                        format!("Reglas cargadas, pero dnsmasq no se recargó: {}", short(&err, 300)),
                    );
                }
            }
        }
        ApplyResult::new(true, "Reglas cargadas en nftables.")
    }

    fn applied(&self) -> Applied {
        let (code, out, _) = run(&["nft", "list", "table", "inet", TABLE], None, Duration::from_secs(10));
        if code == 0 { parse_applied(&out) } else { Applied::new() }
    }

    fn setup_accounting(&mut self) -> String {
        let script = build_accounting(&self.cfg);
        if script.is_empty() {
            return "Sin --lan-if no se puede medir el consumo por aparato.".into();
        }
        let (code, _, err) = run(&["nft", "-f", "-"], Some(&script), Duration::from_secs(20));
        if code == 0 { String::new() } else { format!("No se pudieron crear los contadores: {}", short(&err, 300)) }
    }

    fn usage(&self) -> Vec<Value> {
        if self.cfg.lan_if.is_empty() {
            return vec![];
        }
        let read = |set: &str| {
            let (code, out, _) = run(&["nft", "-j", "list", "set", "inet", ACCT_TABLE, set], None, Duration::from_secs(10));
            if code == 0 { parse_set_counters(&out) } else { BTreeMap::new() }
        };
        let (code, neigh, _) =
            run(&["ip", "-j", "neigh", "show", "dev", &self.cfg.lan_if], None, Duration::from_secs(10));
        merge_usage(&read("up4"), &read("down4"), &parse_neigh(if code == 0 { &neigh } else { "" }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn eff(scope: Option<&str>, kbit: Option<u64>) -> Effective {
        Effective { scope: scope.map(String::from), rate_kbit: kbit }
    }

    #[test]
    fn nft_script_and_readback() {
        let e: BTreeMap<String, Effective> = [
            ("AA:00:00:00:00:30".to_string(), eff(Some("internet"), None)),
            ("AA:00:00:00:00:31".to_string(), eff(Some("red_completa"), None)),
            ("AA:00:00:00:00:32".to_string(), eff(None, Some(800))),
        ]
        .into();
        let script = build_nft(&e, &NetConfig::new("br-lan", ""));
        assert!(script.starts_with("table inet wifiquien {}\ndelete table inet wifiquien\n"));
        assert!(script.contains("iifname \"br-lan\" ether saddr aa:00:00:00:00:30 drop comment \"wq:internet\""));
        assert!(script.contains("ct mark set 0x5703 comment \"wq:marca\""), "{script}");
        assert!(script.contains("ct mark 0x5703 limit rate over 100 kbytes/second drop"));
        let applied = parse_applied(&script);
        assert_eq!(applied["AA:00:00:00:00:31"], BTreeSet::from(["red_completa".to_string()]));
        assert_eq!(applied["AA:00:00:00:00:32"], BTreeSet::from(["marca".to_string()]));
        assert_eq!(applied.len(), 3);
        assert!(build_dnsmasq(&["ads.example.com".into()]).contains("address=/ads.example.com/0.0.0.0\n"));
        // misma salida que el gateway en Python de la 0.9.1
        let one: BTreeMap<String, Effective> = [("AA:00:00:00:00:30".to_string(), eff(Some("pausa"), None))].into();
        assert_eq!(
            build_nft(&one, &NetConfig::new("", "")),
            "table inet wifiquien {}\ndelete table inet wifiquien\ntable inet wifiquien {\n\tchain forward {\n\t\ttype filter hook forward priority -10; policy accept;\n\t\tether saddr aa:00:00:00:00:30 drop comment \"wq:pausa\"\n\t}\n\tchain input {\n\t\ttype filter hook input priority -10; policy accept;\n\t}\n}\n"
        );
    }

    #[test]
    fn reads_real_nft_listing() {
        let listing = "table inet wifiquien {\n\tchain forward {\n\t\ttype filter hook forward priority -10; policy accept;\n\t\tiifname \"br-lan\" ether saddr aa:00:00:00:00:20 drop comment \"wq:internet\"\n\t\tct mark 0x00005701 limit rate over 100 kbytes/second drop comment \"wq:limite\"\n\t}\n}\n";
        let a = parse_applied(listing);
        assert_eq!(a.len(), 1);
        assert!(a["AA:00:00:00:00:20"].contains("internet"));
    }

    #[test]
    fn accounting() {
        assert_eq!(build_accounting(&NetConfig::new("", "")), "");
        let s = build_accounting(&NetConfig::new("br-lan", ""));
        assert!(s.contains("table inet wifiquien_acct {\n"));
        assert!(s.contains("\tset up4 { type ipv4_addr; size 4096; flags dynamic; }\n"));
        assert!(s.contains("type filter hook forward priority 10; policy accept;"));
        assert!(s.contains("flush chain inet wifiquien_acct forward\n"));
        assert!(s.contains("iifname \"br-lan\" update @up4 { ip saddr counter }"));
        assert!(s.contains("oifname \"br-lan\" update @down4 { ip daddr counter }"));
        let sets = r#"{"nftables": [{"metainfo": {}}, {"set": {"name": "up4", "elem": [
            {"elem": {"val": "192.168.50.20", "counter": {"packets": 3, "bytes": 1500}}},
            {"elem": {"val": "192.168.50.21", "counter": {"packets": 1, "bytes": 60}}}]}}]}"#;
        let up = parse_set_counters(sets);
        assert_eq!(up["192.168.50.20"], 1500);
        assert_eq!(up["192.168.50.21"], 60);
        assert!(parse_set_counters("no es json").is_empty());
        let neigh = parse_neigh(
            r#"[{"dst": "192.168.50.20", "lladdr": "aa:00:00:00:00:20"}, {"dst": "192.168.50.99", "state": ["FAILED"]}]"#,
        );
        assert_eq!(neigh.len(), 1);
        let rows = merge_usage(&up, &[("192.168.50.20".to_string(), 9000)].into(), &neigh);
        assert_eq!(rows[0], json!({"ip": "192.168.50.20", "mac": "AA:00:00:00:00:20", "up_bytes": 1500, "down_bytes": 9000}));
        assert!(rows[1]["mac"].is_null());
        let mut b = DryRun::new(NetConfig::new("", ""));
        assert!(b.setup_accounting().contains("lan-if"));
        b.fake_usage = vec![json!({"ip": "1.1.1.1", "mac": null, "up_bytes": 1, "down_bytes": 2})];
        assert_eq!(b.usage()[0]["down_bytes"], 2);
    }
}
