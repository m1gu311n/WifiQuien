"""Textos en inglés de la 0.9.0: centro de control del aparato (diagnóstico, mensajes, control), agente de avisos,
PIN de administración, actualización desde la app y número de serie del router."""

EN_09 = {
    # --- laboratorio DDoS (educativo/defensivo)
    "Laboratorio DDoS": "DDoS lab",
    "Laboratorio DDoS: formación <b>defensiva</b>. Aquí se explica cómo funcionan los ataques de denegación de "
    "servicio en WiFi, cómo <b>detectarlos</b> y cómo <b>protegerte</b>. WifiQuién <b>no ejecuta ataques</b> de "
    "ningún tipo, ni contra la red simulada.":
        "DDoS lab: <b>defensive</b> training. It explains how denial-of-service attacks on WiFi work, how to "
        "<b>detect</b> them and how to <b>protect</b> yourself. WifiQuién <b>does not run attacks</b> of any kind, "
        "not even against the simulated network.",
    "¿Está protegida tu red?": "Is your network protected?",
    "Evaluado solo con lo que WifiQuién ya sabe (el cifrado de tu wifi). No se prueba ningún ataque.":
        "Assessed only from what WifiQuién already knows (your wifi encryption). No attack is run.",
    "Autoevaluación": "Self-check",
    "Este equipo va por cable": "This computer is on a cable",
    "Un ataque de deautenticación por radio no afecta a lo que va por cable. Para cámaras, NAS y equipos críticos, "
    "el cable es la defensa más simple.":
        "A radio deauthentication attack does not affect wired devices. For cameras, NAS and critical gear, a cable "
        "is the simplest defence.",
    "Tu wifi usa WPA3": "Your wifi uses WPA3",
    "WPA3 exige marcos de gestión protegidos (802.11w/PMF). El ataque de deautenticación clásico no funciona contra "
    "una red WPA3 bien configurada.":
        "WPA3 requires protected management frames (802.11w/PMF). The classic deauthentication attack does not work "
        "against a well-configured WPA3 network.",
    "Tu wifi usa WPA2": "Your wifi uses WPA2",
    "WPA2 protege tus datos, pero el ataque de deautenticación sigue siendo posible salvo que actives PMF (marcos "
    "de gestión protegidos). Activa «WPA2/WPA3» y «PMF obligatorio» en el router, o pasa a WPA3.":
        "WPA2 protects your data, but the deauthentication attack is still possible unless you enable PMF "
        "(protected management frames). Turn on “WPA2/WPA3” and “PMF required” in the router, or move to WPA3.",
    "Tu wifi usa WEP (obsoleto)": "Your wifi uses WEP (obsolete)",
    "WEP está roto: ni protege tus datos ni frena un DoS. Cambia a WPA2/WPA3 cuanto antes; si el router no lo "
    "permite, pide uno nuevo.":
        "WEP is broken: it neither protects your data nor stops a DoS. Switch to WPA2/WPA3 as soon as possible; if "
        "the router won't allow it, ask for a new one.",
    "Tu wifi está abierto (sin contraseña)": "Your wifi is open (no password)",
    "Sin cifrado, cualquiera a tiro de radio puede molestar la red y además leer tráfico. Pon WPA2/WPA3 con "
    "contraseña ya.":
        "With no encryption, anyone within radio range can disrupt the network and read traffic too. Set WPA2/WPA3 "
        "with a password right away.",
    "No se ha podido leer el cifrado del wifi": "Could not read the wifi encryption",
    "Haz un escaneo con el wifi conectado, o míralo en Calidad del wifi. En el panel del router debería figurar como "
    "WPA2 o WPA3.":
        "Scan with wifi connected, or check it in Wifi quality. The router panel should list it as WPA2 or WPA3.",
    "Mucho vecino en el mismo canal provoca cortes y lentitud que se parecen a un ataque. Cambiar de canal reduce "
    "los falsos positivos y mejora la señal.":
        "Many neighbours on the same channel cause drops and slowness that look like an attack. Changing channel "
        "cuts false alarms and improves signal.",
    # --- diagnóstico
    "IP o nombre (para ping, traceroute y DNS también vale uno de Internet)":
        "IP or name (ping, traceroute and DNS also accept an Internet host)",
    "Ping": "Ping",
    "Veces: ": "Count: ",
    "Ping continuo": "Continuous ping",
    "Detener": "Stop",
    "Saltos: ": "Hops: ",
    "Traceroute": "Traceroute",
    "Resolver DNS": "Resolve DNS",
    "Nombre del equipo": "Device name",
    "Puerto: ": "Port: ",
    "Prueba TCP": "TCP test",
    "Pruebas de conectividad. Solo observan: no cambian nada en el aparato. Las pruebas TCP solo se permiten contra "
    "aparatos de tu red.":
        "Connectivity tests. They only observe: nothing on the device changes. TCP tests are only allowed against "
        "devices on your network.",
    "Destino:": "Target:",
    "Este aparato no tiene IP conocida.": "This device has no known IP.",
    "La prueba TCP solo se permite contra aparatos de tu red local.":
        "The TCP test is only allowed against devices on your local network.",
    "Solo para aparatos de tu red local.": "Only for devices on your local network.",
    "Respuesta de": "Reply from",
    "Ping continuo a": "Continuous ping to",
    "veces cada": "times every",
    "respuestas": "replies",
    "media": "avg",
    "Nombre de": "Name of",
    "Disponibilidad de": "Availability of",
    "Ping continuo terminado": "Continuous ping finished",
    "Traceroute terminado": "Traceroute finished",
    "saltos": "hops",
    "llega al destino": "reaches the target",
    "no llega al destino": "does not reach the target",
    "abierto": "open",
    "cerrado": "closed",
    "sin respuesta": "no response",
    "error": "error",
    "La orden ping no devolvió nada (¿no está disponible o tardó demasiado?).":
        "The ping command returned nothing (is it unavailable or did it take too long?).",
    "No se pudo resolver el nombre.": "The name could not be resolved.",
    "Destino inaccesible (no hay ruta hasta él).": "Destination unreachable (no route to it).",
    "Sin respuesta: tiempo agotado. Puede estar apagado o su cortafuegos no responde al ping.":
        "No response: timed out. It may be off, or its firewall does not answer ping.",
    "No se pudo ejecutar traceroute (¿no está instalado? En Linux: paquete «traceroute»).":
        "Could not run traceroute (is it installed? On Linux: the “traceroute” package).",
    "Ese aparato no tiene nombre registrado (ni en el DNS ni en la red local).":
        "That device has no registered name (neither in DNS nor on the local network).",
    "El aparato responde, pero nada escucha en ese puerto.": "The device answers, but nothing listens on that port.",
    "Probablemente disponible: no responde al ping ni a puertos comunes, pero está en la tabla ARP.":
        "Probably available: it does not answer ping or common ports, but it is in the ARP table.",
    "No disponible: no responde al ping, a los puertos comunes ni aparece en la tabla ARP.":
        "Not available: no answer to ping or common ports, and not in the ARP table.",
    # --- mensajes
    "Agente: sin comprobar": "Agent: not checked",
    "Código de 6 cifras que muestra el receptor": "6-digit code shown by the receiver",
    "Cuándo:": "When:",
    "Comprobar respuesta": "Check reply",
    "Enviar aviso": "Send notice",
    "Buscando agente…": "Looking for the agent…",
    "Avisos voluntarios: el otro aparato tiene que tener el agente WifiQuién encendido (Ajustes → Recibir avisos, o "
    "«wifiquien agente») y haberte aceptado con su código. No se puede mandar texto a una IP sin nada que lo reciba.":
        "Opt-in notices: the other device must have the WifiQuién agent on (Settings → Receive notices, or "
        "“wifiquien agente”) and have accepted you with its code. Text cannot be sent to an IP with nothing there "
        "to receive it.",
    "Buscar agente": "Find agent",
    "Emparejar": "Pair",
    "Título:": "Title:",
    "Texto:": "Text:",
    "Historial con este aparato": "History with this device",
    "emparejado": "paired",
    "sin emparejar": "not paired",
    "acepta avisos": "accepts notices",
    "«No molestar» activado": "“Do not disturb” on",
    "El código tiene 6 cifras: lo muestra el receptor.": "The code has 6 digits: the receiver shows it.",
    "Emparejado. El token se guarda cifrado.": "Paired. The token is stored encrypted.",
    "Emparejado solo mientras WifiQuién esté abierto: en este sistema no se puede guardar cifrado.":
        "Paired only while WifiQuién is open: it cannot be stored encrypted on this system.",
    "Primero empareja este aparato con el código que muestra su agente.":
        "First pair this device with the code its agent shows.",
    "Elige en el historial una solicitud de autorización.": "Pick an authorization request in the history.",
    "Agente": "Agent",
    "No se pudo entregar": "Could not deliver",
    "¿Enviar este aviso a": "Send this notice to",
    "Mensaje de texto": "Text message",
    "Aviso de mantenimiento": "Maintenance notice",
    "Notificación de administración": "Administration notification",
    "Solicitud de autorización": "Authorization request",
    "Desconexión programada": "Scheduled disconnection",
    "entregado": "delivered",
    "pendiente": "pending",
    "aceptada": "accepted",
    "rechazada": "denied",
    "sin_respuesta": "no reply",
    "desconocido": "unknown",
    "Mensajes": "Messages",
    "¿Lo autorizas?": "Do you authorize it?",
    "No se pudo abrir el puerto": "Could not open port",
    # --- control
    "Funciones de tu router en WifiQuién": "Your router's features in WifiQuién",
    "Cada acción queda en el historial de Control de acceso.": "Every action is recorded in the Access control log.",
    "Desconexión administrativa": "Administrative disconnection",
    "Desconexión administrativa (expulsar sin bloquear)": "Administrative disconnection (kick without blocking)",
    "Orden de desconexión enviada al router.": "Disconnect command sent to the router.",
    "Este aparato no aparece ahora en la lista del router.": "This device is not in the router's list right now.",
    "Este equipo y el router están protegidos: no se pueden bloquear ni desconectar desde WifiQuién.":
        "This computer and the router are protected: they cannot be blocked or disconnected from WifiQuién.",
    "Desconectar ahora…": "Disconnect now…",
    "Ver clientes según el router": "See clients according to the router",
    "No lo bloquea: puede volver a conectarse en segundos.": "It does not block it: it can reconnect in seconds.",
    "No se pudo desconectar": "Could not disconnect",
    "Este aparato": "This device",
    "conectado a": "connected to",
    "¿Desconectar ahora": "Disconnect now",
    "experimental": "experimental",
    "Control": "Control",
    "Disponible": "Available",
    "Guiado (en el panel del router)": "Guided (in the router panel)",
    "Bloquear (guiado)…": "Block (guided)…",
    "No disponible": "Not available",
    "Bloqueo de asociación wifi": "Wi-Fi association block",
    "El router rechaza que el aparato se conecte al wifi (filtro MAC). No afecta a un aparato por cable y dura hasta "
    "que lo quites.":
        "The router refuses the device on Wi-Fi (MAC filter). It does not affect a wired device and lasts until you "
        "remove it.",
    "Bloqueo de acceso a Internet": "Internet access block",
    "El aparato sigue en tu red (impresoras, el móvil…), pero no sale a Internet. Sigue apareciendo en el escaneo.":
        "The device stays on your network (printers, phones…) but cannot reach the Internet. It still shows up in "
        "scans.",
    "Bloqueo de tráfico LAN": "LAN traffic block",
    "Sin Internet ni acceso al router/gateway. Solo lo hace WifiQuién Gateway (nftables).":
        "No Internet and no access to the router/gateway. Only WifiQuién Gateway (nftables) does this.",
    "El punto de acceso echa al aparato una vez, por su API de administración. NO lo bloquea: puede volver a "
    "conectarse en segundos. Útil para que coja otra banda o renueve su IP.":
        "The access point kicks the device once through its admin API. It does NOT block it: it can reconnect in "
        "seconds. Useful to make it pick another band or renew its IP.",
    # --- panel lateral y menú
    "Selecciona un aparato para ver sus datos y acciones.": "Select a device to see its details and actions.",
    "Diagnóstico (ping, traceroute…)": "Diagnostics (ping, traceroute…)",
    "Enviar aviso…": "Send notice…",
    "Control (bloqueos y desconexión)…": "Control (blocks and disconnection)…",
    "Abrir ficha": "Open card",
    "Latencia": "Latency",
    # --- actualización
    "El aviso es opcional: consulta en GitHub, como mucho una vez al día, si hay una versión más nueva. «Actualizar "
    "ahora» descarga el instalador oficial, comprueba su SHA256 y lo instala; solo cuando lo pulsas.":
        "The notice is optional: it checks GitHub at most once a day for a newer version. “Update now” downloads "
        "the official installer, verifies its SHA256 and installs it; only when you press it.",
    "Actualizar ahora": "Update now",
    "Buscando la última versión…": "Looking for the latest version…",
    "Descargando": "Downloading",
    "Versión": "Version",
    "descargada y verificada (SHA256).": "downloaded and verified (SHA256).",
    "WifiQuién se cerrará, se instalará la nueva versión y se volverá a abrir. Tus datos y ajustes se conservan.":
        "WifiQuién will close, install the new version and open again. Your data and settings are kept.",
    "No se pudo actualizar": "Could not update",
    "Instalar WifiQuién": "Install WifiQuién",
    "No se pudo iniciar el instalador": "Could not start the installer",
    "Estás usando la versión portátil: descarga el nuevo WifiQuien.exe desde la página de versiones y sustituye el "
    "que tienes. Tus datos no se pierden.":
        "You are using the portable version: download the new WifiQuien.exe from the releases page and replace "
        "yours. Your data is kept.",
    "Estás ejecutando WifiQuién desde Python: actualiza con «pip install -U wifiquien» o, si es una copia del "
    "repositorio, con «git pull». Tus datos no se pierden.":
        "You are running WifiQuién from Python: update with “pip install -U wifiquien” or, for a repository copy, "
        "with “git pull”. Your data is kept.",
    "El SHA256 del instalador no coincide con el publicado: se ha borrado y no se instala.":
        "The installer's SHA256 does not match the published one: it was deleted and will not be installed.",
    # --- número de serie
    "Número de serie": "Serial number",
    "No lo publica (míralo en la pegatina o escríbelo en Router)":
        "Not published (check the sticker or type it in Router)",
    "Número de serie del router (de la pegatina; vacío para borrarlo):":
        "Router serial number (from the sticker; empty to clear):",
    "Escribirlo a mano…": "Type it in…",
    "lo anuncia el propio router (UPnP)": "announced by the router itself (UPnP)",
    "escrito a mano": "typed in by hand",
    "tu router no lo publica (UPnP desactivado o no lo incluye). Viene en la pegatina de debajo del router: puedes "
    "escribirlo a mano.":
        "your router does not publish it (UPnP off or not included). It is on the sticker under the router: you can "
        "type it in.",
    "pulsa «Revisar mi router»": "press “Check my router”",
    # --- ajustes: agente y PIN
    "Recibir avisos de esta red": "Receive notices from this network",
    "Enciende el agente para que otros equipos con WifiQuién te puedan mandar avisos (mantenimiento, desconexiones "
    "programadas, solicitudes de autorización). Solo los que empareje con el código que se muestra aquí. Escucha en "
    "el puerto 8791 solo para la red local; Windows puede preguntar por el cortafuegos la primera vez.":
        "Turn on the agent so other computers with WifiQuién can send you notices (maintenance, scheduled "
        "disconnections, authorization requests). Only those paired with the code shown here. It listens on port "
        "8791 for the local network only; Windows may ask about the firewall the first time.",
    "Recibir avisos (agente WifiQuién encendido)": "Receive notices (WifiQuién agent on)",
    "No molestar (rechazar avisos sin apagar el agente)": "Do not disturb (reject notices without turning off the agent)",
    "Nombre con el que te ven (p. ej. Portátil de Ana)": "Name others see (e.g. Ana's laptop)",
    "Mostrar código de emparejamiento": "Show pairing code",
    "Remitentes emparejados": "Paired senders",
    "Revocar el seleccionado": "Revoke selected",
    "Avisos recibidos": "Received notices",
    "Primero enciende el agente.": "Turn on the agent first.",
    "Código": "Code",
    "caduca en": "expires in",
    "PIN de administración": "Admin PIN",
    "Opcional. Si lo pones, bloquear, pausar o desconectar aparatos y enviar avisos de administración piden el PIN "
    "(además de la confirmación). Se guarda solo un hash PBKDF2, nunca el PIN. Tras escribirlo queda desbloqueado 5 "
    "minutos.":
        "Optional. If set, blocking, pausing or disconnecting devices and sending admin notices ask for the PIN (on "
        "top of the confirmation). Only a PBKDF2 hash is stored, never the PIN. Once entered it stays unlocked for 5 "
        "minutes.",
    "PIN nuevo (de 4 a 32 caracteres):": "New PIN (4 to 32 characters):",
    "Repite el PIN nuevo:": "Repeat the new PIN:",
    "PIN guardado.": "PIN saved.",
    "PIN actual:": "Current PIN:",
    "Poner o cambiar PIN": "Set or change PIN",
    "Quitar PIN": "Remove PIN",
    "PIN puesto: las acciones administrativas lo piden.": "PIN set: administrative actions ask for it.",
    "Sin PIN: las acciones administrativas solo piden confirmación.":
        "No PIN: administrative actions only ask for confirmation.",
    "Los dos PIN no coinciden.": "The two PINs do not match.",
    "PIN incorrecto.": "Wrong PIN.",
    "PIN de administración para": "Admin PIN for",
    "El PIN actual no es correcto.": "The current PIN is not correct.",
    "El PIN debe tener entre 4 y 32 caracteres.": "The PIN must be 4 to 32 characters long.",
}
