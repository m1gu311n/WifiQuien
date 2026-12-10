"""Temario de nivel ASIR: fichas por módulo, banco de preguntas, casos prácticos y chuleta de comandos.

Complementa a learn.py (nivel básico/SMR). Los módulos siguen el ciclo de Administración de Sistemas
Informáticos en Red:
  PAR  Planificación y Administración de Redes
  SRI  Servicios de Red e Internet
  SAD  Seguridad y Alta Disponibilidad
Siempre que se puede, cada ficha usa los datos reales de tu red (los mismos que ve WifiQuién).
"""

from __future__ import annotations

import ipaddress
import random
import sys
from dataclasses import dataclass

from wifiquien.learn import Card, LearnContext, Question
from wifiquien.subnetting import eui64_link_local, ipv4_info

IS_WINDOWS = sys.platform.startswith("win")

MODULES = {
    "PAR": "Planificación y Administración de Redes",
    "SRI": "Servicios de Red e Internet",
    "SAD": "Seguridad y Alta Disponibilidad",
}


@dataclass
class AsirCard(Card):
    module: str = "PAR"


def _c(text: str) -> str:
    return f"<code>{text}</code>"


def _table(head: list[str], rows: list[list[str]]) -> str:
    th = "".join(f"<th align='left'>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table cellpadding='4' cellspacing='0' border='1' style='border-collapse:collapse'><tr>{th}</tr>{body}</table>"


def _cmd(win: str, linux: str) -> str:
    return win if IS_WINDOWS else linux


# ------------------------------------------------------------------------------------------- fichas

def cards(ctx: LearnContext) -> list[AsirCard]:
    try:
        net = ipaddress.IPv4Network(ctx.network) if ctx.network else ipaddress.IPv4Network("192.168.1.0/24")
    except ValueError:
        net = ipaddress.IPv4Network("192.168.1.0/24")
    ip = ctx.local_ip or str(net.network_address + 130 if net.num_addresses > 131 else net.network_address + 1)
    gw = ctx.gateway_ip or str(next(net.hosts()))
    info = ipv4_info(f"{ip}/{net.prefixlen}")
    out: list[AsirCard] = []

    def add(module, title, body, command, hint):
        out.append(AsirCard(title, body, command, hint, module))

    # ------------------------------------------------------------------------------------- PAR
    add("PAR", "Modelos OSI y TCP/IP: encapsulación",
        "<p>El modelo <b>OSI</b> tiene 7 capas y el modelo <b>TCP/IP</b>, 4. Cada capa añade su cabecera a los "
        "datos de la de arriba (<b>encapsulación</b>) y el receptor las quita en orden inverso.</p>"
        + _table(["OSI", "TCP/IP", "PDU", "Ejemplos", "Dónde lo ves en WifiQuién"], [
            ["7 Aplicación · 6 Presentación · 5 Sesión", "Aplicación", "Datos", "HTTP, DNS, DHCP, SSH",
             "Comprobar DNS, revisión del router"],
            ["4 Transporte", "Transporte", "Segmento (TCP) / datagrama (UDP)", "TCP, UDP", "Puertos abiertos"],
            ["3 Red", "Internet", "Paquete", "IPv4, IPv6, ICMP", "Escaneo por ping, IPv6"],
            ["2 Enlace", "Acceso a la red", "Trama", "Ethernet, 802.11, ARP", "Tabla ARP, MAC, fabricante"],
            ["1 Física", "Acceso a la red", "Bits", "Cable, radio", "Señal wifi en dBm"],
        ])
        + "<p>Truco para el examen: el <b>switch</b> trabaja en capa 2 (mira MAC), el <b>router</b> en capa 3 "
          "(mira IP) y un <b>cortafuegos con estado</b> llega hasta la 4 (puertos y conexiones) o más.</p>",
        _cmd("tracert -d 8.8.8.8", "traceroute -n 8.8.8.8"),
        "Cada línea es un router (capa 3) entre tú e Internet.")

    subs = list(net.subnets(prefixlen_diff=2)) if net.prefixlen <= 28 else [net]
    sub_rows = [[_c(str(s)), _c(str(s.network_address + 1)), _c(str(s.broadcast_address - 1)),
                 _c(str(s.broadcast_address)), str(s.num_addresses - 2)] for s in subs[:4]]
    add("PAR", "Subnetting con tu propia red",
        f"<p>Tu equipo es {_c(info.ip)}/{info.prefix}. En binario:</p>"
        f"<p>{_c(info.ip_bits)} (IP)<br>{_c(info.mask_bits)} (máscara {info.netmask})</p>"
        f"<p>Los <b>{info.prefix}</b> primeros bits son la red ({_c(info.net_bits)}) y los "
        f"<b>{32 - info.prefix}</b> últimos, el equipo ({_c(info.host_bits or '—')}). Haciendo un <b>AND</b> "
        f"entre IP y máscara sale la red {_c(info.network)}; poniendo a 1 los bits de equipo, el broadcast "
        f"{_c(info.broadcast)}. Wildcard: {_c(info.wildcard)}.</p>"
        + (f"<p>Si <b>tomas prestados 2 bits</b> de la parte de equipo (/{info.prefix + 2}) tu red se divide en "
           f"4 subredes de {subs[0].num_addresses - 2} equipos:</p>"
           + _table(["Subred", "Primer equipo", "Último equipo", "Broadcast", "Equipos"], sub_rows)
           if len(subs) > 1 else "")
        + "<p>Fórmulas: subredes = 2<sup>bits prestados</sup>; equipos por subred = 2<sup>bits de equipo</sup> − 2. "
          "Practica en <b>ASIR → Subnetting</b>, que genera ejercicios nuevos y los corrige.</p>",
        _cmd("ipconfig", "ip -4 addr"), "Comprueba tu IP y tu máscara y repite el cálculo a mano.")

    add("PAR", "VLSM y sumarización de rutas",
        "<p>Con <b>VLSM</b> (máscara de longitud variable) cada subred tiene el tamaño que necesita en vez de "
        "partir la red en trozos iguales. Método: ordenar de mayor a menor número de equipos, asignar a cada una "
        "el prefijo mínimo y colocarlas seguidas, cada una alineada a su tamaño.</p>"
        "<p>Ejemplo con 192.168.10.0/24: Administración 60 equipos → /26 (192.168.10.0), Ventas 28 → /27 "
        "(192.168.10.64), Dirección 12 → /28 (192.168.10.96) y un enlace entre routers de 2 → /30 "
        "(192.168.10.112). Sobran 192.168.10.116 en adelante para crecer.</p>"
        "<p>La <b>sumarización</b> (o superredes) es lo contrario: anunciar varias redes contiguas con una sola "
        "ruta. 192.168.0.0/24, .1.0/24, .2.0/24 y .3.0/24 comparten los 22 primeros bits → "
        f"{_c('192.168.0.0/22')}. Las tablas de rutas son más pequeñas y los cambios de una subred no se propagan.</p>",
        "WifiQuién → Aprender → ASIR → Subnetting (planificador VLSM)",
        "Mete tus departamentos y comprueba tu reparto con el planificador.")

    add("PAR", "Ethernet y switching",
        "<p>Un <b>switch</b> aprende en qué puerto está cada MAC mirando el origen de las tramas y lo guarda en "
        "su <b>tabla CAM</b>. Si conoce el destino, envía la trama solo por ese puerto; si no, la "
        "<b>inunda</b> por todos (igual que un broadcast).</p>"
        "<ul><li>Cada puerto de switch es un <b>dominio de colisión</b> propio; con full dúplex ya no hay "
        "colisiones.</li><li>Todo lo que está en la misma VLAN es un <b>dominio de broadcast</b>; solo un router "
        "(o un switch de capa 3) lo corta.</li><li>Trama Ethernet II: MAC destino, MAC origen, EtherType "
        "(0x0800 IPv4, 0x86DD IPv6, 0x0806 ARP, 0x8100 etiqueta 802.1Q), datos (46–1500 bytes: la <b>MTU</b>) "
        "y FCS (CRC).</li><li>Cableado: categoría 5e para 1 Gbps y 6A para 10 Gbps hasta 100 m; norma "
        "T568B la más usada en España.</li></ul>",
        _cmd("netsh interface ipv4 show subinterfaces", "ip link show"),
        "Mira la MTU de tu interfaz: lo normal en Ethernet es 1500.")

    add("PAR", "VLAN, enlaces troncales y enrutamiento entre VLAN",
        "<p>Una VLAN es un dominio de broadcast separado dentro del mismo switch. Tipos de puerto:</p>"
        "<ul><li><b>Acceso</b>: pertenece a una sola VLAN; el equipo conectado no sabe nada de etiquetas.</li>"
        "<li><b>Troncal (trunk)</b>: lleva varias VLAN con la etiqueta <b>802.1Q</b> de 4 bytes (VLAN ID de 12 "
        "bits: de 1 a 4094). La <b>VLAN nativa</b> va sin etiquetar; conviene cambiarla de la 1 y no usarla para "
        "equipos.</li></ul>"
        "<p>Para que dos VLAN se hablen hace falta capa 3: un router con subinterfaces "
        "(<b>router-on-a-stick</b>), un <b>switch de capa 3</b> con interfaces SVI o un cortafuegos que además "
        "filtre qué puede pasar de una a otra.</p>"
        "<p>Diseño típico: VLAN 10 administración, 20 usuarios, 30 servidores, 40 VoIP, 99 gestión de "
        "switches y una para invitados sin acceso a las demás.</p>",
        "show vlan brief   (Cisco IOS)",
        "En un switch gestionable: lista las VLAN y qué puertos tiene cada una.")

    add("PAR", "STP: evitar bucles en la red",
        "<p>Si conectas dos switches por dos cables tienes redundancia… y un <b>bucle</b>: los broadcasts dan "
        "vueltas sin fin (tormenta de broadcast) y la red se cae en segundos, porque Ethernet no tiene TTL.</p>"
        "<p><b>STP</b> (802.1D) lo evita bloqueando los enlaces sobrantes:</p>"
        "<ol><li>Se elige el <b>puente raíz</b>: el de menor Bridge ID (prioridad, 32768 por defecto, + MAC).</li>"
        "<li>Cada switch elige su <b>puerto raíz</b>: el de menor coste hacia la raíz.</li>"
        "<li>En cada segmento hay un <b>puerto designado</b>; los demás se <b>bloquean</b>.</li></ol>"
        "<p>Los switches se intercambian <b>BPDU</b>. El STP clásico tarda 30–50 s en converger; <b>RSTP</b> "
        "(802.1w) lo hace en pocos segundos. Buenas prácticas: fijar a mano qué switch es la raíz, activar "
        "<i>PortFast</i> y <i>BPDU Guard</i> en los puertos de equipos.</p>",
        "show spanning-tree   (Cisco IOS)", "Muestra la raíz, los costes y qué puertos están bloqueados.")

    add("PAR", "Enrutamiento: tabla de rutas y protocolos",
        f"<p>Tu equipo tiene una ruta para su red ({_c(str(net))}, entrega directa) y una <b>ruta por defecto</b> "
        f"(0.0.0.0/0) hacia {_c(gw)}. Para cada paquete, el router elige la ruta con el <b>prefijo más largo</b> "
        "que coincide con el destino.</p>"
        "<p>Si hay varias rutas al mismo destino aprendidas de distintas formas, gana la de menor <b>distancia "
        "administrativa</b> (valores de Cisco):</p>"
        + _table(["Origen", "Distancia", "Notas"], [
            ["Conectada", "0", "Red de una interfaz propia"], ["Estática", "1", "Escrita a mano"],
            ["EIGRP", "90", "Propietario de Cisco"], ["OSPF", "110", "Estado de enlace, métrica = coste"],
            ["RIP v2", "120", "Vector distancia, métrica = saltos (máx. 15)"]])
        + "<p>Entre rutas del mismo protocolo decide la <b>métrica</b>. Estático: simple y predecible, pero no "
          "se adapta. Dinámico: se adapta a caídas, a cambio de más configuración y tráfico de control. Entre "
          "operadoras se usa <b>BGP</b>.</p>",
        _cmd("route print -4", "ip route"), "Busca la ruta 0.0.0.0 y la de tu red local.")

    add("PAR", "TCP y UDP: la capa de transporte",
        "<p><b>TCP</b> es fiable y orientado a conexión: numera los bytes, confirma lo recibido (ACK), "
        "reenvía lo perdido y regula la velocidad (ventana). Se abre con el <b>saludo en tres pasos</b>:</p>"
        "<p>cliente → <b>SYN</b> · servidor → <b>SYN+ACK</b> · cliente → <b>ACK</b>. Se cierra con FIN/ACK "
        "(o se corta con RST).</p>"
        "<p><b>UDP</b> no confirma nada: menos retardo y menos cabecera (8 bytes frente a 20). Se usa en DNS, "
        "DHCP, NTP, SNMP, VoIP, juegos y vídeo en directo. QUIC (HTTP/3) va sobre UDP.</p>"
        "<p>Una conexión se identifica por 5 datos: protocolo, IP y puerto de origen, IP y puerto de destino. "
        "Puertos: 0–1023 bien conocidos, 1024–49151 registrados, 49152–65535 dinámicos (los que usa el "
        "cliente).</p>",
        _cmd("netstat -ano | findstr ESTABLISHED", "ss -tunp"),
        "Tus conexiones abiertas ahora: IP:puerto local y remoto.")

    eui = eui64_link_local(ctx.local_mac) if ctx.local_mac else None
    own6 = ", ".join(_c(a) for a in ctx.ipv6_own[:3]) if ctx.ipv6_own else None
    add("PAR", "IPv6 para administradores",
        "<p>Tipos de dirección: <b>global unicast</b> (2000::/3, pública), <b>única local</b> (fc00::/7, "
        "la «privada» de IPv6), <b>enlace local</b> (fe80::/10, siempre presente) y <b>multicast</b> (ff00::/8). "
        "En IPv6 no hay broadcast: se usa multicast (ff02::1 = todos los nodos del enlace).</p>"
        "<p>Lo normal es una red /64 por segmento; a un cliente o a una sede se le da un /48 o un /56. Formas de "
        "configurar: estática, <b>SLAAC</b> (el router anuncia el prefijo con mensajes RA y el equipo pone su "
        "parte), <b>DHCPv6</b> con estado o SLAAC + DHCPv6 sin estado (solo para el DNS).</p>"
        "<p>La parte de equipo puede salir de la MAC (<b>EUI-64</b>) o ser aleatoria (extensiones de privacidad, "
        "lo que hace Windows por defecto).</p>"
        + (f"<p>Con tu MAC ({_c(ctx.local_mac)}), la dirección EUI-64 de enlace local sería {_c(eui)}.</p>"
           if eui else "")
        + (f"<p>Tu equipo tiene ahora: {own6}.</p>" if own6 else ""),
        _cmd("netsh interface ipv6 show addresses", "ip -6 addr"),
        "Compara tu fe80:: con la EUI-64 de la ficha: si no coincide, tu sistema la genera aleatoria.")

    add("PAR", "Wifi profesional: estándares y seguridad",
        _table(["Nombre", "Estándar", "Bandas", "Novedad"], [
            ["Wi-Fi 4", "802.11n", "2,4 y 5 GHz", "MIMO, canales de 40 MHz"],
            ["Wi-Fi 5", "802.11ac", "5 GHz", "Canales de 80/160 MHz, MU-MIMO de bajada"],
            ["Wi-Fi 6 / 6E", "802.11ax", "2,4, 5 (y 6 GHz en 6E)", "OFDMA, BSS Coloring, TWT"],
            ["Wi-Fi 7", "802.11be", "2,4, 5 y 6 GHz", "Canales de 320 MHz, MLO (varias bandas a la vez)"]])
        + "<p><b>Personal (PSK/SAE)</b>: una contraseña para todos. <b>Empresarial (802.1X)</b>: cada usuario "
          "entra con sus credenciales o un certificado, el punto de acceso pregunta a un servidor <b>RADIUS</b> "
          "y se usa EAP (PEAP, EAP-TLS). Si alguien se va de la empresa se le da de baja a él solo.</p>"
          "<p>En una empresa los puntos de acceso los gestiona una <b>controladora</b> y se planifican canales "
          "sin solape (1/6/11 en 2,4 GHz), potencia moderada y roaming rápido (802.11r/k/v).</p>",
        _cmd("netsh wlan show interfaces", "iw dev"), "Mira el tipo de autenticación (WPA2-Personal, WPA3…).")

    # ------------------------------------------------------------------------------------- SRI
    add("SRI", "DHCP a fondo: DORA, reservas y relay",
        "<p>Un cliente consigue IP en cuatro pasos (<b>DORA</b>), por UDP 67 (servidor) y 68 (cliente):</p>"
        "<ol><li><b>Discover</b>: el cliente pregunta por broadcast.</li><li><b>Offer</b>: el servidor le "
        "ofrece una IP.</li><li><b>Request</b>: el cliente la pide (también por broadcast, para que los demás "
        "servidores sepan que no aceptó su oferta).</li><li><b>Ack</b>: el servidor la confirma.</li></ol>"
        "<p>A mitad de la concesión (T1, 50 %) el cliente intenta renovarla con su servidor; al 87,5 % (T2) "
        "con cualquiera. Opciones más usadas: 1 máscara, 3 puerta de enlace, 6 DNS, 15 dominio, 51 tiempo de "
        "concesión, 66/67 arranque por red (PXE).</p>"
        "<p>Como el Discover es broadcast, no pasa de un router: hace falta un <b>agente relay</b> "
        f"({_c('ip helper-address')} en Cisco) para tener un solo servidor DHCP para varias VLAN. Las "
        "<b>reservas</b> dan siempre la misma IP a una MAC (WifiQuién te ayuda en «Reservas DHCP»).</p>",
        _cmd("ipconfig /release; ipconfig /renew", "sudo dhclient -v -r && sudo dhclient -v"),
        "Verás el proceso de pedir IP de nuevo (corta la red unos segundos).")

    dns_txt = ("<p>Tu equipo pregunta a: " + ", ".join(_c(s) for s in ctx.dns_servers) + ".</p>"
               if ctx.dns_servers else "")
    add("SRI", "DNS a fondo: zonas y registros",
        "<p>Un servidor <b>autoritativo</b> guarda las zonas de un dominio; un <b>resolutor recursivo</b> busca "
        "la respuesta por ti preguntando de forma <b>iterativa</b> a la raíz, al TLD y al autoritativo, y la "
        "guarda en caché el tiempo que marca el TTL.</p>"
        + _table(["Registro", "Para qué sirve"], [
            ["A / AAAA", "Nombre → IPv4 / IPv6"], ["CNAME", "Alias de otro nombre"],
            ["MX", "Servidor de correo del dominio (con prioridad)"], ["NS", "Servidores autoritativos de la zona"],
            ["SOA", "Datos de la zona: servidor principal, correo del responsable, número de serie, tiempos"],
            ["PTR", "IP → nombre (zona inversa, in-addr.arpa)"], ["TXT", "Texto libre: SPF, DKIM, verificaciones"],
            ["SRV", "Servicio, puerto y servidor (_ldap._tcp, lo usa Active Directory)"]])
        + "<p>El servidor <b>secundario</b> copia la zona del primario con transferencias (AXFR/IXFR, por TCP 53), "
          "que hay que limitar a los secundarios. <b>DNSSEC</b> firma las respuestas para que no se puedan "
          "falsificar. Servidores habituales: BIND, Windows Server DNS, Unbound, dnsmasq.</p>" + dns_txt,
        _cmd("nslookup -type=mx gmail.com", "dig mx gmail.com"),
        "Pide los servidores de correo de un dominio; prueba también -type=ns y -type=soa.")

    add("SRI", "Servicios web: HTTP, HTTPS y servidores",
        "<p><b>HTTP</b> (TCP 80) es texto: el cliente manda un método (GET, POST, PUT, DELETE…) y el servidor "
        "responde con un código: <b>2xx</b> bien (200), <b>3xx</b> redirección (301, 302), <b>4xx</b> error "
        "del cliente (401, 403, 404) y <b>5xx</b> error del servidor (500, 502, 503).</p>"
        "<p><b>HTTPS</b> (TCP 443) mete HTTP dentro de <b>TLS</b>: el servidor presenta un <b>certificado</b> "
        "firmado por una autoridad (CA) en la que confía el navegador y se acuerda una clave de sesión. Hoy "
        "se usan TLS 1.2 y 1.3; Let's Encrypt da certificados gratuitos con ACME.</p>"
        "<p>Servidores: <b>Apache</b> (VirtualHost, .htaccess), <b>Nginx</b> (bloques server, muy usado como "
        "<b>proxy inverso</b> y balanceador) e <b>IIS</b> en Windows Server. Varios dominios en la misma IP se "
        "distinguen por la cabecera Host (y por SNI en TLS).</p>",
        "curl -I https://www.wikipedia.org", "Muestra solo las cabeceras: código de respuesta, servidor, HSTS…")

    add("SRI", "Correo electrónico: SMTP, IMAP, POP3",
        _table(["Protocolo", "Uso", "Puertos"], [
            ["SMTP", "Enviar correo y pasarlo entre servidores", "25 (servidores), 587 (STARTTLS), 465 (TLS)"],
            ["IMAP", "Leer dejando el correo en el servidor", "143 / 993 (TLS)"],
            ["POP3", "Descargar el correo al equipo", "110 / 995 (TLS)"]])
        + "<p>El servidor que envía busca el registro <b>MX</b> del dominio destino. Contra la suplantación: "
          "<b>SPF</b> (TXT con las IP autorizadas a enviar), <b>DKIM</b> (firma criptográfica del mensaje) y "
          "<b>DMARC</b> (qué hacer si fallan y a quién informar). Software: Postfix (MTA), Dovecot (IMAP/POP3), "
          "Exchange.</p><p>Muchas operadoras domésticas bloquean la salida al puerto 25 para frenar el spam.</p>",
        _cmd("nslookup -type=txt gmail.com", "dig txt gmail.com"), "Busca la línea que empieza por v=spf1.")

    add("SRI", "Acceso remoto y transferencia de ficheros",
        _table(["Servicio", "Puerto", "Comentario"], [
            ["SSH", "TCP 22", "Terminal cifrada; mejor con claves que con contraseña"],
            ["SFTP / SCP", "TCP 22", "Ficheros sobre SSH"],
            ["FTP", "TCP 21 (+20 o puertos pasivos)", "Sin cifrar; modo activo y pasivo"],
            ["FTPS", "TCP 21 / 990", "FTP con TLS"],
            ["RDP", "TCP/UDP 3389", "Escritorio remoto de Windows; nunca expuesto a Internet sin VPN"],
            ["VNC", "TCP 5900+", "Escritorio remoto multiplataforma"],
            ["Telnet", "TCP 23", "Obsoleto: todo en claro"]])
        + "<p>Claves SSH: se generan con <b>ssh-keygen</b>, la pública se copia al servidor "
          f"({_c('~/.ssh/authorized_keys')}) y la privada no sale de tu equipo. En el servidor conviene "
          f"desactivar {_c('PasswordAuthentication')} y el acceso directo de root.</p>"
          "<p>FTP <b>activo</b>: el servidor abre la conexión de datos hacia el cliente (problemas con NAT). "
          "<b>Pasivo</b>: el cliente abre las dos, por eso es el que se usa hoy.</p>",
        "ssh-keygen -t ed25519", "Crea un par de claves moderno (en Windows 10/11 viene OpenSSH).")

    add("SRI", "NAT, PAT y proxy",
        "<p>Tipos de NAT:</p><ul><li><b>SNAT / PAT</b> (NAT con sobrecarga): muchas IP privadas salen con una "
        "pública distinguiéndose por el puerto de origen. Es lo que hace tu router.</li>"
        "<li><b>DNAT / redirección de puertos</b>: lo que llega a la IP pública en un puerto se manda a un "
        "equipo interno (por ejemplo, 443 → servidor web en la DMZ).</li>"
        "<li><b>NAT estático 1:1</b>: una pública fija para un equipo interno.</li>"
        "<li><b>CGNAT</b>: la operadora hace NAT otra vez (rango 100.64.0.0/10); no puedes abrir puertos.</li></ul>"
        "<p>Un <b>proxy</b> trabaja en capa 7: el cliente le pide la web y él la trae. Sirve para cachear, "
        "filtrar y registrar accesos (Squid). Puede ser explícito (configurado en el navegador o por WPAD) o "
        "<b>transparente</b> (el router desvía el tráfico). Un <b>proxy inverso</b> está delante de los "
        "servidores, no de los clientes.</p>",
        _cmd("netsh winhttp show proxy", "env | grep -i proxy"), "Comprueba si tu equipo usa un proxy.")

    # ------------------------------------------------------------------------------------- SAD
    add("SAD", "Cortafuegos: filtrado con estado",
        "<p>Un cortafuegos <b>con estado</b> recuerda las conexiones: si dejas salir una, deja volver sus "
        "respuestas (ESTABLISHED, RELATED) sin regla extra. La política segura es <b>denegar todo por "
        "defecto</b> y permitir solo lo necesario.</p>"
        "<p>En Linux, el filtro del núcleo es <b>netfilter</b>, que se maneja con <b>nftables</b> (actual) o "
        "iptables. Cadenas: <b>input</b> (hacia el propio equipo), <b>output</b> (desde él) y <b>forward</b> "
        "(lo que lo atraviesa, si hace de router). Ejemplo nftables:</p>"
        f"<p>{_c('nft add rule inet filter input tcp dport 22 ip saddr 192.168.10.0/24 accept')}</p>"
        "<p>WifiQuién Gateway usa nftables precisamente así para bloquear o limitar aparatos. En Windows: "
        "Firewall de Windows Defender con perfiles dominio/privado/público.</p>"
        "<p>Arquitectura con <b>DMZ</b>: los servidores que se publican a Internet en una red aparte; desde la "
        "DMZ no se puede iniciar conexión hacia la LAN.</p>",
        _cmd("netsh advfirewall show allprofiles", "sudo nft list ruleset"),
        "Lista el estado y las reglas de tu cortafuegos.")

    add("SAD", "VPN: túneles cifrados",
        "<p>Una <b>VPN</b> crea un túnel cifrado sobre una red no fiable. Dos usos: <b>acceso remoto</b> "
        "(un teletrabajador a la oficina) y <b>sitio a sitio</b> (dos sedes unidas entre routers).</p>"
        + _table(["Tecnología", "Transporte", "Notas"], [
            ["IPsec (IKEv2)", "UDP 500/4500, ESP", "Estándar en routers y cortafuegos; sitio a sitio"],
            ["OpenVPN", "UDP o TCP 1194", "TLS, muy flexible"],
            ["WireGuard", "UDP 51820", "Muy simple y rápido; claves públicas como SSH"],
            ["SSL VPN", "TCP 443", "Desde el navegador o un cliente; pasa casi cualquier cortafuegos"]])
        + "<p>Conceptos: <b>split tunneling</b> (solo el tráfico de la empresa va por la VPN), autenticación "
          "con certificados o doble factor, y no solapar rangos (si casa y oficina usan 192.168.1.0/24, el túnel "
          "da problemas: por eso las empresas usan rangos menos comunes).</p>",
        _cmd("route print -4", "ip route"), "Con una VPN activa verás rutas nuevas hacia la red remota.")

    add("SAD", "Alta disponibilidad y redundancia",
        "<p>La disponibilidad se mide en «nueves»:</p>"
        + _table(["Disponibilidad", "Caída máxima al año"], [
            ["99 %", "3,65 días"], ["99,9 %", "8,76 horas"], ["99,99 %", "52,6 minutos"],
            ["99,999 %", "5,26 minutos"]])
        + "<p>Técnicas: eliminar <b>puntos únicos de fallo</b> (dos fuentes de alimentación, dos enlaces, dos "
          "operadoras), agregación de enlaces (<b>LACP</b>, 802.3ad), <b>VRRP</b> (estándar) o HSRP (Cisco) "
          "para que dos routers compartan una IP de puerta de enlace virtual, balanceadores de carga, "
          "clústeres activo-pasivo o activo-activo, RAID en discos y SAI.</p>"
          "<p>Y <b>copias de seguridad</b> con la regla 3-2-1: 3 copias, en 2 soportes distintos, 1 fuera de "
          "la empresa. RAID no es una copia de seguridad.</p>",
        f"ping -t {gw}" if IS_WINDOWS else f"ping {gw}",
        "Déjalo corriendo y desconecta un cable: así se mide cuánto tarda en recuperarse un enlace.")

    add("SAD", "Monitorización: SNMP, syslog y alertas",
        "<p>Para saber qué pasa en una red hay que medirla de forma continua:</p>"
        "<ul><li><b>SNMP</b>: consultas a los equipos por UDP 161 (contadores de interfaces, CPU…) y avisos "
        "(<i>traps</i>) al gestor por UDP 162. La versión 2c usa una «comunidad» que viaja en claro; la 3 "
        "añade usuario, autenticación y cifrado. La información se organiza en la <b>MIB</b> (OID).</li>"
        "<li><b>Syslog</b> (UDP 514 o TCP/TLS): los equipos mandan sus registros a un servidor central con "
        "nivel de gravedad 0 (emergencia) a 7 (depuración).</li>"
        "<li><b>NetFlow / sFlow / IPFIX</b>: quién habla con quién y cuánto.</li>"
        "<li>Herramientas: Zabbix, Nagios/Icinga, PRTG, LibreNMS, Grafana.</li></ul>"
        "<p>WifiQuién hace una versión doméstica de esto: monitor de latencia y pérdida, historial de "
        "aparatos, alertas por aparato nuevo y consumo por IP con el Gateway.</p>",
        _cmd("Get-WinEvent -LogName System -MaxEvents 10", "journalctl -n 20"),
        "Los últimos eventos del sistema: el «syslog» de tu equipo.")

    add("SAD", "Ataques de red de capa 2 y cómo se paran",
        "<p>En ASIR hay que conocerlos para <b>defender</b> la red (probarlos solo en un laboratorio propio):</p>"
        + _table(["Ataque", "Qué hace", "Defensa en el switch"], [
            ["Suplantación ARP", "Un equipo dice ser el router para ver el tráfico", "Dynamic ARP Inspection"],
            ["DHCP falso", "Un servidor no autorizado reparte una puerta de enlace trampa", "DHCP Snooping"],
            ["Agotamiento DHCP", "Pide todas las IP con MAC inventadas", "DHCP Snooping + límite de peticiones"],
            ["Inundación MAC", "Llena la tabla CAM para que el switch inunde", "Port Security (máx. MAC por puerto)"],
            ["Salto de VLAN", "Doble etiqueta o negociar un troncal", "Desactivar DTP, VLAN nativa sin usar"],
            ["Bucle o BPDU falsa", "Hacerse puente raíz", "BPDU Guard, Root Guard"]])
        + "<p>Además: <b>802.1X</b> en los puertos de cable (solo entra quien se autentica), apagar los puertos "
          "que no se usan y separar la VLAN de gestión. El detector de intrusos de WifiQuién avisa de cambios "
          "de MAC del router, que es el síntoma típico de una suplantación ARP.</p>",
        _cmd("arp -a", "ip neigh"), "Si dos IP distintas tienen la misma MAC que tu router, investígalo.")

    add("SAD", "Auditoría, bastionado y legalidad",
        "<p><b>Bastionar</b> (hardening) es reducir la superficie de ataque: cerrar servicios y puertos que no "
        "se usan, actualizar el firmware, cambiar credenciales por defecto, mínimos privilegios, registrar y "
        "revisar accesos.</p>"
        "<p>Una auditoría sigue fases: alcance y <b>autorización por escrito</b>, reconocimiento, análisis de "
        "vulnerabilidades, informe con riesgos y recomendaciones, y verificación de las correcciones. "
        "Herramientas habituales: Nmap, OpenVAS/Greenbone, Wireshark, Lynis.</p>"
        "<p><b>Legalidad</b>: acceder sin permiso a un sistema o interceptar comunicaciones ajenas es delito en "
        "España (artículos 197 bis y siguientes del Código Penal). Escanea y analiza solo redes tuyas o con "
        "permiso expreso. Por eso WifiQuién solo mira la red en la que estás y no incluye herramientas de "
        "ataque. El RGPD obliga además a proteger los datos personales que haya en registros y capturas.</p>",
        _cmd("netstat -abno", "sudo ss -tulpn"), "Lista los servicios que escuchan en tu equipo: ¿sobra alguno?")
    return out


# ---------------------------------------------------------------------------------------- preguntas

@dataclass
class AsirQuestion(Question):
    module: str = "PAR"


def _q(module, text, options, correct, why) -> AsirQuestion:
    return AsirQuestion(text, options, correct, why, module)


BANK: list[AsirQuestion] = [
    # PAR
    _q("PAR", "¿Cuántos equipos utilizables tiene una subred /27?", ["32", "30", "62", "14"], 1,
       "2^(32−27) − 2 = 32 − 2 = 30."),
    _q("PAR", "¿Cuál es la dirección de red de 172.16.45.200/20?",
       ["172.16.32.0", "172.16.45.0", "172.16.48.0", "172.16.0.0"], 0,
       "/20 deja 4 bits de red en el tercer octeto: bloques de 16. 45 cae en el bloque 32–47."),
    _q("PAR", "¿Qué máscara corresponde a /22?", ["255.255.252.0", "255.255.254.0", "255.255.248.0", "255.255.255.252"],
       0, "22 unos: 8 + 8 + 6 → el tercer octeto vale 11111100 = 252."),
    _q("PAR", "Necesitas 6 subredes partiendo de un /24. ¿Qué prefijo usas?", ["/25", "/26", "/27", "/29"], 2,
       "Hacen falta 3 bits prestados (2³ = 8 ≥ 6): /24 + 3 = /27."),
    _q("PAR", "¿Qué red resume 10.1.4.0/24, 10.1.5.0/24, 10.1.6.0/24 y 10.1.7.0/24?",
       ["10.1.0.0/16", "10.1.4.0/22", "10.1.4.0/23", "10.1.0.0/21"], 1,
       "Las cuatro comparten los 22 primeros bits: 4 = 000001|00 … 7 = 000001|11."),
    _q("PAR", "¿En qué capa OSI trabaja un switch tradicional?", ["1", "2", "3", "4"], 1,
       "Reenvía tramas según la MAC de destino: capa 2 (enlace)."),
    _q("PAR", "¿Qué separa los dominios de broadcast?", ["Un hub", "Un switch sin VLAN", "Un router", "Un repetidor"],
       2, "Los broadcasts no atraviesan routers (ni pasan entre VLAN distintas)."),
    _q("PAR", "¿Qué estándar etiqueta las tramas con el número de VLAN?", ["802.3", "802.1Q", "802.11", "802.1X"], 1,
       "802.1Q añade una etiqueta de 4 bytes con un VLAN ID de 12 bits."),
    _q("PAR", "¿Para qué sirve STP?", ["Para cifrar los enlaces", "Para evitar bucles de capa 2",
                                       "Para repartir IP", "Para enrutar entre VLAN"], 1,
       "Bloquea enlaces redundantes para que no haya tormentas de broadcast."),
    _q("PAR", "En STP, ¿qué switch es el puente raíz?", ["El de mayor Bridge ID", "El de menor Bridge ID",
                                                         "El que tenga más puertos", "El primero que arranca"], 1,
       "Gana el menor Bridge ID: prioridad (32768 por defecto) y, si empatan, la MAC más baja."),
    _q("PAR", "Un router tiene rutas a 10.0.0.0/8, 10.1.0.0/16 y 10.1.2.0/24. ¿Por cuál envía a 10.1.2.9?",
       ["10.0.0.0/8", "10.1.0.0/16", "10.1.2.0/24", "Por la ruta por defecto"], 2,
       "Se elige la coincidencia de prefijo más largo."),
    _q("PAR", "¿Qué distancia administrativa tiene OSPF en Cisco?", ["1", "90", "110", "120"], 2,
       "Conectada 0, estática 1, EIGRP 90, OSPF 110, RIP 120."),
    _q("PAR", "¿Cuál es la métrica de RIP?", ["El ancho de banda", "El número de saltos", "El retardo", "El coste"],
       1, "RIP cuenta saltos y considera inalcanzable un destino a 16."),
    _q("PAR", "¿Cuál es el orden del saludo TCP?", ["SYN, ACK, SYN+ACK", "SYN, SYN+ACK, ACK", "ACK, SYN, FIN",
                                                    "SYN, FIN, ACK"], 1,
       "El cliente envía SYN, el servidor responde SYN+ACK y el cliente confirma con ACK."),
    _q("PAR", "¿Cuál de estos servicios usa normalmente UDP?", ["SSH", "HTTP/1.1", "DNS", "SMTP"], 2,
       "Las consultas DNS normales van por UDP 53 (TCP para respuestas grandes y transferencias)."),
    _q("PAR", "¿Qué prefijo IPv6 es de enlace local?", ["2000::/3", "fc00::/7", "fe80::/10", "ff00::/8"], 2,
       "fe80::/10 es de enlace local; fc00::/7, única local; ff00::/8, multicast; 2000::/3, global."),
    _q("PAR", "¿Cómo se comprime 2001:0db8:0000:0000:0000:0000:0000:0001?",
       ["2001:db8::1", "2001:db8:0:0::1", "2001:db8:::1", "21:db8::1"], 0,
       "Se quitan los ceros a la izquierda y la tira de grupos a cero se sustituye por :: (una sola vez)."),
    _q("PAR", "¿Qué mecanismo permite a un equipo configurarse IPv6 solo con los anuncios del router?",
       ["DHCPv4", "SLAAC", "ARP", "NAT64"], 1,
       "SLAAC: el router envía mensajes RA con el prefijo y el equipo genera su identificador."),
    _q("PAR", "¿Qué seguridad wifi autentica a cada usuario contra un servidor RADIUS?",
       ["WPA2-Personal", "WEP", "WPA2/WPA3-Enterprise (802.1X)", "WPS"], 2,
       "El modo empresarial usa 802.1X con EAP y un servidor RADIUS."),
    _q("PAR", "¿Qué número de Wi-Fi corresponde a 802.11ax?", ["Wi-Fi 4", "Wi-Fi 5", "Wi-Fi 6", "Wi-Fi 7"], 2,
       "n = Wi-Fi 4, ac = Wi-Fi 5, ax = Wi-Fi 6/6E, be = Wi-Fi 7."),
    # SRI
    _q("SRI", "¿Cuál es el orden de los mensajes DHCP?", ["Request, Offer, Discover, Ack",
                                                          "Discover, Offer, Request, Ack",
                                                          "Discover, Request, Offer, Ack", "Offer, Discover, Ack, Request"],
       1, "DORA: Discover, Offer, Request, Ack."),
    _q("SRI", "¿Qué puertos usa DHCP en IPv4?", ["53 y 54", "67 y 68", "80 y 443", "161 y 162"], 1,
       "UDP 67 en el servidor y 68 en el cliente."),
    _q("SRI", "¿Qué hace falta para que un solo servidor DHCP atienda varias VLAN?",
       ["Nada, el broadcast llega solo", "Un agente relay (ip helper-address)", "Un servidor DNS", "STP"], 1,
       "El Discover es broadcast y no cruza routers; el relay lo reenvía por unicast al servidor."),
    _q("SRI", "¿Cuándo intenta un cliente DHCP renovar su concesión por primera vez?",
       ["Al 25 %", "Al 50 %", "Al 87,5 %", "Cuando caduca"], 1,
       "T1 = 50 % del tiempo de concesión; T2 = 87,5 %."),
    _q("SRI", "¿Qué registro DNS indica el servidor de correo de un dominio?", ["A", "CNAME", "MX", "PTR"], 2,
       "MX (mail exchanger), con un número de prioridad."),
    _q("SRI", "¿Qué registro DNS se usa en la resolución inversa (IP → nombre)?", ["PTR", "SOA", "SRV", "AAAA"], 0,
       "Los PTR viven en la zona in-addr.arpa (o ip6.arpa)."),
    _q("SRI", "¿Qué registro contiene el número de serie de la zona?", ["NS", "SOA", "TXT", "MX"], 1,
       "El SOA guarda el servidor principal, el responsable, el serial y los tiempos de refresco."),
    _q("SRI", "Un resolutor pregunta a la raíz, luego al TLD y luego al autoritativo. Esas consultas son…",
       ["Recursivas", "Iterativas", "Inversas", "Transferencias"], 1,
       "El cliente hace una consulta recursiva al resolutor; el resolutor hace consultas iterativas."),
    _q("SRI", "¿Qué protocolo copia una zona DNS completa al servidor secundario?", ["AXFR", "ARP", "ICMP", "SNMP"],
       0, "AXFR (completa) o IXFR (incremental), por TCP 53."),
    _q("SRI", "¿Qué código HTTP significa «no encontrado»?", ["200", "301", "403", "404"], 3,
       "404 Not Found; 403 es prohibido y 301 redirección permanente."),
    _q("SRI", "¿Qué permite alojar varios sitios HTTPS en la misma IP y puerto?", ["NAT", "SNI", "ARP", "DHCP"], 1,
       "Con SNI el cliente dice en el saludo TLS a qué nombre quiere conectar."),
    _q("SRI", "¿Por qué puerto envía correo un cliente al servidor (con STARTTLS)?", ["25", "110", "143", "587"], 3,
       "587 es el puerto de envío (submission); 25 queda para servidor a servidor."),
    _q("SRI", "¿Qué registro DNS publica las IP autorizadas a enviar correo de un dominio?",
       ["MX", "SPF (en un TXT)", "PTR", "CNAME"], 1, "SPF se publica como registro TXT que empieza por v=spf1."),
    _q("SRI", "¿Qué protocolo deja el correo en el servidor y sincroniza carpetas?", ["POP3", "SMTP", "IMAP", "FTP"],
       2, "IMAP (143/993) trabaja sobre el buzón del servidor."),
    _q("SRI", "En FTP pasivo, ¿quién abre la conexión de datos?", ["El servidor", "El cliente", "El router", "Nadie"],
       1, "En pasivo el cliente abre también la conexión de datos, por eso funciona detrás de NAT."),
    _q("SRI", "¿Qué tipo de NAT hace un router doméstico para que todos salgan con una IP?",
       ["NAT estático 1:1", "PAT / NAT con sobrecarga", "DNAT", "NAT64"], 1,
       "Traduce muchas IP privadas a una pública distinguiendo por puerto."),
    _q("SRI", "Abrir el puerto 443 del router hacia un servidor interno es…", ["SNAT", "DNAT (redirección de puertos)",
                                                                              "Proxy directo", "VLAN"], 1,
       "Se cambia el destino del paquete: Destination NAT."),
    # SAD
    _q("SAD", "¿Qué política es la recomendada en un cortafuegos?", ["Permitir todo y bloquear lo malo",
                                                                     "Denegar todo y permitir lo necesario",
                                                                     "Bloquear solo ICMP", "No registrar nada"], 1,
       "Denegar por defecto reduce la superficie de ataque."),
    _q("SAD", "En netfilter, ¿qué cadena filtra el tráfico que atraviesa el equipo cuando hace de router?",
       ["input", "output", "forward", "prerouting"], 2,
       "input es hacia el propio equipo, output desde él y forward lo que pasa a través."),
    _q("SAD", "¿Qué es una DMZ?", ["Una VLAN para impresoras", "Una red aparte para los servidores publicados",
                                   "Un tipo de VPN", "Un protocolo de enrutamiento"], 1,
       "Aísla lo que se publica a Internet para que, si cae, no dé acceso a la LAN."),
    _q("SAD", "¿Qué puerto usa WireGuard por defecto?", ["UDP 51820", "TCP 1194", "UDP 500", "TCP 443"], 0,
       "WireGuard usa UDP (51820 por defecto); IPsec usa UDP 500/4500 y OpenVPN 1194."),
    _q("SAD", "¿Cuánto tiempo de caída al año permite una disponibilidad del 99,9 %?",
       ["5 minutos", "52 minutos", "8,76 horas", "3,65 días"], 2, "0,1 % de 8760 horas = 8,76 horas."),
    _q("SAD", "¿Qué protocolo estándar hace que dos routers compartan una puerta de enlace virtual?",
       ["STP", "VRRP", "LACP", "OSPF"], 1, "VRRP (RFC 5798); HSRP es la versión propietaria de Cisco."),
    _q("SAD", "¿Qué dice la regla de copias 3-2-1?", ["3 discos en RAID 2+1", "3 copias, 2 soportes, 1 fuera",
                                                      "3 días, 2 semanas, 1 mes", "3 usuarios, 2 claves, 1 admin"], 1,
       "Tres copias, en dos soportes distintos, una de ellas fuera de la organización."),
    _q("SAD", "¿Por qué puerto recibe el gestor SNMP las traps?", ["161", "162", "514", "123"], 1,
       "161 para consultas a los equipos, 162 para los avisos (traps)."),
    _q("SAD", "¿Qué versión de SNMP cifra y autentica?", ["v1", "v2c", "v3", "Ninguna"], 2,
       "v1 y v2c usan una comunidad en texto claro; v3 añade usuarios, autenticación y cifrado."),
    _q("SAD", "¿Qué función del switch frena los servidores DHCP falsos?", ["Port Security", "DHCP Snooping",
                                                                             "PortFast", "LACP"], 1,
       "DHCP Snooping solo deja responder DHCP por los puertos marcados como de confianza."),
    _q("SAD", "¿Qué función del switch limita cuántas MAC puede haber en un puerto?", ["BPDU Guard", "Port Security",
                                                                                       "VTP", "DAI"], 1,
       "Port Security frena las inundaciones MAC y los equipos no autorizados."),
    _q("SAD", "¿Qué hay que tener antes de auditar una red que no es tuya?", ["Nada", "Una VPN",
                                                                              "Autorización expresa por escrito",
                                                                              "Una IP pública"], 2,
       "Sin autorización, escanear o acceder puede ser delito (art. 197 bis y siguientes del Código Penal)."),
]


def quiz(modules: list[str] | None = None, count: int = 15, seed: int | None = None) -> list[AsirQuestion]:
    """Preguntas al azar del banco, con las opciones barajadas (la correcta no está siempre en el mismo sitio)."""
    pool = [q for q in BANK if not modules or q.module in modules]
    rng = random.Random(seed)
    out = []
    for q in rng.sample(pool, min(count, len(pool))):
        order = list(range(len(q.options)))
        rng.shuffle(order)
        out.append(AsirQuestion(q.text, [q.options[i] for i in order], order.index(q.correct), q.why, q.module))
    return out


# -------------------------------------------------------------------------------- casos prácticos

@dataclass
class Case:
    id: str
    module: str
    title: str
    situation: str          # HTML: síntoma y datos (salidas de comandos)
    options: list[str]
    correct: int
    explanation: str
    fix: str                # comandos o pasos para arreglarlo


CASES: list[Case] = [
    Case("apipa", "SRI", "El portátil tiene una IP rara",
         "<p>Un usuario dice que no tiene Internet. En su equipo:</p><pre>Dirección IPv4 . . . . : 169.254.37.112\n"
         "Máscara de subred . . . : 255.255.0.0\nPuerta de enlace . . . : </pre>",
         ["El DNS está caído", "No ha recibido respuesta de ningún servidor DHCP",
          "Tiene un virus", "La IP pública ha cambiado"], 1,
         "169.254.0.0/16 es APIPA: Windows se la pone sola cuando no le contesta ningún DHCP. El problema está "
         "entre el equipo y el servidor DHCP (cable, wifi, VLAN, relay o servidor parado).",
         "ipconfig /renew · comprobar enlace y VLAN · revisar el servicio DHCP y el ip helper-address"),
    Case("gw_fuera", "PAR", "Ve la red local pero no Internet",
         "<p>Configuración estática de un servidor nuevo:</p><pre>IP ....... 192.168.20.130\nMáscara .. 255.255.255.128\n"
         "Puerta ... 192.168.20.1</pre><p>Hace ping a 192.168.20.140 pero no a 8.8.8.8.</p>",
         ["La máscara es demasiado grande", "La puerta de enlace está fuera de su subred",
          "Falta el DNS", "El switch tiene STP"], 1,
         "Con /25, 192.168.20.130 está en la subred 192.168.20.128–255. La puerta 192.168.20.1 está en la otra "
         "mitad, así que el equipo no puede llegar a ella.",
         "Poner una puerta de enlace de su subred (p. ej. 192.168.20.129) o corregir la máscara a /24"),
    Case("dns", "SRI", "Por IP funciona, por nombre no",
         "<pre>ping 8.8.8.8          → Respuesta desde 8.8.8.8: tiempo=14ms\nping www.ejemplo.es   → "
         "No se pudo encontrar el host</pre>",
         ["El router no tiene Internet", "Falla la resolución DNS", "El cable está mal", "Falta la ruta por defecto"],
         1, "Hay conectividad IP hasta Internet; lo que falla es traducir nombres. Revisa los servidores DNS "
            "configurados o el propio servidor DNS.",
         "ipconfig /all (servidores DNS) · nslookup www.ejemplo.es 1.1.1.1 · ipconfig /flushdns"),
    Case("duplicada", "PAR", "Se corta cada pocos minutos",
         "<p>Windows avisa de «conflicto de direcciones IP». En el visor de eventos aparece la MAC "
         "<code>00:1B:A9:70:80:30</code> usando la misma IP que el equipo.</p>",
         ["IP duplicada: otro aparato tiene una IP fija dentro del rango DHCP", "El DNS es lento",
          "Hay un bucle STP", "El wifi está en el canal 6"], 0,
         "Dos aparatos con la misma IP se pisan las entradas ARP. Suele ser una IP estática puesta dentro del "
         "rango que reparte el DHCP.",
         "Buscar la MAC (fabricante con WifiQuién), sacar las estáticas del rango DHCP o usar reservas"),
    Case("bucle", "PAR", "Toda la planta se cae de golpe",
         "<p>Al conectar un switch pequeño debajo de una mesa, la red de toda la planta deja de funcionar. Los "
         "LED de todos los switches parpadean sin parar.</p>",
         ["Un servidor DHCP falso", "Un bucle de capa 2 (tormenta de broadcast)", "Una saturación del enlace a Internet",
          "La operadora ha cortado"], 1,
         "Alguien ha conectado los dos extremos de un cable al mismo switch o hay dos caminos sin STP: los "
         "broadcasts circulan sin fin.",
         "Quitar el cable que cierra el bucle · activar STP/RSTP y BPDU Guard en puertos de usuario"),
    Case("rogue_dhcp", "SAD", "Algunos equipos reciben otra puerta de enlace",
         "<p>Varios equipos tienen IP 192.168.0.x y puerta de enlace 192.168.0.1, cuando la red de la empresa es "
         "10.10.0.0/16. Alguien ha traído un router de casa.</p>",
         ["Un servidor DHCP no autorizado", "Un fallo de DNS", "SLAAC", "La VLAN nativa"], 0,
         "El router doméstico reparte IP con su propio DHCP y gana a veces la carrera al servidor legítimo.",
         "Localizar el puerto por la MAC en la tabla CAM y apagarlo · activar DHCP Snooping"),
    Case("mtu", "PAR", "Por la VPN, unas webs cargan y otras se quedan colgadas",
         "<p>Con la VPN, <code>ping -f -l 1472 10.0.0.5</code> responde «Es necesario fragmentar el paquete»; con "
         "<code>-l 1380</code> funciona.</p>",
         ["La MTU efectiva del túnel es menor de 1500 y algo bloquea los avisos ICMP", "El DNS falla",
          "Falta la ruta por defecto", "Hay una IP duplicada"], 0,
         "El túnel añade cabeceras, así que caben menos datos por paquete. Si el ICMP «fragmentation needed» se "
         "filtra, el descubrimiento de MTU falla y las conexiones grandes se cuelgan.",
         "Ajustar la MTU/MSS del túnel (MSS clamping) y no bloquear ICMP tipo 3 en el cortafuegos"),
    Case("vlan_trunk", "PAR", "Una VLAN nueva no llega a la otra planta",
         "<p>Se ha creado la VLAN 30 en el switch principal. Los equipos de la VLAN 30 de la planta 1 se ven "
         "entre ellos, pero no con los de la planta 2. La VLAN 10 sí funciona entre plantas.</p>",
         ["El enlace troncal no permite la VLAN 30", "Hay que reiniciar el servidor DNS",
          "Falta un registro MX", "La wildcard es incorrecta"], 0,
         "El troncal solo lleva las VLAN de su lista permitida (o la VLAN no existe en el otro switch).",
         "Crear la VLAN 30 en los dos switches · switchport trunk allowed vlan add 30"),
    Case("asym", "SAD", "Responde al ping pero no abre la web",
         "<pre>ping 192.168.30.10                  → responde\nTest-NetConnection 192.168.30.10 -Port 80 "
         "→ TcpTestSucceeded : False</pre>",
         ["El servidor está apagado", "El servicio web no escucha o un cortafuegos bloquea el puerto 80",
          "Fallo de ARP", "La máscara está mal"], 1,
         "Si hay ping, hay red hasta el equipo. Falla la capa 4/7: el servicio está parado, escucha en otro puerto "
         "o el cortafuegos lo filtra.",
         "En el servidor: netstat -ano | findstr :80 (o ss -tlnp) · revisar reglas del cortafuegos"),
    Case("cgnat", "SRI", "La redirección de puertos no funciona nunca",
         "<p>Se ha abierto el puerto 443 en el router hacia el servidor, pero desde fuera no conecta. La WAN del "
         "router tiene la IP <code>100.72.14.9</code>.</p>",
         ["La operadora usa CGNAT: la IP de la WAN no es pública", "Falta un registro PTR", "HTTP/3 no funciona",
          "La VLAN nativa es la 1"], 0,
         "100.64.0.0/10 es espacio de CGNAT: hay otro NAT en la operadora y desde Internet no se llega al router.",
         "Pedir IP pública a la operadora, usar IPv6 o un túnel/VPN saliente"),
]


def check_case(case: Case, choice: int) -> bool:
    return choice == case.correct


# ------------------------------------------------------------------------------ chuleta de comandos

COMMANDS: list[tuple[str, str, str, str]] = [
    # (tarea, Windows, Linux, Cisco IOS)
    ("Ver IP y máscara", "ipconfig /all", "ip addr", "show ip interface brief"),
    ("Ver tabla de rutas", "route print", "ip route", "show ip route"),
    ("Añadir ruta estática", "route add 10.0.0.0 mask 255.0.0.0 192.168.1.254",
     "ip route add 10.0.0.0/8 via 192.168.1.254", "ip route 10.0.0.0 255.0.0.0 192.168.1.254"),
    ("Tabla ARP / vecinos", "arp -a", "ip neigh", "show arp"),
    ("Tabla MAC del switch", "—", "bridge fdb show", "show mac address-table"),
    ("Probar conectividad", "ping 8.8.8.8", "ping -c 4 8.8.8.8", "ping 8.8.8.8"),
    ("Ruta hasta un destino", "tracert 8.8.8.8", "traceroute 8.8.8.8", "traceroute 8.8.8.8"),
    ("Probar un puerto TCP", "Test-NetConnection host -Port 443", "nc -zv host 443", "telnet host 443"),
    ("Consultar DNS", "nslookup -type=mx dominio", "dig mx dominio", "—"),
    ("Vaciar caché DNS", "ipconfig /flushdns", "resolvectl flush-caches", "clear host *"),
    ("Renovar IP (DHCP)", "ipconfig /release · ipconfig /renew", "dhclient -r · dhclient", "—"),
    ("Conexiones y puertos en escucha", "netstat -ano", "ss -tulpn", "show control-plane host open-ports"),
    ("Ver VLAN", "—", "ip -d link show", "show vlan brief"),
    ("Configurar puerto troncal", "—", "—", "switchport mode trunk"),
    ("Ver estado de STP", "—", "bridge link", "show spanning-tree"),
    ("Cortafuegos: ver reglas", "netsh advfirewall firewall show rule name=all", "nft list ruleset",
     "show access-lists"),
    ("Capturar tráfico", "pktmon start --capture", "tcpdump -i eth0", "monitor capture"),
    ("Ver interfaces wifi", "netsh wlan show interfaces", "iw dev", "—"),
    ("Guardar configuración", "—", "—", "copy running-config startup-config"),
    ("Registros del sistema", "Get-WinEvent -LogName System", "journalctl -xe", "show logging"),
]


def commands_search(text: str) -> list[tuple[str, str, str, str]]:
    q = text.strip().lower()
    if not q:
        return list(COMMANDS)
    return [row for row in COMMANDS if any(q in c.lower() for c in row)]


# ------------------------------------------------------------------------------- glosario ampliado

GLOSSARY_ASIR: dict[str, str] = {
    "ACL": "Lista de control de acceso: reglas de permitir/denegar en un router o cortafuegos.",
    "AXFR": "Transferencia completa de una zona DNS del servidor primario al secundario.",
    "BGP": "Protocolo de enrutamiento entre sistemas autónomos (operadoras). Es el que mantiene Internet unida.",
    "BPDU": "Mensaje que se intercambian los switches en STP.",
    "CIDR": "Notación /n para indicar el prefijo de red, sin clases (A, B, C).",
    "CGNAT": "NAT de la operadora: varios clientes comparten una IP pública. Rango 100.64.0.0/10.",
    "DMZ": "Red aislada para los servidores que se publican a Internet.",
    "DNSSEC": "Extensiones que firman las respuestas DNS para que no se puedan falsificar.",
    "DORA": "Discover, Offer, Request, Ack: los cuatro mensajes con los que DHCP da una IP.",
    "EUI-64": "Forma de generar la parte de equipo de una IPv6 a partir de la MAC.",
    "HSRP / VRRP": "Protocolos para que dos routers compartan una puerta de enlace virtual.",
    "LACP": "Protocolo para agrupar varios enlaces físicos en uno lógico (802.3ad).",
    "MIB": "Base de datos jerárquica de lo que se puede consultar por SNMP (OID).",
    "MTU": "Tamaño máximo de datos por trama o paquete. En Ethernet, 1500 bytes.",
    "OSPF": "Protocolo de enrutamiento de estado de enlace; métrica basada en el coste.",
    "PAT": "NAT con sobrecarga: muchas IP privadas salen por una pública usando puertos distintos.",
    "RADIUS": "Servidor de autenticación centralizada (wifi empresarial, VPN, 802.1X).",
    "RIP": "Protocolo de enrutamiento por vector distancia; métrica = saltos (máximo 15).",
    "SLAAC": "Autoconfiguración de IPv6 a partir de los anuncios del router.",
    "SNMP": "Protocolo para monitorizar equipos de red (UDP 161 y 162).",
    "SOA": "Registro DNS con los datos principales de una zona y su número de serie.",
    "STP": "Protocolo que evita bucles en redes de switches bloqueando enlaces redundantes.",
    "Syslog": "Protocolo para enviar registros a un servidor central (UDP 514).",
    "Troncal (trunk)": "Enlace entre switches que lleva varias VLAN etiquetadas con 802.1Q.",
    "VLSM": "Subredes de distinto tamaño dentro de la misma red, según lo que necesita cada una.",
    "Wildcard": "Máscara inversa (0.0.0.255 para un /24). Se usa en ACL y OSPF.",
    "802.1X": "Control de acceso por puerto: hay que autenticarse antes de usar la red.",
}
