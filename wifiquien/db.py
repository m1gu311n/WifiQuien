"""Guarda dispositivos conocidos e historial en SQLite, en el propio equipo.

Nada sale del ordenador: no hay servidor ni telemetría.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from wifiquien import oui
from wifiquien.classify import classify
from wifiquien.classify import label as type_label
from wifiquien.paths import data_dir
from wifiquien.scanner import Device

SCHEMA_VERSION = 4

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS devices (
    key TEXT NOT NULL,
    network TEXT NOT NULL,
    mac TEXT,
    ip TEXT,
    hostname TEXT,
    vendor TEXT,
    alias TEXT,
    known INTEGER NOT NULL DEFAULT 0,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    is_gateway INTEGER NOT NULL DEFAULT 0,
    is_self INTEGER NOT NULL DEFAULT 0,
    auto_type TEXT,
    user_type TEXT,
    open_ports TEXT,
    ports_checked_at TEXT,
    PRIMARY KEY (key, network)
);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    device_count INTEGER NOT NULL,
    new_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS scan_devices (
    scan_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    PRIMARY KEY (scan_id, key)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    key TEXT NOT NULL,
    kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    scope TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT
);
CREATE TABLE IF NOT EXISTS sec_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS latency (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    router_ms REAL,
    internet_ms REAL
);
CREATE INDEX IF NOT EXISTS latency_net_at ON latency(network, at);
CREATE TABLE IF NOT EXISTS speedtests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    down_mbps REAL,
    up_mbps REAL,
    ping_ms REAL
);
"""

# Columnas añadidas en la 0.3.0 (se crean solas en bases de datos antiguas)
EXTRA_COLUMNS = {
    "devices": [("notes", "TEXT"), ("room", "TEXT"), ("watch", "INTEGER NOT NULL DEFAULT 0")],
    "events": [("detail", "TEXT")],
}

# Tipos de evento del historial
NEW, JOINED, LEFT, PORTS = "nuevo", "entra", "sale", "puertos"


def default_path() -> Path:
    return data_dir() / "wifiquien.db"


@dataclass
class StoredDevice:
    key: str
    network: str
    mac: str | None
    ip: str | None
    hostname: str | None
    vendor: str | None
    alias: str | None
    known: bool
    first_seen: str
    last_seen: str
    is_gateway: bool = False
    is_self: bool = False
    auto_type: str | None = None
    user_type: str | None = None
    open_ports: list[int] | None = None
    ports_checked_at: str | None = None
    notes: str | None = None
    room: str | None = None
    watch: bool = False
    is_new: bool = False
    online: bool = False
    ipv6: list[str] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        return self.alias or self.hostname or "Sin nombre"

    @property
    def device_type(self) -> str:
        return self.user_type or self.auto_type or "desconocido"

    @property
    def private_mac(self) -> bool:
        return oui.is_private_mac(self.mac)

    @property
    def seen_ago(self) -> str:
        from wifiquien.util import ago

        return ago(self.last_seen)

    @property
    def is_camera(self) -> bool:
        return self.device_type == "camara"


@dataclass
class Event:
    at: str
    kind: str
    key: str
    name: str
    ip: str | None = None
    device_type: str = "desconocido"
    detail: str | None = None


@dataclass
class ScanInfo:
    id: int
    at: str
    device_count: int
    new_count: int


@dataclass
class ScanDiff:
    added: list[StoredDevice]
    removed: list[StoredDevice]
    stayed: int


@dataclass
class Presence:
    device: StoredDevice
    at_home: bool
    since: str | None   # cuándo llegó (si está) o cuándo se fue (si no)


@dataclass
class LatencySample:
    at: str
    router_ms: float | None
    internet_ms: float | None


@dataclass
class SpeedResult:
    at: str
    down_mbps: float | None
    up_mbps: float | None
    ping_ms: float | None


@dataclass
class Outage:
    scope: str          # "internet" o "red"
    started_at: str
    ended_at: str | None

    @property
    def ongoing(self) -> bool:
        return self.ended_at is None


@dataclass
class SecAlert:
    at: str
    kind: str
    detail: str


@dataclass
class ScanResult:
    devices: list[StoredDevice]
    new: list[StoredDevice] = field(default_factory=list)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _minutes_between(start_iso: str, end_iso: str) -> str:
    try:
        delta = datetime.fromisoformat(end_iso) - datetime.fromisoformat(start_iso)
    except ValueError:
        return "un rato"
    secs = int(delta.total_seconds())
    if secs < 60:
        return f"{secs} segundos"
    if secs < 3600:
        return f"{secs // 60} minutos"
    return f"{secs // 3600} h {secs % 3600 // 60} min"


class Store:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_path()
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self._migrate()

    def close(self) -> None:
        self.conn.close()

    def _migrate(self) -> None:
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(devices)")}
        if cols and "auto_type" not in cols:
            # Versión 0.0.1: la clave primaria era solo la MAC. La pasamos a (MAC, red).
            with self.conn:
                self.conn.execute("ALTER TABLE devices RENAME TO devices_v1")
                self.conn.executescript(SCHEMA)
                self.conn.execute(
                    "INSERT OR IGNORE INTO devices(key, network, mac, ip, hostname, vendor, alias, known, "
                    "first_seen, last_seen, is_self, is_gateway) "
                    "SELECT key, network, mac, ip, hostname, vendor, alias, known, first_seen, last_seen, "
                    "alias='Este equipo', alias='Router' FROM devices_v1"
                )
                self.conn.execute("DROP TABLE devices_v1")
                for r in self.conn.execute("SELECT * FROM devices").fetchall():
                    self.conn.execute(
                        "UPDATE devices SET auto_type=? WHERE key=? AND network=?",
                        (classify(r["vendor"], r["hostname"], r["mac"], None,
                                  bool(r["is_gateway"]), bool(r["is_self"])), r["key"], r["network"]),
                    )
        else:
            self.conn.executescript(SCHEMA)
        with self.conn:
            for table, columns in EXTRA_COLUMNS.items():
                have = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
                for name, decl in columns:
                    if name not in have:
                        self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        self.set_setting("schema_version", str(SCHEMA_VERSION))

    # --- ajustes -------------------------------------------------------------
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    # --- escaneos ------------------------------------------------------------
    def _merge_private(self, network: str, d: Device) -> bool:
        """Un móvil puede cambiar de MAC privada. Si ya conocemos uno con el mismo nombre
        y también con MAC privada, es el mismo aparato: actualizamos su MAC en lugar de
        darlo por nuevo."""
        if not (d.private_mac and d.hostname):
            return False
        row = self.conn.execute(
            "SELECT key, mac FROM devices WHERE network=? AND LOWER(hostname)=LOWER(?) AND key<>?",
            (network, d.hostname, d.key),
        ).fetchone()
        if not row or not oui.is_private_mac(row["mac"]):
            return False
        self.conn.execute(
            "UPDATE devices SET key=?, mac=? WHERE key=? AND network=?",
            (d.key, d.mac, row["key"], network),
        )
        self.conn.execute("UPDATE events SET key=? WHERE key=? AND network=?", (d.key, row["key"], network))
        return True

    def record_scan(self, network: str, devices: list[Device]) -> list[StoredDevice]:
        """Guarda el resultado de un escaneo y devuelve los dispositivos con la marca de 'nuevo'.

        Un dispositivo es nuevo si nunca se había visto en esta red. El primer escaneo
        de una red no marca nada como nuevo: todo lo que hay es el punto de partida.
        """
        now = _now()
        prev = self.conn.execute(
            "SELECT id FROM scans WHERE network=? ORDER BY id DESC LIMIT 1", (network,)
        ).fetchone()
        first_scan = prev is None
        prev_online = set() if first_scan else {
            r["key"] for r in self.conn.execute("SELECT key FROM scan_devices WHERE scan_id=?", (prev["id"],))
        }
        new_keys: set[str] = set()
        with self.conn:
            for d in devices:
                exists = self.conn.execute(
                    "SELECT open_ports FROM devices WHERE key=? AND network=?", (d.key, network)
                ).fetchone()
                if not exists and self._merge_private(network, d):
                    exists = self.conn.execute(
                        "SELECT open_ports FROM devices WHERE key=? AND network=?", (d.key, network)
                    ).fetchone()
                if exists:
                    ports = json.loads(exists["open_ports"]) if exists["open_ports"] else None
                    auto = classify(d.vendor, d.hostname, d.mac, ports, d.is_gateway, d.is_self)
                    self.conn.execute(
                        "UPDATE devices SET ip=?, mac=?, hostname=COALESCE(?, hostname), vendor=?, last_seen=?, "
                        "is_gateway=?, is_self=?, auto_type=? WHERE key=? AND network=?",
                        (d.ip, d.mac, d.hostname, d.vendor, now, int(d.is_gateway), int(d.is_self),
                         auto, d.key, network),
                    )
                else:
                    known = 1 if (first_scan or d.is_self) else 0
                    self.conn.execute(
                        "INSERT INTO devices(key, network, mac, ip, hostname, vendor, alias, known, first_seen, "
                        "last_seen, is_gateway, is_self, auto_type) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (d.key, network, d.mac, d.ip, d.hostname, d.vendor,
                         "Este equipo" if d.is_self else ("Router" if d.is_gateway else None),
                         known, now, now, int(d.is_gateway), int(d.is_self), d.auto_type),
                    )
                    if not first_scan and not d.is_self:
                        new_keys.add(d.key)

            cur = self.conn.execute(
                "INSERT INTO scans(network, at, device_count, new_count) VALUES(?,?,?,?)",
                (network, now, len(devices), len(new_keys)),
            )
            online = {d.key for d in devices}
            self.conn.executemany(
                "INSERT OR IGNORE INTO scan_devices(scan_id, key) VALUES(?, ?)",
                [(cur.lastrowid, k) for k in online],
            )
            if not first_scan:
                events = [(network, now, k, NEW) for k in new_keys]
                if prev_online:  # los escaneos de la 0.0.1 no guardaban quién estaba
                    events += [(network, now, k, JOINED) for k in online - prev_online - new_keys]
                    events += [(network, now, k, LEFT) for k in prev_online - online]
                self.conn.executemany(
                    "INSERT INTO events(network, at, key, kind) VALUES(?,?,?,?)", events
                )

        result = [s for s in self.devices(network) if s.key in online]
        for s in result:
            s.online = True
            s.is_new = s.key in new_keys
        return result

    def last_scan(self, network: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM scans WHERE network=? ORDER BY id DESC LIMIT 1", (network,)
        ).fetchone()

    def events(self, network: str, limit: int = 200) -> list[Event]:
        rows = self.conn.execute(
            "SELECT e.at, e.kind, e.key, e.detail, d.alias, d.hostname, d.ip, d.user_type, d.auto_type "
            "FROM events e LEFT JOIN devices d ON d.key=e.key AND d.network=e.network "
            "WHERE e.network=? ORDER BY e.id DESC LIMIT ?",
            (network, limit),
        ).fetchall()
        return [
            Event(at=r["at"], kind=r["kind"], key=r["key"],
                  name=r["alias"] or r["hostname"] or "Sin nombre", ip=r["ip"],
                  device_type=r["user_type"] or r["auto_type"] or "desconocido", detail=r["detail"])
            for r in rows
        ]

    # --- comparar escaneos ---------------------------------------------------
    def scans(self, network: str, limit: int = 100) -> list[ScanInfo]:
        rows = self.conn.execute(
            f"SELECT id, at, device_count, new_count FROM scans WHERE network=? AND {self._HAS_MEMBERS} "
            "ORDER BY id DESC LIMIT ?",
            (network, limit),
        ).fetchall()
        return [ScanInfo(r["id"], r["at"], r["device_count"], r["new_count"]) for r in rows]

    # los escaneos de la 0.0.1 no guardaban quién estaba: no sirven para comparar
    _HAS_MEMBERS = "EXISTS (SELECT 1 FROM scan_devices sd WHERE sd.scan_id=scans.id)"

    def scan_near(self, network: str, hours_ago: float) -> ScanInfo | None:
        """El escaneo más cercano a hace `hours_ago` horas (para «qué ha cambiado desde ayer»)."""
        from datetime import timedelta

        target = (datetime.now() - timedelta(hours=hours_ago)).isoformat(timespec="seconds")
        r = self.conn.execute(
            f"SELECT id, at, device_count, new_count FROM scans WHERE network=? AND at<=? AND {self._HAS_MEMBERS} "
            "ORDER BY at DESC LIMIT 1", (network, target),
        ).fetchone()
        if not r:
            r = self.conn.execute(
                f"SELECT id, at, device_count, new_count FROM scans WHERE network=? AND {self._HAS_MEMBERS} "
                "ORDER BY id ASC LIMIT 1", (network,),
            ).fetchone()
        return ScanInfo(r["id"], r["at"], r["device_count"], r["new_count"]) if r else None

    def _scan_keys(self, scan_id: int) -> set[str]:
        return {r["key"] for r in self.conn.execute("SELECT key FROM scan_devices WHERE scan_id=?", (scan_id,))}

    def diff(self, network: str, old_scan: int, new_scan: int) -> ScanDiff:
        old, new = self._scan_keys(old_scan), self._scan_keys(new_scan)
        by_key = {d.key: d for d in self.devices(network)}
        added = [by_key[k] for k in new - old if k in by_key]
        removed = [by_key[k] for k in old - new if k in by_key]
        return ScanDiff(added=added, removed=removed, stayed=len(old & new))

    # --- presencia -----------------------------------------------------------
    def presence(self, network: str) -> list[Presence]:
        """Aparatos vigilados (normalmente móviles): si están ahora y desde cuándo."""
        last = self.last_scan(network)
        online = self._scan_keys(last["id"]) if last else set()
        out = []
        for d in self.devices(network):
            if not d.watch:
                continue
            here = d.key in online
            kinds = (JOINED, NEW) if here else (LEFT,)
            row = self.conn.execute(
                f"SELECT at FROM events WHERE network=? AND key=? AND kind IN ({','.join('?' * len(kinds))}) "
                "ORDER BY id DESC LIMIT 1", (network, d.key, *kinds),
            ).fetchone()
            since = row["at"] if row else (d.first_seen if here else d.last_seen)
            out.append(Presence(device=d, at_home=here, since=since))
        out.sort(key=lambda p: (not p.at_home, p.device.display_name.lower()))
        return out

    # --- latencia ------------------------------------------------------------
    def record_latency(self, network: str, router_ms: float | None, internet_ms: float | None,
                       keep_days: int = 7) -> None:
        from datetime import timedelta

        cutoff = (datetime.now() - timedelta(days=keep_days)).isoformat(timespec="seconds")
        with self.conn:
            self.conn.execute(
                "INSERT INTO latency(network, at, router_ms, internet_ms) VALUES(?,?,?,?)",
                (network, _now(), router_ms, internet_ms),
            )
            self.conn.execute("DELETE FROM latency WHERE at<?", (cutoff,))

    def latency(self, network: str, hours: float = 24) -> list[LatencySample]:
        from datetime import timedelta

        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        rows = self.conn.execute(
            "SELECT at, router_ms, internet_ms FROM latency WHERE network=? AND at>=? ORDER BY at",
            (network, since),
        ).fetchall()
        return [LatencySample(r["at"], r["router_ms"], r["internet_ms"]) for r in rows]

    # --- test de velocidad ---------------------------------------------------
    def record_speed(self, network: str, down: float | None, up: float | None, ping: float | None) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO speedtests(network, at, down_mbps, up_mbps, ping_ms) VALUES(?,?,?,?,?)",
                (network, _now(), down, up, ping),
            )

    def speeds(self, network: str, limit: int = 30) -> list[SpeedResult]:
        rows = self.conn.execute(
            "SELECT at, down_mbps, up_mbps, ping_ms FROM speedtests WHERE network=? ORDER BY id DESC LIMIT ?",
            (network, limit),
        ).fetchall()
        return [SpeedResult(r["at"], r["down_mbps"], r["up_mbps"], r["ping_ms"]) for r in rows]

    # --- cortes de conexión --------------------------------------------------
    def record_connectivity(self, network: str, status: str) -> str | None:
        """Guarda un corte cuando empieza y lo cierra cuando vuelve. `status` es monitor.OK/NO_INTERNET/NO_RED.

        Devuelve un aviso de texto si acaba de empezar o terminar un corte, o None si nada cambió.
        """
        now = _now()
        scope = {"sin_internet": "internet", "sin_red": "red"}.get(status)
        open_row = self.conn.execute(
            "SELECT id, scope, started_at FROM outages WHERE network=? AND ended_at IS NULL "
            "ORDER BY id DESC LIMIT 1", (network,)
        ).fetchone()
        with self.conn:
            if scope is None:  # todo va bien
                if open_row:
                    self.conn.execute("UPDATE outages SET ended_at=? WHERE id=?", (now, open_row["id"]))
                    mins = _minutes_between(open_row["started_at"], now)
                    which = "Internet" if open_row["scope"] == "internet" else "la red"
                    return f"{which} ha vuelto (estuvo caído {mins})."
                return None
            if open_row and open_row["scope"] == scope:
                return None  # el mismo corte sigue
            if open_row:  # cambió el tipo de corte: cerramos el anterior
                self.conn.execute("UPDATE outages SET ended_at=? WHERE id=?", (now, open_row["id"]))
            self.conn.execute(
                "INSERT INTO outages(network, scope, started_at) VALUES(?,?,?)", (network, scope, now)
            )
        return ("Se ha cortado Internet (tu red funciona; suele ser la operadora)."
                if scope == "internet" else "Se ha cortado la red (no se llega al router).")

    def outages(self, network: str, limit: int = 50) -> list[Outage]:
        rows = self.conn.execute(
            "SELECT scope, started_at, ended_at FROM outages WHERE network=? ORDER BY id DESC LIMIT ?",
            (network, limit),
        ).fetchall()
        return [Outage(r["scope"], r["started_at"], r["ended_at"]) for r in rows]

    # --- alertas de seguridad ------------------------------------------------
    def record_sec_alert(self, network: str, kind: str, detail: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO sec_alerts(network, at, kind, detail) VALUES(?,?,?,?)",
                (network, _now(), kind, detail),
            )

    def sec_alerts(self, network: str, limit: int = 50) -> list[SecAlert]:
        rows = self.conn.execute(
            "SELECT at, kind, detail FROM sec_alerts WHERE network=? ORDER BY id DESC LIMIT ?",
            (network, limit),
        ).fetchall()
        return [SecAlert(r["at"], r["kind"], r["detail"]) for r in rows]

    # --- dispositivos --------------------------------------------------------
    def devices(self, network: str) -> list[StoredDevice]:
        rows = self.conn.execute(
            "SELECT * FROM devices WHERE network=? ORDER BY last_seen DESC", (network,)
        ).fetchall()
        return [
            StoredDevice(
                key=r["key"], network=r["network"], mac=r["mac"], ip=r["ip"],
                hostname=r["hostname"], vendor=r["vendor"], alias=r["alias"],
                known=bool(r["known"]), first_seen=r["first_seen"], last_seen=r["last_seen"],
                is_gateway=bool(r["is_gateway"]), is_self=bool(r["is_self"]),
                auto_type=r["auto_type"], user_type=r["user_type"],
                open_ports=json.loads(r["open_ports"]) if r["open_ports"] else None,
                ports_checked_at=r["ports_checked_at"],
                notes=r["notes"], room=r["room"], watch=bool(r["watch"]),
            )
            for r in rows
        ]

    def rooms(self, network: str) -> list[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT room FROM devices WHERE network=? AND room IS NOT NULL AND room<>'' ORDER BY room",
            (network,),
        ).fetchall()
        return [r["room"] for r in rows]

    def device(self, network: str, ident: str) -> StoredDevice | None:
        key = self._find_key(network, ident)
        return next((d for d in self.devices(network) if d.key == key), None) if key else None

    def _find_key(self, network: str, ident: str) -> str | None:
        """Busca un dispositivo por MAC o por IP."""
        ident = ident.strip().upper().replace("-", ":")
        row = self.conn.execute(
            "SELECT key FROM devices WHERE network=? AND (UPPER(mac)=? OR ip=? OR key=?) "
            "ORDER BY last_seen DESC",
            (network, ident, ident.lower(), ident),
        ).fetchone()
        return row["key"] if row else None

    def _update(self, network: str, ident: str, sql: str, *values) -> bool:
        key = self._find_key(network, ident)
        if not key:
            return False
        with self.conn:
            self.conn.execute(f"UPDATE devices SET {sql} WHERE key=? AND network=?", (*values, key, network))
        return True

    def rename(self, network: str, ident: str, alias: str) -> bool:
        return self._update(network, ident, "alias=?", alias or None)

    def set_known(self, network: str, ident: str, known: bool = True) -> bool:
        return self._update(network, ident, "known=?", int(known))

    def set_type(self, network: str, ident: str, type_id: str | None) -> bool:
        """Tipo elegido por el usuario (None = volver al automático)."""
        return self._update(network, ident, "user_type=?", type_id)

    def set_notes(self, network: str, ident: str, notes: str) -> bool:
        return self._update(network, ident, "notes=?", notes.strip() or None)

    def set_room(self, network: str, ident: str, room: str) -> bool:
        return self._update(network, ident, "room=?", room.strip() or None)

    def set_watch(self, network: str, ident: str, watch: bool) -> bool:
        return self._update(network, ident, "watch=?", int(watch))

    def set_ports(self, network: str, ident: str, ports: list[int]) -> bool:
        d = self.device(network, ident)
        if not d:
            return False
        auto = classify(d.vendor, d.hostname, d.mac, ports, d.is_gateway, d.is_self)
        if d.open_ports is not None:
            opened = sorted(set(ports) - set(d.open_ports))
            closed = sorted(set(d.open_ports) - set(ports))
            if opened or closed:
                parts = []
                if opened:
                    parts.append("abiertos " + ", ".join(map(str, opened)))
                if closed:
                    parts.append("cerrados " + ", ".join(map(str, closed)))
                with self.conn:
                    self.conn.execute(
                        "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
                        (network, _now(), d.key, PORTS, "Puertos " + "; ".join(parts)),
                    )
        return self._update(network, ident, "open_ports=?, ports_checked_at=?, auto_type=?",
                            json.dumps(sorted(ports)), _now(), auto)

    def export_csv(self, network: str, path: Path | str) -> int:
        devs = self.devices(network)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Nombre", "Tipo", "Habitación", "IP", "MAC", "Fabricante", "Conocido",
                        "Puertos abiertos", "Notas", "Visto por primera vez", "Visto por última vez"])
            for d in devs:
                ports = ", ".join(map(str, d.open_ports)) if d.open_ports is not None else ""
                w.writerow([d.display_name, type_label(d.device_type), d.room or "", d.ip, d.mac or "",
                            d.vendor or "", "Sí" if d.known else "No", ports, d.notes or "",
                            d.first_seen, d.last_seen])
        return len(devs)
