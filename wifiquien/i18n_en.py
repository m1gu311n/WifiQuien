"""Traducciones al inglés de la interfaz 0.3.0 (se mezclan con i18n.EN)."""

EN_UI: dict[str, str] = {
    # menú y secciones
    "MI RED": "MY NETWORK", "CONEXIÓN": "CONNECTION", "SEGURIDAD": "SECURITY", "APRENDER": "LEARN",
    "Inicio": "Home", "Mapa de la red": "Network map", "Historial": "History", "Presencia": "Presence",
    "Velocidad y cortes": "Speed & outages", "Router": "Router", "Wifi": "Wi-Fi", "Internet": "Internet",
    "Velocidad": "Speed",
    # cabeceras de página
    "Todo lo que está conectado a tu red ahora mismo. Doble clic en uno para ver su ficha, ponerle nombre o revisar sus puertos.":
        "Everything connected to your network right now. Double-click one to see its details, name it or check its ports.",
    "Internet arriba, tu router en el centro y cada aparato conectado a él. Pasa el ratón por encima para ver los datos y haz clic para abrir su ficha.":
        "Internet at the top, your router in the middle and every device hanging from it. Hover to see details, click to open a device.",
    "Qué ha pasado en tu red: aparatos que llegan y se van, y qué ha cambiado entre dos momentos.":
        "What has happened on your network: devices coming and going, and what changed between two moments.",
    "Quién está en casa, según los móviles conectados al wifi.": "Who is home, based on the phones connected to the Wi-Fi.",
    "La señal, la banda y el canal de tu wifi, y cuántas redes vecinas compiten contigo. Se lee de tu propia conexión, sin tocar nada.":
        "Your Wi-Fi signal, band and channel, and how many neighbouring networks compete with you. Read from your own connection, nothing is changed.",
    "¿Va Internet? ¿Cuánto tarda en responder? ¿Se corta? ¿Te llega la velocidad que pagas?":
        "Is the internet up? How fast does it respond? Does it drop? Are you getting the speed you pay for?",
    "Señales de que alguien intenta colarse o espiar en tu red. WifiQuién solo observa y pregunta: no ataca ni prueba nada.":
        "Signs that someone is trying to get in or spy on your network. WifiQuién only watches and asks: it never attacks or tests anything.",
    "Comprobaciones automáticas de tu router y una lista guiada de lo que solo puedes mirar tú. Nunca se prueban contraseñas ni se cambia nada.":
        "Automatic checks of your router plus a guided list of what only you can look at. Passwords are never tried and nothing is changed.",
    "Redes explicadas con tu propia red como ejemplo. Pensado para SMR y ASIR, pero sirve para cualquiera.":
        "Networking explained using your own network as the example. Made for IT students, useful for anyone.",
    "Cómo trabaja WifiQuién en segundo plano, idioma y tus datos.": "How WifiQuién works in the background, language and your data.",
    # inicio
    "Preparando tu red…": "Getting your network ready…", "Escaneando tu red…": "Scanning your network…",
    "Hay algo que revisar en tu red": "Something on your network needs a look",
    "Tu red está bien, con algún detalle": "Your network is fine, with a couple of details",
    "Tu red está bien": "Your network is fine",
    "Lo que te recomendamos": "What we recommend",
    "Ordenado de más a menos importante. Pulsa el botón para ir directamente.":
        "Sorted from most to least important. Press the button to go straight there.",
    "Nada pendiente. Tu red está en orden.": "Nothing pending. Your network is in order.",
    "Todos conocidos": "All known", "Escaneando…": "Scanning…", "Sin escanear": "Not scanned",
    "Cable": "Cable", "No estás conectado por wifi.": "You are not connected over Wi-Fi.", "Info": "Info",
    "Sin conexión": "Offline", "Comprobando…": "Checking…",
    "Pulsa para comprobar si hay Internet y cuánto tarda.": "Click to check whether the internet works and how fast it responds.",
    "Sin comprobar": "Not checked", "Medida": "Measured", "Pulsa para medir la velocidad (opcional).": "Click to measure the speed (optional).",
    "Sin medir": "Not measured", "Aviso": "Warning", "Sin avisos": "No warnings",
    "Vigilando la suplantación del router.": "Watching for router impersonation.",
    "Pulsa para revisar tu router (no toca nada).": "Click to check your router (changes nothing).",
    "Sin revisar": "Not checked", "comprobaciones bien": "checks OK",
    "Hay un aviso de seguridad": "There is a security warning", "Ver seguridad": "See security",
    "Ver dispositivos": "See devices", "aparato(s) nuevo(s) en tu wifi": "new device(s) on your Wi-Fi",
    "Si no lo reconoces, cambia la contraseña del wifi.": "If you don't recognise it, change your Wi-Fi password.",
    "Hay más de un servidor DHCP": "There is more than one DHCP server", "Problema de conexión": "Connection problem",
    "Ver conexión": "See connection", "Tu router tiene": "Your router has", "riesgo(s)": "risk(s)", "Ver router": "See router",
    "Puertos delicados abiertos hacia Internet": "Sensitive ports open to the internet",
    "aparato(s) sin identificar": "unidentified device(s)",
    "Ábrelos, ponles nombre y márcalos como tuyos si los reconoces. Así WifiQuién solo te avisará de lo que de verdad es nuevo.":
        "Open them, name them and mark them as yours if you recognise them. Then WifiQuién will only warn you about what is really new.",
    "Revisar": "Review", "La señal del wifi es floja": "Your Wi-Fi signal is weak", "Ver wifi": "See Wi-Fi",
    "Revisa la seguridad de tu router": "Check your router's security",
    "Tarda unos segundos y no toca nada: mira el cifrado del wifi, Telnet, UPnP…":
        "Takes a few seconds and changes nothing: checks Wi-Fi encryption, Telnet, UPnP…",
    "Revisar router": "Check router", "Activa la vigilancia de la conexión": "Turn on connection monitoring",
    "Así sabrás cuándo se corta Internet y si es culpa tuya o de la operadora.":
        "So you know when the internet drops and whether it's your side or your provider's.",
    "Activar": "Turn on", "Mide la velocidad de tu conexión": "Measure your connection speed",
    "Para saber si te llega lo que pagas (usa un servidor de Cloudflare).": "To know if you get what you pay for (uses a Cloudflare server).",
    "Medir": "Measure", "nuevo(s)": "new", "sin identificar": "unidentified", "canal": "channel",
    "último escaneo": "last scan", "Red": "Network", "este equipo": "this computer",
    "dispositivos en tu red": "devices on your network", "dispositivos": "devices",
    "vigilando en segundo plano": "monitoring in the background",
    # estados
    "Bien": "Good", "Riesgo": "Risk", "Compruébalo tú": "Check it yourself", "Nuevo": "New",
    "Funciona": "Working", "Caído": "Down", "Conocido": "Known", "Sin identificar": "Unidentified",
    # dispositivos
    "Guardar informe": "Save report", "Informe de la red en HTML o PDF": "Network report as HTML or PDF",
    "Informe en PDF…": "PDF report…", "Informe en HTML…": "HTML report…", "Exportar CSV (Excel)…": "Export CSV (Excel)…",
    "Buscar por nombre, IP, MAC, fabricante o notas…": "Search by name, IP, MAC, vendor or notes…",
    "Todos": "All", "Nuevos": "New", "Conocidos": "Known", "Cámaras": "Cameras", "Vigilados (presencia)": "Watched (presence)",
    "Todas las habitaciones": "All rooms", "Habitación": "Room", "Visto": "Seen", "ahora": "now", "aparatos": "devices",
    "Parece una cámara. Míralas solo en redes tuyas o con permiso.": "Looks like a camera. Only look at cameras on your own network or with permission.",
    "En unos segundos aparecerán aquí todos tus aparatos.": "All your devices will appear here in a few seconds.",
    # mapa
    "Agrupar por habitación": "Group by room", "Sin identificar o cámara": "Unidentified or camera",
    "Rueda del ratón: zoom · arrastrar: mover": "Mouse wheel: zoom · drag: move",
    # historial
    "Actividad": "Activity", "Comparar escaneos": "Compare scans", "Detalle": "Detail", "Cambio de puertos": "Ports changed",
    "Todavía no hay cambios. Aparecerán a partir del segundo escaneo. Activa los avisos en Ajustes para que WifiQuién vigile solo.":
        "No changes yet. They will appear from the second scan on. Turn on alerts in Settings so WifiQuién keeps watch.",
    "Elige dos escaneos y WifiQuién te dice quién ha llegado y quién se ha ido entre medias.":
        "Pick two scans and WifiQuién tells you who arrived and who left in between.",
    "Desde:": "From:", "Hasta:": "To:", "Comparar": "Compare", "Atajos:": "Shortcuts:",
    "Desde hace 1 hora": "Last hour", "Desde ayer": "Since yesterday", "Desde hace una semana": "Last week",
    "Hacen falta al menos dos escaneos para comparar.": "You need at least two scans to compare.",
    "Has elegido el mismo escaneo dos veces.": "You picked the same scan twice.",
    "Han llegado": "Arrived", "Se han ido": "Left", "Nadie.": "Nobody.",
    "aparatos siguen igual en los dos escaneos.": "devices are the same in both scans.",
    # presencia
    "Elegir aparatos": "Choose devices", "Elegir aparatos…": "Choose devices…",
    "Marca los aparatos que quieras vigilar (normalmente los móviles de casa):": "Tick the devices you want to watch (usually the household phones):",
    "Cancelar": "Cancel", "Guardar": "Save",
    "Úsalo solo con aparatos de tu casa y con el conocimiento de quienes los usan. WifiQuién no localiza a nadie: solo mira si su móvil está conectado a tu wifi. Un móvil dormido puede desconectarse un rato aunque su dueño siga en casa.":
        "Only use this with your household's devices and with their owners' knowledge. WifiQuién doesn't locate anyone: it only sees whether a phone is on your Wi-Fi. A sleeping phone may drop off for a while even if its owner is home.",
    "Avisarme cuando alguien llegue o se vaya (necesita los avisos en segundo plano)":
        "Notify me when someone arrives or leaves (needs background alerts)",
    "En casa": "Home", "Fuera": "Away", "Dejar de vigilar": "Stop watching", "En casa desde": "Home since",
    "En casa desde el": "Home since", "se fue": "left",
    "Todavía no vigilas ningún aparato": "You are not watching any device yet",
    "Pulsa «Elegir aparatos…» y marca los móviles de casa.": "Click “Choose devices…” and tick the household phones.",
    "ha llegado a casa": "has arrived home", "se ha ido": "has left",
    # wifi
    "Volver a medir": "Measure again", "Señal": "Signal", "Consejos": "Tips", "Red (SSID)": "Network (SSID)",
    "Banda": "Band", "Canal": "Channel", "Velocidad del enlace": "Link speed",
    "¿Cómo de ocupados están los canales?": "How busy are the channels?",
    "Cuántas redes wifi hay en cada canal de tu banda. La barra verde es la tuya: cuanto más sola esté, mejor.":
        "How many Wi-Fi networks are on each channel of your band. The green bar is yours: the lonelier, the better.",
    "Mide el wifi para ver los canales": "Measure the Wi-Fi to see the channels", "Redes vecinas": "Neighbouring networks",
    "Midiendo…": "Measuring…", "Sin wifi": "No Wi-Fi",
    "Por encima del 50 % va bien para vídeo; por debajo del 30 % habrá cortes.": "Above 50% is fine for video; below 30% you'll get drop-outs.",
    "(oculta)": "(hidden)", "en tu canal": "on your channel", "No se pudo medir el wifi": "Couldn't measure the Wi-Fi",
    # conexión
    "Comprobar ahora": "Check now", "Comprobando la conexión…": "Checking the connection…",
    "Vigilancia en segundo plano": "Background monitoring",
    "Comprobar la conexión cada minuto y apuntar los cortes": "Check the connection every minute and log outages",
    "Privacidad: para saber si hay Internet se hace un <b>ping</b> a <b>1.1.1.1</b> (Cloudflare). No se envía ningún dato tuyo; es lo único que sale de tu red, y solo con esta opción activada o al pulsar «Comprobar ahora».":
        "Privacy: to know whether the internet works, WifiQuién <b>pings</b> <b>1.1.1.1</b> (Cloudflare). None of your data is sent; it's the only thing that leaves your network, and only with this option on or when you press “Check now”.",
    "Tiempo de respuesta (latencia)": "Response time (latency)",
    "Lo que tardan en contestar tu router y un servidor de Internet. Más bajo es mejor: por debajo de 30 ms va muy bien; picos altos o rayas rojas son tirones o cortes.":
        "How long your router and an internet server take to answer. Lower is better: under 30 ms is great; spikes or red marks are hiccups or outages.",
    "Aún no hay medidas. Activa la vigilancia o pulsa «Comprobar ahora».": "No measurements yet. Turn on monitoring or press “Check now”.",
    "Última hora": "Last hour", "Últimas 24 horas": "Last 24 hours", "Última semana": "Last week",
    "Test de velocidad": "Speed test",
    "Opcional. Descarga y sube datos de relleno a <b>speed.cloudflare.com</b> durante unos 20 segundos. Cloudflare verá tu IP pública, como cualquier web que visitas. Para un resultado fiable, para las descargas y vídeos mientras tanto.":
        "Optional. Downloads and uploads filler data to <b>speed.cloudflare.com</b> for about 20 seconds. Cloudflare will see your public IP, like any website you visit. For a reliable result, pause downloads and videos meanwhile.",
    "Bajada": "Download", "Subida": "Upload", "Latencia": "Latency", "Hacer test de velocidad": "Run speed test",
    "Cortes registrados": "Logged outages", "Sin cortes registrados. 👍": "No outages logged. 👍",
    "Midiendo… no cierres la ventana (unos 20 segundos).": "Measuring… don't close the window (about 20 seconds).",
    "Se cortó Internet (operadora)": "Internet dropped (provider)", "Se cortó la red (wifi/router)": "Network dropped (Wi-Fi/router)",
    "Empezó": "Started", "Duró": "Lasted", "comprobado": "checked", "medidas": "measurements",
    "media a Internet": "internet average", "máximo": "max", "sin respuesta": "no response",
    "Tu conexión es": "Your connection is", "Medido": "Measured", "sigue": "ongoing", "No se pudo medir": "Couldn't measure",
    # seguridad
    "Comprobar todo": "Check everything", "Suplantación del router": "Router impersonation",
    "Si la MAC de tu router cambia de repente, o dos aparatos dicen ser el router, alguien podría estar haciéndose pasar por él para espiar tu tráfico (ARP spoofing). Se comprueba solo en cada escaneo.":
        "If your router's MAC suddenly changes, or two devices claim to be the router, someone may be impersonating it to spy on your traffic (ARP spoofing). Checked automatically on every scan.",
    "He cambiado de router": "I changed my router", "Servidores DHCP": "DHCP servers",
    "En casa solo el router debería repartir direcciones IP. Si hay dos, puede ser un repetidor mal configurado… o alguien desviando tu tráfico. Se envía una sola pregunta, como hace cualquier móvil al conectarse.":
        "At home only the router should hand out IP addresses. Two of them may mean a misconfigured repeater… or someone diverting your traffic. A single question is sent, just like any phone does when it connects.",
    "DNS (la guía de nombres)": "DNS (the name directory)",
    "Comprueba a quién pregunta tu equipo por las webs y que las respuestas sean honradas. Un DNS manipulado puede llevarte a una web falsa aunque escribas bien la dirección.":
        "Checks who your computer asks for websites and that the answers are honest. A tampered DNS can send you to a fake site even if you type the address correctly.",
    "Puertos abiertos hacia Internet (UPnP)": "Ports open to the internet (UPnP)",
    "Consolas, programas de descargas o cámaras pueden abrir puertos del router hacia Internet sin avisarte. Aquí se le pregunta al router por esa lista. Solo se lee: no se abre ni se cierra nada.":
        "Consoles, download programs or cameras can open router ports to the internet without telling you. This asks the router for that list. Read-only: nothing is opened or closed.",
    "Comprobar": "Check", "Preguntando quién reparte las IPs (unos segundos)…": "Asking who hands out IPs (a few seconds)…",
    "Comprobando el DNS…": "Checking DNS…", "Preguntando al router…": "Asking the router…",
    "Aún no sé cuál es tu router. Haz un escaneo primero.": "I don't know your router yet. Run a scan first.",
    "¿Has cambiado tú de router? Guardaré la MAC del router actual como de confianza y dejaré de avisarte del cambio.":
        "Did you change your router? I'll save the current router's MAC as trusted and stop warning you about the change.",
    "Sin avisos.": "No warnings.", "Resultado": "Result", "Tu router": "Your router", "es el mismo de siempre.": "is the same as always.",
    "Servidor": "Server", "ofrece": "offers", "router": "router", "UPnP apagado": "UPnP off",
    "Que el UPnP esté apagado es lo más seguro.": "Having UPnP off is the safest option.",
    "Ningún aparato ha abierto puertos hacia Internet.": "No device has opened ports to the internet.",
    "Puerto en Internet": "Internet port", "Puerto del aparato": "Device port", "Protocolo": "Protocol", "Programa": "Program",
    "Los puertos en rojo dan acceso a servicios delicados (Telnet, escritorio remoto, compartir archivos…) desde Internet. Ciérralos en ese programa o desactiva UPnP en el router.":
        "Ports in red expose sensitive services (Telnet, remote desktop, file sharing…) to the internet. Close them in that program or turn off UPnP on the router.",
    "Son puertos que algún programa abrió para funcionar (descargas, juegos…). Si no reconoces el programa, desactiva UPnP en el router.":
        "These are ports some program opened to work (downloads, games…). If you don't recognise the program, turn off UPnP on the router.",
    # router
    "Modelo sin identificar": "Unidentified model", "Pulsa «Revisar mi router» para empezar.": "Press “Check my router” to start.",
    "Revisando tu router (unos segundos)…": "Checking your router (a few seconds)…", "No se pudo revisar": "Couldn't check",
    "Consejo": "Tip", "Cómo arreglarlo": "How to fix it", "Ya lo he comprobado": "I've checked it",
    "bien": "good", "a revisar": "to review", "riesgo": "risk", "por comprobar tú": "for you to check",
    # aprender
    "Fichas": "Cards", "Práctica guiada": "Guided lab", "Test": "Quiz", "Glosario": "Glossary",
    "abre PowerShell o una terminal y escribe:": "open PowerShell or a terminal and type:",
    "Una ficha de laboratorio que se corrige sola. Busca cada dato con el comando que se indica, escríbelo y pulsa «Corregir». WifiQuién lo compara con lo que ha medido en tu red. Al final puedes guardar la hoja para entregarla.":
        "A lab sheet that marks itself. Find each value with the suggested command, type it and press “Check answers”. WifiQuién compares it with what it measured on your network. You can save the sheet to hand it in.",
    "Nombre del alumno/a:": "Student name:", "Opcional, sale en la hoja": "Optional, printed on the sheet",
    "Sin responder": "Unanswered", "Tu respuesta": "Your answer", "Borrar respuestas": "Clear answers",
    "Guardar hoja (HTML)": "Save sheet (HTML)", "Corregir": "Check answers", "Sin datos": "No data",
    "Haz un escaneo (y mide el wifi / el DNS) para poder corregir esta pregunta.": "Run a scan (and measure Wi-Fi / DNS) to mark this question.",
    "Revisa": "Check again", "Guardar hoja": "Save sheet", "Hoja guardada. Se abre en cualquier navegador.": "Sheet saved. It opens in any browser.",
    "Busca una palabra: DHCP, MAC, latencia…": "Look up a word: DHCP, MAC, latency…",
    "No hay ninguna palabra con eso.": "No word matches that.", "WifiQuién ha medido": "WifiQuién measured", "Nota": "Score",
    "Comprobar ": "Check", "✅ Correcto.": "✅ Correct.", "❌ No era esa.": "❌ Not that one.", "Ver resultado": "See result",
    "¡Perfecto! Te sabes la red al dedillo.": "Perfect! You know your network inside out.",
    "Muy bien. Repasa las fichas de lo que has fallado y lo clavas.": "Very good. Review the cards for what you missed and you'll nail it.",
    "Repasa las fichas de Aprender y vuelve a intentarlo.": "Review the Learn cards and try again.",
    "Repetir el test": "Retake the quiz", "Test de repaso": "Review quiz", "Pregunta": "Question", "aciertos": "correct",
    "Has acertado": "You got",
    # ficha de aparato
    "Resumen": "Summary", "Puertos": "Ports", "Acciones": "Actions", "Cerrar": "Close",
    "Nombre en la red": "Network name", "Visto por primera vez": "First seen", "Visto por última vez": "Last seen",
    "ahora mismo": "right now", "Ponle un nombre (p. ej. Móvil de Ana)": "Give it a name (e.g. Ana's phone)",
    "Nombre:": "Name:", "Tipo:": "Type:", "¿Dónde está? (opcional)": "Where is it? (optional)", "Habitación:": "Room:",
    "Es mío / lo conozco": "It's mine / I know it", "Vigilar presencia (saber cuándo llega o se va)": "Watch presence (know when it arrives or leaves)",
    "Notas": "Notes", "Apuntes libres: quién lo usa, contraseña cambiada el…, etc.": "Free notes: who uses it, password changed on…, etc.",
    "Este aparato usa una MAC privada (aleatoria). Es normal en móviles y portátiles modernos; por eso no se sabe el fabricante.":
        "This device uses a private (random) MAC. That's normal on modern phones and laptops, which is why the vendor is unknown.",
    "Los puertos son las «puertas» de un aparato: cada servicio escucha en uno. Cuantos menos haya abiertos, mejor.":
        "Ports are a device's “doors”: each service listens on one. The fewer open, the better.",
    "Pulsa «Revisar puertos» para ver qué servicios tiene abiertos.": "Press “Check ports” to see which services are open.",
    "Encender a distancia (Wake-on-LAN)": "Remote power-on (Wake-on-LAN)",
    "Envía un «paquete mágico» para encender este equipo. Solo funciona si lo tiene activado en la BIOS y en la tarjeta de red, y casi siempre solo por cable.":
        "Sends a “magic packet” to power on this computer. Only works if enabled in the BIOS and network card, and almost always only over cable.",
    "Despertar este equipo": "Wake this computer", "Si no reconoces este aparato": "If you don't recognise this device",
    "1. Cambia la contraseña del wifi en el panel del router (y usa WPA2 o WPA3).<br>2. Vuelve a conectar tus aparatos con la contraseña nueva.<br>3. Si tu router lo permite, puedes bloquear su MAC (filtro MAC) mientras tanto.<br>WifiQuién no expulsa aparatos: eso se hace desde tu router, que es quien manda.":
        "1. Change the Wi-Fi password in the router panel (and use WPA2 or WPA3).<br>2. Reconnect your devices with the new password.<br>3. If your router allows it, block its MAC (MAC filter) meanwhile.<br>WifiQuién doesn't kick devices off: that's done from your router, which is in charge.",
    "Paquete de encendido enviado. Si el equipo tiene Wake-on-LAN activado y va por cable, debería encenderse en unos segundos.":
        "Power-on packet sent. If the computer has Wake-on-LAN enabled and is on cable, it should start in a few seconds.",
    "Fabricante desconocido": "Unknown vendor", "Automático": "Automatic", "No se pudo enviar": "Couldn't send",
    "Revisando los puertos más comunes...": "Checking the most common ports...", "Revisado": "Checked",
    "No hay puertos comunes abiertos.": "No common ports are open.", "Bien: cuantas menos puertas abiertas, mejor.": "Good: the fewer open doors, the better.",
    # ajustes
    "Avisos en segundo plano": "Background alerts",
    "Al cerrar la ventana, WifiQuién se queda junto al reloj (bandeja del sistema) y vigila solo.":
        "When you close the window, WifiQuién stays next to the clock (system tray) and keeps watch.",
    "Avisarme cuando un aparato vigilado llegue o se vaya (Presencia)": "Notify me when a watched device arrives or leaves (Presence)",
    "Vigilancia de la conexión": "Connection monitoring",
    "Comprobar la conexión cada minuto y apuntar los cortes y la latencia": "Check the connection every minute and log outages and latency",
    "Hace un ping a 1.1.1.1 (Cloudflare) para saber si hay Internet.": "Pings 1.1.1.1 (Cloudflare) to know whether the internet works.",
    "Idioma": "Language", "El menú cambia al momento; el resto de textos, al volver a abrir WifiQuién.":
        "The menu changes right away; the rest of the texts after reopening WifiQuién.",
    "Descarga la base OUI del IEEE para reconocer la marca de cada aparato.": "Downloads the IEEE OUI database to recognise each device's brand.",
    "Abrir carpeta de datos": "Open data folder", "Privacidad": "Privacy",
    "Todo se guarda solo en este ordenador. WifiQuién no tiene servidor, cuentas ni telemetría. Solo sale algo a Internet en estos casos, y siempre porque tú lo activas o lo pulsas:<br>• <b>Base de fabricantes</b>: se descarga del IEEE cuando la actualizas.<br>• <b>Vigilancia de la conexión</b>: un ping a 1.1.1.1 (Cloudflare) cada minuto.<br>• <b>Test de velocidad</b>: datos de relleno con speed.cloudflare.com.<br>• <b>Comprobar DNS</b>: las mismas consultas de nombres que hace tu navegador.":
        "Everything is stored only on this computer. WifiQuién has no server, accounts or telemetry. Something only leaves for the internet in these cases, always because you turn it on or press it:<br>• <b>Vendor database</b>: downloaded from the IEEE when you update it.<br>• <b>Connection monitoring</b>: a ping to 1.1.1.1 (Cloudflare) every minute.<br>• <b>Speed test</b>: filler data with speed.cloudflare.com.<br>• <b>DNS check</b>: the same name lookups your browser does.",
    "5 minutos": "5 minutes", "15 minutos": "15 minutes", "30 minutos": "30 minutes", "1 hora": "1 hour",
    "Código abierto, licencia MIT.": "Open source, MIT licence.",
    "Úsalo solo en redes tuyas o con permiso de su dueño.": "Only use it on your own networks or with the owner's permission.",
    "No se pudo cambiar": "Couldn't change",
    # frases del motor que se enseñan tal cual
    "Todo va bien: router e Internet responden.": "All good: router and internet respond.",
    "Tu red funciona, pero no hay Internet. Suele ser culpa de la operadora.":
        "Your network works, but there's no internet. Usually your provider's fault.",
    "No se llega ni al router. Revisa el wifi o el cable.": "Can't even reach the router. Check the Wi-Fi or cable.",
    "excelente": "excellent", "buena": "good", "regular": "fair", "débil": "weak", "desconocida": "unknown",
    "muy rápida": "very fast", "algo lenta": "a bit slow", "lenta": "slow",
    "muy rápida: puedes con todo a la vez": "very fast: you can do everything at once",
    "rápida: varias películas en 4K a la vez": "fast: several 4K movies at once",
    "buena: vídeo en HD y videollamadas sin problema": "good: HD video and video calls with no trouble",
    "justa: vídeo en HD para una o dos personas": "tight: HD video for one or two people",
    "lenta: el vídeo puede ir a trompicones": "slow: video may stutter", "sin medir": "not measured",
    # ventana
    "Herramienta para mirar,\nno para entrar.": "A tool to look,\nnot to break in.",
    "Buscando tu red…": "Looking for your network…",
    "Sigo vigilando tu wifi desde aquí. Clic derecho en el icono para salir.": "I'm still watching your Wi-Fi from here. Right-click the icon to quit.",
    "No se pudo escanear": "Couldn't scan", "Aviso de seguridad en tu red": "Security warning on your network",
    "Nuevo aparato en tu wifi": "New device on your Wi-Fi", "aparatos nuevos en tu wifi": "new devices on your Wi-Fi",
    "Exportar": "Export", "Exportados": "Exported", "Haz un escaneo primero.": "Run a scan first.", "Página web": "Web page",
    "Informe guardado.": "Report saved.", "No se pudo guardar": "Couldn't save", "No se pudo descargar": "Couldn't download",
    "Base de fabricantes lista": "Vendor database ready", "Vuelvo a escanear.": "Scanning again.",
}
