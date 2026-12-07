"""Ediciones del producto (FREE / PRO / ADVANCED) — preparación, SIN pagos ni licencias reales.

Solo existe el mapa de qué función pertenece a qué edición, para poder ofrecerlas en el futuro. Hoy la
edición activa es DEVELOPMENT, que lo desbloquea todo. No hay comprobación en línea, ni claves, ni cobros:
eso queda fuera de esta versión a propósito.
"""

from __future__ import annotations

FREE, PRO, ADVANCED, DEVELOPMENT = "free", "pro", "advanced", "development"
LABEL = {FREE: "Free", PRO: "Pro", ADVANCED: "Advanced", DEVELOPMENT: "Desarrollo (todo desbloqueado)"}
ORDER = [FREE, PRO, ADVANCED]

FEATURES = {
    # función: edición mínima
    "escaneo": FREE, "alertas": FREE, "auditoria": FREE, "mapa": FREE, "historial": FREE,
    "rendimiento": FREE, "diagnostico": FREE,
    "trafico": PRO, "device_intel": PRO, "anomalias": PRO, "informes": PRO, "informes_programados": PRO,
    "bloqueos_programados": PRO, "multi_red": PRO,
    "gateway": ADVANCED, "filtro_dns": ADVANCED, "limite_velocidad": ADVANCED, "multi_sitio": ADVANCED,
}
FEATURE_LABEL = {
    "escaneo": "Escaneo de aparatos", "alertas": "Alertas", "auditoria": "Auditoría de seguridad",
    "mapa": "Mapa de red", "historial": "Historial", "rendimiento": "Network Performance",
    "diagnostico": "Diagnóstico inteligente", "trafico": "Traffic Intelligence",
    "device_intel": "Device Intelligence", "anomalias": "Anomaly Detection", "informes": "Network Reports",
    "informes_programados": "Informes programados", "bloqueos_programados": "Bloqueos programados",
    "multi_red": "Varias redes", "gateway": "WifiQuién Gateway", "filtro_dns": "Filtro DNS",
    "limite_velocidad": "Límite de velocidad", "multi_sitio": "Varias ubicaciones (futuro)",
}


def current() -> str:
    return DEVELOPMENT


def allowed(feature: str, edition: str | None = None) -> bool:
    edition = edition or current()
    if feature not in FEATURES:
        raise KeyError(feature)
    if edition == DEVELOPMENT:
        return True
    return ORDER.index(edition) >= ORDER.index(FEATURES[feature])


def table() -> list[tuple[str, str]]:
    return [(FEATURE_LABEL[f], LABEL[e]) for f, e in FEATURES.items()]
