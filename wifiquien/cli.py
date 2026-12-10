"""Línea de comandos de WifiQuién."""

from __future__ import annotations

import argparse
import json
import sys

from wifiquien import (
    APP_NAME, __version__, classify, monitor, oui, report, router_check,
    security, upnp, wifi_quality, wol,
)
from wifiquien.db import Store
from wifiquien.net import detect
from wifiquien.ports import explain
from wifiquien.scanner import scan, scan_ports

NOTICE = (
    "Aviso: WifiQuién solo escanea la red a la que está conectado este equipo.\n"
    "Úsalo solo en redes tuyas o con permiso de su dueño. Es una herramienta para mirar, no para entrar."
)


def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _first_run_notice(store: Store) -> None:
    if not store.get_setting("notice_shown"):
        print(NOTICE + "\n")
        store.set_setting("notice_shown", "1")


def _progress(done: int, total: int) -> None:
    width = 30
    filled = int(width * done / total)
    if done != total and filled == int(width * (done - 1) / total):
        return  # solo redibujar cuando avanza la barra
    print(f"\rEscaneando [{'#' * filled}{'.' * (width - filled)}] {done}/{total}", end="", flush=True)
    if done == total:
        print()


def _table(rows: list[list[str]], headers: list[str]) -> str:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    out = [line, "  ".join("-" * w for w in widths)]
    out += ["  ".join(str(c).ljust(w) for c, w in zip(r, widths)) for r in rows]
    return "\n".join(out)


def cmd_scan(args: argparse.Namespace, store: Store) -> int:
    local = detect()
    network = str(local.network)
    if not oui.has_database():
        print("Consejo: ejecuta `wifiquien update-oui` para ver el fabricante de cada aparato.\n")
    print(f"Red: {network}  ·  Este equipo: {local.ip}")
    devices = scan(local, progress=None if args.json else _progress)
    stored = store.record_scan(network, devices)
    new = [d for d in stored if d.is_new]

    if args.json:
        print(json.dumps([d.__dict__ for d in stored], ensure_ascii=False, indent=2))
        return 0

    print(f"\nHay {len(stored)} dispositivos en tu wifi" + (f", {len(new)} nuevo(s)." if new else "."))
    rows = []
    for d in sorted(stored, key=lambda s: tuple(int(p) for p in (s.ip or "0.0.0.0").split("."))):
        estado = "NUEVO" if d.is_new else ("Conocido" if d.known else "Desconocido")
        rows.append([d.ip or "", classify.label(d.device_type), d.display_name, d.vendor or "",
                     d.mac or "", estado])
    print(_table(rows, ["IP", "Tipo", "Nombre", "Fabricante", "MAC", "Estado"]))
    if new:
        print("\nSi no reconoces un aparato nuevo, cambia la contraseña del wifi.")
        print("Para marcarlo como tuyo: wifiquien known <IP o MAC>")
    return 0


def _network(store: Store) -> str:
    return str(detect().network)


def cmd_devices(args: argparse.Namespace, store: Store) -> int:
    devs = store.devices(_network(store))
    if not devs:
        print("Todavía no hay dispositivos guardados. Ejecuta `wifiquien scan`.")
        return 0
    rows = [[d.ip or "", classify.label(d.device_type), d.display_name, d.vendor or "", d.mac or "",
             "Sí" if d.known else "No", d.last_seen] for d in devs]
    print(_table(rows, ["IP", "Tipo", "Nombre", "Fabricante", "MAC", "Conocido", "Visto"]))
    return 0


def cmd_rename(args: argparse.Namespace, store: Store) -> int:
    if store.rename(_network(store), args.device, " ".join(args.name)):
        print("Nombre guardado.")
        return 0
    print("No encuentro ese dispositivo. Usa la IP o la MAC que sale en `wifiquien devices`.")
    return 1


def cmd_known(args: argparse.Namespace, store: Store) -> int:
    if store.set_known(_network(store), args.device, not args.unset):
        print("Marcado como desconocido." if args.unset else "Marcado como conocido.")
        return 0
    print("No encuentro ese dispositivo. Usa la IP o la MAC que sale en `wifiquien devices`.")
    return 1


def cmd_ports(args: argparse.Namespace, store: Store) -> int:
    local = detect()
    import ipaddress

    try:
        if ipaddress.IPv4Address(args.ip) not in local.network:
            print(f"Solo se pueden revisar equipos de tu red ({local.network}).")
            return 1
    except ValueError:
        print("Esa IP no es válida.")
        return 1
    print(f"Revisando puertos comunes de {args.ip}...")
    open_ports = scan_ports(args.ip)
    store.set_ports(str(local.network), args.ip, open_ports)
    if not open_ports:
        print("No hay puertos comunes abiertos. Bien.")
        return 0
    icons = {"ok": "  ", "ojo": "! ", "riesgo": "!!"}
    for p in open_ports:
        name, text, risk = explain(p)
        print(f"{icons[risk]} {p:>5}  {name}: {text}")
    return 0


def cmd_export(args: argparse.Namespace, store: Store) -> int:
    n = store.export_csv(_network(store), args.file)
    print(f"Exportados {n} dispositivos a {args.file}")
    return 0


def cmd_update_oui(args: argparse.Namespace, store: Store) -> int:
    print(f"Descargando la base de fabricantes del IEEE ({oui.IEEE_URL})...")
    n = oui.update_database()
    print(f"Listo: {n} fabricantes.")
    return 0


def cmd_router(args: argparse.Namespace, store: Store) -> int:
    local = detect()
    print("Revisando tu router (sin tocar nada)...\n")
    facts = router_check.gather(local.ip)
    if not facts.gateway:
        print("No encuentro tu router.")
        return 1
    store.set_ports(str(local.network), facts.gateway, facts.open_ports)
    from wifiquien import router_info

    info = router_info.gather(facts.gateway, local.ip)
    print(f"Modelo: {info.summary or 'sin identificar'}\n")
    marks = {"ok": "[ BIEN ]", "ojo": "[REVISA]", "riesgo": "[RIESGO]", "manual": "[ TÚ   ]"}
    for c in router_check.run_checks(facts):
        print(f"{marks[c.status]} {c.title}: {c.detail}")
        if c.fix:
            print(f"          → {c.fix}")
    return 0


def cmd_history(args: argparse.Namespace, store: Store) -> int:
    events = store.events(_network(store), limit=args.limit)
    if not events:
        print("Todavía no hay cambios. Aparecerán a partir del segundo escaneo.")
        return 0
    text = {"nuevo": "NUEVO", "entra": "entra", "sale": "sale"}
    rows = [[e.at.replace("T", " ")[:16], text.get(e.kind, e.kind), e.name, e.ip or ""] for e in events]
    print(_table(rows, ["Cuándo", "Qué", "Aparato", "IP"]))
    return 0


def cmd_wifi(args: argparse.Namespace, store: Store) -> int:
    st = wifi_quality.status()
    if not st.connected:
        for tip in wifi_quality.advice(st):
            print(tip)
        return 0
    print(f"Red: {st.ssid}")
    print(f"Señal: {wifi_quality.signal_words(st.signal)} ({st.signal}%)  ·  "
          f"Banda: {st.band or '—'}  ·  Canal: {st.channel or '—'}"
          + (f"  ·  Enlace: {st.rx_mbps} Mbps" if st.rx_mbps else ""))
    print(f"Redes vecinas: {len(st.neighbors)} ({len(st.same_channel)} en tu mismo canal)")
    tips = wifi_quality.advice(st)
    if tips:
        print("\nConsejos:")
        for tip in tips:
            print(f"  - {tip}")
    return 0


def cmd_cortes(args: argparse.Namespace, store: Store) -> int:
    network = _network(store)
    if args.check:
        print("Aviso: para comprobar Internet se envía un ping a 1.1.1.1 (Cloudflare).")
        state = monitor.check()
        print(state.text)
        notice = store.record_connectivity(network, state.status)
        if notice:
            print(notice)
        return 0
    outs = store.outages(network, limit=args.limit)
    if not outs:
        print("No hay cortes apuntados. Usa `wifiquien cortes --check` para comprobar la conexión ahora.")
        return 0
    from wifiquien.db import _minutes_between
    from wifiquien.util import ago
    rows = []
    for o in outs:
        que = "Internet" if o.scope == "internet" else "la red"
        dur = f"sigue ({ago(o.started_at)})" if o.ongoing else _minutes_between(o.started_at, o.ended_at)
        rows.append([o.started_at.replace("T", " ")[:16], que, dur])
    print(_table(rows, ["Empezó", "Qué se cortó", "Duró / sigue"]))
    return 0


def cmd_puertos_internet(args: argparse.Namespace, store: Store) -> int:
    local = detect()
    print("Preguntando al router por los puertos abiertos hacia Internet (UPnP)...")
    try:
        mappings = upnp.list_mappings(local.ip)
    except RuntimeError as exc:
        print(str(exc))
        return 1
    if not mappings:
        print("No hay puertos abiertos hacia Internet por UPnP. Bien.")
        return 0
    rows = [[str(m.external_port), m.protocol, f"{m.internal_client}:{m.internal_port}",
             m.description or ""] for m in mappings]
    print(_table(rows, ["Puerto ext.", "Prot.", "Aparato", "Descripción"]))
    risky = upnp.risky(mappings)
    if risky:
        print("\nOjo con estos puertos abiertos hacia Internet:")
        for m in risky:
            print(f"  - {m.external_port} → {m.internal_client}:{m.internal_port} ({m.description or 'sin nombre'})")
        print("Si no sabes qué programa los abrió, considera desactivar UPnP en el router.")
    return 0


def cmd_seguridad(args: argparse.Namespace, store: Store) -> int:
    network = _network(store)
    local = detect()
    devices = store.devices(network)
    if not devices:
        print("No hay dispositivos guardados. Ejecuta `wifiquien scan` primero.")
        return 0
    issues = security.check_and_record(store, network, devices)
    if not issues:
        print("Sin alertas de seguridad. Buena señal.")
    else:
        for i in issues:
            mark = "[RIESGO]" if i.level == "riesgo" else "[REVISA]"
            print(f"{mark} {i.detail}")
    return 0 if not any(i.level == "riesgo" for i in issues) else 2


def cmd_wol(args: argparse.Namespace, store: Store) -> int:
    try:
        wol.wake(args.mac)
    except (ValueError, OSError) as exc:
        print(f"No se pudo enviar: {exc}", file=sys.stderr)
        return 1
    print(f"Paquete de encendido enviado a {args.mac}. Si el equipo tiene Wake-on-LAN activado y va por "
          "cable, debería encenderse en unos segundos.")
    return 0


def cmd_informe(args: argparse.Namespace, store: Store) -> int:
    local = detect()
    network = str(local.network)
    devices = store.devices(network)
    if not devices:
        print("No hay dispositivos guardados. Ejecuta `wifiquien scan` primero.")
        return 1
    speeds = store.speeds(network, 1)
    html = report.build(network, devices, security=store.sec_alerts(network, 10), outages=store.outages(network),
                        speed=speeds[0] if speeds else None)
    if args.file.lower().endswith(".pdf"):
        try:
            report.save_pdf(html, args.file)
        except ImportError:
            print("Para el PDF hace falta PySide6:  py -m pip install PySide6", file=sys.stderr)
            return 1
    else:
        with open(args.file, "w", encoding="utf-8") as fh:
            fh.write(html)
    print(f"Informe guardado en {args.file}.")
    return 0


def _print_levels(items) -> None:
    marks = {"ok": "[ BIEN ]", "ojo": "[REVISA]", "riesgo": "[RIESGO]", "manual": "[  ??  ]"}
    for level, text in items:
        print(f"{marks.get(level, '[    ]')} {text}")


def cmd_dhcp(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import dhcp

    local = detect()
    print("Preguntando quién reparte las IPs (se envía un DHCPDISCOVER; no se acepta ninguna oferta)...")
    offers = dhcp.discover(local.ip, local.mac)
    for o in offers:
        print(f"  Servidor {o.server}: ofrece {o.offered_ip}, router {o.router}, DNS {', '.join(o.dns) or '—'}")
    from wifiquien.scanner import default_gateway

    _print_levels([dhcp.verdict(offers, default_gateway())])
    return 0


def cmd_dns(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import dns_check
    from wifiquien.scanner import default_gateway

    _print_levels(dns_check.verdict(dns_check.check(), default_gateway()))
    return 0


def cmd_velocidad(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import speedtest

    print("Test de velocidad con speed.cloudflare.com (Cloudflare verá tu IP pública). Unos 20 segundos...")
    res = speedtest.run_test(progress=None if args.json else _progress)
    store.record_speed(_network(store), res.down_mbps, res.up_mbps, res.ping_ms)
    print(f"Bajada {res.down_mbps} Mbps · Subida {res.up_mbps} Mbps · Latencia {res.ping_ms} ms")
    print(f"Tu conexión es {speedtest.speed_words(res.down_mbps)}.")
    return 0


def cmd_ipv6(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import ipv6

    info = ipv6.gather()
    print("Este equipo " + ("tiene IPv6 pública." if info.has_global else "solo tiene IPv6 de enlace local (fe80::)."))
    for a in info.own:
        print(f"  {a}")
    if info.neighbors:
        print("\nVecinos IPv6:")
        for mac, addrs in info.neighbors.items():
            print(f"  {mac}  {', '.join(addrs)}")
    return 0


def cmd_comparar(args: argparse.Namespace, store: Store) -> int:
    net = _network(store)
    old = store.scan_near(net, args.horas)
    last = store.last_scan(net)
    if not old or not last or old.id == last["id"]:
        print("Hacen falta al menos dos escaneos para comparar.")
        return 0
    d = store.diff(net, old.id, last["id"])
    print(f"Desde {old.at.replace('T', ' ')[:16]} hasta {last['at'].replace('T', ' ')[:16]}:")
    for title, items in (("Han llegado", d.added), ("Se han ido", d.removed)):
        print(f"\n{title} ({len(items)}):")
        for x in items:
            print(f"  {x.ip or '':15} {x.display_name} · {x.vendor or ''}")
    print(f"\n{d.stayed} aparatos siguen igual.")
    return 0


def cmd_alertas(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import alerts as A

    center = A.AlertCenter(store)
    net = _network(store)
    if args.revisar:
        n = center.mark_all_reviewed(net)
        print(f"{n} alerta(s) marcadas como revisadas.")
        return 0
    rows = center.list(net, only_open=not args.todas, limit=args.limit)
    if not rows:
        print("No hay alertas sin revisar." if not args.todas else "No hay alertas.")
        return 0
    print(_table([[a.at.replace("T", " ")[:16], a.severity_label, A.CATEGORIES.get(a.category, a.category),
                   a.title, "sí" if a.reviewed else "no"] for a in rows],
                 ["Cuándo", "Gravedad", "Categoría", "Alerta", "Revisada"]))
    return 0


def _recent_sec_alerts(store: Store, net: str, days: int = 7):
    from datetime import datetime, timedelta

    cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    cleared = store.get_setting(f"alerts_cleared:{net}", "")
    return [a for a in store.sec_alerts(net) if a.at >= cutoff and a.at > cleared]


def cmd_auditoria(args: argparse.Namespace, store: Store) -> int:
    """Auditoría completa por línea de comandos (solo lectura): router, DHCP, DNS y UPnP."""
    from wifiquien import audit, dhcp, dns_check, router_info, security

    local = detect()
    net = str(local.network)
    print("Auditando tu red (solo lectura, tarda unos segundos)...\n")
    facts = router_check.gather(local.ip)
    info = router_info.gather(facts.gateway, local.ip) if facts.gateway else None
    try:
        offers = dhcp.discover(local.ip, local.mac)
        dh = dhcp.verdict(offers, facts.gateway)
    except Exception as exc:  # noqa: BLE001
        dh = ("manual", str(exc))
    try:
        dn = dns_check.verdict(dns_check.check(), facts.gateway)
    except Exception as exc:  # noqa: BLE001
        dn = [("manual", str(exc))]
    try:
        risky = upnp.risky(upnp.list_mappings(local.ip))
    except Exception:  # noqa: BLE001
        risky = []
    res = audit.run(router_checks=router_check.run_checks(facts), wifi_auth=facts.wifi.auth,
                    router_model=info.summary if info else None, upnp_risky=risky, dhcp=dh, dns=dn,
                    security_alerts=_recent_sec_alerts(store, net), statuses=store.risk_statuses(net))
    store.record_audit(net, res.score, res.as_dicts())
    print(f"Puntuación: {res.score}/100 ({res.grade})\n")
    for f in res.risks:
        print(f"[{f.severity_label.upper():^11}] {f.title}: {f.detail}")
        if f.advice:
            print(f"              → {f.advice}")
    for f in res.unverified:
        print(f"[ POR MIRAR ] {f.title}: {f.advice}")
    print(f"\n{len(res.passed)} comprobaciones correctas.")
    return 0


def cmd_equipo(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import host_security

    rep = host_security.gather()
    for err in rep.errors:
        print(f"Aviso: {err}")
    for f in host_security.findings(rep):
        mark = "OK " if f.passed else f"[{f.severity}]"
        print(f"{mark} {f.title}: {f.detail}")
        if f.advice and not f.passed:
            print(f"      Qué hacer: {f.advice}")
    open_ports = sorted({x.port for x in rep.listeners if x.everywhere})
    print("Puertos en escucha para toda la red: " + (", ".join(map(str, open_ports)) or "ninguno"))
    return 0


def cmd_calidad(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import linequality

    print("Aviso: se envían 20 pings a 1.1.1.1 (Cloudflare).")
    q = linequality.measure(count=20)
    print(f"Pérdida: {q.loss_pct} % · media {q.avg_ms} ms · jitter {q.jitter_ms} ms")
    print(linequality.quality_words(q)[1])
    if args.saturacion:
        print("Prueba de saturación: se descargan datos de relleno de speed.cloudflare.com unos 10 segundos…")
        r = linequality.bufferbloat_test()
        print(f"Nota {r.grade}: en reposo {r.idle_ms} ms, con la línea llena {r.loaded_ms} ms "
              f"(+{r.increase_ms} ms). {linequality.GRADE_TEXT[r.grade]}")
    return 0


def cmd_pcap(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import pcap

    try:
        cap = pcap.read_file(args.archivo)
    except (OSError, ValueError) as exc:
        print(f"No se pudo abrir: {exc}")
        return 1
    st = cap.stats()
    print(f"{st['packets']} paquetes en {st['duration']} s. Protocolos: "
          + ", ".join(f"{p} ({n})" for p, n in st["protocols"][:8]))
    for p in cap.packets[:args.limite]:
        print(f"{p.number:>5} {p.time:>9.3f}s {p.src:>17} -> {p.dst:<17} {p.protocol:<8} {p.summary}")
    return 0


def cmd_trafico(args: argparse.Namespace, store: Store) -> int:
    import time

    from wifiquien import traffic

    local = detect()
    rc = traffic.RouterCounters(local.ip)
    a_local, a_router = traffic.read_local(local.mac, local.interface), rc.read()
    print(f"Midiendo durante {args.segundos} s (solo lectura: contadores del router por UPnP y de este equipo)...")
    time.sleep(max(1, args.segundos))
    b_local, b_router = traffic.read_local(local.mac, local.interface), rc.read()
    for name, a, b, err in [("Toda la casa (router)", a_router, b_router, rc.error),
                            ("Este equipo", a_local, b_local, None)]:
        d = traffic.delta(a, b)
        if d:
            print(f"{name}: ↓ {traffic.human_rate(d.down_bps)}  ↑ {traffic.human_rate(d.up_bps)}")
            store.record_traffic(str(local.network), traffic.INTERNET if "router" in name else traffic.LOCAL,
                                 d.rx, d.tx, d.seconds)
        else:
            print(f"{name}: sin datos" + (f" ({err})" if err else ""))
    print("El consumo de cada aparato no se mide: el router no lo ofrece por una vía estándar.")
    return 0


def cmd_subred(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import subnetting

    try:
        if args.vlsm:
            needs = []
            for item in args.vlsm:
                name, _, hosts = item.rpartition(":")
                if not hosts.isdigit():
                    raise ValueError(f"«{item}»: usa nombre:equipos, por ejemplo Ventas:28")
                needs.append((name or f"Subred {len(needs) + 1}", int(hosts)))
            plan = subnetting.vlsm(args.red, needs)
            print(f"VLSM sobre {plan.base}:")
            for r in plan.rows:
                print(f"  {r.name:<18} {r.needed:>5} equipos  {r.network}/{r.prefix:<3} "
                      f"{r.first} - {r.last}  broadcast {r.broadcast}  (caben {r.capacity})")
            print("  Libre: " + (", ".join(plan.free) or "nada"))
            return 0
        if ":" in args.red and args.red.count(".") == 0:
            i6 = subnetting.ipv6_info(args.red)
            print(f"Comprimida: {i6.compressed}")
            print(f"Expandida:  {i6.exploded}")
            print(f"Tipo:       {i6.kind}")
            if i6.network:
                print(f"Red:        {i6.network}")
            return 0
        i = subnetting.ipv4_info(args.red)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Red:          {i.network}/{i.prefix}")
    print(f"Máscara:      {i.netmask}")
    print(f"Wildcard:     {i.wildcard}")
    print(f"Broadcast:    {i.broadcast}")
    print(f"Equipos:      {i.first} - {i.last} ({i.hosts})")
    print(f"Tipo:         {i.kind} (clase histórica {i.klass})")
    print(f"IP binario:   {i.ip_bits}")
    print(f"Máscara bin.: {i.mask_bits}")
    if args.dividir:
        subs = subnetting.split(f"{i.network}/{i.prefix}", args.dividir)
        print(f"Dividida en /{args.dividir}: {len(subs)} subredes")
        for n, sub_net in enumerate(subs[:64], 1):
            print(f"  {n:>3}. {sub_net}  broadcast {sub_net.broadcast_address}")
        if len(subs) > 64:
            print(f"  … y {len(subs) - 64} más")
    return 0


def cmd_gui(args: argparse.Namespace, store: Store) -> int:
    store.close()
    from wifiquien.gui import main as gui_main

    return gui_main(minimized=args.minimized)


def _local_net() -> str | None:
    try:
        return str(detect().network)
    except Exception:  # noqa: BLE001
        return None


def cmd_ping(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import netdiag

    host = netdiag.valid_target(args.destino)
    sess = netdiag.PingSession(host, args.veces, args.intervalo)
    print(f"Ping a {host}: {sess.count} veces cada {sess.interval:g} s (Ctrl+C para parar)")
    try:
        while not sess.done:
            r = sess.step()
            if r:
                print(f"  {r.ms:g} ms" if r.ok else f"  {r.error}")
            if not sess.done:
                import time

                time.sleep(sess.interval)
    except KeyboardInterrupt:
        sess.stop()
    st = sess.stats()
    f = lambda v: "—" if v is None else f"{v:g}"  # noqa: E731
    print(f"{st.received}/{st.sent} respuestas · pérdida {st.loss_pct:g} % · min {f(st.min_ms)} / media "
          f"{f(st.avg_ms)} / max {f(st.max_ms)} ms · jitter {f(st.jitter_ms)} ms")
    return 0 if st.received else 1


def cmd_traza(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import netdiag

    res = netdiag.traceroute(netdiag.valid_target(args.destino), args.saltos)
    if res.error:
        print(res.error)
        return 1
    for h in res.hops:
        print(f"  {h.n:>2}  {h.ip or '*':<40} " + (", ".join(f"{x:g} ms" for x in h.times_ms) or "*"))
    print(f"{'Llega' if res.reached else 'No llega'} al destino en {len(res.hops)} saltos ({res.elapsed:.1f} s)")
    return 0 if res.reached else 1


def cmd_resolver(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import netdiag
    import ipaddress

    q = netdiag.valid_target(args.nombre)
    try:
        ipaddress.ip_address(q)
        r = netdiag.reverse(q)
    except ValueError:
        r = netdiag.resolve(q)
    print(f"{r.query}: " + (", ".join(r.answers) if r.answers else r.error) + f" ({r.elapsed * 1000:.0f} ms)")
    return 0 if r.answers else 1


def cmd_tcp(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import netdiag

    try:
        r = netdiag.tcp_check(args.ip, args.puerto, _local_net())
    except netdiag.OutOfScope as exc:
        print(exc)
        return 2
    print(f"{r.target}:{r.port} → {r.state}" + (f" {r.ms:g} ms" if r.ms is not None else "")
          + (f" · {r.error}" if r.error else ""))
    return 0 if r.state == "abierto" else 1


def cmd_agente(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import messenger, paths, secret

    ok = secret.available()
    state = messenger.AgentState(paths.data_dir() / "agente.json", secret.protect if ok else None,
                                 secret.unprotect if ok else None)
    if args.revocar:
        state.revoke(args.revocar)
        print("Revocado.")
        return 0
    if args.lista:
        for sid, s in state.senders.items():
            print(f"{sid}  {s['name']}")
        for m in state.inbox[-20:]:
            print(f"{m['at']} · {m.get('sender_name', '')} · {m['kind']} · {m.get('title') or m.get('text', '')}")
        return 0

    def show(rec: dict) -> None:
        print(f"\n[{rec['at']}] {messenger.KINDS.get(rec['kind'], rec['kind'])} de {rec['sender_name']}: "
              f"{rec.get('title') or ''} {rec.get('text') or ''}" + (f" (cuándo: {rec['when']})" if rec.get("when")
                                                                      else ""))
        if rec["kind"] == messenger.KIND_AUTH:
            ans = input("¿Lo autorizas? [s/N] ").strip().lower()
            state.answer(rec["id"], ans in ("s", "si", "sí", "y", "yes"))

    agent = messenger.Agent(state, args.nombre or "WifiQuién", on_message=show)
    port = agent.start(args.escucha, args.puerto)
    print(f"Agente WifiQuién escuchando en el puerto {port} (solo acepta peticiones de la red local).")
    if not args.sin_codigo:
        print(f"Código de emparejamiento: {agent.start_pairing()} (vale 5 minutos y una sola vez)")
    print("Ctrl+C para parar. Usa --lista para ver remitentes y --revocar ID para quitar uno.")
    try:
        import time

        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        agent.stop()
    return 0


def cmd_actualizar(args: argparse.Namespace, store: Store) -> int:
    from wifiquien import paths, updater

    mode = updater.install_mode()
    rel = updater.latest()
    if not rel.newer:
        print(f"Tienes la última versión ({rel.version}).")
        return 0
    print(f"Hay una versión nueva: {rel.version}.")
    if mode != "instalada":
        print(updater.manual_steps(mode))
        return 0
    if not args.si and input("¿Descargar e instalar ahora? [s/N] ").strip().lower() not in ("s", "si", "sí"):
        return 0
    _rel, path = updater.prepare(paths.data_dir() / "actualizaciones",
                                 progress=lambda d, n: print(f"\r  {d // 1_000_000} MB", end=""))
    print("\nSHA256 verificado. Lanzando el instalador…")
    updater.launch_installer(path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wifiquien", description=f"{APP_NAME}: mira quién está en tu wifi.")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    p.add_argument("--db", help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("scan", help="Escanea tu red (por defecto)")
    s.add_argument("--json", action="store_true", help="Salida en JSON")
    s.set_defaults(func=cmd_scan)

    sub.add_parser("devices", help="Lista los dispositivos guardados").set_defaults(func=cmd_devices)

    r = sub.add_parser("rename", help="Pone nombre a un dispositivo")
    r.add_argument("device", help="IP o MAC")
    r.add_argument("name", nargs="+")
    r.set_defaults(func=cmd_rename)

    k = sub.add_parser("known", help="Marca un dispositivo como conocido")
    k.add_argument("device", help="IP o MAC")
    k.add_argument("--unset", action="store_true", help="Marcarlo como desconocido")
    k.set_defaults(func=cmd_known)

    pt = sub.add_parser("ports", help="Revisa los puertos comunes de un equipo de tu red")
    pt.add_argument("ip")
    pt.set_defaults(func=cmd_ports)

    e = sub.add_parser("export", help="Exporta los dispositivos a CSV")
    e.add_argument("file")
    e.set_defaults(func=cmd_export)

    sub.add_parser("update-oui", help="Descarga la base de fabricantes del IEEE").set_defaults(func=cmd_update_oui)
    sub.add_parser("router", help="Revisa la seguridad de tu router").set_defaults(func=cmd_router)
    h = sub.add_parser("history", help="Historial de aparatos que entran y salen")
    h.add_argument("--limit", type=int, default=30)
    h.set_defaults(func=cmd_history)

    sub.add_parser("wifi", help="Calidad del wifi: señal, banda, canal y redes vecinas").set_defaults(func=cmd_wifi)
    c = sub.add_parser("cortes", help="Cortes de Internet y de la red")
    c.add_argument("--check", action="store_true", help="Comprobar la conexión ahora (hace ping a 1.1.1.1)")
    c.add_argument("--limit", type=int, default=30)
    c.set_defaults(func=cmd_cortes)
    sub.add_parser("puertos-internet",
                   help="Puertos que tus aparatos han abierto hacia Internet (UPnP)").set_defaults(func=cmd_puertos_internet)
    sub.add_parser("seguridad",
                   help="Busca señales de suplantación del router y MAC duplicadas").set_defaults(func=cmd_seguridad)
    w = sub.add_parser("wol", help="Enciende un equipo de tu red (Wake-on-LAN)")
    w.add_argument("mac", help="MAC del equipo a despertar")
    w.set_defaults(func=cmd_wol)
    inf = sub.add_parser("informe", help="Guarda un informe de tu red (.html o .pdf)")
    inf.add_argument("file", help="Archivo .html o .pdf a crear")
    inf.set_defaults(func=cmd_informe)
    sub.add_parser("dhcp", help="¿Hay más de un servidor DHCP en tu red?").set_defaults(func=cmd_dhcp)
    sub.add_parser("dns", help="Comprueba tu DNS (servidores, secuestro, redirección de errores)").set_defaults(func=cmd_dns)
    v = sub.add_parser("velocidad", help="Test de velocidad (usa speed.cloudflare.com)")
    v.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    v.set_defaults(func=cmd_velocidad)
    sub.add_parser("ipv6", help="Direcciones IPv6 de este equipo y vecinos").set_defaults(func=cmd_ipv6)
    cp = sub.add_parser("comparar", help="Quién ha llegado y quién se ha ido desde hace X horas")
    cp.add_argument("--horas", type=float, default=24)
    cp.set_defaults(func=cmd_comparar)
    al = sub.add_parser("alertas", help="Alertas sin revisar del detector de intrusos y de seguridad")
    al.add_argument("--todas", action="store_true", help="Incluir las ya revisadas")
    al.add_argument("--revisar", action="store_true", help="Marcar todas como revisadas")
    al.add_argument("--limit", type=int, default=50)
    al.set_defaults(func=cmd_alertas)
    sub.add_parser("auditoria", help="Auditoría de seguridad con puntuación (solo lectura)").set_defaults(func=cmd_auditoria)
    tr = sub.add_parser("trafico", help="Velocidad actual de Internet (router) y de este equipo")
    tr.add_argument("--segundos", type=int, default=10)
    tr.set_defaults(func=cmd_trafico)
    sub.add_parser("equipo", help="Seguridad de este equipo: cortafuegos, puertos en escucha y carpetas "
                                  "compartidas").set_defaults(func=cmd_equipo)
    lq = sub.add_parser("calidad", help="Pérdida de paquetes y jitter (pings a 1.1.1.1)")
    lq.add_argument("--saturacion", action="store_true", help="Además, prueba de saturación (bufferbloat)")
    lq.set_defaults(func=cmd_calidad)
    pc = sub.add_parser("pcap", help="Explica en español una captura de Wireshark (.pcap/.pcapng)")
    pc.add_argument("archivo")
    pc.add_argument("--limite", type=int, default=30, help="Paquetes a mostrar (por defecto 30)")
    pc.set_defaults(func=cmd_pcap)
    sn = sub.add_parser("subred", help="Calculadora de subredes (IPv4/IPv6) y VLSM, sin tocar la red")
    sn.add_argument("red", help="192.168.1.130/26, 10.0.0.0 255.255.0.0 entre comillas o una IPv6")
    sn.add_argument("--dividir", type=int, metavar="PREFIJO", help="Divide la red en subredes de ese prefijo")
    sn.add_argument("--vlsm", nargs="+", metavar="NOMBRE:EQUIPOS", help="Reparte la red con VLSM")
    sn.set_defaults(func=cmd_subred)
    pg = sub.add_parser("ping", help="Ping (una vez o continuo) con pérdida, latencia y jitter")
    pg.add_argument("destino")
    pg.add_argument("--veces", type=int, default=4, help="De 1 a 500 (por defecto 4)")
    pg.add_argument("--intervalo", type=float, default=1.0, help="Segundos entre pings, de 0,5 a 60")
    pg.set_defaults(func=cmd_ping)
    tz = sub.add_parser("traza", help="Traceroute: saltos hasta un destino")
    tz.add_argument("destino")
    tz.add_argument("--saltos", type=int, default=15, help="Máximo de saltos (hasta 30)")
    tz.set_defaults(func=cmd_traza)
    rs = sub.add_parser("resolver", help="Resolución DNS de un nombre o nombre de una IP")
    rs.add_argument("nombre")
    rs.set_defaults(func=cmd_resolver)
    tc = sub.add_parser("tcp", help="Prueba de conexión TCP a un aparato de tu red")
    tc.add_argument("ip")
    tc.add_argument("puerto", type=int)
    tc.set_defaults(func=cmd_tcp)
    ag = sub.add_parser("agente", help="Recibir avisos de otros equipos WifiQuién de tu red (voluntario)")
    ag.add_argument("--nombre", help="Nombre con el que te ven")
    ag.add_argument("--puerto", type=int, default=8791)
    ag.add_argument("--escucha", default="0.0.0.0", help="Dirección local donde escuchar")
    ag.add_argument("--sin-codigo", action="store_true", help="No mostrar código de emparejamiento")
    ag.add_argument("--lista", action="store_true", help="Ver remitentes emparejados y últimos avisos")
    ag.add_argument("--revocar", metavar="ID", help="Quitar un remitente")
    ag.set_defaults(func=cmd_agente)
    up = sub.add_parser("actualizar", help="Buscar e instalar la última versión (verifica SHA256)")
    up.add_argument("--si", action="store_true", help="No preguntar antes de instalar")
    up.set_defaults(func=cmd_actualizar)
    g = sub.add_parser("gui", help="Abre la ventana")
    g.add_argument("--minimized", action="store_true", help="Arrancar en la bandeja del sistema")
    g.set_defaults(func=cmd_gui)
    return p


def main(argv: list[str] | None = None) -> int:
    _setup_console()
    args = build_parser().parse_args(argv)
    if not getattr(args, "func", None):
        rest = argv if argv is not None else sys.argv[1:]
        args = build_parser().parse_args(["scan", *rest])
    store = Store(args.db)
    try:
        if args.func is not cmd_update_oui:
            _first_run_notice(store)
        return args.func(args, store)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelado.")
        return 130
    finally:
        try:
            store.close()
        except Exception:
            pass
