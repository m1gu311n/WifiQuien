//! Ejercicios que se corrigen solos, de nivel básico (numeración, IPv4, cableado, puertos) y avanzado (subredes,
//! VLSM, IPv6). Se generan a partir de una semilla: con el mismo número de examen salen los mismos ejercicios.

use std::net::{IpAddr, Ipv6Addr};
use std::sync::LazyLock;

use regex::Regex;
use serde::{Deserialize, Serialize};

use super::rng::Rng;
use super::subnet::{self, info_of, ip4s, mask, Net4};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Exercise {
    pub id: String,
    pub kind: String,
    pub question: String,
    pub expected: String,
    /// Explicación de cómo se resuelve.
    pub how: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct Graded {
    pub id: String,
    pub question: String,
    pub answer: String,
    pub expected: String,
    pub ok: bool,
}

fn ex(kind: &str, n: usize, q: String, expected: String, how: String) -> Exercise {
    Exercise { id: format!("{kind}-{n}"), kind: kind.into(), question: q, expected, how }
}

pub const T568B: [&str; 8] =
    ["blanco-naranja", "naranja", "blanco-verde", "azul", "blanco-azul", "verde", "blanco-marrón", "marrón"];
pub const T568A: [&str; 8] =
    ["blanco-verde", "verde", "blanco-naranja", "azul", "blanco-azul", "naranja", "blanco-marrón", "marrón"];

const SERVICES: [(&str, u16); 12] = [
    ("DHCP (servidor)", 67), ("DNS", 53), ("Escritorio remoto (RDP)", 3389), ("FTP (control)", 21), ("HTTP", 80),
    ("HTTPS", 443), ("IMAP", 143), ("POP3", 110), ("SMB (carpetas de Windows)", 445), ("SMTP", 25), ("SSH", 22),
    ("Telnet", 23),
];

/// Tipos de ejercicio de nivel básico, en orden.
pub const BASIC_KINDS: [&str; 14] = [
    "dec_bin", "bin_dec", "hex_dec", "dec_hex", "clase", "privada", "mascara_def", "misma_red24", "hosts_simple",
    "t568b", "t568a", "puerto", "velocidad", "unidades",
];
/// Tipos de ejercicio de nivel avanzado, en orden.
pub const ADVANCED_KINDS: [&str; 15] = [
    "red", "broadcast", "primero", "ultimo", "hosts", "mascara", "wildcard", "prefijo", "subred_n", "misma_red",
    "tipo", "vlsm", "v6_comprimir", "v6_expandir", "v6_eui64",
];

fn first_octet_in(rng: &mut Rng, ranges: &[(i64, i64)]) -> i64 {
    // Igual que en la 0.9.1: se calcula un número de cada rango y se elige uno.
    let cands: Vec<i64> = ranges.iter().map(|(a, b)| rng.randint(*a, *b)).collect();
    rng.choice(&cands)
}

fn rand_ip(rng: &mut Rng, first: i64) -> String {
    format!("{first}.{}.{}.{}", rng.randint(0, 255), rng.randint(0, 255), rng.randint(1, 254))
}

/// Un equipo al azar en una red privada o pública, nunca la dirección de red ni el broadcast.
fn random_host(rng: &mut Rng, prefix: u8) -> (u32, u8) {
    let r = rng.randint(11, 223);
    let first = rng.choice(&[10, 172, 192, r]);
    let a: [i64; 4] = match first {
        172 => [172, rng.randint(16, 31), rng.randint(0, 255), rng.randint(1, 254)],
        192 => [192, 168, rng.randint(0, 255), rng.randint(1, 254)],
        f => [f, rng.randint(0, 255), rng.randint(0, 255), rng.randint(1, 254)],
    };
    let ip = a.iter().fold(0u32, |acc, o| (acc << 8) | *o as u32);
    let net = Net4::containing(ip, prefix);
    if prefix <= 30 && (ip == net.addr || ip == net.broadcast()) {
        return (net.addr + 1, prefix);
    }
    (ip, prefix)
}


pub fn make_exercise(kind: &str, rng: &mut Rng, n: usize) -> Result<Exercise, String> {
    if BASIC_KINDS.contains(&kind) {
        Ok(make_basic(kind, rng, n))
    } else if ADVANCED_KINDS.contains(&kind) {
        Ok(make_advanced(kind, rng, n))
    } else {
        Err(format!("Tipo de ejercicio desconocido: {kind}"))
    }
}

fn make_basic(kind: &str, rng: &mut Rng, n: usize) -> Exercise {
    let s = |x: &str| x.to_string();
    match kind {
        "dec_bin" => {
            let v = rng.randint(1, 255);
            ex(kind, n, format!("Pasa a binario (8 bits) el número {v}."), format!("{v:08b}"),
               s("Ve restando 128, 64, 32, 16, 8, 4, 2, 1: pon 1 si cabe y 0 si no."))
        }
        "bin_dec" => {
            let v = rng.randint(1, 255);
            ex(kind, n, format!("Pasa a decimal el byte {v:08b}."), v.to_string(),
               s("Suma el valor de cada bit a 1: 128, 64, 32, 16, 8, 4, 2, 1."))
        }
        "hex_dec" => {
            let v = rng.randint(16, 255);
            ex(kind, n, format!("Un byte de una MAC vale {v:02X} en hexadecimal. ¿Cuánto es en decimal?"), v.to_string(),
               s("Primera cifra × 16 + segunda cifra (A=10, B=11, C=12, D=13, E=14, F=15)."))
        }
        "dec_hex" => {
            let v = rng.randint(16, 255);
            ex(kind, n, format!("Pasa a hexadecimal el número {v}."), format!("{v:02X}"),
               s("Divide entre 16: el cociente es la primera cifra y el resto, la segunda."))
        }
        "clase" => {
            let first = first_octet_in(rng, &[(1, 126), (128, 191), (192, 223), (224, 239)]);
            let ip = rand_ip(rng, first);
            let k = subnet::historic_class(&ip).unwrap()[..1].to_string();
            ex(kind, n, format!("¿De qué clase es la IP {ip}? (A, B, C o D)"), k,
               s("A: 1–126, B: 128–191, C: 192–223, D: 224–239 (primer número)."))
        }
        "privada" => {
            let pool = [
                format!("10.{}.{}.{}", rng.randint(0, 255), rng.randint(0, 255), rng.randint(1, 254)),
                format!("172.{}.{}.{}", rng.randint(16, 31), rng.randint(0, 255), rng.randint(1, 254)),
                format!("192.168.{}.{}", rng.randint(0, 255), rng.randint(1, 254)),
                format!("172.{}.{}.{}", rng.choice(&[15, 32, 40]), rng.randint(0, 255), rng.randint(1, 254)),
                format!("{}.{}.{}.{}", rng.choice(&[8, 31, 62, 80, 88, 193, 212]), rng.randint(0, 255),
                        rng.randint(0, 255), rng.randint(1, 254)),
            ];
            let ip = rng.choice(&pool);
            let private = subnet::is_private_v4(subnet::ip4(&ip).unwrap());
            ex(kind, n, format!("La IP {ip}, ¿es privada o pública?"), s(if private { "privada" } else { "pública" }),
               s("Privadas: 10.0.0.0/8, 172.16.0.0 a 172.31.255.255 y 192.168.0.0/16."))
        }
        "mascara_def" => {
            let first = first_octet_in(rng, &[(1, 126), (128, 191), (192, 223)]);
            let ip = rand_ip(rng, first);
            let m = match &subnet::historic_class(&ip).unwrap()[..1] {
                "A" => "255.0.0.0",
                "B" => "255.255.0.0",
                _ => "255.255.255.0",
            };
            ex(kind, n, format!("¿Qué máscara por defecto tiene la IP {ip} según su clase?"), s(m),
               s("Clase A: 255.0.0.0, B: 255.255.0.0, C: 255.255.255.0."))
        }
        "misma_red24" => {
            let a = rng.randint(0, 255);
            let c = rng.randint(0, 255);
            let same = rng.random() < 0.5;
            let c2 = if same { c } else { (c + rng.randint(1, 5)) % 256 };
            let ip1 = if rng.random() < 0.5 {
                format!("192.168.{c}.{}", rng.randint(1, 254))
            } else {
                format!("10.{a}.{c}.{}", rng.randint(1, 254))
            };
            let prefix = ip1.rsplitn(3, '.').nth(2).unwrap().to_string();
            let ip2 = format!("{prefix}.{c2}.{}", rng.randint(1, 254));
            ex(kind, n, format!("Con máscara 255.255.255.0, ¿están {ip1} y {ip2} en la misma red? (sí / no)"),
               s(if same { "sí" } else { "no" }), s("Con /24 tienen que coincidir los tres primeros números."))
        }
        "hosts_simple" => {
            let p: u32 = rng.choice(&[8, 16, 24, 25, 26, 27, 28, 30]);
            ex(kind, n, format!("¿Cuántos equipos caben en una red /{p}?"), ((1u64 << (32 - p)) - 2).to_string(),
               format!("2 elevado a los bits de equipo (32 − {p} = {}) menos 2 (red y broadcast).", 32 - p))
        }
        "t568b" | "t568a" => {
            let pin = rng.randint(1, 8) as usize;
            let (colors, norm) = if kind == "t568b" { (T568B, "T568B") } else { (T568A, "T568A") };
            ex(kind, n, format!("En la norma {norm}, ¿de qué color es el hilo del pin {pin}?"), s(colors[pin - 1]),
               format!("{norm}: {}.", colors.join(", ")))
        }
        "puerto" => {
            let (name, port) = rng.choice(&SERVICES);
            ex(kind, n, format!("¿Qué puerto usa por defecto el servicio {name}?"), port.to_string(),
               s("Repasa la tabla de puertos de la ficha «Servicios de red y puertos»."))
        }
        "velocidad" => {
            let (mbps, secs) = loop {
                let mbps = rng.choice(&[50i64, 100, 200, 300, 500, 600, 1000]);
                let secs = rng.randint(4, 60);
                if (secs * mbps) % 8 == 0 {
                    break (mbps, secs);
                }
            };
            let mb = secs * mbps / 8;
            ex(kind, n,
               format!("Con una conexión de {mbps} Mbps a plena velocidad, ¿cuántos segundos tarda como mínimo en \
                        bajar un archivo de {mb} MB?"),
               secs.to_string(),
               format!("MB × 8 = megabits: {mb} × 8 = {} Mb; entre {mbps} Mbps = {secs} s.", mb * 8))
        }
        _ => {
            let mbps = rng.choice(&[80, 160, 240, 400, 600, 800, 1000]);
            ex(kind, n, format!("¿Cuántos megabytes por segundo (MB/s) son {mbps} Mbps?"), (mbps / 8).to_string(),
               s("Un byte son 8 bits: divide entre 8."))
        }
    }
}

fn make_advanced(kind: &str, rng: &mut Rng, n: usize) -> Exercise {
    let s = |x: &str| x.to_string();
    match kind {
        "red" | "broadcast" | "primero" | "ultimo" | "hosts" | "wildcard" => {
            let p = rng.choice(&[8u8, 12, 16, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30]);
            let (ip, p) = random_host(rng, p);
            let info = info_of(ip, p);
            let mask_txt = rng.choice(&[format!("/{p}"), format!(" con máscara {}", info.netmask)]);
            let (what, expected, how) = match kind {
                "red" => ("la dirección de red", info.network.clone(),
                          s("Pon a 0 todos los bits de equipo (AND lógico entre la IP y la máscara).")),
                "broadcast" => ("la dirección de broadcast", info.broadcast.clone(), s("Pon a 1 todos los bits de equipo.")),
                "primero" => ("el primer equipo utilizable", info.first.clone(), s("Dirección de red + 1.")),
                "ultimo" => ("el último equipo utilizable", info.last.clone(), s("Broadcast − 1.")),
                "hosts" => ("el número de equipos utilizables", info.hosts.to_string(),
                            format!("2^(32−{p}) − 2 = 2^{} − 2.", 32 - p)),
                _ => ("la wildcard (máscara inversa)", info.wildcard.clone(),
                      s("255.255.255.255 menos la máscara, octeto a octeto. Se usa en ACL y OSPF.")),
            };
            ex(kind, n, format!("El equipo {}{mask_txt}: ¿cuál es {what}?", info.ip), expected,
               format!("{how} Máscara en binario: {}.", info.mask_bits))
        }
        "mascara" => {
            let p = rng.randint(8, 30) as u8;
            ex(kind, n, format!("Escribe en decimal la máscara /{p}."), ip4s(mask(p)),
               format!("/{p} son {p} unos seguidos de {} ceros, agrupados de 8 en 8.", 32 - p))
        }
        "prefijo" => {
            let hosts = rng.choice(&[2u64, 5, 10, 14, 25, 30, 50, 62, 100, 126, 200, 254, 300, 500, 1000, 2000]);
            let p = subnet::prefix_for_hosts(hosts).unwrap();
            let cap = (1u64 << (32 - p)) - 2;
            ex(kind, n, format!("¿Qué prefijo hace falta como mínimo para una subred de {hosts} equipos?"), p.to_string(),
               format!("Busca la potencia de 2 que menos 2 llega a {hosts}: 2^{} − 2 = {cap}, así que /{p}.", 32 - p))
        }
        "subred_n" => {
            let base_p = rng.choice(&[16u8, 20, 22, 24]);
            let bits = rng.randint(2, 4) as u8;
            let (ip, _) = random_host(rng, base_p);
            let base = Net4::containing(ip, base_p);
            let count = 1usize << bits;
            let idx = rng.randint(2, count as i64) as usize;
            let target = base.subnets(base_p + bits)[idx - 1];
            ex(kind, n,
               format!("Divides {base} en {count} subredes iguales. ¿Cuál es la dirección de red de la subred número \
                        {idx} (contando desde 1)?"),
               ip4s(target.addr),
               format!("{count} subredes = {bits} bits prestados → /{}. Cada subred ocupa {} direcciones: la nº {idx} \
                        empieza en {} + {}×{}.", target.prefix, target.size(), ip4s(base.addr), idx - 1, target.size()))
        }
        "misma_red" => {
            let p = rng.choice(&[22u8, 23, 24, 25, 26, 27, 28]);
            let (a, _) = random_host(rng, p);
            let net = Net4::containing(a, p);
            let b = if rng.random() < 0.5 {
                net.addr + rng.randint(1, net.size() as i64 - 2) as u32
            } else {
                let step = net.size() as u32;
                if rng.random() < 0.5 { a.checked_sub(step).unwrap_or(a + step) } else { a.checked_add(step).unwrap_or(a - step) }
            };
            let same = net.contains(b);
            ex(kind, n,
               format!("Con máscara {}, ¿están {} y {} en la misma subred? (sí / no)", net.netmask(), ip4s(a), ip4s(b)),
               s(if same { "sí" } else { "no" }),
               format!("Calcula la red de cada una: {} y {}.", ip4s(net.addr), ip4s(Net4::containing(b, p).addr)))
        }
        "tipo" => {
            let pool = ["10.20.30.40", "172.20.1.5", "172.32.0.1", "192.168.0.10", "169.254.10.20", "127.0.0.1",
                        "8.8.8.8", "224.0.0.5", "100.70.1.2", "80.58.61.250", "239.255.255.250", "172.15.0.1"];
            let ip = rng.choice(&pool);
            ex(kind, n,
               format!("¿De qué tipo es la dirección {ip}? (privada, pública, APIPA, loopback, multicast, CGNAT…)"),
               subnet::address_type(ip).unwrap(),
               s("Privadas: 10/8, 172.16/12, 192.168/16 (RFC 1918). APIPA: 169.254/16. Loopback: 127/8. \
                  Multicast: 224/4. CGNAT: 100.64/10."))
        }
        "vlsm" => {
            let bp = rng.choice(&[22u8, 23, 24]);
            let (ip, _) = random_host(rng, bp);
            let base = Net4::containing(ip, bp);
            let names = ["Administración", "Producción", "Ventas", "Dirección", "Servidores", "Wifi invitados"];
            let k = rng.randint(3, 5) as usize;
            let chosen = rng.sample(&names, k);
            let mut needs: Vec<(String, u64)> = chosen
                .iter()
                .map(|nm| (nm.to_string(), rng.choice(&[2u64, 6, 12, 20, 28, 40, 55, 60, 100, 120])))
                .collect();
            let plan = loop {
                match subnet::vlsm(&base.to_string(), &needs) {
                    Ok(p) => break p,
                    Err(_) => needs = needs.into_iter().map(|(nm, h)| (nm, (h / 2).max(2))).collect(),
                }
            };
            let target = rng.choice(&plan.rows);
            let list = needs.iter().map(|(nm, h)| format!("{nm} ({h})")).collect::<Vec<_>>().join(", ");
            let order = plan.rows.iter().map(|r| format!("{} /{} → {}", r.name, r.prefix, r.network)).collect::<Vec<_>>();
            ex(kind, n,
               format!("Reparte {base} con VLSM (de mayor a menor, sin huecos): {list}. ¿Qué dirección de red le toca \
                        a {}?", target.name),
               target.network.clone(),
               format!("Orden de mayor a menor: {}. (Red de {} direcciones.)", order.join(", "), base.size()))
        }
        "v6_comprimir" | "v6_expandir" => {
            let zero_start = rng.randint(1, 5) as usize;
            let zero_len = rng.randint(2, 3) as usize;
            let mut groups = [0u16; 8];
            for (i, g) in groups.iter_mut().enumerate() {
                if !(zero_start <= i && i < zero_start + zero_len) {
                    let r = rng.randint(1, 0xFFFF) as u16;
                    *g = rng.choice(&[0, 1, 0xA, 0xDB8, 0x2001, 0xFE80, r]);
                }
            }
            groups[0] = rng.choice(&[0x2001, 0xFD12, 0xFE80, 0x2A02]);
            let addr = Ipv6Addr::from(groups);
            if kind == "v6_comprimir" {
                ex(kind, n, format!("Escribe comprimida (forma canónica, RFC 5952): {}", subnet::v6_exploded(&addr)),
                   addr.to_string(),
                   s("Quita los ceros a la izquierda de cada grupo y cambia por :: la tira de grupos 0000 más larga \
                      (solo una vez; si hay empate, la primera). Minúsculas."))
            } else {
                ex(kind, n, format!("Escribe expandida (8 grupos de 4 cifras): {addr}"), subnet::v6_exploded(&addr),
                   s("Cada grupo con 4 cifras (ceros a la izquierda) y el :: sustituido por los grupos 0000 que falten \
                      hasta llegar a 8."))
            }
        }
        _ => {
            let mut b: Vec<u8> = (0..6).map(|_| rng.randint(0, 255) as u8).collect();
            b[0] &= 0xFC; // MAC universal y unicast
            let mac = b.iter().map(|x| format!("{x:02x}")).collect::<Vec<_>>().join(":");
            ex(kind, n, format!("¿Qué dirección de enlace local IPv6 (EUI-64) sale de la MAC {mac}?"),
               subnet::eui64_link_local(&mac).unwrap(),
               s("Parte la MAC en dos, mete FF:FE en medio e invierte el 7.º bit (el 0x02) del primer byte. \
                  Delante va fe80::."))
        }
    }
}

/// Examen reproducible: misma semilla y mismos tipos → mismos ejercicios.
pub fn exam(seed: u64, kinds: &[String], count: usize) -> Result<Vec<Exercise>, String> {
    let kinds: Vec<&String> =
        kinds.iter().filter(|k| BASIC_KINDS.contains(&k.as_str()) || ADVANCED_KINDS.contains(&k.as_str())).collect();
    if kinds.is_empty() {
        return Err("Elige al menos un tipo de ejercicio".into());
    }
    let mut rng = Rng::new(seed);
    let order: Vec<&String> = if count >= kinds.len() {
        (0..count).map(|i| kinds[i % kinds.len()]).collect()
    } else {
        rng.sample(&kinds, count)
    };
    let mut out = order.iter().enumerate().map(|(i, k)| make_exercise(k, &mut rng, i + 1)).collect::<Result<Vec<_>, _>>()?;
    rng.shuffle(&mut out);
    Ok(out)
}

// ---------------------------------------------------------------------------------------------- corrección

static INT_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^\s*/?(\d[\d.\s]*)\s*$").unwrap());
static INT_UNIT_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^\s*(\d[\d.\s]*)\s*([a-zA-Z/]*)\s*$").unwrap());
static COLOR_SPLIT: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"[\s\-/,y]+").unwrap());

fn norm(s: &str) -> String {
    s.trim().to_lowercase().chars().filter(|c| !c.is_whitespace()).collect()
}

fn same_ip(a: &str, e: &str) -> bool {
    matches!((a.trim().parse::<IpAddr>(), e.parse::<IpAddr>()), (Ok(x), Ok(y)) if x == y)
}

fn same_mask(a: &str, e: &str) -> bool {
    let t = a.trim().trim_start_matches('/');
    if !t.is_empty() && t.chars().all(|c| c.is_ascii_digit()) {
        return subnet::prefix_of(e).is_ok_and(|p| t.parse::<u32>().is_ok_and(|x| x == p as u32));
    }
    same_ip(t, e)
}

fn digits_value(s: &str) -> Option<u64> {
    s.chars().filter(|c| !c.is_whitespace() && *c != '.').collect::<String>().parse().ok()
}

fn same_int(a: &str, e: &str) -> bool {
    INT_RE.captures(a).and_then(|c| digits_value(&c[1])).is_some_and(|v| Some(v) == e.parse().ok())
}

fn same_int_unit(a: &str, e: &str) -> bool {
    INT_UNIT_RE.captures(a).and_then(|c| digits_value(&c[1])).is_some_and(|v| Some(v) == e.parse().ok())
}

fn same_word(a: &str, e: &str) -> bool {
    let a = norm(a).replace('í', "i");
    let e = norm(e).replace('í', "i");
    a == e || ((e == "si" || e == "no") && a.starts_with(&e) && a.chars().count() <= 3)
}

fn same_kind(a: &str, e: &str) -> bool {
    let a = norm(a);
    let (head, rest) = e.split_once(" (").unwrap_or((e, ""));
    [norm(e), norm(head), norm(rest.trim_end_matches(')'))].iter().any(|x| !x.is_empty() && *x == a)
}

fn bits_int(a: &str, e: &str) -> bool {
    let a: String = a.chars().filter(|c| !c.is_whitespace() && *c != '.').collect();
    (1..=8).contains(&a.len())
        && a.chars().all(|c| c == '0' || c == '1')
        && u32::from_str_radix(&a, 2).ok() == u32::from_str_radix(e, 2).ok()
}

fn hex_int(a: &str, e: &str) -> bool {
    let a = a.trim().to_lowercase();
    let a = a.strip_prefix("0x").or_else(|| a.strip_prefix('#')).unwrap_or(&a);
    (1..=2).contains(&a.len())
        && a.chars().all(|c| c.is_ascii_hexdigit())
        && u32::from_str_radix(a, 16).ok() == u32::from_str_radix(e, 16).ok()
}

fn word_basic(a: &str, e: &str) -> bool {
    let n = |s: &str| s.trim().to_lowercase().replace('í', "i").replace('ú', "u").replace('é', "e");
    n(a) == n(e)
}

fn color(a: &str, e: &str) -> bool {
    let tokens = |s: &str| {
        let s = s.to_lowercase().replace('ó', "o");
        let mut v: Vec<String> = COLOR_SPLIT.split(&s).filter(|t| !t.is_empty()).map(String::from).collect();
        v.sort();
        v
    };
    tokens(a) == tokens(e)
}

pub fn compare(kind: &str, answer: &str, expected: &str) -> bool {
    match kind {
        "red" | "broadcast" | "primero" | "ultimo" | "subred_n" | "vlsm" | "v6_eui64" | "wildcard" => same_ip(answer, expected),
        "hosts" | "prefijo" => same_int(answer, expected),
        "mascara" => same_mask(answer, expected),
        "misma_red" => same_word(answer, expected),
        "tipo" => same_kind(answer, expected),
        "v6_comprimir" | "v6_expandir" => norm(answer) == norm(expected),
        "dec_bin" => bits_int(answer, expected),
        "dec_hex" => hex_int(answer, expected),
        "clase" | "privada" | "misma_red24" => word_basic(answer, expected),
        "mascara_def" => same_ip(answer, expected),
        "t568b" | "t568a" => color(answer, expected),
        _ => same_int_unit(answer, expected),
    }
}

pub fn grade(e: &Exercise, answer: &str) -> Graded {
    let ok = !answer.trim().is_empty() && compare(&e.kind, answer, &e.expected);
    Graded { id: e.id.clone(), question: e.question.clone(), answer: answer.into(), expected: e.expected.clone(), ok }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn examen_reproducible_y_resoluble() {
        let kinds: Vec<String> = BASIC_KINDS.iter().chain(ADVANCED_KINDS.iter()).map(|s| s.to_string()).collect();
        for seed in 1..40 {
            let a = exam(seed, &kinds, 30).unwrap();
            let b = exam(seed, &kinds, 30).unwrap();
            assert_eq!(a.iter().map(|e| &e.question).collect::<Vec<_>>(), b.iter().map(|e| &e.question).collect::<Vec<_>>());
            for e in &a {
                assert!(grade(e, &e.expected).ok, "{} no acepta su propia solución: {}", e.kind, e.expected);
                assert!(!grade(e, "").ok);
            }
        }
    }

    #[test]
    fn respuestas_flexibles() {
        assert!(compare("mascara", "/24", "255.255.255.0"));
        assert!(compare("mascara", "255.255.255.0", "255.255.255.0"));
        assert!(compare("hosts", "1.022", "1022"));
        assert!(compare("misma_red", "si", "sí"));
        assert!(compare("tipo", "APIPA", "APIPA (enlace local)"));
        assert!(compare("tipo", "enlace local", "APIPA (enlace local)"));
        assert!(compare("dec_bin", "0101 1100", "01011100"));
        assert!(compare("dec_hex", "0x5c", "5C"));
        assert!(compare("t568b", "naranja blanco", "blanco-naranja"));
        assert!(compare("velocidad", "12 s", "12"));
        assert!(!compare("hosts", "abc", "62"));
    }
}
