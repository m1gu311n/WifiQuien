"""Temario de nivel SMR (Sistemas Microinformáticos y Redes): fichas por módulo, preguntas, casos y ejercicios.

Módulos de redes y seguridad del ciclo de grado medio:
  RL  Redes Locales
  SR  Servicios en Red
  SI  Seguridad Informática
Es el paso previo al temario de ASIR (learn_asir.py). Las fichas usan los datos reales de tu red cuando los hay.
"""

from __future__ import annotations

import ipaddress
import random
import re
import sys
from dataclasses import dataclass

from wifiquien.learn import Card, LearnContext, Question
from wifiquien.subnetting import Exercise, historic_class

IS_WINDOWS = sys.platform.startswith("win")

MODULES = {
    "RL": "Redes Locales",
    "SR": "Servicios en Red",
    "SI": "Seguridad Informática",
}


@dataclass
class SmrCard(Card):
    module: str = "RL"


def _c(text: str) -> str:
    return f"<code>{text}</code>"


def _table(head: list[str], rows: list[list[str]]) -> str:
    th = "".join(f"<th align='left'>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table cellpadding='4' cellspacing='0' border='1' style='border-collapse:collapse'><tr>{th}</tr>{body}</table>"


def _cmd(win: str, linux: str) -> str:
    return win if IS_WINDOWS else linux


HOSTS_FILE = r"C:\Windows\System32\drivers\etc\hosts" if IS_WINDOWS else "/etc/hosts"
UNC_EXAMPLE = r"\\NOMBRE-PC\carpeta"
NMCLI_EXAMPLE = ('nmcli con mod "Conexión cableada 1" ipv4.method manual ipv4.addresses 192.168.1.50/24 '
                 "ipv4.gateway 192.168.1.1")

T568B = ["blanco-naranja", "naranja", "blanco-verde", "azul", "blanco-azul", "verde", "blanco-marrón", "marrón"]
T568A = ["blanco-verde", "verde", "blanco-naranja", "azul", "blanco-azul", "naranja", "blanco-marrón", "marrón"]


# ------------------------------------------------------------------------------------------- fichas

def cards(ctx: LearnContext) -> list[SmrCard]:
    ip = ctx.local_ip or "192.168.1.130"
    gw = ctx.gateway_ip or "192.168.1.1"
    try:
        octets = [int(x) for x in ip.split(".")]
    except ValueError:
        octets = [192, 168, 1, 130]
    mac = ctx.local_mac or "00:1A:2B:3C:4D:5E"
    out: list[SmrCard] = []

    def add(module, title, body, command, hint):
        out.append(SmrCard(title, body, command, hint, module))

    # ------------------------------------------------------------------------------------- RL
    add("RL", "Qué es una red: tipos y topologías",
        "<p>Una red une equipos para compartir recursos (Internet, archivos, impresoras). Según su tamaño:</p>"
        + _table(["Tipo", "Alcance", "Ejemplo"], [
            ["PAN", "Unos metros", "Móvil con auriculares Bluetooth"],
            ["LAN", "Una casa, un aula, una oficina", "Tu wifi y los equipos por cable"],
            ["MAN", "Una ciudad", "La red de un ayuntamiento entre sus edificios"],
            ["WAN", "Países enteros", "Internet o la red de una empresa con sedes"]])
        + "<p><b>Topologías</b> (cómo se conectan): <b>estrella</b> (todos a un switch: la de casi todas las "
          "redes de hoy), <b>bus</b> (un cable compartido, antigua), <b>anillo</b>, <b>malla</b> (varios "
          "caminos, como el wifi mesh) y mixtas.</p>"
          "<p>Por su forma de trabajar: <b>cliente-servidor</b> (un equipo da el servicio y los demás lo usan) o "
          "<b>entre iguales</b> (P2P, todos comparten).</p>",
        _cmd("net view", "smbtree -N"), "Lista los equipos que comparten algo en tu red local.")

    add("RL", "Medios de transmisión: cobre, fibra y radio",
        _table(["Medio", "Velocidad típica", "Distancia", "Notas"], [
            ["Par trenzado UTP cat. 5e", "1 Gbps", "100 m", "El más usado en casas y oficinas"],
            ["Par trenzado cat. 6 / 6A", "1 Gbps / 10 Gbps", "100 m (10 Gbps hasta 55 m en cat. 6)", "Más inmune a interferencias"],
            ["FTP / STP (apantallado)", "Igual que su categoría", "100 m", "Para sitios con ruido eléctrico"],
            ["Fibra multimodo", "1–100 Gbps", "Cientos de metros", "Dentro de edificios, entre armarios"],
            ["Fibra monomodo", "1–400 Gbps", "Kilómetros", "La de tu operadora (FTTH)"],
            ["Wifi", "Depende del estándar", "Decenas de metros", "Medio compartido: más usuarios, menos para cada uno"]])
        + "<p>El par trenzado tiene <b>8 hilos en 4 pares</b>; el trenzado cancela interferencias. UTP = sin "
          "pantalla, FTP = con una lámina común, STP = cada par apantallado. La fibra no sufre interferencias "
          "eléctricas porque transmite luz.</p>",
        _cmd("Get-NetAdapter | Format-Table Name, LinkSpeed", "ethtool eth0 | grep Speed"),
        "Mira a qué velocidad ha negociado tu tarjeta: si un cable de gigabit sale a 100 Mbps, revísalo.")

    rows = [[str(i + 1), T568B[i], T568A[i]] for i in range(8)]
    add("RL", "Cable de red: normas T568A y T568B",
        "<p>Un conector <b>RJ45</b> tiene 8 pines. El orden de colores lo marcan dos normas:</p>"
        + _table(["Pin", "T568B", "T568A"], rows)
        + "<p><b>Cable directo</b>: la misma norma en los dos extremos (lo normal, casi siempre B-B). <b>Cable "
          "cruzado</b>: A en un extremo y B en el otro; antes hacía falta para unir dos PC o dos switches, hoy casi "
          "todas las tarjetas tienen <b>Auto-MDIX</b> y se adaptan solas.</p>"
          "<p>Para crimpar: pelar 2–3 cm, destrenzar lo justo, ordenar, cortar recto, meter hasta el fondo y "
          "apretar con la crimpadora. Comprueba siempre con un <b>tester</b>: Fast Ethernet (100 Mbps) usa los pines "
          "1, 2, 3 y 6, pero gigabit necesita los 8.</p>",
        _cmd("Get-NetAdapter | Format-Table Name, Status, LinkSpeed", "ip link"),
        "Si crimpas un cable y la tarjeta solo llega a 100 Mbps, falla algún hilo de los pares 1 o 4.")

    add("RL", "Cableado estructurado",
        "<p>En una oficina el cable no va «de cualquier manera»: sigue un sistema ordenado (normas ISO/IEC 11801 y "
        "TIA-568) para que se pueda ampliar y reparar.</p>"
        "<ul><li><b>Armario o rack</b> (19 pulgadas, medido en U): switches, router, <b>panel de parcheo</b> y "
        "regletas.</li><li><b>Cableado horizontal</b>: del panel de parcheo a cada <b>roseta</b> de pared (máximo "
        "90 m + 10 m de latiguillos).</li><li><b>Cableado vertical o troncal</b> (backbone): entre armarios de "
        "distintas plantas, a menudo con fibra.</li><li><b>Latiguillos</b>: cables cortos del panel al switch y de "
        "la roseta al equipo.</li><li><b>Etiquetado</b>: cada roseta y cada puerto del panel con el mismo código "
        "(por ejemplo 1-A-07).</li></ul>"
        "<p>Ventaja: si un equipo cambia de sitio, solo se cambia un latiguillo en el armario.</p>",
        "WifiQuién → Aprender → Fichas → Puertos", "Busca en tu centro el rack y fíjate en el panel de parcheo y las etiquetas.")

    gwv = f" Tu router ({_c(gw)}) es de <b>{ctx.gateway_vendor}</b>." if ctx.gateway_vendor else f" Tu router es {_c(gw)}."
    add("RL", "Dispositivos de red",
        _table(["Aparato", "Qué hace", "Capa"], [
            ["Tarjeta de red (NIC)", "Conecta el equipo a la red; tiene la MAC", "1-2"],
            ["Hub (concentrador)", "Repite lo que recibe por todos los puertos (obsoleto)", "1"],
            ["Switch (conmutador)", "Envía cada trama solo al puerto del destino, según la MAC", "2"],
            ["Router (encaminador)", "Une redes distintas y saca el tráfico a Internet", "3"],
            ["Punto de acceso (AP)", "Da wifi y lo une a la red por cable", "2"],
            ["Repetidor / mesh", "Amplía la cobertura wifi", "1-2"],
            ["ONT / módem", "Convierte la señal de la operadora (fibra, cobre, cable)", "1"]])
        + "<p>El «router» de casa es en realidad varios aparatos en uno: router, switch de 4 puertos, punto de "
          f"acceso wifi, servidor DHCP y, a veces, ONT.{gwv}</p>",
        _cmd("arp -a", "ip neigh"), "La MAC de tu router te dice su fabricante (busca su OUI en WifiQuién).")

    o = octets
    add("RL", "Binario, decimal y hexadecimal",
        "<p>Los equipos trabajan en <b>binario</b> (0 y 1). Una IPv4 son 4 bytes de 8 bits; cada bit vale, de "
        "izquierda a derecha, <b>128, 64, 32, 16, 8, 4, 2, 1</b>.</p>"
        f"<p>Tu IP {_c(ip)} en binario: {_c('.'.join(f'{x:08b}' for x in o))}.</p>"
        f"<p>Ejemplo: {o[0]} = " + " + ".join(str(v) for v in (128, 64, 32, 16, 8, 4, 2, 1) if o[0] & v) + ".</p>"
        "<p>El <b>hexadecimal</b> usa 16 cifras (0–9 y A–F) y cada una equivale a 4 bits. Las MAC y las IPv6 se "
        f"escriben en hexadecimal. Tu MAC {_c(mac)}: el primer byte {_c(mac[:2])} vale "
        f"{int(mac[:2], 16)} en decimal y {_c(f'{int(mac[:2], 16):08b}')} en binario.</p>"
        "<p>Truco: la calculadora de Windows en modo <b>Programador</b> convierte entre bases.</p>",
        "calc", "Abre la calculadora, ponla en modo Programador y comprueba la conversión de tu IP.")

    try:
        klass = historic_class(ip)
    except (ValueError, IndexError):
        klass = "C"
    add("RL", "Direcciones IPv4: clases, privadas y máscara",
        "<p>Antes de CIDR, las IPv4 se repartían por <b>clases</b> según el primer número:</p>"
        + _table(["Clase", "Primer octeto", "Máscara por defecto", "Redes privadas"], [
            ["A", "1–126", "255.0.0.0 (/8)", "10.0.0.0 – 10.255.255.255"],
            ["B", "128–191", "255.255.0.0 (/16)", "172.16.0.0 – 172.31.255.255"],
            ["C", "192–223", "255.255.255.0 (/24)", "192.168.0.0 – 192.168.255.255"],
            ["D", "224–239", "—", "Multicast"], ["E", "240–255", "—", "Experimental"]])
        + f"<p>Tu IP {_c(ip)} es de clase <b>{klass}</b>. Direcciones especiales: <b>127.0.0.1</b> (el propio "
          "equipo, loopback), <b>169.254.x.x</b> (APIPA: el equipo no ha encontrado DHCP), la primera de cada red "
          "(dirección de red) y la última (broadcast).</p>"
          "<p>Dos equipos se ven directamente si están en la <b>misma red</b>: con /24, si sus tres primeros "
          "números coinciden.</p>",
        _cmd("ipconfig", "ip -4 addr"), "Comprueba tu IP, tu máscara y deduce tu clase.")

    add("RL", "Configurar la red en Windows y Linux",
        "<p><b>Windows</b>: Configuración → Red e Internet, o el clásico panel <b>ncpa.cpl</b> → Propiedades → "
        "Protocolo de Internet versión 4. Ahí se elige «Obtener una dirección IP automáticamente» (DHCP) o se "
        "escriben IP, máscara, puerta de enlace y DNS.</p>"
        f"<p>Con PowerShell: {_c('New-NetIPAddress -InterfaceAlias Ethernet -IPAddress 192.168.1.50 -PrefixLength 24 -DefaultGateway 192.168.1.1')} "
        f"y {_c('Set-DnsClientServerAddress -InterfaceAlias Ethernet -ServerAddresses 1.1.1.1')}.</p>"
        "<p><b>Linux</b>: con NetworkManager, "
        f"{_c(NMCLI_EXAMPLE)}; "
        "en Ubuntu Server, el archivo YAML de <b>/etc/netplan/</b> y luego <b>netplan apply</b>.</p>"
        "<p>Nombre del equipo y <b>grupo de trabajo</b> (red entre iguales) o <b>dominio</b> (gestión central "
        "con un servidor, como Active Directory).</p>",
        "ncpa.cpl" if IS_WINDOWS else "nmcli con show", "Abre la configuración de tus adaptadores de red.")

    band = ctx.wifi_band or "2,4 o 5 GHz"
    add("RL", "Montar una red wifi",
        f"<p>Tu wifi va por {band}. Para montar una red inalámbrica bien:</p>"
        "<ul><li><b>SSID</b> claro, sin datos personales. Ocultarlo no da seguridad.</li>"
        "<li>Seguridad <b>WPA2-AES</b> o <b>WPA3</b>, nunca WEP ni red abierta; contraseña larga.</li>"
        "<li>El punto de acceso <b>alto y en el centro</b>, lejos de microondas, espejos, peceras y paredes "
        "gruesas.</li><li>En 2,4 GHz, canal <b>1, 6 u 11</b>; en 5 GHz hay más canales libres.</li>"
        "<li>Para cubrir más: mejor <b>puntos de acceso por cable</b> o <b>mesh</b> que repetidores baratos, que "
        "dividen la velocidad.</li><li>Red de <b>invitados</b> aparte para visitas y aparatos domóticos.</li></ul>",
        _cmd("netsh wlan show interfaces", "nmcli dev wifi"), "Mira la señal, el canal y el tipo de seguridad de tu wifi.")

    add("RL", "Diagnosticar fallos de red paso a paso",
        "<p>Ve de abajo arriba, como en el modelo de capas:</p><ol>"
        "<li><b>Físico</b>: ¿está el cable puesto? ¿luz en el puerto? ¿wifi activado?</li>"
        f"<li><b>Tarjeta</b>: {_c('ping 127.0.0.1')}. Si falla, problema del propio equipo (controlador, pila "
        "TCP/IP).</li>"
        f"<li><b>Configuración</b>: {_c('ipconfig')}. ¿IP 169.254.x.x? No hay DHCP. ¿Tiene puerta de enlace?</li>"
        f"<li><b>Red local</b>: {_c('ping ' + gw)} (tu router).</li>"
        f"<li><b>Internet</b>: {_c('ping 8.8.8.8')}. Si responde, hay salida.</li>"
        f"<li><b>Nombres</b>: {_c('nslookup www.wikipedia.org')}. Si falla pero el ping a 8.8.8.8 funciona, es "
        "el DNS.</li></ol>"
        "<p>WifiQuién hace estos pasos en <b>Sistema → Diagnóstico</b> y te dice dónde se corta.</p>",
        f"ping {gw}", "Empieza siempre por lo más sencillo.")

    # ------------------------------------------------------------------------------------- SR
    add("SR", "Servicios de red y puertos",
        "<p>Un <b>servicio</b> es un programa que espera peticiones en un <b>puerto</b>. Los más habituales:</p>"
        + _table(["Servicio", "Puerto", "Para qué"], [
            ["HTTP / HTTPS", "80 / 443", "Páginas web"], ["DNS", "53", "Traducir nombres a IP"],
            ["DHCP", "67 / 68", "Repartir IP"], ["FTP", "21", "Transferir archivos (sin cifrar)"],
            ["SSH", "22", "Terminal remota cifrada"], ["Telnet", "23", "Terminal remota sin cifrar (obsoleto)"],
            ["SMTP", "25 / 587", "Enviar correo"], ["POP3 / IMAP", "110 / 143", "Recibir correo"],
            ["SMB", "445", "Carpetas e impresoras compartidas de Windows"], ["RDP", "3389", "Escritorio remoto"]])
        + "<p>El <b>cliente</b> (tu navegador) usa un puerto alto y aleatorio; el <b>servidor</b>, el puerto "
          "conocido. WifiQuién revisa qué puertos tiene abiertos cada aparato.</p>",
        _cmd("netstat -an | findstr LISTENING", "ss -tln"), "Lista los puertos en los que escucha tu equipo.")

    add("SR", "DHCP en el router de casa u oficina",
        f"<p>El servidor DHCP (en casa, el router {_c(gw)}) da a cada equipo: IP, máscara, puerta de enlace y DNS. "
        "En su configuración verás:</p>"
        "<ul><li><b>Rango</b> o ámbito: por ejemplo de .100 a .199. Deja fuera las IP fijas (impresora, NAS, "
        "servidor).</li><li><b>Tiempo de concesión</b>: cuánto dura el préstamo (horas o días).</li>"
        "<li><b>Reservas</b>: la misma IP siempre para una MAC; mejor que poner IP fija en el propio aparato.</li>"
        "<li><b>Lista de clientes</b>: quién tiene cada IP ahora.</li></ul>"
        "<p>En un servidor Windows se instala el rol «Servidor DHCP»; en Linux, por ejemplo, <b>isc-dhcp-server</b> "
        "o <b>dnsmasq</b>.</p>",
        _cmd("ipconfig /all", "nmcli dev show"), "Busca «Servidor DHCP» y «Concesión expira».")

    add("SR", "DNS para el día a día",
        "<p>El DNS traduce nombres a IP. Antes de preguntar a un servidor, el equipo mira su <b>archivo hosts</b> "
        f"({_c(HOSTS_FILE)}) y su <b>caché</b>.</p>"
        "<ul><li>Cambiar de DNS (por ejemplo a 1.1.1.1 o 9.9.9.9) se hace en la configuración IP del equipo o, para "
        "toda la casa, en el DHCP del router.</li><li>Si una web ha cambiado de servidor y no carga, vacía la caché "
        f"con {_c('ipconfig /flushdns')}.</li><li>El archivo hosts sirve para pruebas (apuntar un nombre a una IP "
        "de la red local) y también lo usa el malware para desviarte: revísalo si algo raro pasa.</li></ul>",
        "nslookup www.wikipedia.org", "Mira qué servidor DNS te responde y qué IP da.")

    add("SR", "Compartir carpetas e impresoras",
        "<p>En Windows se comparte con <b>SMB</b> (puerto 445). Pasos: carpeta → Propiedades → Compartir → "
        f"Uso compartido avanzado. Desde otro equipo: {_c(UNC_EXAMPLE)} o «Conectar unidad de red».</p>"
        "<ul><li>Hay dos permisos: los de <b>compartición</b> (por la red) y los de <b>NTFS</b> (en el disco). "
        "Vale el más restrictivo de los dos.</li><li>La red tiene que estar como <b>privada</b>: en una red "
        "pública Windows oculta el equipo.</li><li>Nunca compartas con «Todos – Control total».</li>"
        "<li>En Linux, <b>Samba</b> hace lo mismo y se entiende con Windows.</li></ul>"
        "<p>Impresoras: compartirlas desde el PC al que están conectadas o, mejor, darles IP propia (reserva DHCP) "
        "y añadirlas por red en cada equipo.</p>",
        "net share" if IS_WINDOWS else "smbclient -L localhost -N", "Lista lo que comparte tu equipo.")

    add("SR", "Servidor web y FTP básicos",
        "<p>Un <b>servidor web</b> entrega páginas por HTTP/HTTPS. Los más usados: <b>Apache</b> y <b>Nginx</b> "
        "(Linux) e <b>IIS</b> (Windows). La web está en la carpeta raíz (por ejemplo <b>/var/www/html</b> o "
        "<b>C:\\inetpub\\wwwroot</b>).</p>"
        f"<p>Para probarlo en tu equipo: {_c('http://localhost')}. Desde otros equipos, con la IP del servidor.</p>"
        "<p>Un <b>servidor FTP</b> (vsftpd, FileZilla Server) permite subir y bajar archivos. FTP no cifra nada: "
        "es mejor <b>SFTP</b> (sobre SSH) o FTPS. Cliente gráfico típico: FileZilla.</p>",
        "curl -I http://localhost", "Si tienes un servidor web en marcha, responderá con su cabecera.")

    add("SR", "Acceso remoto",
        "<ul><li><b>Escritorio remoto de Windows</b> (RDP, 3389): se activa en Configuración → Sistema → "
        "Escritorio remoto. Solo en ediciones Pro.</li><li><b>SSH</b> (22): terminal remota cifrada, lo normal en "
        "Linux y disponible en Windows 10/11.</li><li><b>VNC</b>: ver y controlar el escritorio, multiplataforma.</li>"
        "<li>Programas de asistencia (de terceros) que funcionan con un código: cómodos, pero solo con gente de "
        "confianza. Muchos timos telefónicos piden instalarlos.</li></ul>"
        "<p>Regla de oro: no abrir RDP ni VNC directamente a Internet; usar una VPN.</p>",
        "mstsc" if IS_WINDOWS else "ssh usuario@192.168.1.10", "Abre el cliente de escritorio remoto.")

    add("SR", "Configurar el correo en un cliente",
        "<p>Para usar Thunderbird, Outlook o el correo del móvil hacen falta los servidores de entrada y salida:</p>"
        + _table(["Dato", "Valor habitual"], [
            ["Entrada IMAP", "imap.dominio.com, puerto 993, SSL/TLS"],
            ["Entrada POP3", "pop.dominio.com, puerto 995, SSL/TLS"],
            ["Salida SMTP", "smtp.dominio.com, puerto 587 STARTTLS (o 465 SSL/TLS)"],
            ["Usuario", "La dirección de correo completa"]])
        + "<p><b>IMAP</b> deja el correo en el servidor y sincroniza todos tus dispositivos; <b>POP3</b> lo "
          "descarga a un solo equipo. Hoy se recomienda IMAP. Muchas cuentas exigen una «contraseña de "
          "aplicación» si tienen la verificación en dos pasos activada.</p>",
        _cmd("Test-NetConnection imap.gmail.com -Port 993", "nc -zv imap.gmail.com 993"),
        "Comprueba que llegas al puerto del servidor de correo.")

    # ------------------------------------------------------------------------------------- SI
    add("SI", "Conceptos de seguridad informática",
        "<p>La seguridad protege tres cosas (<b>CID</b>, o <b>CIA</b> en inglés):</p>"
        "<ul><li><b>Confidencialidad</b>: solo accede quien debe.</li><li><b>Integridad</b>: nadie cambia los "
        "datos sin permiso.</li><li><b>Disponibilidad</b>: los datos y servicios están cuando hacen falta.</li></ul>"
        "<p>Vocabulario: <b>activo</b> (lo que vale algo), <b>amenaza</b> (lo que puede pasar), "
        "<b>vulnerabilidad</b> (el punto débil), <b>riesgo</b> (probabilidad × impacto) y <b>salvaguarda</b> (la "
        "medida).</p><p>Tipos de medidas: <b>física</b> (puertas, SAI) o <b>lógica</b> (contraseñas, cortafuegos); "
        "<b>activa</b> (evita el daño) o <b>pasiva</b> (reduce el daño cuando ya ha ocurrido, como las copias).</p>",
        "WifiQuién → Seguridad → Auditoría", "La auditoría de WifiQuién es un ejemplo de análisis de vulnerabilidades.")

    add("SI", "Contraseñas y autenticación",
        "<ul><li>Longitud antes que complicación: una <b>frase de 4–5 palabras</b> es mejor que «P@ss1».</li>"
        "<li>Una contraseña distinta para cada servicio, guardadas en un <b>gestor de contraseñas</b>.</li>"
        "<li><b>Verificación en dos pasos</b> (2FA): algo que sabes + algo que tienes (app, llave física).</li>"
        "<li>Cambia las contraseñas <b>por defecto</b> de routers, cámaras e impresoras.</li></ul>"
        "<p>En Windows, las políticas de contraseñas (longitud mínima, bloqueo tras intentos fallidos) están en "
        f"{_c('secpol.msc')} o, en una empresa, en las directivas de grupo del dominio.</p>",
        "net accounts" if IS_WINDOWS else "chage -l $USER", "Muestra la política de contraseñas de tu equipo.")

    add("SI", "Malware, phishing e ingeniería social",
        _table(["Tipo", "Qué hace"], [
            ["Virus", "Se pega a archivos y se activa al abrirlos"], ["Gusano", "Se propaga solo por la red"],
            ["Troyano", "Parece un programa útil y abre una puerta trasera"],
            ["Ransomware", "Cifra tus archivos y pide un rescate"], ["Spyware", "Espía lo que haces"],
            ["Adware", "Llena el equipo de publicidad"]])
        + "<p>El <b>phishing</b> es un correo, SMS o llamada que se hace pasar por tu banco o una empresa para que "
          "des tus datos. Señales: prisa, amenazas, enlaces a dominios raros, faltas de ortografía, adjuntos "
          "inesperados.</p><p>Defensa: antivirus actualizado, sistema al día, no abrir adjuntos ni enlaces "
          "dudosos, cuentas sin permisos de administrador y copias de seguridad. Si dudas, llama tú al número "
          "oficial. En España, el teléfono gratuito de ayuda en ciberseguridad del INCIBE es el <b>017</b>.</p>",
        _cmd("Get-MpComputerStatus | Select AntivirusEnabled, AntivirusSignatureLastUpdated",
             "systemctl status clamav-freshclam"), "Comprueba que tu antivirus está activo y al día.")

    add("SI", "Copias de seguridad",
        _table(["Tipo", "Qué copia", "Para restaurar"], [
            ["Completa", "Todo", "Solo la última completa"],
            ["Incremental", "Lo cambiado desde la última copia (de cualquier tipo)", "La completa + todas las incrementales"],
            ["Diferencial", "Lo cambiado desde la última completa", "La completa + la última diferencial"]])
        + "<p>Regla <b>3-2-1</b>: 3 copias, en 2 soportes distintos, 1 fuera de casa o de la empresa (o en la "
          "nube). Una copia que no se ha probado a restaurar no es una copia fiable.</p>"
          "<p>Herramientas: Historial de archivos e Imagen del sistema en Windows, <b>rsync</b> o Déjà Dup en Linux. "
          "Contra el ransomware, guarda una copia <b>desconectada</b>.</p>",
        "control /name Microsoft.FileHistory" if IS_WINDOWS else "rsync --version",
        "Abre la herramienta de copias de tu sistema.")

    add("SI", "Cortafuegos personal y actualizaciones",
        "<p>El <b>cortafuegos</b> decide qué conexiones entran y salen del equipo. Windows trae el Firewall de "
        "Windows Defender con tres perfiles: <b>dominio</b>, <b>privado</b> (casa, trabajo) y <b>público</b> "
        "(cafetería, aeropuerto: el más restrictivo). En Ubuntu: <b>ufw</b> "
        f"({_c('sudo ufw enable')}, {_c('sudo ufw allow 22/tcp')}).</p>"
        "<p>Las <b>actualizaciones</b> cierran vulnerabilidades conocidas: Windows Update, "
        f"{_c('sudo apt update && sudo apt upgrade')} y el firmware del router. Un equipo sin actualizar es la "
        "puerta más fácil.</p><p>WifiQuién revisa el cortafuegos y los programas que escuchan en <b>Seguridad de "
        "este equipo</b>.</p>",
        _cmd("netsh advfirewall show allprofiles state", "sudo ufw status verbose"),
        "Comprueba que el cortafuegos está activo en todos los perfiles.")

    add("SI", "Seguridad física: SAI, discos y acceso",
        "<ul><li><b>SAI</b> (UPS): batería que mantiene el equipo encendido en un corte de luz y filtra picos. "
        "Tipos: <b>off-line</b> (básico), <b>interactivo</b> (corrige variaciones, el más común en oficinas) y "
        "<b>on-line</b> (doble conversión, para servidores).</li>"
        "<li><b>RAID 1</b> (espejo): dos discos con los mismos datos; si uno se rompe, sigue funcionando. No sustituye "
        "a las copias.</li><li>Control de acceso a la sala de servidores, bloqueo de pantalla (Windows + L) y "
        "cifrado del disco (BitLocker, LUKS) en portátiles.</li>"
        "<li>Temperatura y polvo: los equipos de red también necesitan ventilación.</li></ul>",
        "manage-bde -status" if IS_WINDOWS else "lsblk -f", "Comprueba si tus discos están cifrados.")

    add("SI", "Legislación: datos personales y delitos informáticos",
        "<ul><li><b>RGPD</b> (Reglamento europeo) y <b>LOPDGDD</b> (ley española): los datos personales se tratan "
        "con permiso o base legal, solo los necesarios, protegidos y con derecho a acceder, rectificar y suprimir. "
        "La autoridad es la <b>AEPD</b>.</li>"
        "<li><b>LSSI</b>: comercio electrónico, cookies y correo comercial.</li>"
        "<li><b>Código Penal</b>: entrar sin permiso en un sistema o interceptar comunicaciones ajenas es delito "
        "(artículos 197 bis y siguientes), también «solo por probar».</li>"
        "<li><b>Propiedad intelectual</b>: el software tiene licencia; instalar copias piratas en una empresa es "
        "ilegal.</li></ul>"
        "<p>Por eso WifiQuién solo mira la red en la que estás y nunca ataca nada.</p>",
        "WifiQuién → Sistema → Privacidad", "Mira qué datos guarda WifiQuién y dónde.")
    return out


# ---------------------------------------------------------------------------------------- preguntas

@dataclass
class SmrQuestion(Question):
    module: str = "RL"


def _q(module, text, options, correct, why) -> SmrQuestion:
    return SmrQuestion(text, options, correct, why, module)


BANK: list[SmrQuestion] = [
    # RL
    _q("RL", "¿Qué tipo de red es la de tu casa?", ["PAN", "LAN", "MAN", "WAN"], 1,
       "Una red local (LAN) cubre una casa, un aula o una oficina."),
    _q("RL", "¿Qué topología usan casi todas las redes de cable actuales?", ["Bus", "Anillo", "Estrella", "Malla"], 2,
       "Todos los equipos se conectan a un switch central."),
    _q("RL", "¿Cuál es la longitud máxima de un enlace de par trenzado Ethernet?", ["10 m", "55 m", "100 m", "1 km"], 2,
       "100 m en total: 90 m de cableado fijo y 10 m de latiguillos."),
    _q("RL", "¿Qué categoría mínima de cable se usa para gigabit Ethernet?", ["Cat. 3", "Cat. 5", "Cat. 5e", "Cat. 7A"],
       2, "Cat. 5e es la mínima para 1000BASE-T; cat. 6A llega a 10 Gbps."),
    _q("RL", "¿Qué medio no sufre interferencias electromagnéticas?", ["UTP", "Coaxial", "Fibra óptica", "Wifi"], 2,
       "La fibra transmite luz, no corriente eléctrica."),
    _q("RL", "En la norma T568B, ¿qué color va en el pin 1?", ["Blanco-verde", "Blanco-naranja", "Naranja", "Azul"], 1,
       "T568B: blanco-naranja, naranja, blanco-verde, azul, blanco-azul, verde, blanco-marrón, marrón."),
    _q("RL", "Un cable con T568A en un extremo y T568B en el otro es…", ["Directo", "Cruzado", "De consola", "Coaxial"],
       1, "Las dos normas intercambian los pares naranja y verde: el resultado es un cable cruzado."),
    _q("RL", "¿Qué aparato reenvía las tramas solo al puerto del destino?", ["Hub", "Switch", "Repetidor", "Módem"], 1,
       "El switch aprende las MAC de cada puerto; el hub repite por todos."),
    _q("RL", "¿Qué aparato une tu red local con Internet?", ["Switch", "Hub", "Router", "Patch panel"], 2,
       "El router encamina entre redes distintas (capa 3)."),
    _q("RL", "¿Dónde terminan los cables horizontales dentro del armario?", ["En la roseta", "En el panel de parcheo",
                                                                            "En el SAI", "En la ONT"], 1,
       "El panel de parcheo recoge el cableado fijo; los latiguillos lo unen al switch."),
    _q("RL", "¿Cuánto vale 11000000 en decimal?", ["128", "192", "224", "255"], 1, "128 + 64 = 192."),
    _q("RL", "¿Cuánto es 255 en binario?", ["11111110", "11111111", "10000000", "01111111"], 1,
       "Todos los bits a 1: 128+64+32+16+8+4+2+1 = 255."),
    _q("RL", "¿Cuánto vale el número hexadecimal FF en decimal?", ["15", "100", "255", "256"], 2, "F = 15: 15×16 + 15 = 255."),
    _q("RL", "¿De qué clase es la IP 172.20.5.9?", ["A", "B", "C", "D"], 1, "El primer octeto (172) está entre 128 y 191."),
    _q("RL", "¿Cuál de estas IP es privada?", ["8.8.8.8", "192.168.10.4", "80.58.0.1", "172.32.1.1"], 1,
       "Privadas: 10.x, 172.16–31.x y 192.168.x. 172.32 ya es pública."),
    _q("RL", "Un equipo tiene la IP 169.254.20.7. ¿Qué significa?", ["Que tiene IP pública", "Que no ha encontrado servidor DHCP",
                                                                     "Que es el router", "Que usa IPv6"], 1,
       "Es una dirección APIPA: Windows se la pone sola si nadie le da IP."),
    _q("RL", "¿Qué IP usa un equipo para hablar consigo mismo?", ["0.0.0.0", "127.0.0.1", "192.168.1.1", "255.255.255.255"],
       1, "127.0.0.1 es la dirección de loopback."),
    _q("RL", "Con máscara 255.255.255.0, ¿están 192.168.1.20 y 192.168.2.20 en la misma red?",
       ["Sí", "No", "Solo por wifi", "Depende del DNS"], 1, "Con /24 tienen que coincidir los tres primeros números: 1 ≠ 2."),
    _q("RL", "¿Qué canales de 2,4 GHz no se solapan?", ["1, 6 y 11", "1, 2 y 3", "6, 7 y 8", "Todos"], 0,
       "Solo 1, 6 y 11 están lo bastante separados."),
    _q("RL", "Si ping 127.0.0.1 falla, el problema está en…", ["El router", "La operadora", "El propio equipo", "El DNS"], 2,
       "Ese ping no sale del equipo: falla la pila TCP/IP o la tarjeta."),
    # SR
    _q("SR", "¿Qué puerto usa HTTPS?", ["21", "80", "443", "8080"], 2, "HTTP usa el 80 y HTTPS el 443."),
    _q("SR", "¿Qué servicio reparte automáticamente las IP?", ["DNS", "DHCP", "FTP", "SMTP"], 1,
       "DHCP da IP, máscara, puerta de enlace y DNS."),
    _q("SR", "¿Qué conviene usar para que la impresora tenga siempre la misma IP?", ["Una reserva DHCP", "Reiniciarla",
                                                                                    "Cambiar el DNS", "Un cable cruzado"], 0,
       "La reserva asocia su MAC a una IP fija desde el router."),
    _q("SR", "¿Qué archivo consulta el equipo antes de preguntar al DNS?", ["boot.ini", "hosts", "autoexec.bat", "passwd"],
       1, "El archivo hosts asocia nombres e IP a mano."),
    _q("SR", "¿Qué comando vacía la caché DNS en Windows?", ["ipconfig /release", "ipconfig /flushdns", "ping -t",
                                                             "netstat -a"], 1, "ipconfig /flushdns borra las respuestas guardadas."),
    _q("SR", "¿Qué protocolo usa Windows para compartir carpetas?", ["NFS", "SMB", "FTP", "HTTP"], 1,
       "SMB (puerto 445). En Linux, Samba lo implementa."),
    _q("SR", "Si los permisos de compartición dan «Cambiar» y los de NTFS solo «Leer», el usuario puede…",
       ["Cambiar", "Leer", "Nada", "Control total"], 1, "Se aplica el permiso más restrictivo de los dos."),
    _q("SR", "¿Por qué no aparece un equipo en «Red» de Windows?", ["Porque su red está como pública",
                                                                     "Porque tiene IP privada", "Porque usa DHCP",
                                                                     "Porque tiene cable"], 0,
       "En el perfil público Windows desactiva la detección de redes."),
    _q("SR", "¿Qué alternativa cifrada conviene usar en vez de FTP?", ["Telnet", "SFTP", "HTTP", "TFTP"], 1,
       "SFTP va sobre SSH y cifra usuario, contraseña y datos."),
    _q("SR", "¿Qué dirección pruebas en el navegador para ver tu propio servidor web?", ["http://localhost", "http://0.0.0.0",
                                                                                         "http://255.255.255.255", "ftp://localhost"],
       0, "localhost es el propio equipo (127.0.0.1)."),
    _q("SR", "¿Qué puerto usa el Escritorio remoto de Windows?", ["22", "443", "3389", "5900"], 2,
       "RDP usa el 3389; VNC, el 5900 y siguientes; SSH, el 22."),
    _q("SR", "¿Qué protocolo deja el correo en el servidor y lo sincroniza en todos tus dispositivos?",
       ["POP3", "IMAP", "SMTP", "SNMP"], 1, "IMAP sincroniza; POP3 descarga a un solo equipo."),
    _q("SR", "¿Qué protocolo se usa para enviar correo?", ["SMTP", "IMAP", "POP3", "DNS"], 0,
       "SMTP envía (587 desde un cliente); IMAP y POP3 reciben."),
    _q("SR", "Para usar SSH desde Windows 10/11…", ["Hay que comprar un programa", "Viene el cliente OpenSSH",
                                                    "No se puede", "Hay que usar Telnet"], 1,
       "Windows incluye el cliente OpenSSH: basta con escribir ssh usuario@equipo."),
    # SI
    _q("SI", "¿Qué tres propiedades protege la seguridad de la información?",
       ["Velocidad, coste y tamaño", "Confidencialidad, integridad y disponibilidad", "Hardware, software y red",
        "Usuario, contraseña y correo"], 1, "Es la tríada CID (CIA en inglés)."),
    _q("SI", "Un punto débil de un sistema que puede aprovecharse se llama…", ["Activo", "Amenaza", "Vulnerabilidad",
                                                                               "Salvaguarda"], 2,
       "La amenaza aprovecha una vulnerabilidad para dañar un activo."),
    _q("SI", "Una copia de seguridad es una medida…", ["Activa", "Pasiva", "Física", "Ilegal"], 1,
       "No evita el incidente, pero reduce sus consecuencias."),
    _q("SI", "¿Cuál es la contraseña más robusta?", ["P@ss1", "123456789", "tortuga-lunes-faro-cometa", "Admin2024"], 2,
       "Una frase larga de palabras al azar tiene mucha más entropía."),
    _q("SI", "¿Qué añade la verificación en dos pasos?", ["Una segunda contraseña igual", "Algo que tienes, como el móvil",
                                                          "Más velocidad", "Un antivirus"], 1,
       "Combina algo que sabes (la contraseña) con algo que tienes."),
    _q("SI", "¿Qué malware cifra tus archivos y pide un rescate?", ["Adware", "Ransomware", "Gusano", "Spyware"], 1,
       "El ransomware secuestra los datos; la mejor defensa es una copia desconectada."),
    _q("SI", "¿Qué malware se propaga solo por la red sin que lo abras?", ["Virus", "Gusano", "Troyano", "Adware"], 1,
       "El gusano se replica por la red aprovechando fallos."),
    _q("SI", "Un correo de «tu banco» con prisa y un enlace a banco-verificacion-segura.com es probablemente…",
       ["Un aviso real", "Phishing", "Spam inofensivo", "Una actualización"], 1,
       "Prisa, amenaza y dominio que no es el oficial: phishing."),
    _q("SI", "¿Qué copia guarda lo cambiado desde la última copia completa?", ["Incremental", "Diferencial", "Espejo",
                                                                               "Completa"], 1,
       "La diferencial va siempre contra la última completa; la incremental, contra la última copia de cualquier tipo."),
    _q("SI", "¿Qué dice la regla 3-2-1?", ["3 contraseñas, 2 usuarios, 1 equipo", "3 copias, 2 soportes, 1 fuera",
                                           "3 antivirus, 2 cortafuegos, 1 VPN", "3 discos en RAID"], 1,
       "Tres copias, en dos soportes distintos, una fuera del lugar habitual."),
    _q("SI", "¿Qué perfil del Firewall de Windows es el más restrictivo?", ["Dominio", "Privado", "Público", "Todos igual"],
       2, "El perfil público es para redes en las que no confías."),
    _q("SI", "¿Qué aparato mantiene encendido un equipo durante un corte de luz?", ["Un switch", "Un SAI", "Un RAID",
                                                                                    "Un router"], 1,
       "El SAI (UPS) tiene baterías y filtra picos de tensión."),
    _q("SI", "RAID 1 sirve para…", ["Hacer copias de seguridad", "Seguir funcionando si falla un disco",
                                    "Ir más rápido en Internet", "Cifrar el disco"], 1,
       "Duplica los datos en dos discos, pero no protege de borrados ni de ransomware."),
    _q("SI", "¿Qué ley europea protege los datos personales?", ["LSSI", "RGPD", "LPI", "ISO 9001"], 1,
       "El Reglamento General de Protección de Datos; en España se completa con la LOPDGDD."),
    _q("SI", "Entrar en el wifi del vecino adivinando su contraseña es…", ["Legal si no rompes nada", "Delito",
                                                                           "Legal si es para aprender", "Una falta leve"], 1,
       "Acceder sin permiso a un sistema es delito (art. 197 bis del Código Penal)."),
]


def quiz(modules: list[str] | None = None, count: int = 15, seed: int | None = None) -> list[SmrQuestion]:
    pool = [q for q in BANK if not modules or q.module in modules]
    rng = random.Random(seed)
    out = []
    for q in rng.sample(pool, min(count, len(pool))):
        order = list(range(len(q.options)))
        rng.shuffle(order)
        out.append(SmrQuestion(q.text, [q.options[i] for i in order], order.index(q.correct), q.why, q.module))
    return out


# -------------------------------------------------------------------------------- casos prácticos

@dataclass
class Case:
    id: str
    module: str
    title: str
    situation: str
    options: list[str]
    correct: int
    explanation: str
    fix: str


CASES: list[Case] = [
    Case("s_cable", "RL", "El ordenador dice «Cable de red desconectado»",
         "<p>El icono de red tiene una X roja y el LED del puerto de red del PC está apagado. Ayer funcionaba; "
         "han movido la mesa.</p>",
         ["El DNS está mal", "El cable se ha soltado o se ha dañado", "Falta el antivirus", "La IP es privada"], 1,
         "Sin luz en el puerto no hay enlace físico: es lo primero que hay que mirar.",
         "Comprobar el cable en los dos extremos, probar otro latiguillo y otro puerto del switch o de la roseta"),
    Case("s_100", "RL", "El cable nuevo va a 100 Mbps",
         "<p>Has crimpado un cable para un PC con tarjeta gigabit. Funciona, pero Windows dice «Velocidad: 100 Mbps». "
         "El tester marca bien los pines 1, 2, 3 y 6 y mal el 7 y el 8.</p>",
         ["Es normal en cat. 5e", "Falla un par: gigabit necesita los 8 hilos", "El router es lento", "Falta el DNS"], 1,
         "Fast Ethernet solo usa los pines 1, 2, 3 y 6; gigabit usa los cuatro pares. Con un par mal, la tarjeta "
         "baja a 100 Mbps.", "Volver a crimpar el conector siguiendo T568B y comprobarlo con el tester"),
    Case("s_ipfija", "RL", "Tras cambiar el router, un PC no conecta",
         "<p>La operadora ha cambiado el router. Todos los equipos van bien menos uno, que tiene:</p>"
         "<pre>IPv4 ...... 192.168.0.50\nMáscara ... 255.255.255.0\nPuerta .... 192.168.0.1</pre>"
         "<p>Los demás equipos tienen IP 192.168.1.x.</p>",
         ["Tiene una IP fija de la red antigua", "Tiene un virus", "El cable es cruzado", "Le falta el SAI"], 0,
         "El router nuevo usa 192.168.1.0/24 y ese equipo sigue con una IP fija de la red anterior.",
         "Poner «Obtener una dirección IP automáticamente» o una IP fija de la red nueva"),
    Case("s_loop", "RL", "Ni siquiera responde el ping a sí mismo",
         "<pre>ping 127.0.0.1\nError general.</pre><p>El equipo tampoco ve ninguna red, ni por cable ni por wifi.</p>",
         ["Problema de la operadora", "Falla la pila TCP/IP o el controlador de red del propio equipo",
          "El router está apagado", "El DNS está caído"], 1,
         "El ping a 127.0.0.1 no sale del equipo: si falla, el problema está dentro.",
         "Reinstalar el controlador de red y restablecer la pila: netsh int ip reset y netsh winsock reset (y reiniciar)"),
    Case("s_wifi_lejos", "RL", "Internet va lento solo en una habitación",
         "<p>Con cable, el test de velocidad da 600 Mbps. Por wifi en el salón da 300 Mbps, pero en el dormitorio del "
         "fondo da 15 Mbps y se corta. Señal: 25 %.</p>",
         ["La operadora limita el dormitorio", "Señal wifi débil por distancia y paredes", "El PC tiene poca RAM",
          "Falta un registro DNS"], 1,
         "La velocidad del wifi cae con la distancia y los obstáculos.",
         "Recolocar el router, añadir un punto de acceso por cable o un sistema mesh, o usar 5 GHz más cerca"),
    Case("s_publica", "SR", "No veo el PC que comparte la impresora",
         "<p>El PC del salón comparte su impresora. Desde el portátil no aparece en «Red» y "
         "<code>\\\\PC-SALON</code> no responde. En el PC del salón, la red figura como <b>Pública</b>.</p>",
         ["La impresora no tiene tinta", "El perfil de red público bloquea la detección y el uso compartido",
          "Hay que usar FTP", "El portátil necesita IP pública"], 1,
         "En una red marcada como pública, Windows oculta el equipo y bloquea SMB.",
         "Cambiar la red a Privada en el PC del salón y activar la detección de redes y el uso compartido"),
    Case("s_dhcp_lleno", "SR", "Los últimos en llegar no tienen IP",
         "<p>En una sala con 40 portátiles, los últimos en encenderse reciben 169.254.x.x. El DHCP del router tiene el "
         "rango 192.168.1.100 a 192.168.1.130.</p>",
         ["El rango DHCP solo tiene 31 direcciones", "El DNS es lento", "El cable es UTP", "Falta un antivirus"], 0,
         "Del .100 al .130 hay 31 direcciones: cuando se agotan, los demás no reciben IP.",
         "Ampliar el rango (por ejemplo .100 a .199) o bajar el tiempo de concesión"),
    Case("s_ransom", "SI", "Los archivos han cambiado de nombre",
         "<p>Todos los documentos de un PC acaban en <code>.locked</code> y hay un archivo LEEME.txt que pide un pago "
         "en criptomonedas para recuperarlos.</p>",
         ["Un fallo del disco", "Ransomware", "Una actualización de Windows", "Un problema de DNS"], 1,
         "Es un ransomware: ha cifrado los archivos.",
         "Desconectar el equipo de la red, no pagar, avisar al responsable (o al 017 del INCIBE), limpiar y restaurar desde una copia desconectada"),
    Case("s_phishing", "SI", "Un correo urgente del banco",
         "<p>«Su cuenta será bloqueada en 24 horas. Verifique sus datos aquí: "
         "<code>https://banco-seguridad-verificacion.com</code>». Viene de una dirección que no es la del banco.</p>",
         ["Un aviso real que hay que atender ya", "Un intento de phishing", "Una actualización del navegador",
          "Publicidad legal"], 1, "Prisa, amenaza y un dominio que no es el oficial: es phishing.",
         "No pulsar el enlace, no dar datos, avisar al banco por su canal oficial y borrar o reportar el correo"),
    Case("s_router_admin", "SI", "Cualquiera puede entrar al router",
         "<p>Revisando la red de una pequeña oficina, el panel del router acepta el usuario <code>admin</code> con la "
         "contraseña <code>admin</code>, y la gestión remota desde Internet está activada.</p>",
         ["Es la configuración recomendada", "Credenciales por defecto y gestión remota abierta: hay que corregirlo",
          "Solo es un problema si hay wifi", "Lo arregla el antivirus"], 1,
         "Cualquiera que conozca el modelo puede entrar y cambiar la configuración, incluso desde Internet.",
         "Cambiar la contraseña del panel, desactivar la gestión remota y actualizar el firmware"),
]


def check_case(case: Case, choice: int) -> bool:
    return choice == case.correct


# --------------------------------------------------------------------------------------- ejercicios

KINDS = {
    "dec_bin": "Decimal a binario",
    "bin_dec": "Binario a decimal",
    "hex_dec": "Hexadecimal a decimal",
    "dec_hex": "Decimal a hexadecimal",
    "clase": "Clase de una IP",
    "privada": "¿Privada o pública?",
    "mascara_def": "Máscara por defecto",
    "misma_red24": "¿Misma red? (/24)",
    "hosts_simple": "Equipos de una red",
    "t568b": "Colores T568B",
    "t568a": "Colores T568A",
    "puerto": "Puerto de un servicio",
    "velocidad": "Tiempo de descarga",
    "unidades": "Mbps a MB/s",
}

SERVICES = {"HTTP": 80, "HTTPS": 443, "SSH": 22, "FTP (control)": 21, "DNS": 53, "SMTP": 25, "POP3": 110,
            "IMAP": 143, "Escritorio remoto (RDP)": 3389, "Telnet": 23, "SMB (carpetas de Windows)": 445,
            "DHCP (servidor)": 67}


def _bits_int(answer: str, expected: str) -> bool:
    a = re.sub(r"[\s.]", "", answer)
    return bool(re.fullmatch(r"[01]{1,8}", a)) and int(a, 2) == int(expected, 2)


def _hex_int(answer: str, expected: str) -> bool:
    a = re.sub(r"^(0x|#)", "", answer.strip().lower())
    return bool(re.fullmatch(r"[0-9a-f]{1,2}", a)) and int(a, 16) == int(expected, 16)


def _int(answer: str, expected: str) -> bool:
    m = re.fullmatch(r"\s*(\d[\d.\s]*)\s*([a-zA-Z/]*)\s*", answer)
    return bool(m) and int(re.sub(r"[.\s]", "", m.group(1))) == int(expected)


def _word(answer: str, expected: str) -> bool:
    norm = lambda s: s.strip().lower().replace("í", "i").replace("ú", "u").replace("é", "e")  # noqa: E731
    return norm(answer) == norm(expected)


def _color(answer: str, expected: str) -> bool:
    def tokens(s: str) -> list[str]:
        s = s.lower().replace("ó", "o")
        return sorted(t for t in re.split(r"[\s\-/,y]+", s) if t)
    return tokens(answer) == tokens(expected)


def _ip(answer: str, expected: str) -> bool:
    try:
        return ipaddress.ip_address(answer.strip()) == ipaddress.ip_address(expected)
    except ValueError:
        return False


COMPARE = {"dec_bin": _bits_int, "bin_dec": _int, "hex_dec": _int, "dec_hex": _hex_int, "clase": _word,
           "privada": _word, "mascara_def": _ip, "misma_red24": _word, "hosts_simple": _int, "t568b": _color,
           "t568a": _color, "puerto": _int, "velocidad": _int, "unidades": _int}


def make_exercise(kind: str, rng: random.Random, n: int = 1) -> Exercise:
    eid = f"{kind}-{n}"
    if kind == "dec_bin":
        v = rng.randint(1, 255)
        return Exercise(eid, kind, f"Pasa a binario (8 bits) el número {v}.", f"{v:08b}",
                        "Ve restando 128, 64, 32, 16, 8, 4, 2, 1: pon 1 si cabe y 0 si no.")
    if kind == "bin_dec":
        v = rng.randint(1, 255)
        return Exercise(eid, kind, f"Pasa a decimal el byte {v:08b}.", str(v),
                        "Suma el valor de cada bit a 1: 128, 64, 32, 16, 8, 4, 2, 1.")
    if kind == "hex_dec":
        v = rng.randint(16, 255)
        return Exercise(eid, kind, f"Un byte de una MAC vale {v:02X} en hexadecimal. ¿Cuánto es en decimal?", str(v),
                        "Primera cifra × 16 + segunda cifra (A=10, B=11, C=12, D=13, E=14, F=15).")
    if kind == "dec_hex":
        v = rng.randint(16, 255)
        return Exercise(eid, kind, f"Pasa a hexadecimal el número {v}.", f"{v:02X}",
                        "Divide entre 16: el cociente es la primera cifra y el resto, la segunda.")
    if kind == "clase":
        first = rng.choice([rng.randint(1, 126), rng.randint(128, 191), rng.randint(192, 223), rng.randint(224, 239)])
        ip = f"{first}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
        return Exercise(eid, kind, f"¿De qué clase es la IP {ip}? (A, B, C o D)", historic_class(ip)[0],
                        "A: 1–126, B: 128–191, C: 192–223, D: 224–239 (primer número).")
    if kind == "privada":
        pool = [f"10.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}",
                f"172.{rng.randint(16, 31)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}",
                f"192.168.{rng.randint(0, 255)}.{rng.randint(1, 254)}",
                f"172.{rng.choice([15, 32, 40])}.{rng.randint(0, 255)}.{rng.randint(1, 254)}",
                f"{rng.choice([8, 31, 62, 80, 88, 193, 212])}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"]
        ip = rng.choice(pool)
        priv = ipaddress.ip_address(ip).is_private
        return Exercise(eid, kind, f"La IP {ip}, ¿es privada o pública?", "privada" if priv else "pública",
                        "Privadas: 10.0.0.0/8, 172.16.0.0 a 172.31.255.255 y 192.168.0.0/16.")
    if kind == "mascara_def":
        first = rng.choice([rng.randint(1, 126), rng.randint(128, 191), rng.randint(192, 223)])
        ip = f"{first}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
        mask = {"A": "255.0.0.0", "B": "255.255.0.0", "C": "255.255.255.0"}[historic_class(ip)[0]]
        return Exercise(eid, kind, f"¿Qué máscara por defecto tiene la IP {ip} según su clase?", mask,
                        "Clase A: 255.0.0.0, B: 255.255.0.0, C: 255.255.255.0.")
    if kind == "misma_red24":
        a, b, c = rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)
        same = rng.random() < 0.5
        c2 = c if same else (c + rng.randint(1, 5)) % 256
        ip1 = f"192.168.{c}.{rng.randint(1, 254)}" if rng.random() < 0.5 else f"10.{a}.{c}.{rng.randint(1, 254)}"
        prefix = ip1.rsplit(".", 2)[0]
        ip2 = f"{prefix}.{c2}.{rng.randint(1, 254)}"
        del b
        return Exercise(eid, kind, f"Con máscara 255.255.255.0, ¿están {ip1} y {ip2} en la misma red? (sí / no)",
                        "sí" if same else "no", "Con /24 tienen que coincidir los tres primeros números.")
    if kind == "hosts_simple":
        p = rng.choice([8, 16, 24, 25, 26, 27, 28, 30])
        return Exercise(eid, kind, f"¿Cuántos equipos caben en una red /{p}?", str(2 ** (32 - p) - 2),
                        f"2 elevado a los bits de equipo (32 − {p} = {32 - p}) menos 2 (red y broadcast).")
    if kind in ("t568b", "t568a"):
        pin = rng.randint(1, 8)
        colors = T568B if kind == "t568b" else T568A
        norm = "T568B" if kind == "t568b" else "T568A"
        return Exercise(eid, kind, f"En la norma {norm}, ¿de qué color es el hilo del pin {pin}?", colors[pin - 1],
                        f"{norm}: " + ", ".join(colors) + ".")
    if kind == "puerto":
        name = rng.choice(sorted(SERVICES))
        return Exercise(eid, kind, f"¿Qué puerto usa por defecto el servicio {name}?", str(SERVICES[name]),
                        "Repasa la tabla de puertos de la ficha «Servicios de red y puertos».")
    if kind == "velocidad":
        while True:
            mbps = rng.choice([50, 100, 200, 300, 500, 600, 1000])
            secs = rng.randint(4, 60)
            if (secs * mbps) % 8 == 0:
                break
        mb = secs * mbps // 8
        return Exercise(eid, kind, f"Con una conexión de {mbps} Mbps a plena velocidad, ¿cuántos segundos tarda como "
                                   f"mínimo en bajar un archivo de {mb} MB?", str(secs),
                        f"MB × 8 = megabits: {mb} × 8 = {mb * 8} Mb; entre {mbps} Mbps = {secs} s.")
    if kind == "unidades":
        mbps = rng.choice([80, 160, 240, 400, 600, 800, 1000])
        return Exercise(eid, kind, f"¿Cuántos megabytes por segundo (MB/s) son {mbps} Mbps?", str(mbps // 8),
                        "Un byte son 8 bits: divide entre 8.")
    raise ValueError(f"Tipo de ejercicio desconocido: {kind}")


EXAM_KINDS = list(KINDS)


# ------------------------------------------------------------------------------------------ glosario

GLOSSARY_SMR: dict[str, str] = {
    "2FA": "Verificación en dos pasos: contraseña más un segundo factor (app, SMS, llave física).",
    "Adware": "Programa que llena el equipo de publicidad no deseada.",
    "APIPA": "IP 169.254.x.x que Windows se pone sola cuando no encuentra servidor DHCP.",
    "Auto-MDIX": "Función de las tarjetas y switches que detecta si el cable es directo o cruzado y se adapta.",
    "Copia diferencial": "Copia de lo cambiado desde la última copia completa.",
    "Copia incremental": "Copia de lo cambiado desde la última copia de cualquier tipo.",
    "Crimpadora": "Herramienta para fijar el conector RJ45 al cable de red.",
    "Fibra óptica": "Cable que transmite luz; no sufre interferencias y llega muy lejos.",
    "Hexadecimal": "Sistema de numeración en base 16 (0–9 y A–F). Se usa en MAC e IPv6.",
    "Hub": "Concentrador antiguo que repite lo que recibe por todos sus puertos.",
    "Latiguillo": "Cable corto de red, del panel de parcheo al switch o de la roseta al equipo.",
    "NTFS (permisos)": "Permisos de archivos y carpetas en el disco de Windows.",
    "ONT": "Aparato que convierte la fibra de la operadora en una conexión Ethernet.",
    "Panel de parcheo": "Panel del armario donde terminan los cables que van a las rosetas.",
    "Phishing": "Engaño que se hace pasar por una empresa o banco para robar datos.",
    "Punto de acceso": "Aparato que da wifi y lo une a la red de cable.",
    "Rack": "Armario normalizado de 19 pulgadas para equipos de red.",
    "Ransomware": "Malware que cifra los archivos y pide un rescate.",
    "RJ45": "Conector de 8 pines del cable de red de par trenzado.",
    "Roseta": "Toma de red de la pared.",
    "SAI": "Sistema de alimentación ininterrumpida: batería que aguanta un corte de luz.",
    "SMB": "Protocolo de Windows para compartir carpetas e impresoras (puerto 445).",
    "T568A / T568B": "Las dos normas de orden de colores del conector RJ45.",
    "Troyano": "Programa que parece útil pero abre una puerta trasera.",
    "UTP": "Par trenzado sin apantallar, el cable de red más común.",
}
