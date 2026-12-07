"""Motor central de alertas.

Todas las alertas (aparatos, seguridad, conexión, auditoría, control de acceso) pasan por aquí:
- se guardan en SQLite con fecha, aparato, descripción, motivo, gravedad y recomendación;
- no se repiten: una alerta con la misma clave de duplicado no se vuelve a crear mientras
  siga sin revisar o dentro de su ventana de silencio;
- cada categoría se puede activar o desactivar en Ajustes.

Este módulo no sabe nada de Qt: la ventana decide si además lanza una notificación de Windows.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

# Gravedad, de menos a más
INFO, LOW, MEDIUM, HIGH, CRITICAL = "info", "baja", "media", "alta", "critica"
SEVERITIES = [INFO, LOW, MEDIUM, HIGH, CRITICAL]
SEVERITY_LABEL = {INFO: "Informativa", LOW: "Baja", MEDIUM: "Media", HIGH: "Alta", CRITICAL: "Crítica"}

# Categorías
CAT_NEW = "nuevo_aparato"
CAT_UNKNOWN = "desconocido"
CAT_GONE = "desaparecido"
CAT_CHANGED = "cambio_aparato"
CAT_ANOMALY = "anomalia"
CAT_SECURITY = "seguridad"
CAT_CONNECTION = "conexion"
CAT_ACCESS = "control_acceso"
CATEGORIES = {
    CAT_NEW: "Nuevo aparato detectado",
    CAT_UNKNOWN: "Aparato desconocido en la red",
    CAT_GONE: "Aparato habitual desaparecido",
    CAT_CHANGED: "Aparato conocido con cambios (IP o MAC)",
    CAT_ANOMALY: "Posible anomalía en la red",
    CAT_SECURITY: "Seguridad (router, DHCP, DNS)",
    CAT_CONNECTION: "Cortes de conexión",
    CAT_ACCESS: "Control de acceso",
}
# Las que salen en Windows por defecto (el resto, solo dentro de la aplicación)
DEFAULT_NOTIFY = {CAT_NEW, CAT_CHANGED, CAT_ANOMALY, CAT_SECURITY}


@dataclass
class Alert:
    id: int
    at: str
    category: str
    severity: str
    device_key: str | None
    title: str
    detail: str | None
    reason: str | None
    advice: str | None
    reviewed: bool

    @property
    def severity_label(self) -> str:
        return SEVERITY_LABEL.get(self.severity, self.severity)

    @property
    def rank(self) -> int:
        return SEVERITIES.index(self.severity) if self.severity in SEVERITIES else 0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class AlertCenter:
    """Guarda y consulta alertas. Usa la misma conexión SQLite que `db.Store`."""

    def __init__(self, store):
        self.store = store
        self.conn: sqlite3.Connection = store.conn

    # --- ajustes ---------------------------------------------------------------
    def enabled(self, category: str) -> bool:
        return self.store.get_setting(f"alert_cat:{category}", "1") == "1"

    def set_enabled(self, category: str, on: bool) -> None:
        self.store.set_setting(f"alert_cat:{category}", "1" if on else "0")

    def notifies(self, category: str) -> bool:
        default = "1" if category in DEFAULT_NOTIFY else "0"
        return self.store.get_setting(f"alert_notify:{category}", default) == "1"

    def set_notifies(self, category: str, on: bool) -> None:
        self.store.set_setting(f"alert_notify:{category}", "1" if on else "0")

    # --- crear -----------------------------------------------------------------
    def raise_alert(self, network: str, category: str, severity: str, title: str, *,
                    detail: str | None = None, reason: str | None = None, advice: str | None = None,
                    device_key: str | None = None, dedup: str | None = None,
                    quiet_hours: float = 24) -> Alert | None:
        """Crea una alerta. Devuelve None si la categoría está desactivada o si es un duplicado.

        Un duplicado es otra alerta con la misma `dedup` que aún no se ha revisado o que se
        creó hace menos de `quiet_hours` horas. Así un aparato desconocido no avisa en cada escaneo.
        """
        if severity not in SEVERITIES:
            raise ValueError(f"gravedad no válida: {severity}")
        if not self.enabled(category):
            return None
        dedup = dedup or f"{category}:{device_key or title}"
        cutoff = (datetime.now() - timedelta(hours=quiet_hours)).isoformat(timespec="seconds")
        dup = self.conn.execute(
            "SELECT id FROM alerts WHERE network=? AND dedup=? AND (reviewed=0 OR at>=?) LIMIT 1",
            (network, dedup, cutoff),
        ).fetchone()
        if dup:
            return None
        at = _now()
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO alerts(network, at, category, severity, device_key, title, detail, reason, advice, "
                "dedup) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (network, at, category, severity, device_key, title, detail, reason, advice, dedup),
            )
        return Alert(cur.lastrowid, at, category, severity, device_key, title, detail, reason, advice, False)

    # --- consultar -------------------------------------------------------------
    def list(self, network: str, *, only_open: bool = False, category: str | None = None,
             min_severity: str | None = None, limit: int = 500) -> list[Alert]:
        sql = "SELECT * FROM alerts WHERE network=?"
        args: list = [network]
        if only_open:
            sql += " AND reviewed=0"
        if category:
            sql += " AND category=?"
            args.append(category)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        out = [self._row(r) for r in self.conn.execute(sql, args)]
        if min_severity:
            floor = SEVERITIES.index(min_severity)
            out = [a for a in out if a.rank >= floor]
        return out

    def open_count(self, network: str) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM alerts WHERE network=? AND reviewed=0",
                                 (network,)).fetchone()[0]

    def worst_open(self, network: str) -> str | None:
        rows = self.list(network, only_open=True)
        return max(rows, key=lambda a: a.rank).severity if rows else None

    # --- revisar ---------------------------------------------------------------
    def mark_reviewed(self, network: str, alert_id: int, reviewed: bool = True) -> None:
        with self.conn:
            self.conn.execute("UPDATE alerts SET reviewed=? WHERE network=? AND id=?",
                              (int(reviewed), network, alert_id))

    def mark_all_reviewed(self, network: str) -> int:
        with self.conn:
            cur = self.conn.execute("UPDATE alerts SET reviewed=1 WHERE network=? AND reviewed=0", (network,))
        return cur.rowcount

    @staticmethod
    def _row(r) -> Alert:
        return Alert(r["id"], r["at"], r["category"], r["severity"], r["device_key"], r["title"],
                     r["detail"], r["reason"], r["advice"], bool(r["reviewed"]))
