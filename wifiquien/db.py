"""Guarda dispositivos conocidos e historial en SQLite, en el propio equipo.

Nada sale del ordenador: no hay servidor ni telemetría.
"""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from wifiquien.paths import data_dir
from wifiquien.scanner import Device

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS devices (
    key TEXT PRIMARY KEY,
    network TEXT NOT NULL,
    mac TEXT,
    ip TEXT,
    hostname TEXT,
    vendor TEXT,
    alias TEXT,
    known INTEGER NOT NULL DEFAULT 0,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    network TEXT NOT NULL,
    at TEXT NOT NULL,
    device_count INTEGER NOT NULL,
    new_count INTEGER NOT NULL
);
"""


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
    is_new: bool = False
    online: bool = False

    @property
    def display_name(self) -> str:
        return self.alias or self.hostname or "Sin nombre"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_path()
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    # --- ajustes -------------------------------------------------------------
    def get_setting(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    # --- escaneos ------------------------------------------------------------
    def record_scan(self, network: str, devices: list[Device]) -> list[StoredDevice]:
        """Guarda el resultado de un escaneo y devuelve los dispositivos con la marca de 'nuevo'.

        Un dispositivo es nuevo si nunca se había visto en esta red. El primer escaneo
        de una red no marca nada como nuevo: todo lo que hay es el punto de partida.
        """
        now = _now()
        first_scan = self.conn.execute(
            "SELECT COUNT(*) FROM scans WHERE network=?", (network,)
        ).fetchone()[0] == 0
        new_keys: set[str] = set()
        with self.conn:
            for d in devices:
                exists = self.conn.execute(
                    "SELECT 1 FROM devices WHERE key=? AND network=?", (d.key, network)
                ).fetchone()
                if exists:
                    self.conn.execute(
                        "UPDATE devices SET ip=?, mac=?, hostname=COALESCE(?, hostname), vendor=?, last_seen=? "
                        "WHERE key=? AND network=?",
                        (d.ip, d.mac, d.hostname, d.vendor, now, d.key, network),
                    )
                else:
                    known = 1 if (first_scan or d.is_self) else 0
                    self.conn.execute(
                        "INSERT INTO devices(key, network, mac, ip, hostname, vendor, alias, known, first_seen, last_seen) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (d.key, network, d.mac, d.ip, d.hostname, d.vendor,
                         "Este equipo" if d.is_self else ("Router" if d.is_gateway else None),
                         known, now, now),
                    )
                    if not first_scan and not d.is_self:
                        new_keys.add(d.key)
            self.conn.execute(
                "INSERT INTO scans(network, at, device_count, new_count) VALUES(?,?,?,?)",
                (network, now, len(devices), len(new_keys)),
            )
        online = {d.key for d in devices}
        result = [s for s in self.devices(network) if s.key in online]
        for s in result:
            s.online = True
            s.is_new = s.key in new_keys
        return result

    def last_scan(self, network: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM scans WHERE network=? ORDER BY id DESC LIMIT 1", (network,)
        ).fetchone()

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
            )
            for r in rows
        ]

    def _find_key(self, network: str, ident: str) -> str | None:
        """Busca un dispositivo por MAC o por IP."""
        ident = ident.strip().upper().replace("-", ":")
        row = self.conn.execute(
            "SELECT key FROM devices WHERE network=? AND (UPPER(mac)=? OR ip=? OR key=?)",
            (network, ident, ident.lower(), ident),
        ).fetchone()
        return row["key"] if row else None

    def rename(self, network: str, ident: str, alias: str) -> bool:
        key = self._find_key(network, ident)
        if not key:
            return False
        with self.conn:
            self.conn.execute(
                "UPDATE devices SET alias=? WHERE key=? AND network=?", (alias or None, key, network)
            )
        return True

    def set_known(self, network: str, ident: str, known: bool = True) -> bool:
        key = self._find_key(network, ident)
        if not key:
            return False
        with self.conn:
            self.conn.execute(
                "UPDATE devices SET known=? WHERE key=? AND network=?", (int(known), key, network)
            )
        return True

    def export_csv(self, network: str, path: Path | str) -> int:
        devs = self.devices(network)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Nombre", "IP", "MAC", "Fabricante", "Conocido", "Visto por primera vez", "Visto por última vez"])
            for d in devs:
                w.writerow([d.display_name, d.ip, d.mac or "", d.vendor or "",
                            "Sí" if d.known else "No", d.first_seen, d.last_seen])
        return len(devs)
