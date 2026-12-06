"""Puertos comunes y qué significa que estén abiertos, en español claro."""

from __future__ import annotations

# puerto: (servicio, explicación, riesgo: "ok" | "ojo" | "riesgo")
COMMON_PORTS: dict[int, tuple[str, str, str]] = {
    21: ("FTP", "Compartir archivos sin cifrar. Las contraseñas viajan a la vista.", "riesgo"),
    22: ("SSH", "Acceso remoto seguro por consola. Normal en servidores y Raspberry Pi.", "ok"),
    23: ("Telnet", "Acceso remoto viejo e inseguro: todo viaja sin cifrar. Conviene desactivarlo.", "riesgo"),
    53: ("DNS", "Traduce nombres de webs a IPs. Normal en el router.", "ok"),
    80: ("HTTP", "Página web sin cifrar. Suele ser el panel de un router, cámara o impresora.", "ojo"),
    139: ("NetBIOS", "Compartir archivos de Windows (versión antigua).", "ojo"),
    443: ("HTTPS", "Página web cifrada. Normal en routers y NAS.", "ok"),
    445: ("SMB", "Carpetas compartidas de Windows. Bien en casa, peligroso si se abre a Internet.", "ojo"),
    515: ("LPD", "Cola de impresión. Típico de impresoras.", "ok"),
    554: ("RTSP", "Vídeo en directo. Típico de cámaras IP: revisa que tenga contraseña.", "ojo"),
    631: ("IPP", "Impresión por red. Típico de impresoras.", "ok"),
    1883: ("MQTT", "Mensajes de domótica sin cifrar (bombillas, sensores).", "ojo"),
    3389: ("RDP", "Escritorio remoto de Windows. Nunca debe estar abierto a Internet.", "ojo"),
    5000: ("UPnP / NAS", "Panel de NAS o servicio UPnP.", "ojo"),
    5900: ("VNC", "Control remoto de pantalla. Muchas veces sin contraseña fuerte.", "riesgo"),
    8008: ("Chromecast", "Servicio de Chromecast o Google TV.", "ok"),
    8080: ("HTTP alternativo", "Panel web alternativo, a menudo de cámaras o routers.", "ojo"),
    8443: ("HTTPS alternativo", "Panel web cifrado alternativo.", "ok"),
    9100: ("Impresión RAW", "Impresión directa. Típico de impresoras.", "ok"),
    62078: ("iPhone sync", "Sincronización de iPhone/iPad con iTunes. Normal en Apple.", "ok"),
}


def explain(port: int) -> tuple[str, str, str]:
    return COMMON_PORTS.get(port, (f"Puerto {port}", "Servicio no reconocido.", "ojo"))
