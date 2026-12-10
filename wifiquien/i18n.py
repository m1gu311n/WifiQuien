"""Traducción de la interfaz. Idiomas: español (por defecto), inglés y, en parte, catalán, gallego,
euskera y portugués.

Se traduce por el texto en español: `t("Escanear ahora")`. Si no hay traducción, se
muestra el español tal cual (así nunca sale una cadena vacía). El idioma se guarda en
los ajustes y se puede cambiar en caliente.
"""

from __future__ import annotations

_lang = "es"

EN: dict[str, str] = {
    # pestañas
    "Dispositivos": "Devices",
    "Alertas": "Alerts",
    "Revisión del router": "Router check",
    "Calidad del wifi": "Wi-Fi quality",
    "Cortes": "Outages",
    "Seguridad": "Security",
    "Aprender": "Learn",
    "Ajustes": "Settings",
    # botones comunes
    "Escanear ahora": "Scan now",
    "Exportar CSV": "Export CSV",
    "Guardar informe HTML": "Save HTML report",
    "Revisar mi router": "Check my router",
    "Revisar puertos": "Check ports",
    "Renombrar": "Rename",
    "Marcar como conocido": "Mark as known",
    "Marcar como desconocido": "Mark as unknown",
    "Anterior": "← Previous",
    "← Anterior": "← Previous",
    "Siguiente →": "Next →",
    "Copiar": "Copy",
    "Actualizar base de fabricantes": "Update vendor database",
    "Abrir WifiQuién": "Open WifiQuién",
    "Salir": "Quit",
    "Comprobar conexión": "Check connection",
    "Despertar equipo (Wake-on-LAN)": "Wake device (Wake-on-LAN)",
    # ajustes
    "Avisos": "Alerts",
    "Avisarme cuando entre un aparato nuevo en mi wifi": "Warn me when a new device joins my wifi",
    "Vigilar los cortes de Internet y de la red": "Watch for internet and network outages",
    "Escanear cada:": "Scan every:",
    "Abrir WifiQuién al iniciar Windows (en la bandeja)": "Open WifiQuién at Windows startup (in the tray)",
    "Datos": "Data",
    "Idioma:": "Language:",
    # encabezados / varios
    "Historial de tu red": "Your network's history",
    "Cuándo": "When",
    "Qué pasó": "What happened",
    "Aparato": "Device",
    "Nuevo aparato": "New device",
    "Se ha conectado": "Joined",
    "Se ha ido": "Left",
    "Tipo": "Type",
    "Nombre": "Name",
    "Fabricante": "Vendor",
    "Estado": "State",
    "Conocido": "Known",
    "Desconocido": "Unknown",
    "Nuevo": "New",
    "Ficha": "Card",
    "de": "of",
    "Pruébalo tú": "Try it yourself",
}


from wifiquien.i18n_en import EN_UI  # noqa: E402
from wifiquien.i18n_en04 import EN_04  # noqa: E402
from wifiquien.i18n_en05 import EN_05  # noqa: E402
from wifiquien.i18n_en06 import EN_06  # noqa: E402
from wifiquien.i18n_en07 import EN_07  # noqa: E402
from wifiquien.i18n_en08 import EN_08  # noqa: E402
from wifiquien.i18n_en081 import EN_081  # noqa: E402
from wifiquien.i18n_en083 import EN_083  # noqa: E402
from wifiquien.i18n_en09 import EN_09  # noqa: E402
from wifiquien.i18n_en10 import EN_10  # noqa: E402

EN.update(EN_UI)
EN.update(EN_04)
EN.update(EN_05)
EN.update(EN_06)
EN.update(EN_07)
EN.update(EN_08)
EN.update(EN_081)
EN.update(EN_083)
EN.update(EN_09)
EN.update(EN_10)


from wifiquien.i18n_extra import CATALOGS, NAMES as EXTRA_NAMES  # noqa: E402

CATALOGS = {"en": EN, **CATALOGS}
# (código, nombre en su idioma, cobertura)
LANGUAGES = [("es", "Español", "completa"), ("en", "English", "completa")] + [
    (code, name, "parcial") for code, name in EXTRA_NAMES.items()]


def set_language(lang: str) -> None:
    global _lang
    code = str(lang).lower()[:2]
    _lang = code if code in CATALOGS else "es"


def language() -> str:
    return _lang


def t(es: str) -> str:
    if _lang == "es":
        return es
    cat = CATALOGS.get(_lang, {})
    if es in cat:
        return cat[es]
    return es
