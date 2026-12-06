"""Modo Aprender: fichas cortas de redes con tu propia red como ejemplo.

Pensado para estudiantes de SMR y ASIR: cada ficha explica un concepto, lo enseña
con datos reales de tu red y propone un comando para comprobarlo tú.
"""

from __future__ import annotations

import ipaddress
import sys
from dataclasses import dataclass, field

from wifiquien.ports import explain

IS_WINDOWS = sys.platform.startswith("win")


@dataclass
class LearnContext:
    network: str | None = None
    local_ip: str | None = None
    local_mac: str | None = None
    gateway_ip: str | None = None
    gateway_mac: str | None = None
    gateway_vendor: str | None = None
    devices: list[tuple[str, str | None, str | None, str | None]] = field(default_factory=list)
    # (ip, mac, fabricante, nombre)
    router_ports: list[int] | None = None
    dns_servers: list[str] = field(default_factory=list)
    ipv6_own: list[str] = field(default_factory=list)
    ipv6_global: bool = False
    wifi_band: str | None = None
    wifi_channel: int | None = None
    public_ip_hint: str | None = None


@dataclass
class Card:
    title: str
    body: str  # HTML sencillo
    command: str
    command_hint: str


@dataclass
class Question:
    text: str
    options: list[str]
    correct: int          # índice de la opción correcta
    why: str


def quiz() -> list[Question]:
    """Preguntas de repaso para después de leer las fichas. Pensadas para clase (SMR/ASIR)."""
    return [
        Question(
            "¿Para qué sirve la máscara de subred (el /24)?",
            ["Para cifrar el wifi",
             "Para saber qué parte de la IP es la red y qué parte el aparato",
             "Para darle más velocidad a la red",
             "Para esconder la IP"],
            1,
            "La máscara separa la parte de red de la parte del aparato. Un /24 deja 254 aparatos.",
        ),
        Question(
            "Dentro de tu red local, ¿los aparatos se localizan entre sí por...?",
            ["Su IP", "Su nombre", "Su MAC", "Su fabricante"],
            2,
            "Dentro de la red se habla por MAC. ARP traduce una IP a la MAC correspondiente.",
        ),
        Question(
            "¿Qué hace el protocolo ARP?",
            ["Reparte las IPs", "Traduce una IP a una MAC",
             "Conecta con Internet", "Cifra las contraseñas"],
            1,
            "ARP pregunta «¿quién tiene esta IP?» y apunta la MAC que responde en la tabla ARP.",
        ),
        Question(
            "Un móvil moderno enseña una MAC distinta en cada wifi. ¿Por qué?",
            ["Está estropeado", "Para ir más rápido",
             "Para que no te sigan de una red a otra (MAC privada)", "Porque tiene virus"],
            2,
            "Es la MAC privada o aleatoria, una medida de privacidad. Por eso no se sabe su fabricante.",
        ),
        Question(
            "¿Quién reparte normalmente las direcciones IP en una casa?",
            ["El servidor DHCP, casi siempre el router", "Cada aparato se la pone a mano",
             "La operadora una por una", "El antivirus"],
            0,
            "El DHCP (el router) presta una IP a cada aparato durante un tiempo (la concesión).",
        ),
        Question(
            "Si el puerto 23 (Telnet) está abierto en un aparato, es...",
            ["Lo normal y recomendable", "Un servicio antiguo e inseguro que conviene cerrar",
             "Señal de que va rápido", "El puerto del wifi"],
            1,
            "Telnet manda todo sin cifrar. Hoy se usa SSH (puerto 22) en su lugar.",
        ),
        Question(
            "La puerta de enlace (gateway) es...",
            ["El antivirus del router", "El aparato que saca tu tráfico fuera de la red local",
             "Un puerto abierto", "La contraseña del wifi"],
            1,
            "Es el router: cuando quieres algo fuera de tu red, se lo mandas a él y lo saca a Internet.",
        ),
        Question(
            "¿Cuáles son los canales de 2,4 GHz que no se pisan entre sí?",
            ["Todos", "1, 6 y 11", "2, 4 y 8", "Solo el 1"],
            1,
            "En 2,4 GHz, los canales 1, 6 y 11 no se solapan. Por eso se recomienda usar uno de ellos.",
        ),
    ]


def _code(text: str) -> str:
    return f"<code>{text}</code>"


def cards(ctx: LearnContext) -> list[Card]:
    net = ipaddress.IPv4Network(ctx.network) if ctx.network else ipaddress.IPv4Network("192.168.1.0/24")
    ip = ctx.local_ip or "192.168.1.130"
    gw = ctx.gateway_ip or str(next(net.hosts()))
    hosts = net.num_addresses - 2
    with_mac = [d for d in ctx.devices if d[1]]
    private = [d for d in with_mac if int(d[1].split(":")[0], 16) & 2]
    named = [d for d in ctx.devices if d[3]]
    vendor_example = next(((d[1], d[2]) for d in with_mac
                           if d[2] and not d[2].startswith(("MAC privada", "Desconocido"))), None)
    ex = lambda: "ipconfig /all" if IS_WINDOWS else "ip addr"  # noqa: E731

    out: list[Card] = []

    out.append(Card(
        "Tu IP y tu subred",
        f"<p>Cada aparato de una red tiene una <b>dirección IP</b>. La de este equipo es {_code(ip)}.</p>"
        f"<p>Tu red es {_code(str(net))}. El <b>/{net.prefixlen}</b> es la máscara "
        f"({_code(str(net.netmask))}): indica qué parte de la IP es la «calle» (la red) y qué parte "
        f"el «número de portal» (el aparato).</p>"
        f"<p>En tu red caben <b>{hosts} aparatos</b>: de {_code(str(net.network_address + 1))} a "
        f"{_code(str(net.broadcast_address - 1))}. La primera dirección ({_code(str(net.network_address))}) "
        f"nombra la red y la última ({_code(str(net.broadcast_address))}) es el <i>broadcast</i>, "
        f"para hablar con todos a la vez.</p>",
        ex(), "Busca tu «Dirección IPv4» y tu «Máscara de subred».",
    ))

    gw_extra = f" Su MAC es {_code(ctx.gateway_mac)}" if ctx.gateway_mac else ""
    gw_extra += f" y la fabrica <b>{ctx.gateway_vendor}</b>." if ctx.gateway_vendor else ("." if gw_extra else "")
    out.append(Card(
        "La puerta de enlace (el router)",
        f"<p>Cuando quieres llegar a algo que <b>no está en tu red</b> (una web, un servidor de juegos), "
        f"tu equipo se lo manda a la <b>puerta de enlace</b>, que lo saca a Internet.</p>"
        f"<p>En tu casa es el router: {_code(gw)}.{gw_extra}</p>"
        f"<p>El router también hace <b>NAT</b>: todos tus aparatos salen a Internet con una sola IP pública, "
        f"la del router.</p>",
        "route print -4" if IS_WINDOWS else "ip route", "Mira la línea 0.0.0.0: la «puerta de enlace» es tu router.",
    ))

    rows = "".join(f"<tr><td>{_code(d[0])}</td><td>{_code(d[1])}</td></tr>" for d in with_mac[:5])
    out.append(Card(
        "ARP: de IP a MAC",
        "<p>Dentro de tu red, los aparatos no se hablan por IP sino por <b>MAC</b> (la dirección física "
        "de la tarjeta de red). <b>ARP</b> es el protocolo que pregunta «¿quién tiene esta IP?» y apunta "
        "la respuesta en la <b>tabla ARP</b>.</p>"
        f"<p>WifiQuién lee esa tabla. Ahora mismo en tu red:</p>"
        f"<table cellpadding='3'><tr><th align='left'>IP</th><th align='left'>MAC</th></tr>{rows}</table>"
        if rows else
        "<p>Dentro de tu red, los aparatos se hablan por <b>MAC</b>. <b>ARP</b> traduce IP a MAC. "
        "Haz un escaneo para ver ejemplos reales.</p>",
        f"arp -a -N {ip}" if IS_WINDOWS else "ip neigh", "Verás las mismas parejas IP → MAC que WifiQuién.",
    ))

    if vendor_example:
        mac, vendor = vendor_example
        oui_part = mac[:8]
        vendor_text = (f"<p>Ejemplo de tu red: la MAC {_code(mac)} empieza por {_code(oui_part)}, "
                       f"que el IEEE tiene asignado a <b>{vendor}</b>.</p>")
    else:
        vendor_text = "<p>Haz un escaneo para ver un ejemplo de tu red.</p>"
    out.append(Card(
        "MAC y fabricante (OUI)",
        "<p>Una MAC tiene 6 bytes, por ejemplo <code>F8:77:B8:12:34:56</code>. Los <b>3 primeros</b> "
        "son el <b>OUI</b>: el código que el IEEE da a cada fabricante. Por eso WifiQuién sabe la marca "
        "de tus aparatos sin preguntarles nada.</p>" + vendor_text,
        "getmac /v" if IS_WINDOWS else "ip link", "Busca la MAC de tu tarjeta y mira sus 3 primeros bytes.",
    ))

    out.append(Card(
        "MAC privada (aleatoria)",
        "<p>Para que no te sigan de wifi en wifi, los móviles y Windows inventan una <b>MAC distinta "
        "para cada red</b>. Se reconocen porque el segundo carácter es <b>2, 6, A o E</b> "
        "(bit «administrada localmente»).</p>"
        f"<p>En tu red hay <b>{len(private)}</b> aparato(s) con MAC privada"
        + (f", por ejemplo {_code(private[0][1])}" if private else "")
        + ". Como esa MAC no es del fabricante, no se puede saber la marca.</p>",
        "netsh wlan show interfaces" if IS_WINDOWS else "nmcli dev show",
        "En tu móvil: Ajustes → Wifi → tu red → Privacidad / Dirección MAC.",
    ))

    out.append(Card(
        "DHCP: quién reparte las IPs",
        "<p>Nadie configura a mano la IP de su móvil: al conectarse, el aparato grita «¿alguien me da "
        "una IP?» y el <b>servidor DHCP</b> (casi siempre el router) le presta una durante un tiempo "
        "(la <b>concesión</b>).</p>"
        f"<p>En tu red, el DHCP te dio {_code(ip)} y te dijo que la puerta de enlace es {_code(gw)}. "
        "Por eso una IP puede cambiar de un día para otro, y WifiQuién reconoce los aparatos por su "
        "MAC, no por su IP.</p>",
        "ipconfig /all" if IS_WINDOWS else "nmcli dev show",
        "Busca «Servidor DHCP» y «Concesión obtenida».",
    ))

    if ctx.router_ports:
        port_rows = "".join(f"<li><b>{p}</b> ({explain(p)[0]}): {explain(p)[1]}</li>" for p in ctx.router_ports)
        port_text = f"<p>Tu router tiene abiertos:</p><ul>{port_rows}</ul>"
    else:
        port_text = ("<p>Ve a <b>Revisión del router</b> o abre el detalle de un aparato y pulsa "
                     "«Revisar puertos» para verlo con tu red.</p>")
    out.append(Card(
        "Puertos: las puertas de cada aparato",
        "<p>Una IP es como un edificio y los <b>puertos</b> son sus puertas (del 0 al 65535). Cada "
        "servicio escucha en una: la web en el 80/443, el DNS en el 53, el escritorio remoto en el 3389.</p>"
        "<p>Un puerto <b>abierto</b> es un servicio esperando conexiones. Cuantos menos, mejor: cada "
        "puerta abierta es algo más que proteger.</p>" + port_text,
        f"Test-NetConnection {gw} -Port 80" if IS_WINDOWS else f"nc -zv {gw} 80",
        "Comprueba a mano si el puerto 80 de tu router está abierto.",
    ))

    names_text = (f"<p>En tu red, WifiQuién ha encontrado el nombre de <b>{len(named)}</b> de "
                  f"{len(ctx.devices)} aparatos.</p>") if ctx.devices else ""
    out.append(Card(
        "Nombres en la red: DNS, mDNS y NetBIOS",
        "<p>Las personas recordamos nombres, no IPs. Hay tres formas de averiguar el nombre de un aparato:</p>"
        "<ul><li><b>DNS</b>: el router apunta el nombre que cada aparato le dio al pedir IP.</li>"
        "<li><b>mDNS</b> (puerto 5353): los aparatos responden ellos mismos a «¿quién eres?». "
        "Lo usan Apple, Android, Chromecast e impresoras (nombres acabados en <i>.local</i>).</li>"
        "<li><b>NetBIOS</b> (puerto 137): el método antiguo de Windows.</li></ul>" + names_text,
        f"nslookup {gw}" if IS_WINDOWS else f"getent hosts {gw}",
        "Pregunta al DNS por el nombre de tu router.",
    ))

    out.append(Card(
        "Ping e ICMP: ¿estás ahí?",
        "<p><b>Ping</b> envía un mensaje <b>ICMP</b> «eco» y espera la respuesta. WifiQuién hace ping a "
        f"las {hosts} direcciones de tu red a la vez para ver quién contesta.</p>"
        "<p>Ojo: algunos aparatos (móviles dormidos, PCs con cortafuegos) <b>no responden al ping</b>. "
        "Por eso WifiQuién también mira la tabla ARP: aunque no contesten, para hablar con ellos hace "
        "falta su MAC.</p>"
        "<p>El <b>TTL</b> de la respuesta da una pista del sistema: 64 suele ser Linux, Android o Apple "
        "y 128, Windows.</p>",
        f"ping {gw}", "Fíjate en el TTL de la respuesta.",
    ))

    out.append(Card(
        "NAT: muchos aparatos, una sola IP pública",
        "<p>Las IPs de tu casa ({_ip}) son <b>privadas</b>: solo valen dentro de tu red. Hay tres rangos "
        "reservados para eso: <code>10.0.0.0/8</code>, <code>172.16.0.0/12</code> y "
        "<code>192.168.0.0/16</code>.</p>"
        "<p>Para salir a Internet, el router hace <b>NAT</b> (traducción de direcciones): cambia tu IP "
        "privada por <b>su IP pública</b> y apunta en una tabla qué conexión es de quién, para devolver "
        "cada respuesta al aparato correcto.</p>"
        "<p>Por eso desde Internet no se puede entrar a tus aparatos… salvo que se abra un puerto a mano "
        "o por <b>UPnP</b> (mira «Seguridad → Puertos abiertos hacia Internet»).</p>".replace("{_ip}", _code(ip)),
        "curl ifconfig.me" if not IS_WINDOWS else "nslookup myip.opendns.com resolver1.opendns.com",
        "Te dice tu IP pública: verás que no se parece a tu IP privada.",
    ))

    if ctx.dns_servers:
        dns_text = "<p>Tu equipo pregunta los nombres a: " + ", ".join(_code(s) for s in ctx.dns_servers) + ".</p>"
    else:
        dns_text = "<p>Ve a <b>Seguridad → Comprobar DNS</b> para ver a quién pregunta tu equipo.</p>"
    out.append(Card(
        "DNS a fondo: la guía telefónica de Internet",
        "<p>Cuando escribes <i>wikipedia.org</i>, tu equipo pregunta a un <b>servidor DNS</b> «¿qué IP "
        "tiene este nombre?». Si el servidor no lo sabe, pregunta a otros: primero a los servidores "
        "<b>raíz</b>, luego a los del dominio <b>.org</b> y por último al de <b>wikipedia.org</b>.</p>"
        "<p>Las respuestas se guardan un tiempo (el <b>TTL</b>) en una caché para no preguntar cada vez.</p>"
        + dns_text +
        "<p>Quien controla tu DNS puede mandarte a una web falsa aunque escribas bien la dirección. "
        "Por eso WifiQuién comprueba que tu DNS responde con honradez.</p>",
        "nslookup wikipedia.org", "Verás qué servidor responde y qué IP devuelve.",
    ))

    if ctx.ipv6_own:
        ipv6_text = ("<p>Tu equipo tiene estas direcciones IPv6: "
                     + ", ".join(_code(a) for a in ctx.ipv6_own[:3]) + ". "
                     + ("Alguna es <b>global</b> (pública): tu operadora te da IPv6."
                        if ctx.ipv6_global else
                        "Todas empiezan por <b>fe80</b>: son de <b>enlace local</b>, solo valen dentro de tu "
                        "red. Tu operadora todavía no te da IPv6 pública.") + "</p>")
    else:
        ipv6_text = "<p>Haz un escaneo para ver tus direcciones IPv6.</p>"
    out.append(Card(
        "IPv6: las direcciones del futuro (y del presente)",
        "<p>IPv4 tiene unos 4.300 millones de direcciones y se acabaron hace años; por eso existe el NAT. "
        "<b>IPv6</b> usa direcciones de 128 bits, como <code>2001:db8:84c1::1</code>: hay tantas que "
        "cada aparato puede tener la suya pública.</p>"
        "<ul><li>Se escriben en hexadecimal, en 8 grupos separados por <b>:</b>. Los ceros seguidos se "
        "abrevian con <b>::</b>.</li>"
        "<li>Las que empiezan por <b>fe80</b> son de enlace local (como una IP privada que se pone sola).</li>"
        "<li>En IPv6 no hay ARP: se usa <b>NDP</b> (descubrimiento de vecinos).</li></ul>" + ipv6_text,
        "netsh interface ipv6 show neighbors" if IS_WINDOWS else "ip -6 neigh",
        "Es la «tabla ARP» de IPv6: direcciones IPv6 y sus MAC.",
    ))

    out.append(Card(
        "VLAN: varias redes en el mismo cable",
        "<p>Una <b>VLAN</b> (red local virtual) divide un mismo switch o router en varias redes separadas "
        "que no se ven entre sí. Cada trama lleva una etiqueta (<b>802.1Q</b>) con el número de VLAN.</p>"
        "<p>En casa lo ves en la <b>red de invitados</b>: los invitados tienen Internet pero no pueden ver "
        "tus ordenadores ni tu impresora. En empresas se separan, por ejemplo, las cámaras, los "
        "ordenadores de oficina y el wifi de clientes.</p>"
        "<p>Consejo: pon los aparatos de domótica y las cámaras en la red de invitados si tu router lo "
        "permite. Si uno de ellos tiene un fallo de seguridad, no llegará a tus ordenadores.</p>",
        "ipconfig" if IS_WINDOWS else "ip -d link",
        "Si conectas a la red de invitados, verás otra subred distinta.",
    ))

    band = ctx.wifi_band or "2,4 GHz o 5 GHz"
    chan = f" en el canal {_code(str(ctx.wifi_channel))}" if ctx.wifi_channel else ""
    out.append(Card(
        "Wifi: bandas, canales e interferencias",
        f"<p>Tu wifi va por la banda de <b>{band}</b>{chan}.</p>"
        "<ul><li><b>2,4 GHz</b>: llega más lejos y atraviesa mejor las paredes, pero es más lenta y hay "
        "mucha interferencia (vecinos, microondas, Bluetooth). Solo hay 3 canales que no se pisan: "
        "<b>1, 6 y 11</b>.</li>"
        "<li><b>5 GHz</b>: más rápida y con muchos más canales, pero llega menos lejos.</li>"
        "<li><b>6 GHz</b> (wifi 6E/7): todavía más canales libres, para distancias cortas.</li></ul>"
        "<p>La señal se mide en <b>dBm</b> (-30 es excelente, -67 suficiente para vídeo, -80 apenas "
        "funciona). Windows la enseña como porcentaje.</p>",
        "netsh wlan show networks mode=bssid" if IS_WINDOWS else "nmcli dev wifi",
        "Verás las redes vecinas, su canal y su señal.",
    ))
    return out


# --------------------------------------------------------------------- glosario
GLOSSARY: dict[str, str] = {
    "ARP": "Protocolo que averigua la MAC que corresponde a una IP dentro de la red local.",
    "Ancho de banda": "Cantidad de datos que caben por la conexión por segundo. Se mide en Mbps.",
    "Banda (wifi)": "Rango de frecuencias del wifi: 2,4 GHz (más alcance), 5 GHz y 6 GHz (más velocidad).",
    "Broadcast": "Mensaje enviado a todos los aparatos de la red a la vez. Es la última IP de la subred.",
    "Canal (wifi)": "Trozo de la banda que usa una red wifi. Si muchas redes usan el mismo, se estorban.",
    "Cortafuegos": "Programa o aparato que decide qué conexiones se dejan pasar y cuáles se bloquean.",
    "DHCP": "Servicio que reparte direcciones IP automáticamente. En casa lo hace el router.",
    "DNS": "Sistema que traduce nombres (wikipedia.org) a direcciones IP.",
    "dBm": "Unidad de potencia de la señal wifi. Cuanto más cerca de 0, mejor (-50 es muy buena).",
    "Firmware": "El programa interno de un aparato (router, cámara). Hay que actualizarlo como el móvil.",
    "Gateway": "Puerta de enlace: el aparato que saca tu tráfico fuera de la red local (el router).",
    "ICMP": "Protocolo de mensajes de control. El ping lo usa para preguntar «¿estás ahí?».",
    "IP": "Dirección de un aparato en la red. En IPv4 son cuatro números del 0 al 255.",
    "IPv6": "Versión nueva de las direcciones IP, de 128 bits, escritas en hexadecimal.",
    "Latencia": "Lo que tarda un mensaje en ir y volver. Se mide en milisegundos (ms); menos es mejor.",
    "MAC": "Dirección física de la tarjeta de red, de 6 bytes. Los 3 primeros dicen el fabricante.",
    "MAC privada": "MAC inventada que usan móviles y portátiles para que no los sigan de wifi en wifi.",
    "Máscara de subred": "Indica qué parte de la IP es la red y qué parte el aparato. /24 = 255.255.255.0.",
    "mDNS": "DNS sin servidor: los aparatos responden ellos mismos a su nombre (.local).",
    "NAT": "El router cambia tus IPs privadas por su IP pública para que todos salgáis a Internet.",
    "NetBIOS": "Sistema antiguo de Windows para dar nombre a los equipos en la red local.",
    "OUI": "Los 3 primeros bytes de una MAC: el código del fabricante asignado por el IEEE.",
    "Ping": "Herramienta que comprueba si un aparato responde y cuánto tarda.",
    "Puerto": "Número (0-65535) que identifica un servicio dentro de un aparato. La web usa el 443.",
    "Router": "Aparato que conecta tu red con Internet y suele dar el wifi, el DHCP y el NAT.",
    "SSID": "El nombre de tu red wifi.",
    "Subred": "Grupo de direcciones IP que se ven directamente entre sí, sin pasar por el router.",
    "Suplantación ARP": "Ataque en el que un aparato dice ser el router para espiar el tráfico.",
    "TTL": "Tiempo de vida: en el ping, cuántos saltos le quedan al paquete; en DNS, cuánto se guarda una respuesta.",
    "UPnP": "Sistema que deja a los aparatos abrir puertos del router solos. Cómodo pero arriesgado.",
    "VLAN": "Red virtual: divide un mismo switch o router en varias redes separadas.",
    "WPA2 / WPA3": "Sistemas de cifrado del wifi. WPA3 es el más seguro; WEP y WPA ya no sirven.",
    "WPS": "Botón para conectar sin contraseña. Tiene fallos conocidos: mejor desactivarlo.",
    "Wake-on-LAN": "Encender un ordenador a distancia enviándole un «paquete mágico» por la red.",
}


def glossary_search(text: str) -> list[tuple[str, str]]:
    q = text.strip().lower()
    items = sorted(GLOSSARY.items(), key=lambda kv: kv[0].lower())
    if not q:
        return items
    return [(k, v) for k, v in items if q in k.lower() or q in v.lower()]
