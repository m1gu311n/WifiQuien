"""Bloqueos programados: horarios por aparato y bloqueos temporales.

Dónde se cumplen (dicho con honestidad en la interfaz):
- Con WifiQuién Gateway: el horario se guarda EN EL GATEWAY y lo cumple él, aunque WifiQuién esté cerrado
  o este PC apagado.
- Con un router con control automático (p. ej. OpenWrt): lo ejecuta WifiQuién cada minuto mientras está
  abierto. Al volver a abrirlo recupera el estado correcto (pone o quita según la hora). Si WifiQuién está
  cerrado al acabar la franja, el aparato sigue bloqueado hasta que se abra.
- Con un router solo guiado (ZTE…): WifiQuién avisa cuando toca ponerlo o quitarlo, y el usuario lo hace en
  el panel. No se marca como bloqueado hasta que se confirma y se verifica.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from wifiquien import access
from wifiquien.routers import ACCESS, REMOTE_SCHEDULES, SCOPE_LABEL
from wifiquien_gateway import timewin

ON_GATEWAY = "en_gateway"
APPLIED, REMOVED = "aplicado", "retirado"
ASKED_ON, ASKED_OFF = "aviso_poner", "aviso_quitar"
FAILED = "fallido"


@dataclass
class Notice:
    level: str        # info | ojo | error
    text: str
    mac: str = ""


def where_enforced(adapter) -> str:
    if adapter.supports(REMOTE_SCHEDULES):
        return "Lo cumple el gateway, aunque WifiQuién esté cerrado."
    if adapter.supports(ACCESS):
        return ("Lo aplica WifiQuién mientras está abierto; al abrirlo recupera el estado correcto. Si está "
                "cerrado al acabar la franja, el bloqueo sigue hasta que lo abras.")
    return "Tu router no se puede controlar desde aquí: WifiQuién te avisará para que lo hagas en su panel."


def create(store, network: str, adapter, mac: str, name: str, scope: str, start: str, end: str, days: str = "",
           date_from: str | None = None, date_to: str | None = None) -> int:
    """Valida y guarda un horario. Con gateway, además lo envía para que lo cumpla él."""
    mac = access.normalize_mac(mac)
    if not mac:
        raise ValueError("MAC no válida")
    timewin.validate(start, end, days, date_from, date_to)
    allowed = adapter.scopes() | adapter.guided_scopes()
    if scope not in allowed:
        raise ValueError(f"«{SCOPE_LABEL.get(scope, scope)}» no está disponible con este router.")
    sid = store.add_schedule(network, mac, name, scope, start, end, days, date_from, date_to)
    if adapter.supports(REMOTE_SCHEDULES):
        try:
            adapter.client.add_schedule(mac, scope, start, end, days, date_from, date_to, name)
            store.set_schedule_action(sid, ON_GATEWAY)
        except Exception as exc:  # noqa: BLE001
            store.set_schedule_action(sid, FAILED)
            raise RuntimeError(f"Guardado aquí, pero el gateway no lo aceptó: {exc}") from exc
    return sid


def tick(store, network: str, adapter, now: datetime | None = None) -> list[Notice]:
    """Se llama cada minuto (y al abrir la app). Devuelve avisos para mostrar."""
    now = now or datetime.now()
    out: list[Notice] = []
    # 1) bloqueos temporales vencidos
    for r in access.expired(store, network, now):
        if r["status"] == access.REMOVING:
            continue
        try:
            done = access.request_unblock(store, network, r["mac"], adapter)
        except Exception as exc:  # noqa: BLE001
            out.append(Notice("error", f"No se pudo retirar el bloqueo temporal de {r['name']}: {exc}", r["mac"]))
            continue
        out.append(Notice("info" if done else "ojo",
                          f"Ha terminado el bloqueo temporal de {r['name'] or r['mac']}."
                          + ("" if done else " Quítalo en el panel del router."), r["mac"]))
    # 2) horarios
    if adapter.supports(REMOTE_SCHEDULES):
        return out            # los cumple el gateway
    for s in store.schedules(network):
        if not s["enabled"]:
            continue
        try:
            want = timewin.active(s["start_time"], s["end_time"], s["days"], now, s["date_from"], s["date_to"])
        except ValueError:
            continue
        last = s["last_action"]
        label = s["name"] or s["mac"]
        if adapter.supports(ACCESS):
            if want and last != APPLIED:
                try:
                    if s["kind"] == adapter.default_scope:
                        adapter.block(s["mac"])
                    else:
                        adapter.block(s["mac"], s["kind"])
                    ok = s["mac"] in {access.normalize_mac(m) for m in adapter.blocked()}
                except Exception as exc:  # noqa: BLE001
                    ok, err = False, str(exc)
                else:
                    err = "la regla no aparece en el router"
                store.set_schedule_action(s["id"], APPLIED if ok else FAILED)
                store.log_access(network, s["mac"], label, "horario_inicio", "aplicado" if ok else "error",
                                 f"[{s['kind']}] " + ("Franja empezada." if ok else err))
                out.append(Notice("info" if ok else "error",
                                  f"Horario «{label}»: " + ("bloqueo aplicado y comprobado." if ok
                                                           else f"no se pudo aplicar ({err})."), s["mac"]))
            elif not want and last in (APPLIED, FAILED):
                try:
                    adapter.unblock(s["mac"])
                    ok = s["mac"] not in {access.normalize_mac(m) for m in adapter.blocked()}
                except Exception:  # noqa: BLE001
                    ok = False
                store.set_schedule_action(s["id"], REMOVED if ok else FAILED)
                store.log_access(network, s["mac"], label, "horario_fin", "retirado" if ok else "error",
                                 "Franja terminada.")
                out.append(Notice("info" if ok else "error",
                                  f"Horario «{label}»: " + ("bloqueo retirado." if ok else "no se pudo retirar."),
                                  s["mac"]))
        else:
            if want and last != ASKED_ON:
                store.set_schedule_action(s["id"], ASKED_ON)
                out.append(Notice("ojo", f"Empieza el horario «{label}»: bloquea {s['mac']} en el panel del "
                                         "router (WifiQuién no puede hacerlo en tu modelo).", s["mac"]))
            elif not want and last == ASKED_ON:
                store.set_schedule_action(s["id"], ASKED_OFF)
                out.append(Notice("ojo", f"Termina el horario «{label}»: quita el bloqueo de {s['mac']} en el "
                                         "panel del router.", s["mac"]))
    return out


def describe(row, now: datetime | None = None) -> str:
    now = now or datetime.now()
    days = row["days"] or "todos los días"
    try:
        on = timewin.active(row["start_time"], row["end_time"], row["days"], now, row["date_from"], row["date_to"])
        nxt = timewin.next_change(row["start_time"], row["end_time"], row["days"], now, row["date_from"],
                                  row["date_to"])
    except ValueError:
        return "Horario no válido"
    state = "activo ahora" if on else "inactivo"
    return (f"{row['start_time']}–{row['end_time']} ({days}) · {state}"
            + (f" · cambia {nxt.strftime('%a %H:%M')}" if nxt else ""))
