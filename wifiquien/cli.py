"""Línea de comandos de WifiQuién."""

from __future__ import annotations

import argparse
import json
import sys

from wifiquien import APP_NAME, __version__, classify, oui, router_check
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


def cmd_gui(args: argparse.Namespace, store: Store) -> int:
    store.close()
    from wifiquien.gui import main as gui_main

    return gui_main(minimized=args.minimized)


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
