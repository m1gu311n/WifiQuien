"""Laboratorio DDoS (0.9.0): material **educativo y defensivo** sobre ataques de denegación de servicio en redes
WiFi. Vive dentro del modo Aprender.

Importante: este módulo **no ataca nada**. No implementa deautenticación, inundación, interferencias ni ARP
spoofing, ni siquiera contra la red simulada. Explica cómo funcionan esos ataques, por qué el WiFi es vulnerable a
nivel de enlace, qué protecciones los frenan (802.11w/PMF, WPA3), cómo **detectar** que los estás sufriendo y cómo
**defender** tu red. `exposure()` evalúa, solo con datos que WifiQuién ya ha recogido (el tipo de cifrado del wifi),
cómo de expuesta está tu red, sin probar ningún ataque.

El material está pensado para el temario de redes y seguridad de SMR/ASIR. Textos en español (contenido de curso).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DdosCard:
    title: str
    body: str  # HTML sencillo


# ------------------------------------------------------------------------------------------- fichas (teoría)
CARDS: list[DdosCard] = [
    DdosCard("1 · Qué es un ataque DoS (y qué no es)",
             "<p>Un <b>ataque de denegación de servicio</b> (DoS, <i>Denial of Service</i>) no roba información: "
             "busca que un aparato o un servicio <b>deje de estar disponible</b>. En una red de casa se traduce en "
             "«el móvil se desconecta del wifi», «la cámara deja de responder» o «internet va a trompicones».</p>"
             "<ul>"
             "<li><b>DoS</b>: un solo origen satura o interrumpe el servicio.</li>"
             "<li><b>DDoS</b> (<i>distribuido</i>): muchos orígenes a la vez, típico contra servidores de internet, "
             "no contra la red de tu casa.</li>"
             "</ul>"
             "<p>No confundir con un fallo: un router viejo que se reinicia solo o un wifi saturado de vecinos "
             "producen síntomas parecidos sin que nadie ataque. Parte del trabajo de seguridad es "
             "<b>distinguir un ataque de una avería</b>.</p>"),
    DdosCard("2 · El WiFi por dentro: capa 2 frente a capa 3",
             "<p>Para entender por qué el WiFi es especialmente frágil hay que separar dos niveles:</p>"
             "<ul>"
             "<li><b>Capa 2 (enlace, 802.11)</b>: cómo tu aparato se <i>asocia</i> al punto de acceso y le habla por "
             "radio. Aquí viajan los <b>marcos de gestión</b> (asociación, baliza, deautenticación).</li>"
             "<li><b>Capa 3 (red, IP)</b>: una vez conectado, cómo tu aparato manda paquetes a internet o a otros "
             "de la red.</li>"
             "</ul>"
             "<p>Un ataque <b>de capa 2</b> puede expulsarte del wifi aunque tu contraseña sea perfecta, porque "
             "actúa <i>antes</i> de que el cifrado proteja tus datos. Un ataque <b>de capa 3</b> (inundar de "
             "paquetes) necesita estar ya dentro de la red y suele notarse como lentitud, no como desconexión.</p>"),
    DdosCard("3 · El ataque de deautenticación (802.11)",
             "<p>El caso clásico de DoS en WiFi. En el estándar antiguo, los <b>marcos de gestión</b> (entre ellos el "
             "de <i>deautenticación</i>, que dice «desconéctate») viajaban <b>sin cifrar ni firmar</b>. Cualquiera a "
             "tiro de radio podía <b>falsificar</b> uno haciéndose pasar por el router y echar a un aparato de la "
             "red, una y otra vez.</p>"
             "<p>No hace falta la contraseña del wifi ni entrar en el router: basta con estar cerca y escuchar la "
             "radio. Por eso es un ataque <b>de disponibilidad</b>, no de acceso: no te roba datos, te deja sin "
             "conexión.</p>"
             "<p class='muted'>WifiQuién no implementa este ataque. Aquí solo se explica para que entiendas la "
             "vulnerabilidad y, sobre todo, cómo cerrarla (ficha 4).</p>"),
    DdosCard("4 · Lo que lo frena: 802.11w (PMF) y WPA3",
             "<p>La vulnerabilidad de la ficha 3 está <b>resuelta</b> en el WiFi moderno:</p>"
             "<ul>"
             "<li><b>802.11w / PMF</b> (<i>Protected Management Frames</i>, marcos de gestión protegidos): firma los "
             "marcos de gestión, así que ya no se pueden falsificar. Un marco de deautenticación falso se "
             "<b>ignora</b>.</li>"
             "<li><b>WPA3</b>: exige PMF de serie. Una red WPA3 bien configurada es inmune al deauth clásico.</li>"
             "<li><b>WPA2</b>: puede activar PMF (modo «WPA2/WPA3 mixto» o «PMF obligatorio»), pero muchos routers "
             "de casa lo traen desactivado.</li>"
             "</ul>"
             "<p>Otras capas que ayudan: <b>aislamiento de clientes</b> (que los aparatos no se vean entre sí), "
             "<b>límites de tasa</b> en el router y usar <b>cable</b> para lo crítico (un ataque de radio no afecta "
             "a lo que va por cable).</p>"),
    DdosCard("5 · Detectar que lo estás sufriendo",
             "<p>Señales de un posible DoS, frente a una simple avería:</p>"
             "<ul>"
             "<li>Desconexiones <b>repetidas y a la vez</b> de varios aparatos inalámbricos, mientras lo que va por "
             "<b>cable</b> sigue fino.</li>"
             "<li>El wifi «está» (ves la red) pero <b>no deja asociarse</b>, o te echa a los segundos.</li>"
             "<li>Ocurre <b>a horas concretas</b> o cuando hay alguien cerca, no al azar.</li>"
             "<li>En el registro del router aparecen muchos eventos de <i>deauth</i>.</li>"
             "</ul>"
             "<p>Qué mirar en WifiQuién, sin atacar nada: el <b>historial</b> (quién se va y vuelve), <b>Calidad del "
             "wifi</b> (pérdida y vecinos en tu canal), el <b>detector de intrusos</b> y, en la ficha del aparato, "
             "<b>Diagnóstico → ping continuo</b> para medir la pérdida real.</p>"),
    DdosCard("6 · Defender tu red de casa",
             "<p>Pasos concretos, de más a menos efecto:</p>"
             "<ol>"
             "<li><b>Activa WPA3</b> (o «WPA2/WPA3») y <b>PMF obligatorio</b> en el router. Cierra el deauth clásico.</li>"
             "<li>Pon al día el <b>firmware</b> del router.</li>"
             "<li>Usa <b>cable</b> para cámaras, NAS y lo que no pueda caerse.</li>"
             "<li>Cambia el <b>canal</b> si compartes uno saturado (reduce falsos positivos y mejora la señal).</li>"
             "<li>Activa el <b>aislamiento de clientes</b> para invitados.</li>"
             "<li>Si el router no deja activar PMF y ya es antiguo, pide uno nuevo a tu operadora.</li>"
             "</ol>"
             "<p>Comprueba abajo, en «¿Está protegida tu red?», qué tienes ya y qué te falta.</p>"),
    DdosCard("7 · Legalidad y ética",
             "<p>Lanzar un ataque DoS contra una red o un aparato que no es tuyo, o sin permiso expreso, es "
             "<b>ilegal</b>. En España puede ser delito de daños informáticos (art. 264 y siguientes del Código "
             "Penal), y lo es aunque «solo» cortes la disponibilidad un rato.</p>"
             "<p>Una auditoría de seguridad legítima se hace <b>sobre tu propia red</b> o con <b>autorización por "
             "escrito</b> del titular, con un alcance acordado. Este laboratorio es <b>formación defensiva</b>: "
             "entender el ataque para protegerte, no para ejecutarlo. Por eso WifiQuién no incluye herramientas de "
             "ataque.</p>"),
]


# ------------------------------------------------------------------------------- evaluación de exposición
@dataclass
class ExposureItem:
    level: str      # "ok" | "ojo" | "riesgo" | "info"
    title: str
    detail: str


def _auth_kind(auth: str | None) -> str:
    """Normaliza la cadena de cifrado del wifi a: open / wpa3 / wpa2 / wep / desconocido."""
    a = (auth or "").lower()
    if not a:
        return "desconocido"
    if "wpa3" in a or "sae" in a:
        return "wpa3"
    if "wep" in a:
        return "wep"
    if "open" in a or "abierta" in a or "ninguna" in a or a in ("none", "-"):
        return "open"
    if "wpa2" in a or "wpa" in a or "psk" in a or "rsn" in a:
        return "wpa2"
    return "desconocido"


def exposure(wifi_auth: str | None, wired: bool = False, neighbors_same_channel: int = 0) -> list[ExposureItem]:
    """Evalúa cómo de expuesta está tu red a un DoS inalámbrico, SOLO con datos ya recogidos (el cifrado del wifi).
    No prueba ningún ataque. `wired`: si este equipo va por cable. `neighbors_same_channel`: vecinos en tu canal."""
    kind = _auth_kind(wifi_auth)
    items: list[ExposureItem] = []

    if wired:
        items.append(ExposureItem("ok", "Este equipo va por cable",
                                  "Un ataque de deautenticación por radio no afecta a lo que va por cable. Para "
                                  "cámaras, NAS y equipos críticos, el cable es la defensa más simple."))

    if kind == "wpa3":
        items.append(ExposureItem("ok", "Tu wifi usa WPA3",
                                  "WPA3 exige marcos de gestión protegidos (802.11w/PMF). El ataque de "
                                  "deautenticación clásico no funciona contra una red WPA3 bien configurada."))
    elif kind == "wpa2":
        items.append(ExposureItem("ojo", "Tu wifi usa WPA2",
                                  "WPA2 protege tus datos, pero el ataque de deautenticación sigue siendo posible "
                                  "salvo que actives PMF (marcos de gestión protegidos). Activa «WPA2/WPA3» y «PMF "
                                  "obligatorio» en el router, o pasa a WPA3."))
    elif kind == "wep":
        items.append(ExposureItem("riesgo", "Tu wifi usa WEP (obsoleto)",
                                  "WEP está roto: ni protege tus datos ni frena un DoS. Cambia a WPA2/WPA3 cuanto "
                                  "antes; si el router no lo permite, pide uno nuevo."))
    elif kind == "open":
        items.append(ExposureItem("riesgo", "Tu wifi está abierto (sin contraseña)",
                                  "Sin cifrado, cualquiera a tiro de radio puede molestar la red y además leer "
                                  "tráfico. Pon WPA2/WPA3 con contraseña ya."))
    else:
        items.append(ExposureItem("info", "No se ha podido leer el cifrado del wifi",
                                  "Haz un escaneo con el wifi conectado, o míralo en Calidad del wifi. En el panel "
                                  "del router debería figurar como WPA2 o WPA3."))

    if neighbors_same_channel >= 3:
        items.append(ExposureItem("info", f"{neighbors_same_channel} redes vecinas en tu canal",
                                  "Mucho vecino en el mismo canal provoca cortes y lentitud que se parecen a un "
                                  "ataque. Cambiar de canal reduce los falsos positivos y mejora la señal."))
    return items


# --------------------------------------------------------------------------------- autoevaluación (test)
# (pregunta, opciones, índice correcto, por qué)
QUESTIONS: list[tuple[str, list[str], int, str]] = [
    ("¿Qué busca un ataque DoS?",
     ["Robar tus contraseñas", "Dejar un servicio sin disponibilidad", "Copiar tus archivos", "Cambiar tu DNS"],
     1, "DoS = denegación de servicio: tumba la disponibilidad, no roba datos."),
    ("¿Por qué el deauth clásico funciona sin tener la contraseña del wifi?",
     ["Porque adivina la contraseña", "Porque los marcos de gestión antiguos no van firmados",
      "Porque entra en el router", "Porque usa WPA3"],
     1, "Los marcos de gestión 802.11 antiguos viajan sin firmar y se pueden falsificar."),
    ("¿Qué protección cierra el ataque de deautenticación?",
     ["Cambiar el nombre del wifi (SSID)", "Ocultar el SSID", "802.11w / PMF (y WPA3)", "Abrir más puertos"],
     2, "PMF firma los marcos de gestión; WPA3 lo exige de serie."),
    ("Las cámaras se caen a la vez por wifi pero el PC por cable va bien. ¿Qué es más probable?",
     ["Se ha caído internet", "Un posible DoS inalámbrico (capa 2)", "Un virus en el PC", "Un fallo del DNS"],
     1, "Un ataque de radio afecta a lo inalámbrico y no a lo que va por cable."),
    ("¿Es legal hacer un DoS a la red del vecino «para probar»?",
     ["Sí, si no robas nada", "Sí, si dura poco", "No, puede ser delito de daños informáticos",
      "Sí, si tienes su wifi"],
     2, "Sin permiso del titular es ilegal (en España, art. 264 CP), aunque solo cortes la disponibilidad."),
]


def quiz():
    """Autoevaluación del laboratorio DDoS, como objetos Question (para QuizWidget)."""
    from wifiquien.learn import Question

    return [Question(text=q, options=opts, correct=c, why=why) for q, opts, c, why in QUESTIONS]
