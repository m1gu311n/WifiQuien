"""Textos en inglés de la 0.4.0 (detector de intrusos, alertas, auditoría, tráfico, control de acceso…)."""

EN_04 = {
    # navegación y estructura
    "INICIO": "HOME", "MONITORIZACIÓN": "MONITORING", "SISTEMA": "SYSTEM",
    "Panel de control": "Dashboard", "Mapa de red": "Network map", "Monitor de tráfico": "Traffic monitor",
    "Detector de intrusos": "Intrusion detector", "Auditoría de seguridad": "Security audit", "Alertas": "Alerts",
    "Control de acceso": "Access control", "Seguridad de tu red": "Your network security",
    "Modo claro": "Light mode", "Modo oscuro": "Dark mode",
    "alertas nuevas en tu red": "new alerts on your network",
    "Comprobado con los escaneos posteriores al bloqueo.": "Checked against the scans after the block.",
    "El bloqueo no está funcionando: revisa el filtro del router o cambia la contraseña del wifi.":
        "The block isn't working: check the router filter or change the wifi password.",
    "No hace falta hacer nada.": "Nothing to do.",
    "Detectado en la auditoría de seguridad.": "Found in the security audit.",
    # panel de control
    "ESTADO GENERAL DE LA RED": "OVERALL NETWORK STATUS",
    "Puntuación de la auditoría de seguridad": "Security audit score",
    "Desconocidos": "Unknown", "Señal wifi": "Wifi signal", "Latencia": "Latency",
    "Velocidad contratada": "Plan speed", "Consumo hoy": "Usage today",
    "Latencia (últimas 6 horas)": "Latency (last 6 hours)",
    "Activa la vigilancia de la conexión para ver la latencia.": "Turn on connection monitoring to see latency.",
    "Ancho de banda en tiempo real": "Live bandwidth", "Alertas recientes": "Recent alerts",
    "Ver todas las alertas": "See all alerts", "Actividad reciente": "Recent activity", "Ver historial": "See history",
    "Haz la auditoría de seguridad": "Run the security audit",
    "Tarda unos segundos y no toca nada: revisa el router, el wifi, el DHCP, el DNS y los puertos abiertos, y te da una nota.":
        "Takes a few seconds and changes nothing: checks the router, wifi, DHCP, DNS and open ports, and gives you a score.",
    "Auditar": "Audit", "Toda la casa, según el router": "Whole home, per the router",
    "Prueba opcional (usa Cloudflare).": "Optional test (uses Cloudflare).",
    "Pulsa para revisarlo (no toca nada).": "Click to check it (changes nothing).",
    "La auditoría ha encontrado riesgos con solución.": "The audit found fixable risks.", "Ver riesgos": "See risks",
    "Este equipo (el router no da contadores)": "This computer (the router gives no counters)",
    "vigilancia activa": "monitoring on", "vigilancia en pausa": "monitoring paused",
    "conectados ahora": "connected now", "sin marcar como conocidos": "not marked as known",
    "todos identificados": "all identified", "Este equipo no usa wifi.": "This computer isn't on wifi.",
    "Pulsa para comprobar la conexión.": "Click to check the connection.",
    "Pulsa para hacer la auditoría.": "Click to run the audit.", "Sin auditar": "Not audited",
    "Sin alertas.": "No alerts.", "Sin actividad todavía.": "No activity yet.", "Descarga": "Download",
    "Subida": "Upload", "toda la casa": "whole home", "medido el": "measured on",
    "alerta(s) importantes sin revisar": "important alert(s) not reviewed",
    "alerta(s) sin revisar": "alert(s) not reviewed", "router": "router",
    "Nuevo aparato": "New device", "Se conecta": "Connects", "Se desconecta": "Disconnects", "Puertos": "Ports",
    "Cambio de IP": "IP change", "Cambio de MAC": "MAC change", "Ajuste": "Setting", "Auditoría": "Audit",
    "Bloqueo": "Block", "Desbloqueo": "Unblock", "Cambio de configuración": "Configuration change",
    # dispositivos
    "Todos": "All", "Activos": "Active", "Inactivos": "Inactive", "De confianza": "Trusted",
    "Sin confianza": "Untrusted", "Etiquetas": "Tags", "Conexión": "Connection", "Confianza": "Trust",
    "Primera vez": "First seen", "Última actividad": "Last activity", "Incluir desconectados": "Include offline",
    "Activo": "Active", "Inactivo": "Inactive", "No identificado": "Unidentified", "Propio": "Own",
    "Conocido": "Known", "Desconocido": "Unknown", "No determinado": "Undetermined", "Wifi": "Wifi",
    "Cable": "Cable",
    "Desde fuera no se puede saber si un aparato usa wifi o cable: WifiQuién no lo adivina.":
        "From the outside you can't tell whether a device uses wifi or cable: WifiQuién doesn't guess.",
    "Abrir ficha": "Open details", "Marcar como propio": "Mark as mine", "Marcar como de confianza": "Mark as trusted",
    "Quitar confianza": "Remove trust", "Copiar IP": "Copy IP", "Copiar MAC": "Copy MAC", "Bloquear…": "Block…",
    "Mostrar desconectados": "Show offline", "Desconectado": "Offline",
    "Solo se dibuja la relación que se conoce de verdad (cada aparato con el router). Rueda: zoom · arrastrar: mover":
        "Only the link that is really known is drawn (each device to the router). Wheel: zoom · drag: move",
    "Buscar aparato, IP o detalle…": "Search device, IP or detail…", "Todos los eventos": "All events",
    "Desde": "From", "Hasta": "To", "Exportar CSV…": "Export CSV…", "Exportar historial": "Export history",
    "No hay eventos con esos filtros.": "No events match those filters.", "eventos": "events",
    # ficha
    "Sin confianza asignada": "No trust assigned", "Propio (es mío)": "Own (it's mine)",
    "De confianza (familia, visitas habituales)": "Trusted (family, regular guests)",
    "Etiquetas separadas por comas (p. ej. niños, trabajo)": "Comma-separated tags (e.g. kids, work)",
    "Bloquear este aparato…": "Block this device…", "Confianza:": "Trust:", "Etiquetas:": "Tags:",
    "Fabricante": "Manufacturer", "Estado": "Status", "Historial": "History",
    "1. Cambia la contraseña del wifi en el panel del router (y usa WPA2 o WPA3).<br>2. Vuelve a conectar tus aparatos con la contraseña nueva.<br>3. Si tu router lo permite, bloquea su MAC con el filtro del router: WifiQuién te guía y comprueba después si ha funcionado.<br>WifiQuién no expulsa aparatos con trucos de red: eso se hace desde tu router.":
        "1. Change the wifi password in the router panel (and use WPA2 or WPA3).<br>2. Reconnect your devices with "
        "the new password.<br>3. If your router allows it, block its MAC with the router filter: WifiQuién guides "
        "you and then checks whether it worked.<br>WifiQuién doesn't kick devices with network tricks: that's done "
        "from your router.",
    "Este equipo y el router están protegidos contra bloqueos.": "This computer and the router are protected from blocks.",
    "Sin eventos registrados para este aparato.": "No events recorded for this device.",
    "No determinado (desde fuera no se sabe si usa wifi o cable)": "Undetermined (you can't tell wifi from cable from the outside)",
    "Presente en": "Present in", "de los últimos": "of the last", "escaneos": "scans",
    # detector de intrusos
    "Vigila la entrada de aparatos nuevos o inesperados comparando cada escaneo con lo que ya conoce. Avisa; nunca bloquea nada por su cuenta.":
        "Watches for new or unexpected devices by comparing every scan with what it already knows. It warns; it never blocks anything on its own.",
    "Ver alertas": "See alerts", "Frecuencia": "Frequency", "Sensibilidad": "Sensitivity",
    "Baja: solo aparatos nuevos y anomalías graves": "Low: only new devices and serious anomalies",
    "Normal: también aparatos sin identificar (recomendada)": "Normal: also unidentified devices (recommended)",
    "Alta: todo, incluidos cambios de IP": "High: everything, including IP changes",
    "Conectados ahora": "Connected now", "Nuevos en 7 días": "New in 7 days",
    "Un aparato desconocido <b>no es un intruso por serlo</b>: suele ser una visita, un enchufe inteligente o un móvil que ha cambiado de MAC privada. Y la MAC se puede falsificar, así que no es una prueba de identidad. Marca como de confianza lo que reconozcas; si algo no te cuadra, cambia la contraseña del wifi.":
        "An unknown device <b>isn't an intruder just for being unknown</b>: it's usually a guest, a smart plug or a "
        "phone that changed its private MAC. And MACs can be faked, so they aren't proof of identity. Mark what you "
        "recognise as trusted; if something doesn't add up, change the wifi password.",
    "Aparatos conectados sin confianza": "Connected untrusted devices",
    "Márcalos como tuyos o de confianza si los reconoces. Doble clic para abrir su ficha.":
        "Mark them as yours or trusted if you recognise them. Double-click to open details.",
    "Es mío": "It's mine", "Es de confianza": "It's trusted", "Lista de confianza": "Trusted list",
    "Los aparatos que has marcado como tuyos o de confianza. El router y este equipo cuentan siempre como de confianza.":
        "Devices you marked as yours or trusted. The router and this computer always count as trusted.",
    "Quitar de la lista": "Remove from list", "Últimas detecciones": "Latest detections",
    "Vigilancia activa": "Monitoring on", "Vigilancia en pausa": "Monitoring paused",
    "Escaneo automático cada": "Automatic scan every",
    "Te aviso aunque cierres la ventana (sigo en la bandeja).": "I'll warn you even if you close the window (I stay in the tray).",
    "Solo se analiza cuando pulsas «Escanear ahora». Actívala para vigilar en segundo plano.":
        "Analysis only runs when you click “Scan now”. Turn it on to watch in the background.",
    "Pausar vigilancia": "Pause monitoring", "Activar vigilancia": "Turn on monitoring",
    "aparatos en el último escaneo": "devices in the last scan", "conectados sin marcar": "connected, not marked",
    "en tu lista de confianza": "in your trusted list", "primeras apariciones": "first appearances",
    "Sin detecciones todavía. Cada escaneo compara la red con lo que ya conoce.":
        "No detections yet. Every scan compares the network with what it already knows.",
    "Sin revisar": "Not reviewed", "Ahora": "Now", "Este equipo": "This computer", "Router": "Router",
    # alertas
    "Todo lo que WifiQuién ha detectado, ordenado por fecha. Revisa cada alerta y márcala como revisada.":
        "Everything WifiQuién has detected, newest first. Review each alert and mark it as reviewed.",
    "Marcar todo como revisado": "Mark all as reviewed", "Solo sin revisar": "Only not reviewed",
    "Todas las gravedades": "All severities", "Todas las categorías": "All categories", "Gravedad": "Severity",
    "Fecha": "Date", "Categoría": "Category", "Aparato": "Device", "Alerta": "Alert",
    "Sin alertas": "No alerts", "Cuando WifiQuién detecte algo, aparecerá aquí.": "When WifiQuién detects something, it will show up here.",
    "Marcar como revisada": "Mark as reviewed", "Reabrir": "Reopen", "Abrir aparato": "Open device",
    "Revisada": "Reviewed", "Motivo": "Reason", "Qué hacer": "What to do",
    "Qué categorías te avisan": "Which categories alert you",
    "Activa o desactiva cada tipo de alerta, y elige cuáles salen también como notificación de Windows. Las desactivadas no se registran.":
        "Turn each alert type on or off, and choose which also appear as a Windows notification. Disabled ones aren't recorded.",
    "Registrar": "Record", "Notificar": "Notify",
    "Informativa": "Info", "Baja": "Low", "Media": "Medium", "Alta": "High", "Crítica": "Critical",
    "Nuevo aparato detectado": "New device detected", "Aparato desconocido en la red": "Unknown device on the network",
    "Aparato habitual desaparecido": "Regular device missing",
    "Aparato conocido con cambios (IP o MAC)": "Known device changed (IP or MAC)",
    "Posible anomalía en la red": "Possible network anomaly", "Seguridad (router, DHCP, DNS)": "Security (router, DHCP, DNS)",
    "Cortes de conexión": "Connection outages", "Control de acceso": "Access control",
    # auditoría
    "Revisa la configuración de tu wifi, tu router y tu red, y la resume en una nota. Solo se marca un riesgo cuando se ha comprobado; no se explota nada ni se hacen pruebas dañinas.":
        "Reviews your wifi, router and network settings and sums them up in a score. A risk is only flagged once it "
        "has been checked; nothing is exploited and no harmful tests are run.",
    "Ejecutar auditoría completa": "Run full audit", "Auditando…": "Auditing…",
    "Resumen y riesgos": "Summary and risks", "Comprobaciones de red": "Network checks",
    "PUNTUACIÓN DE SEGURIDAD": "SECURITY SCORE", "Ejecuta la auditoría para obtener la nota.": "Run the audit to get a score.",
    "Riesgos encontrados": "Risks found", "No verificable automáticamente": "Can't be checked automatically",
    "Estas cosas no se pueden comprobar desde fuera del router. No restan puntos, pero conviene revisarlas: márcalas como resueltas cuando lo hayas hecho.":
        "These can't be checked from outside the router. They don't lower the score, but they're worth reviewing: "
        "mark them as resolved once done.",
    "Comprobado y correcto": "Checked and fine", "Pendiente": "Pending", "Resuelto": "Resolved",
    "Riesgo aceptado": "Risk accepted", "Por revisar": "To review", "Cómo solucionarlo": "How to fix it",
    "Excelente": "Excellent", "Buena": "Good", "Mejorable": "Could be better", "Deficiente": "Poor",
    "Ejecuta la auditoría completa: revisa el router, el DHCP, el DNS y los puertos abiertos (tarda unos segundos).":
        "Run the full audit: it checks the router, DHCP, DNS and open ports (takes a few seconds).",
    "Aún no hay resultados.": "No results yet.", "riesgo(s) pendiente(s)": "pending risk(s)",
    "por revisar a mano": "to review by hand", "comprobaciones correctas": "checks passed",
    "Última auditoría guardada": "Last saved audit",
    "Resultado provisional con los datos disponibles (no guardado).": "Provisional result with the data available (not saved).",
    "No se ha comprobado ningún riesgo. 👍": "No risks found. 👍", "Todo revisado.": "All reviewed.",
    "Wifi ": "Wifi ", "Red local": "Local network", "Internet": "Internet",
    # control de acceso
    "Bloquea aparatos usando solo los mecanismos de administración de tu router. WifiQuién registra cada bloqueo y comprueba si de verdad ha funcionado.":
        "Block devices using only your router's own administration tools. WifiQuién records every block and checks "
        "whether it really worked.",
    "Bloquear un aparato…": "Block a device…", "Abrir panel del router": "Open router panel",
    "Router sin identificar": "Unidentified router", "Adaptador": "Adapter",
    "Este router permite bloquear desde WifiQuién.": "This router allows blocking from WifiQuién.",
    "Ningún fabricante soportado publica una forma documentada de bloquear aparatos desde otro programa, así que el bloqueo se aplica en el panel del router siguiendo la guía, y WifiQuién lo verifica.":
        "No supported manufacturer publishes a documented way to block devices from another program, so the block "
        "is applied in the router panel following the guide, and WifiQuién verifies it.",
    "Información del router (modelo y fabricante)": "Router information (model and manufacturer)",
    "Consumo total de Internet": "Total Internet usage", "Estado de la conexión": "Connection status",
    "Lista de clientes del router": "Router client list",
    "Bloquear y desbloquear aparatos desde WifiQuién": "Block and unblock devices from WifiQuién",
    "Bloqueos registrados": "Recorded blocks", "Actualizado": "Updated",
    "No hay ningún bloqueo. Para bloquear, pulsa «Bloquear un aparato…» o hazlo desde la ficha del aparato.":
        "No blocks. To block, click “Block a device…” or do it from the device details.",
    "Ya lo he aplicado en el router": "I've applied it on the router", "Quitar bloqueo": "Remove block",
    "Ya lo he quitado del router": "I've removed it from the router", "Ver guía": "See guide",
    "Listas para el router": "Lists for the router",
    "Copia estas listas para pegarlas en el filtrado MAC del router. Sirven también como copia de seguridad por si tienes que rehacer el filtro.":
        "Copy these lists to paste into the router's MAC filter. They also work as a backup in case you need to redo the filter.",
    "Copiar lista negra (bloqueados)": "Copy blocklist (blocked)", "Copiar lista blanca (de confianza)": "Copy allowlist (trusted)",
    "Cuidado con la <b>lista blanca</b>: si la activas en el router, cualquier aparato que no esté en ella se quedará sin wifi (incluidos los que compres mañana y las visitas).":
        "Careful with the <b>allowlist</b>: if you turn it on in the router, any device not on it will lose wifi "
        "(including ones you buy tomorrow and guests).",
    "Registro de operaciones": "Operations log", "Operación": "Operation", "Resultado": "Result", "Detalle": "Detail",
    "<b>Si te quedas sin acceso</b> (por ejemplo, bloqueaste un aparato por error): conéctate por cable o desde otro aparato, abre el panel del router y vacía la lista de filtrado MAC. Como último recurso, el botón de reinicio de fábrica del router borra el filtro (y toda la configuración). WifiQuién nunca bloquea este equipo ni el router.":
        "<b>If you get locked out</b> (for example, you blocked a device by mistake): connect by cable or from "
        "another device, open the router panel and clear the MAC filter list. As a last resort, the router's factory "
        "reset button wipes the filter (and all settings). WifiQuién never blocks this computer or the router.",
    "Lista copiada al portapapeles.": "List copied to the clipboard.", "La lista está vacía.": "The list is empty.",
    "No hay aparatos que se puedan bloquear. Haz un escaneo primero.": "There are no devices that can be blocked. Scan first.",
    "Bloquear aparato": "Block device", "Nombre": "Name", "Conectado": "Connected", "No conectado": "Not connected",
    "Motivo (opcional, queda en el registro)": "Reason (optional, kept in the log)",
    "Por ejemplo: no lo reconozco": "For example: I don't recognise it",
    "Tu router admite el bloqueo desde WifiQuién. Se aplicará y se comprobará.":
        "Your router supports blocking from WifiQuién. It will be applied and checked.",
    "Tu router no permite bloquear desde otro programa.": "Your router doesn't allow blocking from another program.",
    "WifiQuién registrará el bloqueo, te guiará para aplicarlo en el router y comprobará después que el aparato deja de conectarse.":
        "WifiQuién will record the block, guide you to apply it on the router and then check that the device stops connecting.",
    "Registrar bloqueo": "Record block", "Bloquear": "Block", "Cancelar": "Cancel", "Elige el aparato": "Choose the device",
    "Bloqueo registrado": "Block recorded",
    "Bloqueo registrado. Aplícalo ahora en el panel del router y vuelve para pulsar «Ya lo he aplicado en el router». Después de dos escaneos te diré si el aparato ha dejado de conectarse.":
        "Block recorded. Apply it now in the router panel and come back to click “I've applied it on the router”. "
        "After two scans I'll tell you whether the device has stopped connecting.",
    "¿Quitar el bloqueo de": "Remove the block on",
    "Pendiente de aplicar en el router": "Waiting to be applied on the router",
    "Aplicado · comprobando": "Applied · checking", "Verificado: ya no se conecta": "Verified: no longer connects",
    "Sigue conectándose": "Still connecting", "Pendiente de quitar en el router": "Waiting to be removed on the router",
    "Cómo bloquear un aparato en tu router": "How to block a device on your router",
    "Cómo desbloquear un aparato en tu router": "How to unblock a device on your router",
    # tráfico
    "Cuánto se descarga y se sube en tu red, medido de verdad por el router y por este equipo.":
        "How much is downloaded and uploaded on your network, really measured by the router and this computer.",
    "Toda la casa ahora": "Whole home now", "Este equipo ahora": "This computer now", "Internet hoy": "Internet today",
    "Internet 30 días": "Internet 30 days", "Velocidad en tiempo real": "Live speed",
    "Una muestra cada 5 segundos durante los últimos 10 minutos.": "One sample every 5 seconds over the last 10 minutes.",
    "Toda la casa": "Whole home", "Midiendo… la primera muestra tarda unos segundos.": "Measuring… the first sample takes a few seconds.",
    "Consumo histórico": "Usage history", "Solo cuenta el tiempo en que WifiQuién estaba abierto midiendo.":
        "Only counts the time WifiQuién was open and measuring.",
    "Día": "Day", "Semana": "Week", "Mes": "Month",
    "Todavía no hay consumo guardado. Deja WifiQuién abierto un rato.": "No usage saved yet. Leave WifiQuién open for a while.",
    "Picos de actividad": "Activity peaks", "Comparativas": "Comparisons", "Consumo por aparato": "Usage per device",
    "24 h": "24 h", "30 días": "30 days", "Medido": "Measured", "Midiendo": "Measuring", "Sin datos": "No data",
    "Esperando la segunda muestra…": "Waiting for the second sample…", "medido": "measured",
    "Aún no hay suficientes datos.": "Not enough data yet.", "en un minuto": "in one minute",
    "sin datos del periodo anterior": "no data for the previous period",
    "Últimas 24 h frente a las 24 h anteriores": "Last 24 h vs the 24 h before",
    "Últimos 7 días frente a los 7 anteriores": "Last 7 days vs the 7 before",
    "Últimas 24 horas": "Last 24 hours", "Últimos 7 días": "Last 7 days", "Últimos 30 días": "Last 30 days",
    "Toda la casa (Internet, según el router)": "Whole home (Internet, per the router)",
    "Este equipo (su tarjeta de red)": "This computer (its network card)",
    "<b>Qué se mide:</b> «Toda la casa» es el tráfico total de Internet que cuenta tu router (lo lee por UPnP, solo lectura). «Este equipo» es lo que pasa por la tarjeta de red de este ordenador, incluido lo que hable con otros aparatos de casa. <b>No se mide el consumo de cada aparato</b>: tu router no lo ofrece por una vía estándar y WifiQuién no captura el tráfico de nadie.":
        "<b>What is measured:</b> “Whole home” is the total Internet traffic your router counts (read over UPnP, "
        "read-only). “This computer” is what goes through this computer's network card, including traffic with "
        "other devices at home. <b>Per-device usage isn't measured</b>: your router doesn't offer it through a "
        "standard interface and WifiQuién doesn't capture anyone's traffic.",
    "Tu router no ofrece el consumo de cada aparato por una interfaz estándar, así que WifiQuién no puede medirlo sin capturar el tráfico de los demás (cosa que no hace). Si necesitas ese dato, mira el panel del router o la app de tu operadora: algunos modelos lo muestran en «Dispositivos» o «Estadísticas».":
        "Your router doesn't offer per-device usage through a standard interface, so WifiQuién can't measure it "
        "without capturing other people's traffic (which it doesn't do). If you need it, check the router panel or "
        "your provider's app: some models show it under “Devices” or “Statistics”.",
    "El router no responde por UPnP: no da el consumo total de Internet.":
        "The router doesn't answer over UPnP: no total Internet usage available.",
    "El router tiene UPnP pero no ofrece contadores de tráfico.": "The router has UPnP but offers no traffic counters.",
    "El router no ha respondido a la consulta de tráfico. Se reintentará en unos segundos.":
        "The router didn't answer the traffic query. Retrying in a few seconds.",
    # ajustes
    "Aspecto, vigilancia en segundo plano, detector de intrusos, idioma y tus datos.":
        "Appearance, background monitoring, intrusion detector, language and your data.",
    "Apariencia": "Appearance", "Tema:": "Theme:", "Claro": "Light", "Oscuro": "Dark",
    "Se guarda y se aplica al momento. También puedes cambiarlo desde el botón de la barra lateral.":
        "Saved and applied instantly. You can also change it from the sidebar button.",
    "Sensibilidad:": "Sensitivity:", "Normal (recomendada)": "Normal (recommended)",
    "Categorías de alertas…": "Alert categories…",
    "Baja: solo aparatos nuevos y anomalías. Normal: también aparatos sin identificar. Alta: además cambios de IP y aviso antes de que falte un aparato habitual (6 h).":
        "Low: only new devices and anomalies. Normal: also unidentified devices. High: also IP changes and an "
        "earlier warning when a regular device is missing (6 h).",
    "La interfaz cambia al momento.": "The interface changes instantly.",
    "Todo se guarda solo en este ordenador. WifiQuién no tiene servidor, cuentas ni telemetría. Solo sale algo a Internet en estos casos, y siempre porque tú lo activas o lo pulsas:<br>• <b>Base de fabricantes</b>: se descarga del IEEE cuando la actualizas.<br>• <b>Vigilancia de la conexión</b>: un ping a 1.1.1.1 (Cloudflare) cada minuto.<br>• <b>Test de velocidad</b>: datos de relleno con speed.cloudflare.com.<br>• <b>Comprobar DNS</b>: las mismas consultas de nombres que hace tu navegador.<br>El monitor de tráfico y el control de acceso no salen de tu red: leen los contadores del router por UPnP y los de este equipo. WifiQuién no guarda contraseñas del router ni de nada.":
        "Everything is stored only on this computer. WifiQuién has no server, accounts or telemetry. Something only "
        "goes out to the Internet in these cases, and always because you turn it on or click it:<br>• <b>Manufacturer "
        "database</b>: downloaded from the IEEE when you update it.<br>• <b>Connection monitoring</b>: a ping to "
        "1.1.1.1 (Cloudflare) every minute.<br>• <b>Speed test</b>: filler data with speed.cloudflare.com.<br>• "
        "<b>DNS check</b>: the same name lookups your browser does.<br>The traffic monitor and access control stay "
        "inside your network: they read the router's counters over UPnP and this computer's. WifiQuién stores no "
        "router passwords or any other passwords.",
}
