//! Prueba manual: escanea la red local y resume el resultado sin mostrar IPs ni MACs.
fn main() {
    let t = std::time::Instant::now();
    let local = wifiquien_core::net::detect().expect("red");
    let devs = wifiquien_core::scanner::scan(&local, None);
    let named = devs.iter().filter(|d| d.hostname.is_some()).count();
    let with_mac = devs.iter().filter(|d| d.mac.is_some()).count();
    let gw = devs.iter().any(|d| d.is_gateway);
    let me = devs.iter().any(|d| d.is_self);
    let vendors = devs.iter().filter(|d| d.vendor != wifiquien_core::oui::UNKNOWN_LABEL).count();
    println!("prefijo /{} | aparatos {} | con MAC {} | con nombre {} | con fabricante {} | router {} | este equipo {} | {:.1}s",
        local.network.prefix, devs.len(), with_mac, named, vendors, gw, me, t.elapsed().as_secs_f32());
}
