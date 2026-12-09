"""Textos en inglés que faltaban (auditoría de la 0.8.3): páginas de la 0.7.0, primer arranque, privacidad y
subtítulos de páginas. El inglés se anuncia como traducción completa, así que no debe quedar nada en español fuera
del temario de los ciclos."""

EN_083 = {
    # calidad de la línea
    "pérdida": "loss", "Últimas 24 h": "Last 24 h", "pérdida media": "average loss",
    "Pérdida de paquetes, jitter (variación de la respuesta) y cómo se comporta la conexión cuando está llena.":
        "Packet loss, jitter (variation in response time) and how the connection behaves when it's full.",
    "Opcional. La pérdida y el jitter salen de los pings de la vigilancia (a 1.1.1.1). La prueba de saturación "
    "descarga datos de relleno de <b>speed.cloudflare.com</b> unos 10 segundos mientras hace ping. «Comparar DNS» "
    "pregunta por 5 webs conocidas a tu DNS y a Cloudflare, Google y Quad9: verán tu IP pública, pero ningún dato "
    "tuyo.": "Optional. Loss and jitter come from the monitoring pings (to 1.1.1.1). The load test downloads filler "
    "data from <b>speed.cloudflare.com</b> for about 10 seconds while pinging. “Compare DNS” asks your DNS and "
    "Cloudflare, Google and Quad9 for 5 well-known websites: they will see your public IP, but none of your data.",
    "Midiendo la latencia en reposo y con la línea llena… (unos 15 segundos)":
        "Measuring latency when idle and with the line full… (about 15 seconds)",
    "bajada durante la prueba": "download during the test", "En reposo": "Idle",
    "con la línea llena": "with the line full", "Preguntando a los servidores DNS…": "Asking the DNS servers…",
    # IP pública
    "Solo importa si entras a casa desde fuera (puertos abiertos, DNS dinámico, VPN): cuando la operadora la "
    "cambia, eso deja de funcionar.": "Only matters if you reach your home from outside (open ports, dynamic DNS, "
    "VPN): when your provider changes it, that stops working.",
    "Vigilar mi IP pública y avisarme si cambia (como mucho cada 30 minutos)":
        "Watch my public IP and tell me if it changes (at most every 30 minutes)",
    "Para saber tu IP pública hay que preguntar fuera: se consulta <b>https://1.1.1.1/cdn-cgi/trace</b> "
    "(Cloudflare). Solo con esta opción activada o al pulsar «Consultar ahora».": "To know your public IP you have "
    "to ask outside: WifiQuién queries <b>https://1.1.1.1/cdn-cgi/trace</b> (Cloudflare). Only with this option on "
    "or when you press “Check now”.",
    "desde": "since",
    # expediente para reclamar
    "Compara la velocidad medida con la contratada y reúne cortes, latencia y pérdidas en un documento para "
    "reclamar.": "Compares the measured speed with the contracted one and gathers outages, latency and loss in a "
    "document you can use to complain.",
    "Nombre de la operadora (opcional)": "Provider name (optional)",
    "Titular del contrato (opcional, no se guarda)": "Contract holder (optional, not saved)",
    "Los test se hicieron:": "The tests were run:", "de lo contratado": "of the contracted speed",
    "test de velocidad": "speed tests", "bajada media": "average download", "cortes": "outages",
    "latencia media": "average latency", "medidas de latencia": "latency measurements",
    "Guardar expediente": "Save complaint file", "Expediente guardado.": "Complaint file saved.",
    # redes gemelas
    "Redes gemelas (alguien que imita tu wifi) y puntos de acceso de tu red (router, repetidores o mesh).":
        "Evil twins (someone imitating your Wi-Fi) and your network's access points (router, repeaters or mesh).",
    "Este equipo no está conectado por wifi.": "This computer isn't connected over Wi-Fi.",
    "No se ven redes que imiten la tuya.": "No networks imitating yours can be seen.",
    "Puntos de acceso de tu red": "Your network's access points", "Conectado a": "Connected to",
    "Las redes vecinas solo se ven si el wifi está activado y Windows deja leerlas (en Windows 11 puede pedir "
    "permiso de ubicación).": "Neighbouring networks are only visible if Wi-Fi is on and Windows lets them be read "
    "(Windows 11 may ask for location permission).",
    # contraseña
    "Se comprueba aquí mismo: no se guarda ni se envía a ningún sitio y se borra al salir.":
        "It's checked right here: it isn't saved or sent anywhere and is cleared when you leave.",
    "Escribe la contraseña": "Type the password", "se tardaría": "it would take",
    "en adivinarla probando": "to guess it by trying",
    # wifi de invitados
    "Tus visitas apuntan la cámara del móvil y se conectan sin teclear la contraseña. Mejor con una red de "
    "invitados, si tu router la tiene.": "Your guests point their phone camera and connect without typing the "
    "password. Best with a guest network, if your router has one.",
    "Nombre de la red (p. ej. la de invitados)": "Network name (e.g. the guest one)",
    "Contraseña de esa red": "That network's password", "Abierta (sin contraseña)": "Open (no password)",
    "Red oculta": "Hidden network", "Red:": "Network:", "Contraseña:": "Password:", "Seguridad:": "Security:",
    "La contraseña no se guarda. Quien vea el código puede conectarse: no lo cuelgues donde lo vea gente que no "
    "quieras.": "The password isn't saved. Anyone who sees the code can connect: don't put it where people you "
    "don't want can see it.",
    "Guardar tarjeta": "Save card", "Wifi para invitados": "Guest Wi-Fi",
    "Apunta la cámara del móvil al código para conectarte.": "Point your phone camera at the code to connect.",
    # personas
    "Los aparatos agrupados por su dueño. Asigna la persona en la ficha de cada aparato (Dispositivos → doble clic "
    "→ «Persona»).": "Devices grouped by owner. Set the person in each device's card (Devices → double-click → "
    "“Person”).",
    "Mostrar quién está en casa según sus aparatos (desactivado por defecto)":
        "Show who is at home based on their devices (off by default)",
    "Saber cuándo alguien está en casa es información personal. Úsalo solo con el conocimiento de las personas de "
    "tu casa. Además no es exacto: los móviles en reposo o con MAC privada pueden salir como «fuera» aunque "
    "estén.": "Knowing when someone is at home is personal information. Only use it with the knowledge of the "
    "people in your home. It isn't exact either: idle phones or phones with a private MAC can show as “away” "
    "when they are home.",
    "Aún no hay personas. Abre un aparato y escribe de quién es en «Persona».":
        "No people yet. Open a device and type whose it is in “Person”.",
    "(presencia desactivada)": "(presence off)",
    # IP fija
    "Aparatos a los que conviene dar siempre la misma IP. WifiQuién no entra en el router: copia la lista y sigue "
    "los pasos.": "Devices that should always get the same IP. WifiQuién doesn't log in to the router: copy the "
    "list and follow the steps.",
    "No hay aparatos que lo necesiten. Marca alguno como imprescindible o revisa sus puertos.":
        "No device needs it. Mark one as essential or check its ports.",
    "Lista de aparatos a los que conviene fijar la IP en el router": "List of devices whose IP should be fixed in "
    "the router",
    # seguridad de este equipo
    "Revisa el cortafuegos de este equipo, qué programas aceptan conexiones desde la red y qué carpetas compartes. "
    "Solo lee el estado: no cambia nada.": "Checks this computer's firewall, which programs accept connections from "
    "the network and which folders you share. It only reads the state: it changes nothing.",
    "Buscar también carpetas compartidas en los aparatos de la red (puertos 445/139)":
        "Also look for shared folders on the network's devices (ports 445/139)",
    "Revisando…": "Checking…", "Revisado a las": "Checked at", "todas las interfaces": "all interfaces",
    # capturas
    "Abre una captura de Wireshark (.pcap o .pcapng) y WifiQuién te explica cada paquete. No captura nada: solo "
    "lee el archivo que elijas.": "Open a Wireshark capture (.pcap or .pcapng) and WifiQuién explains each packet. "
    "It captures nothing: it only reads the file you choose. (Explanations are in Spanish.)",
    "Abrir captura": "Open capture", "Capturas": "Captures", "No se pudo abrir": "Couldn't open",
    "paquetes": "packets", "se muestran solo los primeros": "only the first ones are shown", "Paquete": "Packet",
    # modo profesor
    "El alumnado exporta su práctica guiada («Exportar para el profesor») y tú importas todos los archivos .json "
    "para corregirlos de una vez.": "Students export their guided lab (“Export for the teacher”) and you import "
    "all the .json files to mark them in one go.",
    "Importar prácticas": "Import labs", "modificado": "modified", "Preguntas que más fallan":
        "Most-missed questions", "Exportar notas": "Export marks", "Notas exportadas.": "Marks exported.",
    # informes y MQTT
    "Modo privacidad: ocultar nombres, MAC completas y el nombre del wifi en los informes":
        "Privacy mode: hide names, full MACs and the Wi-Fi name in reports",
    "Útil para entregar el informe a un profesor, a un técnico o a la operadora.":
        "Useful when handing the report to a teacher, a technician or your provider.",
    "Publica en tu bróker MQTT los aparatos nuevos, cuántos hay conectados y, si activas «Personas», quién está en "
    "casa. Home Assistant crea las entidades solo (descubrimiento automático).": "Publishes to your MQTT broker the "
    "new devices, how many are connected and, if you turn on “People”, who is at home. Home Assistant creates the "
    "entities itself (auto-discovery).",
    "(guardada cifrada)": "(stored encrypted)", "Usar TLS (cifrado)": "Use TLS (encrypted)",
    "Descubrimiento automático de Home Assistant": "Home Assistant auto-discovery", "Bróker:": "Broker:",
    "Puerto:": "Port:", "Usuario:": "User:",
    "La contraseña se guarda cifrada con DPAPI: solo tu usuario de Windows en este equipo puede leerla.":
        "The password is stored encrypted with DPAPI: only your Windows user on this computer can read it.",
    "En este sistema la contraseña no se guarda: escríbela cada vez que abras WifiQuién.":
        "On this system the password isn't saved: type it each time you open WifiQuién.",
    "Solo se conecta al bróker que escribas (normalmente en tu red). No se envía nada a Internet.":
        "It only connects to the broker you type (normally on your network). Nothing is sent to the Internet.",
    "Guardado.": "Saved.", "Conectando…": "Connecting…",
    # primer arranque
    "WifiQuién te enseña qué aparatos hay en tu red, si tu conexión va bien y si tu wifi es seguro. Es una "
    "herramienta para mirar tu propia red, no para entrar en otras.": "WifiQuién shows you which devices are on "
    "your network, whether your connection is working well and whether your Wi-Fi is secure. It's a tool for "
    "looking at your own network, not for getting into others.",
    "Todo se guarda solo en este ordenador: sin cuentas, sin servidor y sin telemetría. Estas opciones envían algo "
    "fuera de tu red y por eso empiezan apagadas:": "Everything is stored only on this computer: no accounts, no "
    "server and no telemetry. These options send something outside your network, so they start switched off:",
    "Vigilar la conexión cada minuto (ping a 1.1.1.1 de Cloudflare)":
        "Monitor the connection every minute (ping to Cloudflare's 1.1.1.1)",
    "Avisarme de aparatos nuevos en segundo plano (no sale de tu red)":
        "Tell me about new devices in the background (doesn't leave your network)",
    "Avisarme si cambia mi IP pública (consulta a Cloudflare cada 30 min)":
        "Tell me if my public IP changes (asks Cloudflare every 30 min)",
    "Puedes cambiarlo cuando quieras en Ajustes.": "You can change this at any time in Settings.",
    "Al pulsar «Empezar», WifiQuién hará el primer escaneo de tu red: pregunta a cada IP de tu red local quién es "
    "(ARP y ping). Tarda unos segundos.": "When you press “Start”, WifiQuién runs the first scan of your network: "
    "it asks every IP on your local network who it is (ARP and ping). It takes a few seconds.",
    "Lo que encuentre en este primer escaneo se da por conocido: es el punto de partida. A partir de ahí te avisará "
    "de lo nuevo.": "Whatever this first scan finds is treated as known: it's the starting point. From then on it "
    "will tell you about anything new.",
    "Consejo: pulsa Ctrl+K en cualquier momento para buscar un aparato, una página o una acción.":
        "Tip: press Ctrl+K at any time to search for a device, a page or an action.",
    # buscador (Ctrl+K)
    "Busca un aparato (nombre, IP, MAC), una página o una acción…":
        "Search for a device (name, IP, MAC), a page or an action…",
    "Enter para abrir · Esc para cerrar · ↑↓ para moverte": "Enter to open · Esc to close · ↑↓ to move",
    "Página": "Page", "Acción": "Action",
    # inicio y subtítulos de páginas
    "Internet (1.1.1.1)": "Internet (1.1.1.1)",
    "Redes explicadas con tu propia red como ejemplo. «Fichas» para empezar desde cero; en «SMR · ASIR», el "
    "temario de los ciclos de grado medio y superior con ejercicios y exámenes por tema; en «Modo laboratorio», un "
    "minijuego para practicar.": "Networking explained with your own network as the example. “Cards” to start "
    "from scratch; in “SMR · ASIR”, the syllabus of the Spanish intermediate and advanced IT diplomas with "
    "exercises and exams by topic (in Spanish); in “Lab mode”, a mini-game to practise.",
    "Qué se guarda, cuánto tiempo y a quién se contacta. Todo se queda en este equipo salvo lo que actives tú.":
        "What is stored, for how long and who is contacted. Everything stays on this computer except what you turn "
        "on.",
    "Qué ver en el Resumen de red, la edición y lo que está por venir.":
        "What to show in the Network overview, the edition and what's coming.",
    "Estado de la instalación: versión, base de datos y herramientas del sistema que necesita WifiQuién.":
        "Installation status: version, database and the system tools WifiQuién needs.",
    "Disponibilidad, latencia, jitter, pérdida y DNS con las medidas guardadas, y dónde está el problema: tu red o "
    "el proveedor.": "Availability, latency, jitter, loss and DNS from the saved measurements, and where the problem "
    "is: your network or your provider.",
    "Actividad de cada aparato según los escaneos: horario habitual, tiempo conectado (estimado) y sistema "
    "operativo solo cuando hay pruebas.": "Each device's activity according to the scans: usual hours, time "
    "connected (estimated) and operating system only when there's evidence.",
    "Lo que se sale de lo habitual en tu red. Una anomalía no es un ataque: cada una trae la evidencia, la "
    "confianza y varias explicaciones posibles.": "What's out of the ordinary on your network. An anomaly isn't an "
    "attack: each one comes with the evidence, the confidence and several possible explanations.",
    "Informes diarios, semanales, mensuales o de un periodo, en PDF, HTML y CSV. Solo con los datos guardados en "
    "este equipo.": "Daily, weekly, monthly or custom-period reports, in PDF, HTML and CSV. Only with the data "
    "stored on this computer.",
    "Cómo controla WifiQuién los aparatos de esta red: router guiado, OpenWrt o WifiQuién Gateway.":
        "How WifiQuién controls the devices on this network: guided router, OpenWrt or WifiQuién Gateway.",
    "Las cifras clave del periodo elegido. Elige qué ver en Preferencias.":
        "The key figures for the chosen period. Choose what to show in Preferences.",
    "Bloqueos, pausas y límites de cada aparato, con su ámbito real y su estado verificado. Pulsar un botón no "
    "significa que esté bloqueado: mira la columna Estado.": "Blocks, pauses and limits for each device, with their "
    "real scope and verified state. Pressing a button doesn't mean it's blocked: check the State column.",
    "Franjas horarias por aparato (por ejemplo, sin Internet de 22:00 a 07:00). Se guardan y siguen ahí al cerrar "
    "la aplicación.": "Time slots per device (for example, no Internet from 22:00 to 07:00). They're saved and stay "
    "after you close the app.",
    "Todas las redes que WifiQuién ha visto desde este equipo (casa, trabajo, segunda residencia…). Los datos de "
    "cada una se guardan por separado.": "All the networks WifiQuién has seen from this computer (home, work, "
    "second home…). Each one's data is stored separately.",
    "Opcional. Te explica el diagnóstico de tu red en lenguaje sencillo usando la API de Claude con tu propia "
    "clave. Desactivado por defecto.": "Optional. Explains your network's diagnosis in plain language using the "
    "Claude API with your own key. Off by default.",
    "Qué canal está más libre, si un cambio ha mejorado algo y cómo llega el wifi a cada habitación. WifiQuién no "
    "cambia el router: te dice qué hacer.": "Which channel is freest, whether a change has improved anything and how "
    "the Wi-Fi reaches each room. WifiQuién doesn't change the router: it tells you what to do.",
    # ajustes: privacidad (texto corregido en la 0.8.3)
    "Todo se guarda solo en este ordenador. WifiQuién no tiene servidor, cuentas ni telemetría. Solo sale algo a "
    "Internet en estos casos, y siempre porque tú lo activas o lo pulsas:<br>"
    "• <b>Base de fabricantes</b>: se descarga del IEEE cuando la actualizas.<br>"
    "• <b>Vigilancia de la conexión</b>: un ping a 1.1.1.1 (Cloudflare) cada minuto.<br>"
    "• <b>Test de velocidad</b>: datos de relleno con speed.cloudflare.com.<br>"
    "• <b>Comprobar DNS</b>: las mismas consultas de nombres que hace tu navegador.<br>"
    "• <b>Prueba de saturación</b>: datos de relleno de speed.cloudflare.com mientras hace ping a 1.1.1.1.<br>"
    "• <b>Comparar DNS</b>: preguntas por 5 webs conocidas a Cloudflare, Google y Quad9.<br>"
    "• <b>IP pública</b>: una consulta a 1.1.1.1/cdn-cgi/trace como mucho cada 30 minutos.<br>"
    "• <b>MQTT</b>: solo a tu bróker (normalmente en tu red), si lo configuras.<br>"
    "• <b>Aviso de nuevas versiones</b> (desactivado): api.github.com, como mucho una vez al día.<br>"
    "• <b>Asistente IA</b> (desactivado): el resumen anónimo que tú revisas, a api.anthropic.com, solo al "
    "pulsar «Enviar».<br>"
    "El monitor de tráfico y el control de acceso no salen de tu red: leen los contadores del router por UPnP "
    "y los de este equipo. Las contraseñas que escribes (router con API, WifiQuién Gateway, bróker MQTT y la "
    "clave del asistente) se guardan cifradas con DPAPI, que solo tu usuario de Windows puede leer; en otros "
    "sistemas no se guardan.":
        "Everything is stored only on this computer. WifiQuién has no server, accounts or telemetry. Something goes "
        "to the Internet only in these cases, and always because you turn it on or press it:<br>"
        "• <b>Vendor database</b>: downloaded from the IEEE when you update it.<br>"
        "• <b>Connection monitoring</b>: a ping to 1.1.1.1 (Cloudflare) every minute.<br>"
        "• <b>Speed test</b>: filler data with speed.cloudflare.com.<br>"
        "• <b>Check DNS</b>: the same name lookups your browser makes.<br>"
        "• <b>Load test</b>: filler data from speed.cloudflare.com while pinging 1.1.1.1.<br>"
        "• <b>Compare DNS</b>: asks Cloudflare, Google and Quad9 for 5 well-known websites.<br>"
        "• <b>Public IP</b>: one query to 1.1.1.1/cdn-cgi/trace at most every 30 minutes.<br>"
        "• <b>MQTT</b>: only to your broker (normally on your network), if you set it up.<br>"
        "• <b>New version notice</b> (off): api.github.com, at most once a day.<br>"
        "• <b>AI assistant</b> (off): the anonymous summary you review, to api.anthropic.com, only when you press "
        "“Send”.<br>"
        "The traffic monitor and access control don't leave your network: they read the router's counters over "
        "UPnP and this computer's. The passwords you type (router API, WifiQuién Gateway, MQTT broker and the "
        "assistant key) are stored encrypted with DPAPI, which only your Windows user can read; on other systems "
        "they aren't saved.",
    "No se pudo guardar la contraseña cifrada": "Couldn't save the encrypted password",
}

EN_083.update({
    # mensajes de los módulos que se traducen al mostrarse
    "Aún no hay medidas: activa la vigilancia de la conexión.":
        "No measurements yet: turn on connection monitoring.",
    "Conexión estable en el periodo medido.": "Stable connection over the measured period.",
    "La mayoría de problemas están en tu red local (wifi o router).":
        "Most problems are on your local network (Wi-Fi or router).",
    "La mayoría de problemas parecen del proveedor de Internet (el router respondía).":
        "Most problems seem to come from your Internet provider (the router was responding).",
    "Sin incidencias destacadas.": "No notable incidents.",
    "Disponibilidad": "Availability", "Jitter": "Jitter", "Pérdida": "Loss",
    "Filtrar dominios (DNS)": "Filter domains (DNS)",
    "Limitar la velocidad de un aparato": "Limit a device's speed",
    "Horarios que se cumplen aunque WifiQuién esté cerrado": "Schedules that apply even when WifiQuién is closed",
    "Horario no válido": "Invalid schedule",
    "Lo cumple el gateway, aunque WifiQuién esté cerrado.": "The gateway enforces it, even when WifiQuién is closed.",
    "Lo aplica WifiQuién mientras está abierto; al abrirlo recupera el estado correcto. Si está cerrado al acabar "
    "la franja, el bloqueo sigue hasta que lo abras.": "WifiQuién applies it while it's open; when opened it restores "
    "the correct state. If it's closed when the slot ends, the block stays until you open it.",
    "Tu router no se puede controlar desde aquí: WifiQuién te avisará para que lo hagas en su panel.":
        "Your router can't be controlled from here: WifiQuién will remind you to do it in its admin panel.",
})
