"""Uso:
  python -m wifiquien_gateway init   [--state-dir DIR] [--protect MAC ...]
  python -m wifiquien_gateway serve  [--state-dir DIR] [--listen IP] [--port N] [--backend nftables|simulacion]
                                     [--lan-if IFACE] [--dnsmasq-file RUTA]
  python -m wifiquien_gateway check  [--backend …]
  python -m wifiquien_gateway token  [--state-dir DIR]
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
from pathlib import Path

from wifiquien_gateway import __version__
from wifiquien_gateway.backends import BACKENDS, NetConfig
from wifiquien_gateway.server import Gateway, load_or_create_token, serve
from wifiquien_gateway.state import State, norm_mac

DEFAULT_DIR = "/var/lib/wifiquien-gateway" if sys.platform.startswith("linux") else str(
    Path.home() / ".wifiquien-gateway")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wifiquien-gateway", description=f"WifiQuién Gateway {__version__}")
    ap.add_argument("command", choices=["init", "serve", "check", "token"])
    ap.add_argument("--state-dir", default=DEFAULT_DIR)
    ap.add_argument("--listen", default="127.0.0.1", help="IP en la que escuchar (la de la LAN del gateway)")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--backend", choices=sorted(BACKENDS), default="nftables")
    ap.add_argument("--lan-if", default="")
    ap.add_argument("--dnsmasq-file", default="")
    ap.add_argument("--protect", nargs="*", default=[], help="MAC que nunca se pueden bloquear")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    state_dir = Path(args.state_dir)
    cfg = NetConfig(lan_if=args.lan_if, dnsmasq_file=args.dnsmasq_file)
    backend = BACKENDS[args.backend](cfg)

    if args.command == "init":
        st = State(state_dir / "estado.json")
        st.protected |= {norm_mac(m) for m in args.protect}
        st.save()
        load_or_create_token(state_dir)
        print(f"Estado en {state_dir}. Token guardado en {state_dir / 'token'} (cópialo en WifiQuién).")
        return 0
    if args.command == "token":
        print(load_or_create_token(state_dir))
        return 0
    if args.command == "check":
        problems = backend.check()
        for p in problems:
            print("✗", p)
        print("Listo." if not problems else "Corrige lo anterior antes de usar el gateway.")
        return 1 if problems else 0

    problems = backend.check()
    for p in problems:
        logging.warning(p)
    st = State(state_dir / "estado.json")
    gw = Gateway(st, backend)
    gw.accounting_problem = backend.setup_accounting()
    if gw.accounting_problem:
        logging.warning(gw.accounting_problem)
    gw.reconcile(force=True)          # reaplica lo guardado al arrancar
    threading.Thread(target=gw.loop, daemon=True).start()
    httpd = serve(gw, load_or_create_token(state_dir), args.listen, args.port)
    logging.info("Escuchando en http://%s:%s (backend %s)", args.listen, args.port, backend.name)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        gw.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
