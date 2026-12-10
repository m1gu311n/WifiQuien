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

SCHEMA_VERSION = 7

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
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    device_key TEXT,
    title TEXT NOT NULL,
    detail TEXT,
    reason TEXT,
    advice TEXT,
    dedup TEXT,
    reviewed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS alerts_net_at ON alerts(network, at);
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    score INTEGER NOT NULL,
    findings TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS risk_status (
    network TEXT NOT NULL,
    risk_id TEXT NOT NULL,
    status TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (network, risk_id)
);
CREATE TABLE IF NOT EXISTS traffic (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    scope TEXT NOT NULL,
    rx INTEGER NOT NULL,
    tx INTEGER NOT NULL,
    seconds REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS traffic_net_at ON traffic(network, scope, at);
CREATE TABLE IF NOT EXISTS access_rules (
    network TEXT NOT NULL,
    mac TEXT NOT NULL,
    device_key TEXT,
    name TEXT,
    action TEXT NOT NULL,
    reason TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (network, mac)
);
CREATE TABLE IF NOT EXISTS access_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    mac TEXT NOT NULL,
    name TEXT,
    operation TEXT NOT NULL,
    result TEXT NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    mac TEXT NOT NULL,
    name TEXT,
    msg_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT,
    text TEXT,
    due TEXT,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ip_claims (
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    ip TEXT NOT NULL,
    mac TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ip_claims_net_ip ON ip_claims(network, ip, at);
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL,
    unit TEXT NOT NULL,
    device_key TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    method TEXT NOT NULL,
    kind TEXT NOT NULL,
    reliability REAL NOT NULL DEFAULT 1.0
);
CREATE INDEX IF NOT EXISTS metrics_q ON metrics(network, metric, at);
CREATE INDEX IF NOT EXISTS metrics_dev ON metrics(network, device_key, metric, at);
CREATE TABLE IF NOT EXISTS metrics_hourly (
    network TEXT NOT NULL,
    hour TEXT NOT NULL,
    metric TEXT NOT NULL,
    device_key TEXT NOT NULL DEFAULT '',
    n INTEGER NOT NULL,
    total REAL NOT NULL,
    vmin REAL,
    vmax REAL,
    unit TEXT NOT NULL,
    PRIMARY KEY (network, hour, metric, device_key)
);
CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    device_key TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    evidence TEXT NOT NULL,
    reason TEXT NOT NULL,
    confidence REAL NOT NULL,
    score INTEGER NOT NULL,
    explanations TEXT NOT NULL,
    advice TEXT NOT NULL,
    dedup TEXT NOT NULL,
    reviewed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS anomalies_net ON anomalies(network, at);
CREATE TABLE IF NOT EXISTS networks (
    network TEXT PRIMARY KEY,
    name TEXT,
    control_backend TEXT,
    gateway_url TEXT,
    notes TEXT,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    mac TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    start_time TEXT,
    end_time TEXT,
    days TEXT,
    date_from TEXT,
    date_to TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    created TEXT NOT NULL,
    last_action TEXT
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    period TEXT NOT NULL,
    since TEXT NOT NULL,
    until TEXT NOT NULL,
    path TEXT
);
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
    "devices": [("notes", "TEXT"), ("room", "TEXT"), ("watch", "INTEGER NOT NULL DEFAULT 0"),
                # 0.4.0
                ("tags", "TEXT"), ("trust", "TEXT"),
                # 0.5.0
                ("owner", "TEXT"), ("critical", "INTEGER NOT NULL DEFAULT 0")],
    "events": [("detail", "TEXT")],
    "latency": [("loss_pct", "REAL"), ("jitter_ms", "REAL")],
    # 0.6.0: tipo de bloqueo, mecanismo y caducidad (pausas)
    "access_rules": [("scope", "TEXT"), ("backend", "TEXT"), ("expires_at", "TEXT")],
}

# Tipos de evento del historial
NEW, JOINED, LEFT, PORTS = "nuevo", "entra", "sale", "puertos"
IP_CHANGE, MAC_CHANGE, GONE = "cambio_ip", "cambio_mac", "desaparecido"
CONFIG, AUDIT, BLOCK, UNBLOCK = "config", "auditoria", "bloqueo", "desbloqueo"

# Nivel de confianza de un aparato (lo decide siempre el usuario)
TRUST_OWN, TRUST_TRUSTED = "propio", "confianza"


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
    tags: list[str] = field(default_factory=list)
    trust: str | None = None
    owner: str | None = None          # persona a la que pertenece (lo pone el usuario)
    critical: bool = False            # imprescindible: avisar si deja de responder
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

    @property
    def trusted(self) -> bool:
        return self.trust in (TRUST_OWN, TRUST_TRUSTED) or self.is_self or self.is_gateway

    @property
    def identified(self) -> bool:
        """¿Sabemos qué es? (nombre puesto, nombre de red, o fabricante real)."""
        return bool(self.alias or self.hostname or (self.vendor and self.vendor != oui.UNKNOWN_LABEL))

    @property
    def status(self) -> str:
        """activo / inactivo, según el último escaneo."""
        return "activo" if self.online else "inactivo"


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
    loss_pct: float | None = None
    jitter_ms: float | None = None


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


class Store:  # noqa: D101 (los métodos de la 0.6.0 están en Store06Mixin)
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
        self.conn.execute(
            "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
            (network, _now(), d.key, MAC_CHANGE, f"{row['mac']} → {d.mac} ({d.hostname})"))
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
                    "SELECT open_ports, ip FROM devices WHERE key=? AND network=?", (d.key, network)
                ).fetchone()
                if not exists and self._merge_private(network, d):
                    exists = self.conn.execute(
                        "SELECT open_ports, ip FROM devices WHERE key=? AND network=?", (d.key, network)
                    ).fetchone()
                if exists and not first_scan and exists["ip"] and d.ip and exists["ip"] != d.ip:
                    self.conn.execute(
                        "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
                        (network, now, d.key, IP_CHANGE, f"{exists['ip']} → {d.ip}"))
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
                       keep_days: int = 31, loss_pct: float | None = None, jitter_ms: float | None = None) -> None:
        from datetime import timedelta

        cutoff = (datetime.now() - timedelta(days=keep_days)).isoformat(timespec="seconds")
        with self.conn:
            self.conn.execute(
                "INSERT INTO latency(network, at, router_ms, internet_ms, loss_pct, jitter_ms) VALUES(?,?,?,?,?,?)",
                (network, _now(), router_ms, internet_ms, loss_pct, jitter_ms),
            )
            self.conn.execute("DELETE FROM latency WHERE at<?", (cutoff,))

    def latency(self, network: str, hours: float = 24) -> list[LatencySample]:
        from datetime import timedelta

        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        rows = self.conn.execute(
            "SELECT at, router_ms, internet_ms, loss_pct, jitter_ms FROM latency WHERE network=? AND at>=? "
            "ORDER BY at", (network, since),
        ).fetchall()
        return [LatencySample(r["at"], r["router_ms"], r["internet_ms"], r["loss_pct"], r["jitter_ms"])
                for r in rows]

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

    # --- tráfico --------------------------------------------------------------
    def record_traffic(self, network: str, scope: str, rx: int, tx: int, seconds: float,
                       keep_days: int = 400) -> None:
        """Guarda bytes medidos en un intervalo. `scope`: "internet" (router) o "equipo"."""
        if rx < 0 or tx < 0 or seconds <= 0:
            raise ValueError("tráfico no válido")
        from datetime import timedelta

        with self.conn:
            self.conn.execute(
                "INSERT INTO traffic(network, at, scope, rx, tx, seconds) VALUES(?,?,?,?,?,?)",
                (network, _now(), scope, int(rx), int(tx), float(seconds)))
            cutoff = (datetime.now() - timedelta(days=keep_days)).isoformat(timespec="seconds")
            self.conn.execute("DELETE FROM traffic WHERE at<?", (cutoff,))

    def traffic_series(self, network: str, scope: str, hours: float, bucket: str = "hour"
                       ) -> list[tuple[str, int, int]]:
        """Suma por hora ("hour") o por día ("day"): [(inicio, bytes recibidos, bytes enviados)]."""
        from datetime import timedelta

        width = {"minute": 16, "hour": 13, "day": 10}[bucket]
        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        rows = self.conn.execute(
            f"SELECT substr(at, 1, {width}) AS b, SUM(rx) AS rx, SUM(tx) AS tx FROM traffic "
            "WHERE network=? AND scope=? AND at>=? GROUP BY b ORDER BY b",
            (network, scope, since)).fetchall()
        return [(r["b"], r["rx"], r["tx"]) for r in rows]

    def traffic_total(self, network: str, scope: str, hours: float) -> tuple[int, int, float]:
        """Bytes recibidos, enviados y segundos realmente medidos en las últimas `hours` horas."""
        from datetime import timedelta

        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        r = self.conn.execute(
            "SELECT COALESCE(SUM(rx),0), COALESCE(SUM(tx),0), COALESCE(SUM(seconds),0) FROM traffic "
            "WHERE network=? AND scope=? AND at>=?", (network, scope, since)).fetchone()
        return int(r[0]), int(r[1]), float(r[2])

    # --- auditorías ------------------------------------------------------------
    def record_audit(self, network: str, score: int, findings: list[dict]) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO audits(network, at, score, findings) VALUES(?,?,?,?)",
                              (network, _now(), int(score), json.dumps(findings, ensure_ascii=False)))

    def audits(self, network: str, limit: int = 30) -> list[tuple[str, int, list[dict]]]:
        rows = self.conn.execute("SELECT at, score, findings FROM audits WHERE network=? ORDER BY id DESC LIMIT ?",
                                 (network, limit)).fetchall()
        return [(r["at"], r["score"], json.loads(r["findings"])) for r in rows]

    def risk_statuses(self, network: str) -> dict[str, str]:
        return {r["risk_id"]: r["status"] for r in
                self.conn.execute("SELECT risk_id, status FROM risk_status WHERE network=?", (network,))}

    def set_risk_status(self, network: str, risk_id: str, status: str | None) -> None:
        """pendiente (None), resuelto o aceptado (el usuario asume el riesgo)."""
        with self.conn:
            if status is None:
                self.conn.execute("DELETE FROM risk_status WHERE network=? AND risk_id=?", (network, risk_id))
            else:
                if status not in ("resuelto", "aceptado"):
                    raise ValueError("estado no válido")
                self.conn.execute(
                    "INSERT INTO risk_status(network, risk_id, status, at) VALUES(?,?,?,?) "
                    "ON CONFLICT(network, risk_id) DO UPDATE SET status=excluded.status, at=excluded.at",
                    (network, risk_id, status, _now()))

    # --- control de acceso -----------------------------------------------------
    def access_rules(self, network: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM access_rules WHERE network=? ORDER BY updated_at DESC",
                                 (network,)).fetchall()

    def access_rule(self, network: str, mac: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM access_rules WHERE network=? AND mac=?",
                                 (network, mac.upper())).fetchone()

    def save_access_rule(self, network: str, mac: str, device_key: str | None, name: str, action: str,
                         reason: str, status: str) -> None:
        now = _now()
        with self.conn:
            self.conn.execute(
                "INSERT INTO access_rules(network, mac, device_key, name, action, reason, status, created_at, "
                "updated_at) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(network, mac) DO UPDATE SET "
                "device_key=excluded.device_key, name=excluded.name, action=excluded.action, "
                "reason=excluded.reason, status=excluded.status, updated_at=excluded.updated_at",
                (network, mac.upper(), device_key, name, action, reason, status, now, now))

    def set_access_status(self, network: str, mac: str, status: str) -> None:
        with self.conn:
            self.conn.execute("UPDATE access_rules SET status=?, updated_at=? WHERE network=? AND mac=?",
                              (status, _now(), network, mac.upper()))

    def delete_access_rule(self, network: str, mac: str) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM access_rules WHERE network=? AND mac=?", (network, mac.upper()))

    def log_access(self, network: str, mac: str, name: str, operation: str, result: str,
                   detail: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO access_log(network, at, mac, name, operation, result, detail) VALUES(?,?,?,?,?,?,?)",
                (network, _now(), mac.upper(), name, operation, result, detail))

    # --- avisos enviados (Network Messenger) -----------------------------------------------------------
    def add_message(self, network: str, mac: str, name: str, msg_id: str, kind: str, title: str, text: str,
                    due: str | None, status: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO messages(network, at, mac, name, msg_id, kind, title, text, due, status) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (network, _iso(datetime.now()), mac.upper(), name, msg_id, kind, title, text, due, status))

    def messages(self, network: str, mac: str | None = None, limit: int = 200) -> list[sqlite3.Row]:
        if mac:
            return self.conn.execute("SELECT * FROM messages WHERE network=? AND mac=? ORDER BY id DESC LIMIT ?",
                                     (network, mac.upper(), limit)).fetchall()
        return self.conn.execute("SELECT * FROM messages WHERE network=? ORDER BY id DESC LIMIT ?",
                                 (network, limit)).fetchall()

    def set_message_status(self, network: str, msg_id: str, status: str) -> None:
        with self.conn:
            self.conn.execute("UPDATE messages SET status=? WHERE network=? AND msg_id=?", (status, network, msg_id))

    def access_log(self, network: str, limit: int = 200) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM access_log WHERE network=? ORDER BY id DESC LIMIT ?",
                                 (network, limit)).fetchall()

    def seen_since(self, network: str, key: str, since: str) -> bool:
        """¿Ha aparecido el aparato en algún escaneo posterior a `since`?"""
        return self.conn.execute(
            "SELECT 1 FROM scan_devices sd JOIN scans s ON s.id=sd.scan_id WHERE s.network=? AND sd.key=? "
            "AND s.at>? LIMIT 1", (network, key, since)).fetchone() is not None

    def scans_since(self, network: str, since: str) -> int:
        return self.conn.execute(f"SELECT COUNT(*) FROM scans WHERE network=? AND at>? AND {self._HAS_MEMBERS}",
                                 (network, since)).fetchone()[0]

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
                tags=[x for x in (r["tags"] or "").split(",") if x], trust=r["trust"],
                owner=r["owner"], critical=bool(r["critical"]),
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

    def set_tags(self, network: str, ident: str, tags: list[str]) -> bool:
        clean = sorted({x.strip().replace(",", " ")[:30] for x in tags if x.strip()})
        return self._update(network, ident, "tags=?", ",".join(clean) or None)

    def set_trust(self, network: str, ident: str, trust: str | None) -> bool:
        """propio / confianza / None. Un aparato de confianza cuenta también como conocido."""
        if trust not in (None, TRUST_OWN, TRUST_TRUSTED):
            raise ValueError("nivel de confianza no válido")
        if trust:
            return self._update(network, ident, "trust=?, known=1", trust)
        return self._update(network, ident, "trust=NULL")

    def set_owner(self, network: str, ident: str, owner: str | None) -> bool:
        clean = " ".join((owner or "").split())[:40]
        return self._update(network, ident, "owner=?", clean or None)

    def set_critical(self, network: str, ident: str, critical: bool) -> bool:
        return self._update(network, ident, "critical=?", int(bool(critical)))

    def owners(self, network: str) -> list[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT owner FROM devices WHERE network=? AND owner IS NOT NULL AND owner<>'' ORDER BY owner",
            (network,)).fetchall()
        return [r["owner"] for r in rows]

    def people(self, network: str) -> list[tuple[str, bool, list[StoredDevice]]]:
        """Personas (dueños) con sus aparatos y si alguno estaba en el último escaneo."""
        last = self.last_scan(network)
        online = self._scan_keys(last["id"]) if last else set()
        groups: dict[str, list[StoredDevice]] = {}
        for d in self.devices(network):
            if d.owner:
                d.online = d.key in online
                groups.setdefault(d.owner, []).append(d)
        return [(name, any(d.online for d in devs), devs) for name, devs in sorted(groups.items())]

    def missed_last_scans(self, network: str, key: str, n: int = 2) -> bool:
        """¿Faltó el aparato en los `n` últimos escaneos (y había al menos `n`)?"""
        ids = [r["id"] for r in self.conn.execute(
            "SELECT id FROM scans WHERE network=? ORDER BY id DESC LIMIT ?", (network, n))]
        if len(ids) < n:
            return False
        seen = self.conn.execute(
            f"SELECT COUNT(*) FROM scan_devices WHERE key=? AND scan_id IN ({','.join('?' * len(ids))})",
            (key, *ids)).fetchone()[0]
        return seen == 0

    # --- conflictos de IP -----------------------------------------------------
    def record_ip_claims(self, network: str, pairs: list[tuple[str, str]], keep_hours: int = 48) -> None:
        from datetime import timedelta

        now = _now()
        cutoff = (datetime.now() - timedelta(hours=keep_hours)).isoformat(timespec="seconds")
        with self.conn:
            self.conn.executemany("INSERT INTO ip_claims(network, at, ip, mac) VALUES(?,?,?,?)",
                                  [(network, now, ip, mac) for ip, mac in pairs if ip and mac])
            self.conn.execute("DELETE FROM ip_claims WHERE at<?", (cutoff,))

    def ip_claims(self, network: str, hours: float = 24) -> dict[str, list[tuple[str, str]]]:
        """IP -> [(fecha, MAC), ...] ordenado por fecha."""
        from datetime import timedelta

        since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        out: dict[str, list[tuple[str, str]]] = {}
        for r in self.conn.execute("SELECT at, ip, mac FROM ip_claims WHERE network=? AND at>=? ORDER BY at, rowid",
                                   (network, since)):
            out.setdefault(r["ip"], []).append((r["at"], r["mac"]))
        return out

    # --- historial genérico --------------------------------------------------
    def add_event(self, network: str, kind: str, detail: str, key: str = "") -> None:
        """Eventos que no salen de un escaneo: cambios de ajustes, auditorías, bloqueos…"""
        with self.conn:
            self.conn.execute(
                "INSERT INTO events(network, at, key, kind, detail) VALUES(?,?,?,?,?)",
                (network, _now(), key, kind, detail))

    def device_events(self, network: str, key: str, limit: int = 200) -> list[Event]:
        return [e for e in self.events(network, limit=5000) if e.key == key][:limit]

    def events_between(self, network: str, since: str | None = None, until: str | None = None,
                       kinds: list[str] | None = None, text: str = "", limit: int = 2000) -> list[Event]:
        out = []
        needle = text.strip().lower()
        for e in self.events(network, limit=20000):
            if since and e.at < since:
                continue
            if until and e.at > until:
                continue
            if kinds and e.kind not in kinds:
                continue
            if needle and needle not in f"{e.name} {e.ip or ''} {e.detail or ''} {e.key}".lower():
                continue
            out.append(e)
            if len(out) >= limit:
                break
        return out

    def export_events_csv(self, events: list[Event], path: Path | str) -> int:
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Fecha", "Hora", "Tipo", "Aparato", "IP", "MAC/clave", "Detalle"])
            for e in events:
                w.writerow([e.at[:10], e.at[11:19], e.kind, e.name if e.key else "", e.ip or "",
                            e.key, e.detail or ""])
        return len(events)

    def scan_history(self, network: str, key: str, last: int = 30) -> tuple[int, int]:
        """En cuántos de los últimos `last` escaneos apareció el aparato: (vistos, total)."""
        ids = [r["id"] for r in self.conn.execute(
            f"SELECT id FROM scans WHERE network=? AND {self._HAS_MEMBERS} ORDER BY id DESC LIMIT ?",
            (network, last))]
        if not ids:
            return 0, 0
        seen = self.conn.execute(
            f"SELECT COUNT(*) FROM scan_devices WHERE key=? AND scan_id IN ({','.join('?' * len(ids))})",
            (key, *ids)).fetchone()[0]
        return seen, len(ids)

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
            w.writerow(["Nombre", "Tipo", "Habitación", "IP", "MAC", "Fabricante", "Conocido", "Confianza",
                        "Etiquetas", "Persona", "Imprescindible", "Puertos abiertos", "Notas", "Visto por primera vez", "Visto por última vez"])
            for d in devs:
                ports = ", ".join(map(str, d.open_ports)) if d.open_ports is not None else ""
                w.writerow([d.display_name, type_label(d.device_type), d.room or "", d.ip, d.mac or "",
                            d.vendor or "", "Sí" if d.known else "No", d.trust or "", ", ".join(d.tags),
                            d.owner or "", "Sí" if d.critical else "No", ports, d.notes or "", d.first_seen, d.last_seen])
        return len(devs)


# =========================================================================== 0.6.0
def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


class Store06Mixin:
    """Métricas, anomalías, redes, horarios, informes y retención (se añade a Store)."""

    # --- métricas -------------------------------------------------------------
    def add_metrics(self, rows: list[tuple]) -> int:
        """rows: (network, at, metric, value, unit, device_key, source, method, kind, reliability)."""
        if not rows:
            return 0
        with self.conn:
            self.conn.executemany(
                "INSERT INTO metrics(network, at, metric, value, unit, device_key, source, method, kind, reliability) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
        return len(rows)

    def metric_rows(self, network: str, metric: str, since: str, until: str | None = None,
                    device_key: str | None = None) -> list[sqlite3.Row]:
        sql = "SELECT * FROM metrics WHERE network=? AND metric=? AND at>=?"
        args: list = [network, metric, since]
        if until:
            sql += " AND at<?"
            args.append(until)
        if device_key is not None:
            sql += " AND device_key=?"
            args.append(device_key)
        return self.conn.execute(sql + " ORDER BY at", args).fetchall()

    def metric_names(self, network: str) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT metric FROM metrics WHERE network=? ORDER BY 1",
                                                (network,))]

    def rollup_metrics(self, older_than: str) -> int:
        """Agrega por hora las métricas anteriores a `older_than` y borra las filas en bruto."""
        with self.conn:
            self.conn.execute(
                "INSERT INTO metrics_hourly(network, hour, metric, device_key, n, total, vmin, vmax, unit) "
                "SELECT network, substr(at,1,13), metric, device_key, COUNT(value), COALESCE(SUM(value),0), "
                "MIN(value), MAX(value), MAX(unit) FROM metrics WHERE at<? AND value IS NOT NULL "
                "GROUP BY network, substr(at,1,13), metric, device_key "
                "ON CONFLICT(network, hour, metric, device_key) DO UPDATE SET n=n+excluded.n, "
                "total=total+excluded.total, vmin=MIN(vmin, excluded.vmin), vmax=MAX(vmax, excluded.vmax)",
                (older_than,))
            cur = self.conn.execute("DELETE FROM metrics WHERE at<?", (older_than,))
        return cur.rowcount

    def hourly(self, network: str, metric: str, since_hour: str, device_key: str = "") -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM metrics_hourly WHERE network=? AND metric=? AND hour>=? AND device_key=? ORDER BY hour",
            (network, metric, since_hour, device_key)).fetchall()

    def apply_retention(self, raw_days: int = 14, history_days: int = 400) -> dict[str, int]:
        """Limpieza automática: detalle a horas pasado `raw_days`; todo lo demás se borra pasado `history_days`."""
        from datetime import timedelta

        now = datetime.now()
        out = {"agregadas": self.rollup_metrics(_iso(now - timedelta(days=raw_days)))}
        old = _iso(now - timedelta(days=history_days))
        with self.conn:
            for table, col in (("metrics_hourly", "hour"), ("anomalies", "at"), ("events", "at"),
                               ("alerts", "at"), ("scans", "at"), ("speedtests", "at"), ("traffic", "at"),
                               ("access_log", "at"), ("reports", "at"), ("messages", "at")):
                try:
                    out[table] = self.conn.execute(f"DELETE FROM {table} WHERE {col}<?", (old,)).rowcount
                except sqlite3.OperationalError:
                    pass
            self.conn.execute("DELETE FROM scan_devices WHERE scan_id NOT IN (SELECT id FROM scans)")
        return out

    # --- metadatos de bloqueos -----------------------------------------------
    def set_access_meta(self, network: str, mac: str, scope: str | None, backend: str | None,
                        expires_at: str | None) -> None:
        with self.conn:
            self.conn.execute("UPDATE access_rules SET scope=?, backend=?, expires_at=? WHERE network=? AND mac=?",
                              (scope, backend, expires_at, network, mac.upper()))

    # --- anomalías ------------------------------------------------------------
    def add_anomaly(self, network: str, a) -> bool:
        """Guarda una anomalía si no hay otra igual sin revisar en las últimas 24 h."""
        from datetime import timedelta

        since = _iso(datetime.now() - timedelta(hours=24))
        dup = self.conn.execute("SELECT 1 FROM anomalies WHERE network=? AND dedup=? AND (reviewed=0 OR at>=?)",
                                (network, a.dedup, since)).fetchone()
        if dup:
            return False
        with self.conn:
            self.conn.execute(
                "INSERT INTO anomalies(network, at, kind, device_key, title, evidence, reason, confidence, score, "
                "explanations, advice, dedup) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (network, a.at, a.kind, a.device_key or "", a.title, json.dumps(a.evidence, ensure_ascii=False),
                 a.reason, a.confidence, a.score, json.dumps(a.explanations, ensure_ascii=False), a.advice, a.dedup))
        return True

    def anomalies(self, network: str, days: float = 30, only_open: bool = False) -> list[sqlite3.Row]:
        from datetime import timedelta

        since = _iso(datetime.now() - timedelta(days=days))
        sql = "SELECT * FROM anomalies WHERE network=? AND at>=?" + (" AND reviewed=0" if only_open else "")
        return self.conn.execute(sql + " ORDER BY at DESC", (network, since)).fetchall()

    def review_anomaly(self, anomaly_id: int) -> None:
        with self.conn:
            self.conn.execute("UPDATE anomalies SET reviewed=1 WHERE id=?", (anomaly_id,))

    # --- redes ------------------------------------------------------------------
    def ensure_network(self, network: str) -> None:
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO networks(network, created) VALUES(?,?)", (network, _now()))

    def network_profile(self, network: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM networks WHERE network=?", (network,)).fetchone()

    def set_network_profile(self, network: str, **fields) -> None:
        allowed = {"name", "control_backend", "gateway_url", "notes"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"campos no válidos: {bad}")
        self.ensure_network(network)
        with self.conn:
            for k, v in fields.items():
                self.conn.execute(f"UPDATE networks SET {k}=? WHERE network=?",
                                  ((str(v).strip()[:120] or None) if v is not None else None, network))

    def known_networks(self) -> list[dict]:
        nets = {r[0] for r in self.conn.execute("SELECT DISTINCT network FROM devices")}
        nets |= {r[0] for r in self.conn.execute("SELECT network FROM networks")}
        out = []
        for net in sorted(nets):
            prof = self.network_profile(net)
            last = self.conn.execute("SELECT at, device_count FROM scans WHERE network=? ORDER BY id DESC LIMIT 1",
                                     (net,)).fetchone()
            out.append({
                "network": net, "name": prof["name"] if prof else None,
                "backend": prof["control_backend"] if prof else None,
                "devices": self.conn.execute("SELECT COUNT(*) FROM devices WHERE network=?", (net,)).fetchone()[0],
                "last_scan": last["at"] if last else None, "online": last["device_count"] if last else 0,
                "scans": self.conn.execute("SELECT COUNT(*) FROM scans WHERE network=?", (net,)).fetchone()[0],
                "open_alerts": self.conn.execute("SELECT COUNT(*) FROM alerts WHERE network=? AND reviewed=0",
                                                 (net,)).fetchone()[0],
            })
        return out

    # --- horarios de bloqueo ------------------------------------------------------
    def schedules(self, network: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM schedules WHERE network=? ORDER BY id", (network,)).fetchall()

    def add_schedule(self, network: str, mac: str, name: str, kind: str, start_time: str | None = None,
                     end_time: str | None = None, days: str | None = None, date_from: str | None = None,
                     date_to: str | None = None) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO schedules(network, mac, name, kind, start_time, end_time, days, date_from, date_to, "
                "created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (network, mac, name[:80], kind, start_time, end_time, days, date_from, date_to, _now()))
        return cur.lastrowid

    def set_schedule_enabled(self, schedule_id: int, enabled: bool) -> None:
        with self.conn:
            self.conn.execute("UPDATE schedules SET enabled=? WHERE id=?", (int(enabled), schedule_id))

    def set_schedule_action(self, schedule_id: int, action: str) -> None:
        with self.conn:
            self.conn.execute("UPDATE schedules SET last_action=? WHERE id=?", (action, schedule_id))

    def delete_schedule(self, schedule_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM schedules WHERE id=?", (schedule_id,))

    # --- informes ---------------------------------------------------------------
    def record_report(self, network: str, period: str, since: str, until: str, path: str | None) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO reports(network, at, period, since, until, path) VALUES(?,?,?,?,?,?)",
                              (network, _now(), period, since, until, path))

    def reports(self, network: str, limit: int = 50) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM reports WHERE network=? ORDER BY id DESC LIMIT ?",
                                 (network, limit)).fetchall()

    def last_report(self, network: str, period: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM reports WHERE network=? AND period=? ORDER BY id DESC LIMIT 1",
                                 (network, period)).fetchone()

    # --- privacidad -----------------------------------------------------------------
    def integrity(self) -> str:
        return self.conn.execute("PRAGMA integrity_check").fetchone()[0]

    def table_counts(self) -> dict[str, int]:
        tables = [r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1")]
        return {t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables
                if not t.startswith("sqlite_")}

    def delete_network_data(self, network: str) -> None:
        """Borra todo lo guardado de una red (no toca los ajustes generales)."""
        with self.conn:
            ids = [r[0] for r in self.conn.execute("SELECT id FROM scans WHERE network=?", (network,))]
            self.conn.executemany("DELETE FROM scan_devices WHERE scan_id=?", [(i,) for i in ids])
            for table in ("devices", "scans", "events", "outages", "sec_alerts", "latency", "alerts", "audits",
                          "risk_status", "traffic", "access_rules", "access_log", "ip_claims", "metrics",
                          "metrics_hourly", "anomalies", "networks", "schedules", "reports", "speedtests",
                          "messages"):
                try:
                    self.conn.execute(f"DELETE FROM {table} WHERE network=?", (network,))
                except sqlite3.OperationalError:
                    pass


for _name, _fn in list(vars(Store06Mixin).items()):
    if callable(_fn) and not _name.startswith("__"):
        setattr(Store, _name, _fn)
