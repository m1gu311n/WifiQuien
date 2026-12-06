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
    return out
