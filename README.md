# WifiQuién 0.9.3 (beta)

Mira quién está en tu wifi. Gratis, sin cuentas y sin anuncios.

WifiQuién escanea **solo la red a la que está conectado tu equipo**, enseña cada
dispositivo con su tipo y fabricante, dibuja el mapa de tu red, te avisa cuando aparece uno
nuevo, mide la calidad del wifi y de la conexión, vigila los cortes, detecta suplantaciones
del router, DHCP falsos y DNS secuestrados, revisa la seguridad del router y te enseña cómo
funciona tu red. Desde la 0.4.0 es además un centro de seguridad de la red de casa: detector de
intrusos, centro de alertas, auditoría con puntuación, monitor de tráfico real y control de acceso
guiado y verificado. La 0.5.0 añade calidad de la línea (pérdida, jitter, saturación), expediente para reclamar
a la operadora, detector de redes gemelas, QR para invitados, personas, seguridad de este equipo, modo laboratorio,
lector de capturas de Wireshark, modo profesor, integración con Home Assistant y cuatro idiomas más.
La 0.6.0 lo convierte en una plataforma de analítica y gestión: motor de métricas con procedencia, Network
Performance, Device Intelligence, detección de anomalías, diagnóstico que separa hechos de hipótesis, informes
programados, multi-red, bloqueos con ámbito real y verificado, bloqueos programados, OpenWrt (experimental) y
WifiQuién Gateway para control real. La 0.7.0 añade consumo por aparato y panel web en el gateway, routers
Fritz!Box, MikroTik y UniFi (experimentales), optimizador del wifi con mapa de cobertura y un asistente con IA
opcional que nunca envía nada sin que lo veas antes. La 0.8.0 lleva **Aprender** al nivel del ciclo de ASIR:
temario de PAR, SRI y SAD con tu red como ejemplo, subnetting y VLSM, ejercicios que se corrigen solos, casos
prácticos de averías y banco de preguntas tipo examen. La 0.8.1 completa el itinerario desde **SMR** (grado
medio) hasta **ASIR**, con ejercicios y exámenes separados por tema, y añade el minijuego «Carrera de paquetes».
La 0.9.3 está **reescrita entera en Rust** (Tauri 2, con la interfaz en Svelte y Tailwind) y hace lo mismo que la 0.9.1.
Todo se guarda en tu ordenador (SQLite); no hay servidor ni telemetría.

> **Privacidad:** WifiQuién no envía nada a Internet salvo en estos casos, todos opcionales y
> siempre a petición tuya:
> - la descarga de la base de fabricantes del IEEE (cuando la pides);
> - la vigilancia de la conexión, si la activas: un *ping* a `1.1.1.1` (Cloudflare) cada minuto;
> - la prueba de velocidad, cuando pulsas «Medir»: descarga y sube datos de prueba a `speed.cloudflare.com`;
> - la comprobación de DNS: resuelve unos pocos nombres conocidos con el DNS que ya usa tu equipo;
> - la prueba de saturación (al pulsarla): datos de relleno de `speed.cloudflare.com` mientras hace ping a `1.1.1.1`;
> - el comparador de DNS (al pulsarlo): pregunta por 5 webs conocidas a Cloudflare, Google y Quad9;
> - la vigilancia de la IP pública, si la activas: `https://1.1.1.1/cdn-cgi/trace` como mucho cada 30 minutos;
> - MQTT, si lo configuras: solo a tu bróker (normalmente en tu propia red);
> - el asistente IA, si lo activas: el resumen anónimo que revisas, a `api.anthropic.com`, solo al pulsar «Enviar»;
> - el aviso de nuevas versiones, si lo activas: `api.github.com` como mucho una vez al día.
>
> Cada una lo explica en pantalla antes de usarse. Nada más sale de tu ordenador.

> Úsalo solo en redes tuyas o con permiso de su dueño. Es una herramienta para mirar, no para entrar:
> no echa a nadie de la red con trucos (desautenticación, ARP spoofing…), no prueba contraseñas y no
> captura el tráfico de nadie. Los bloqueos se hacen con las herramientas del propio router.

¿Solo quieres usarlo? Lee [Leeme.txt](Leeme.txt).

## Qué hace

Interfaz con identidad propia, **modo claro y modo oscuro** (cada uno con su paleta, se recuerda) y un menú
lateral en seis secciones: Dashboard, Mi red, Analítica, Seguridad, Administración y Sistema. Detalles técnicos y la lista de
qué es medición real, qué es deducción y qué no está disponible: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

**Panel de control** (nuevo en 0.4.0): estado general con la nota de seguridad, aparatos conectados y
desconocidos, señal, latencia, velocidad, consumo de hoy, seguridad y router; gráficas de latencia y de ancho de
banda en tiempo real, alertas y actividad recientes y recomendaciones ordenadas.

**Mi red**
- **Dispositivos:** barrido de ping en paralelo + tabla ARP, sin permisos de administrador. Nivel de confianza
  (propio, de confianza), etiquetas, estado activo/inactivo, primera detección y última actividad, tipo de
  conexión (solo cuando se sabe de verdad), aparatos desconectados, menú contextual y ficha con historial propio.
  Fabricante (base OUI del IEEE), aviso de «MAC privada», nombre por mDNS/NetBIOS/DNS inverso,
  tipo de aparato con icono, IPv6 de cada aparato. Buscador y filtros (nuevos, sin identificar,
  cámaras, por habitación).
- **Ficha de cada aparato** (nuevo en 0.3.0): nombre, tipo, **habitación**, **notas**, vigilar su
  presencia, puertos comunes explicados y Wake-on-LAN.
- **Mapa de la red** (nuevo en 0.3.0): Internet arriba, el router en el centro y cada aparato
  alrededor; se puede agrupar por habitación y abrir cada ficha con un clic.
- **Historial:** aparatos nuevos, que entran, que se van y cambios de puertos, y
  **comparar dos escaneos** (qué hay ahora que no había hace X horas).
- **Presencia** (nuevo en 0.3.0, desactivada por defecto): cuándo se ha visto cada aparato que tú
  marques. Avisa en pantalla de que solo debe usarse con el conocimiento de las personas de la casa.

**Monitorización**
- **Calidad del wifi:** señal, banda y canal, gráfico de ocupación de canales, redes vecinas y consejos.
- **Velocidad y cortes:** distingue un corte de tu red de uno de Internet, gráfico de **latencia**
  (6 h, 24 h, 7 días) con los cortes marcados, **prueba de velocidad opcional** con historial.

**Monitor de tráfico** (nuevo en 0.4.0)
- Velocidad en tiempo real y consumo por día, semana y mes, con picos de actividad y comparativas.
- Dos medidas reales y separadas: **toda la casa** (contadores del router por UPnP, solo lectura) y **este
  equipo** (su tarjeta de red). El consumo de cada aparato no se mide (el router no lo ofrece de forma estándar
  y WifiQuién no captura tráfico ajeno), y la aplicación lo explica.

**Seguridad**
- **Detector de intrusos** (nuevo en 0.4.0): compara cada escaneo con lo conocido y avisa de aparatos nuevos,
  desconocidos, habituales que desaparecen, cambios de IP o MAC y anomalías (muchos nuevos de golpe). Frecuencia y
  sensibilidad ajustables y lista de confianza. Nunca bloquea nada solo ni trata a un desconocido como malicioso.
- **Centro de alertas** (nuevo en 0.4.0): todas las alertas con fecha, aparato, motivo, gravedad (informativa,
  baja, media, alta, crítica) y recomendación; se marcan como revisadas, no se repiten, y cada categoría se puede
  registrar y notificar (Windows) por separado.
- **Auditoría de seguridad** (nuevo en 0.4.0): nota de 0 a 100, riesgos comprobados con su gravedad, explicación y
  solución, y estado (pendiente, resuelto, riesgo aceptado). Lo que no se puede comprobar desde fuera (WPS,
  contraseña del panel, firmware) se lista aparte y no resta puntos.
- **Control de acceso** (nuevo en 0.4.0): bloqueo de aparatos solo con las herramientas del router. Arquitectura de
  adaptadores por marca (ZTE, TP-Link, ASUS, Huawei) que declaran sus capacidades reales. Como ningún fabricante
  soportado publica una API para bloquear desde otro programa, WifiQuién registra el bloqueo, guía para aplicarlo
  en el panel, lo **verifica** con los escaneos siguientes y guarda un registro de operaciones. Este equipo y el
  router están protegidos; hay listas negra y blanca para copiar y guía de recuperación.
- **Suplantación del router (ARP):** avisa si cambia la MAC del router o si dos aparatos la comparten.
- **DHCP falso** (nuevo en 0.3.0): pregunta en la red quién reparte direcciones y avisa si responde
  alguien que no es tu router.
- **DNS** (nuevo en 0.3.0): comprueba si alguien redirige nombres conocidos a tu red local o
  si tu proveedor «inventa» respuestas para dominios que no existen.
- **Puertos abiertos hacia Internet (UPnP):** solo lee lo que el router tiene abierto.
- **Router:** modelo y fabricante (nuevo en 0.3.0, leído de lo que el router anuncia),
  comprobaciones automáticas (cifrado, Telnet, FTP, panel sin cifrar, UPnP, gestión remota) y
  checklist guiado. Nunca prueba contraseñas ni cambia nada.

**Aprender** (de cero a SMR y ASIR)
- 14 fichas con tu propia red como ejemplo (nuevas en 0.3.0: NAT, DNS a fondo, IPv6, VLAN y
  bandas/canales del wifi), cada una con un comando para comprobarlo tú.
- **Práctica guiada** (nuevo en 0.3.0): 11 preguntas que se responden mirando tu propia red
  (tu IP, máscara, puerta de enlace, broadcast…) con corrección y **hoja de práctica** para entregar.
- Test de repaso y **glosario** con buscador (34 términos básicos + 25 de SMR + 27 de ASIR).
- **SMR · ASIR** (0.8.0 y 0.8.1): 46 fichas por nivel y módulo (RL, SR, SI, PAR, SRI, SAD), ejercicios por tema
  que se corrigen solos, prácticas, 20 casos prácticos, 98 preguntas tipo examen, calculadoras y chuleta de
  comandos.
- **Minijuego «Carrera de paquetes»** (0.8.1), en Modo laboratorio: eres el router y enrutas paquetes contra reloj.

**Informes**
- Informe completo de la red en **PDF** o HTML (nuevo en 0.3.0: velocidad, latencia, DHCP, DNS,
  IPv6, modelo de router y nombre del alumno), y exportación a CSV con habitación y notas.

**Avisos en segundo plano:** WifiQuién se queda en la bandeja del sistema, escanea cada
5, 15, 30 o 60 minutos y avisa de aparatos nuevos, alertas de seguridad y (si lo activas)
de la presencia de los aparatos que vigiles. Opción de abrirse al iniciar Windows.

**Idioma:** español (por defecto) o inglés, cambiable en caliente desde Ajustes. Desde la 0.5.0 también
catalán, gallego, euskera y portugués (traducción parcial: menús, botones y textos principales).

### Nuevo en la 0.9.3: reescrita en Rust

- **Todo el programa en Rust**: el núcleo (`crates/wifiquien-core`), la pasarela (`crates/wifiquien-gateway`) y la
  aplicación de escritorio con Tauri 2 (`app/`), con la interfaz en Svelte 5 y Tailwind 4. Tiene todas las funciones
  de la 0.9.1, arranca más rápido y ocupa menos.
- **Migración automática**: la primera vez que se abre, recoge de la base de datos de la 0.9.1 los nombres de los
  aparatos, el historial, los ajustes y el progreso en Aprender.
- **Interfaz también en inglés**, que se elige en Configuración.
- **Instalador Inno Setup** con el mismo identificador que el de la 0.9.1, así que «Actualizar ahora» pasa de una
  versión a la otra. Si al equipo le falta WebView2, lo instala.
- **Lanzador de consola** `wifiquien.com`: las mismas órdenes de siempre desde PowerShell (`wifiquien devices`…).
- **Pasarela para Linux** en x86_64 y ARM64.
- En esta versión no hay aplicación de escritorio para Linux ni macOS; para esos sistemas sigue valiendo la 0.9.1.
- El código Python de la 0.9.1 (`wifiquien/`) se queda en el repositorio como referencia.

### Nuevo en la 0.9.1: Aprender por temas, certificado e interfaz compacta

- **Ruta de aprendizaje por temas.** Aprender ya no se organiza por ciclos (SMR/ASIR) sino por temas: Fundamentos
  de redes, Cableado y conexión, Direccionamiento IP y subredes, Conmutación y enrutamiento, Servicios de red, Redes
  wifi, y Seguridad y mantenimiento. Cada tema reúne sus lecciones (con los datos de tu propia red) y un test; con un
  80% de aciertos el tema queda superado. El progreso se guarda en tu equipo y se puede reiniciar.
- **Certificado de WifiQuién.** Al completar todos los temas y la **práctica del modo laboratorio** (red simulada) se
  activa «Descargar certificado»: un certificado en «Conocimientos en Redes y su mantenimiento», a tu nombre, con fecha,
  temas superados y código de verificación, en **PDF** o página web. Se genera en tu equipo; no es un título oficial.
- **Aprender en cinco pasos:** Ruta de aprendizaje, Estudiar (temario, glosario y comandos), Ejercitarse
  (ejercicios, tests, casos de averías y calculadoras), Laboratorio (red simulada, minijuego, prácticas guiadas y
  análisis de capturas) y Modo profesor. Lecciones más grandes y legibles. El material se etiqueta por nivel
  (básico o avanzado), no por ciclo.
- **Menú más corto y claro.** De 30 entradas a 12, agrupadas por propósito (Aprendizaje, Mi red, Rendimiento,
  Seguridad, Control, Sistema), con **Aprender arriba del todo**. Las páginas relacionadas viven como pestañas dentro de
  su entrada —por ejemplo, Dispositivos → Lista, Mapa, Identificación, Personas, Presencia e Historial— y al pasar el
  ratón por una pestaña se ve para qué sirve. No se ha quitado ninguna función. Los nombres que estaban en inglés
  pasan al español (Rendimiento de la red, Identificación de aparatos, Anomalías, Informes, Redes guardadas).
- Corregido: Ajustes mostraba «Tema: Claro» aunque la app estuviera en modo oscuro.

### Nuevo en la 0.9.0: centro de control de cada aparato

- **Ficha del aparato con tres pestañas nuevas.** *Diagnóstico*: ping (una vez o continuo, hasta 500 con
  intervalo de 0,5 a 60 s, con pérdida, mínimo/media/máximo y jitter), traceroute, DNS y nombre del equipo, prueba
  TCP a un puerto y disponibilidad; con tiempos y errores reales. *Mensajes*: avisos a otros equipos de tu red.
  *Control*: los cuatro tipos de acción bien separados (bloqueo de asociación wifi, bloqueo de Internet, bloqueo de
  tráfico LAN y desconexión administrativa) con «Disponible / No disponible» según tu router y el porqué.
- **Panel lateral** en Dispositivos con los datos del aparato seleccionado y acciones rápidas, y más entradas en
  el menú del botón derecho.
- **Desconexión administrativa** (expulsar sin bloquear) en OpenWrt (`hostapd del_client`) y UniFi (`kick-sta`),
  ambos experimentales.
- **Network Messenger:** avisos de texto, mantenimiento, administración, solicitudes de autorización (con respuesta)
  y desconexiones programadas. Solo llegan a equipos que tengan el **agente WifiQuién** encendido (Ajustes →
  Recibir avisos, o `wifiquien agente`) y te hayan emparejado con su código. El receptor puede activar «No
  molestar», apagarlo o revocar remitentes. No se manda nada «a una IP» sin algo que lo reciba.
- **PIN de administración** opcional para bloquear, pausar, desconectar y enviar avisos de administración (se guarda
  solo un hash PBKDF2).
- **Botón «Actualizar ahora»** (Preferencias → Nuevas versiones): descarga el instalador oficial de GitHub,
  comprueba su SHA256 y se instala y reabre solo. También `wifiquien actualizar`.
- **Número de serie del router** en la página Router y en la ficha del router: si el router lo anuncia por UPnP se
  muestra; si no, se puede escribir a mano desde la pegatina. No va en los informes.
- **ZTE F6640:** investigada su compatibilidad; no hay API oficial, así que sigue en modo guiado. Detalle y
  alternativas en [docs/ZTE_F6640.md](docs/ZTE_F6640.md).
- Corregido: en Windows en español, los aparatos que respondían en menos de 1 ms (`tiempo<1m`) salían como «sin
  respuesta».
- Línea de órdenes: `ping`, `traza`, `resolver`, `tcp`, `agente` y `actualizar`.
- **Nuevo aspecto: tema oscuro de ciberseguridad.** El modo oscuro pasa a ser la experiencia principal, con fondos
  azul marino, cian tecnológico como color de marca y azul/violeta/verde/rojo para información, laboratorio, estado
  correcto y alerta. Aplicado a toda la interfaz desde el sistema de temas de Qt (`theme.py`); el modo claro sigue
  disponible con el botón de la esquina.
### Nuevo en la 0.8.3: auditoría completa

Revisión de toda la aplicación (código, interfaz en los dos idiomas y temas, línea de órdenes, gateway,
privacidad y documentación). Se corrigieron 6 fallos, cada uno con su prueba, y se hizo limpieza de código y
documentación; el detalle está en [docs/AUDITORIA_0.8.3.md](docs/AUDITORIA_0.8.3.md). Lo más visible:

- La interfaz en **inglés** ya está completa: faltaban unos 130 textos (bienvenida, privacidad, páginas de la 0.7.0 y
  subtítulos).
- El aviso de privacidad de **Ajustes** decía cosas que no eran ciertas: no mencionaba el aviso de versiones ni el
  asistente IA, y afirmaba que no se guardaban contraseñas del router (se guardan cifradas con DPAPI).
- En Linux y macOS, guardar la contraseña del router o el token del gateway daba un error y dejaba la configuración a
  medias. Ahora avisa y no cambia nada.
- Minijuego: la barra espaciadora volvía a enviar el paquete por el último botón pulsado en vez de pausar, y el récord
  se leía de la base de datos 30 veces por segundo.

### Nuevo en la 0.8.2

- **Minijuego «Carrera de paquetes»**: los paquetes ya no se solapan en la cinta (se respeta siempre una distancia mínima y el ancho de cada paquete se ajusta al de la ventana) y al subir de nivel hay un **parón de 1,8 segundos** con el aviso «¡Nivel N! Tabla de rutas nueva» para que se vea el cambio antes de seguir.

### Nuevo en la 0.8.1: de SMR a ASIR y minijuego

- **Itinerario completo de SMR a ASIR.** La pestaña **Aprender → SMR · ASIR** ya no es solo para una clase: cada
  apartado se filtra por **nivel** (SMR, grado medio, o ASIR, grado superior) y por **módulo**.
- **Temario SMR ampliado: 24 fichas nuevas** de los módulos de redes y seguridad de grado medio, con tu red como
  ejemplo. **RL, Redes Locales:** tipos de red y topologías, medios de transmisión, normas T568A/T568B y crimpado,
  cableado estructurado, dispositivos, binario y hexadecimal con tu IP y tu MAC, clases y direcciones privadas,
  configurar la red en Windows y Linux, montar un wifi y diagnosticar fallos paso a paso. **SR, Servicios en Red:**
  puertos, DHCP en el router, DNS y archivo hosts, compartir carpetas e impresoras, web y FTP, acceso remoto y
  correo. **SI, Seguridad Informática:** CID, contraseñas y 2FA, malware y phishing, copias de seguridad,
  cortafuegos y actualizaciones, SAI y RAID, y legislación.
- **Ejercicios por tema en los dos niveles.** Los de SMR tienen 14 tipos: binario, hexadecimal, clases, privada o
  pública, máscara por defecto, misma red, equipos, colores T568A/B, puertos, tiempo de descarga y Mbps a MB/s.
  Los de ASIR son los de subnetting, VLSM e IPv6. Se agrupan en temas («RL · Cableado», «PAR · VLSM»…), se
  corrigen solos y van con número de examen, así que el Modo profesor los corrige.
- **Exámenes tipo test por nivel y módulo:** 49 preguntas de SMR y 49 de ASIR. **Casos prácticos:** 10 averías de
  SMR y 10 de ASIR. **Prácticas** guiadas SMR y ASIR. **Glosario** con 25 términos de SMR.
- **Calculadoras:** nuevo conversor binario, decimal y hexadecimal, junto a la calculadora IPv4, el planificador
  VLSM y la herramienta IPv6.
- **Minijuego «Carrera de paquetes»** en **Modo laboratorio**, para quien aún no quiere entrar en el laboratorio.
  Tú eres el router: llegan paquetes con su IP de destino y hay que mandar cada uno por la interfaz correcta antes
  de que se escape. Se juega con las teclas 1–5 o con el ratón. Gana la ruta con el prefijo más largo y, si
  ninguna coincide, la ruta por defecto. Hay niveles con redes /24, ruta por defecto, rutas solapadas, subredes y
  VLSM, cada vez más rápidos. Tienes vidas, rachas y un récord guardado, y cada fallo explica por qué.

### Nuevo en la 0.8.0: Aprender a nivel ASIR

El modo Aprender ya servía para SMR; ahora cubre de verdad el ciclo de **ASIR** (Administración de Sistemas
Informáticos en Red) en una pestaña nueva, **Aprender → ASIR**:

- **Temario de 22 fichas** de los tres módulos de redes del ciclo, con tu red como ejemplo siempre que se puede:
  **PAR** (modelos OSI/TCP-IP, subnetting con tu propia red en binario, VLSM y sumarización, Ethernet y switching,
  VLAN y troncales, STP, enrutamiento y distancia administrativa, TCP/UDP, IPv6 con la EUI-64 de tu MAC, wifi
  profesional y 802.1X), **SRI** (DHCP a fondo con DORA y relay, DNS con zonas y registros, HTTP/HTTPS, correo,
  acceso remoto, NAT/PAT y proxy) y **SAD** (cortafuegos con nftables, VPN, alta disponibilidad, monitorización con
  SNMP y syslog, ataques de capa 2 y sus defensas, auditoría y legalidad). Cada ficha trae un comando para probarlo.
- **Subnetting**: calculadora IPv4 que enseña el cálculo en binario (red, broadcast, rango, wildcard, tipo y clase
  histórica), división en subredes, **planificador VLSM** y herramienta **IPv6** (comprimir, expandir, tipo y EUI-64).
- **Ejercicios ilimitados que se corrigen solos** (15 tipos: red, broadcast, rango, equipos, máscara, wildcard,
  prefijo para N equipos, subred número N, misma subred, tipo de dirección, VLSM, IPv6 comprimir/expandir/EUI-64).
  Con el mismo **número de examen** salen los mismos ejercicios, así que el profesor puede repartir un número y
  recoger las notas en el **Modo profesor**. Hoja HTML para entregar.
- **Práctica ASIR** con los datos de tu red: dirección de red, máscara en binario, wildcard, subredes, si la puerta
  de enlace está en tu subred, clase histórica y la IPv6 EUI-64 de tu MAC.
- **10 casos prácticos** de averías reales (APIPA, puerta de enlace fuera de la subred, DNS, IP duplicada, bucle de
  capa 2, DHCP falso, MTU en la VPN, troncal sin la VLAN, puerto filtrado, CGNAT) con diagnóstico y solución.
- **Test ASIR** con un banco de 49 preguntas tipo examen, filtrable por módulo.
- **Chuleta de comandos** Windows / Linux / Cisco IOS con buscador y **glosario** ampliado con 27 términos de ASIR.
- Nueva orden **`wifiquien subred`**: calculadora de subredes y VLSM en la línea de órdenes, sin tocar la red.

Todo se calcula en local con la biblioteca estándar de Python; nada se envía a Internet.

### Nuevo en la 0.7.0

- **Consumo por aparato** con WifiQuién Gateway: contadores de nftables por IP (traducida a MAC con la tabla de
  vecinos del gateway). Velocidad «ahora» y total de 24 h de cada aparato en Traffic Intelligence. Solo cuenta el
  tráfico que pasa por el gateway, y la app lo dice.
- **Panel web del gateway** para el móvil (`http://<gateway>:8787/`): estado, consumo, bloquear o pausar, reglas
  verificadas y horarios. La página no lleva datos ni el token; el token se escribe en el navegador y solo dura la
  sesión.
- **Fritz!Box (TR-064), MikroTik (RouterOS REST) y UniFi**: adaptadores hechos según la documentación oficial de
  cada fabricante y probados con respuestas simuladas. **Experimentales**: no se han probado en un aparato real.
- **Optimizador y cobertura**: canal más libre de cada banda (con o sin DFS), comparación «antes / después» con
  medidas reales y **mapa de cobertura por habitaciones** («Medir aquí» en cada sitio). WifiQuién no cambia el
  router: dice qué hacer.
- **Asistente IA (opcional, desactivado)**: te explica el diagnóstico en lenguaje sencillo con la API de Claude y
  **tu** clave (guardada con DPAPI). Antes de enviar ves el texto exacto, que es anónimo (sin MACs, IPs, nombres de
  red, de aparatos ni de personas). Necesita `pip install "wifiquien[ia]"`.
- **Aviso de nuevas versiones (opcional, desactivado)**: mira GitHub una vez al día como mucho y solo avisa.
- **Prueba del gateway en Linux real**: un flujo de GitHub Actions monta cliente, gateway e «Internet» con network
  namespaces y comprueba con tráfico real bloqueos, límite de velocidad, pausa temporal y contadores
  ([tests/linux/gateway_netns.sh](tests/linux/gateway_netns.sh)).
- Interfaz en inglés completa para las páginas de la 0.6.0 y la 0.7.0.

### Nuevo en la 0.6.0

- **Analytics Engine**: todas las métricas pasan por un motor común que guarda fuente, método, fiabilidad y si el
  dato es medido, calculado o estimado. Lo que no tiene fuente se muestra como «no disponible».
- **Resumen de red** con widgets elegibles (Preferencias) y rango de 24 h, 7 o 30 días.
- **Network Performance**: disponibilidad, latencia (media y p95), jitter, pérdida, estabilidad, microcortes,
  caídas y DNS; distingue problemas de tu red de los del proveedor; prueba activa a destinos que elijas.
- **Diagnóstico inteligente**: hechos medidos a un lado, hipótesis con confianza y cómo comprobarlas al otro, y el
  tramo probable del cuello de botella.
- **Device Intelligence**: horario habitual, tiempo conectado y sesiones (estimados) y sistema operativo **solo
  cuando hay pruebas**, con su evidencia.
- **Anomaly Detection**: estadística robusta con evidencia, confianza, varias explicaciones y recomendación. Nunca
  dice «ataque».
- **Network Reports**: diario, semanal, mensual o de un periodo, en PDF, HTML y CSV, y generación programada.
- **Multi-red**: todas las redes vistas, con nombre, método de control y borrado de datos por red.
- **Reglas y bloqueos con ámbito**: sin wifi, sin Internet, sin red o pausa, con estado pendiente / aplicado /
  verificado / fallido. Un filtro MAC del wifi no bloquea el cable, y la app lo dice.
- **Bloqueos programados y temporales** que se guardan al cerrar la app.
- **OpenWrt** (experimental, API ubus documentada, sin probar en un router real) y **WifiQuién Gateway**
  ([wifiquien_gateway/](wifiquien_gateway/README.md)): control real para el tráfico que pasa por un Linux que hace
  de router, con horarios que se cumplen aunque la app esté cerrada, límite de velocidad y filtro DNS.
- **Privacidad** (contactos externos, retención configurable, exportar todos los datos), **Preferencias**
  (widgets, ediciones preparadas sin pagos, funciones futuras) y **Diagnóstico** de la instalación.

### Nuevo en la 0.5.0

**Conexión**
- **Pérdida de paquetes y jitter** en cada comprobación de la vigilancia (4 pings), con su historial.
- **Prueba de saturación (bufferbloat)** con nota de A+ a F: cuánto sube la latencia cuando la línea está llena.
- **Comparador de DNS** (opcional): tu DNS frente a Cloudflare, Google y Quad9, con cliente DNS propio.
- **IP pública** (opcional): avisa si la operadora la cambia (útil con DNS dinámico, VPN o puertos abiertos).
- **Expediente para la operadora:** velocidad contratada frente a la medida, test por debajo del 50 % y del 80 %,
  cortes, latencia y pérdidas, con cómo se midió y cómo reclamar. En PDF o HTML.

**Wifi**
- **Detector de redes gemelas:** tu nombre de wifi abierto, con otra seguridad o desde un punto de acceso nuevo.
- **Puntos de acceso (mesh/repetidores):** a cuál estás conectado y si hay otro de tu red con mucha mejor señal.
- **¿Es segura mi contraseña?** Se evalúa en memoria: no se guarda ni se envía.
- **Código QR para invitados** (generador QR propio, sin bibliotecas), en imagen o tarjeta para imprimir.

**Aparatos**
- **Personas:** agrupa los aparatos por su dueño; la presencia por persona está desactivada por defecto y avisa
  de que es información personal.
- **Imprescindibles:** marca la cámara, la alarma o el NAS y te avisa si dejan de responder dos escaneos seguidos.
- **Posibles conflictos de IP** (deducidos de los escaneos y marcados como «posible»).
- **Reservar IP:** lista de aparatos a los que conviene fijar la IP y pasos para hacerlo en tu router.

**Seguridad de este equipo** (en la auditoría): cortafuegos, programas que aceptan conexiones desde la red y
carpetas compartidas; además, qué aparatos de la red comparten carpetas (SMB). Entra en la nota de seguridad.

**Facilidad de uso:** asistente de bienvenida en 3 pasos (idioma y tema, privacidad, primer escaneo), búsqueda
global con **Ctrl+K** (aparatos, páginas y acciones), resumen en el icono de la bandeja y su menú.

**Clase (SMR/ASIR)**
- **Modo laboratorio:** una red de casa inventada con un guion (aparece un intruso, cambia una IP, se va la
  cámara…). No escanea nada real y usa una base de datos aparte.
- **Analizar captura:** abre un `.pcap`/`.pcapng` de Wireshark y explica cada paquete en español (Ethernet, ARP,
  IPv4/IPv6, ICMP, TCP, UDP, DNS, DHCP, SSDP, HTTP…). No captura tráfico: solo lee el archivo.
- **Modo profesor:** el alumnado exporta su práctica guiada a `.json`; el profesor las importa todas, ve las notas
  y las preguntas que más fallan, y exporta a CSV.

**Integraciones y distribución**
- **Home Assistant / MQTT** (opcional): aparatos nuevos, número de aparatos y presencia por persona, con
  descubrimiento automático. Cliente MQTT propio; la contraseña se guarda cifrada con DPAPI (Windows).
- **Modo privacidad en los informes:** oculta nombres, MAC completas y el nombre del wifi.
- **GitHub Actions:** pruebas en Windows y Linux en cada cambio; al publicar una versión se construyen el .exe,
  el instalador y el paquete de Linux. **Firma gratuita con SignPath** preparada (hay que darse de alta; ver
  [docs/DISTRIBUCION.md](docs/DISTRIBUCION.md)). Plantilla para **winget** y app de **macOS experimental**.

## Probarlo y compilarlo

Hace falta [Rust](https://rustup.rs) (estable) y [Node.js](https://nodejs.org) 22 (la que usa CI). En Windows,
WebView2 (ya viene con Windows 10 y 11 actualizados).

```powershell
cd app
npm ci
npx tauri dev                        # la ventana, en modo desarrollo
npx tauri build --no-bundle          # target\release\WifiQuien.exe
cd ..
cargo build --release -p wifiquien-console   # target\release\wifiquien-console.exe (wifiquien.com)
cargo run -p wifiquien-console -- subred 192.168.1.130/26 --dividir 28   # calculadora, sin tocar la red
```

**Instalador de Windows:** necesita [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(`winget install JRSoftware.InnoSetup`). Compila lo que falte y crea el instalador:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1
```

Sale `dist\WifiQuien-<versión>-instalador.exe` (instalación por usuario, sin administrador). Si dejas en
`dist\MicrosoftEdgeWebview2Setup.exe` el instalador oficial de WebView2, va dentro para los equipos que no lo tengan.

**Pasarela Linux:** `cargo build --release -p wifiquien-gateway`.

Los ejecutables no están firmados: SmartScreen avisará, y los equipos con *Control inteligente
de aplicaciones* los bloquean. Para la beta, ver [BETA.md](BETA.md). La firma gratuita para proyectos de código
abierto (SignPath Foundation) ya está preparada en `.github/workflows/release.yml`: ver
[docs/DISTRIBUCION.md](docs/DISTRIBUCION.md).

## Comandos

| Comando | Qué hace |
| --- | --- |
| `scan` | Escanea la red (es el comando por defecto). `--json` para salida JSON |
| `devices` | Lista los dispositivos guardados de esta red |
| `history` | Historial de aparatos nuevos, que entran y que salen |
| `comparar [--horas N]` | Compara el último escaneo con el de hace N horas (24 por defecto) |
| `router` | Modelo del router y revisión de su seguridad |
| `wifi` | Calidad del wifi: señal, banda, canal y redes vecinas |
| `cortes` | Historial de cortes (`--check` para comprobar la conexión ahora) |
| `velocidad` | Prueba de velocidad (contacta con speed.cloudflare.com) |
| `seguridad` | Busca suplantación del router y MAC duplicadas |
| `dhcp` | Busca servidores DHCP falsos en la red |
| `dns` | Comprueba si el DNS está secuestrado o redirige dominios inexistentes |
| `ipv6` | Direcciones IPv6 de tu equipo y de tus vecinos |
| `puertos-internet` | Puertos abiertos hacia Internet por UPnP |
| `wol <MAC>` | Enciende un equipo de tu red (Wake-on-LAN) |
| `informe <archivo.pdf/.html>` | Guarda un informe de la red en PDF o HTML |
| `rename <IP o MAC> <nombre>` | Pone nombre a un dispositivo |
| `known <IP o MAC>` | Lo marca como conocido (`--unset` para lo contrario) |
| `ports <IP>` | Revisa los puertos comunes de un equipo de tu red |
| `export <archivo.csv>` | Exporta los dispositivos |
| `update-oui` | Descarga la base de fabricantes del IEEE |
| `alertas` | Alertas sin revisar (`--todas`, `--revisar` para marcarlas como revisadas) |
| `auditoria` | Auditoría de seguridad con puntuación (solo lectura) |
| `trafico [--segundos N]` | Velocidad actual de Internet (router) y de este equipo |
| `calidad [--saturacion]` | Pérdida de paquetes y jitter (y prueba de saturación) |
| `equipo` | Seguridad de este equipo: cortafuegos, puertos en escucha y carpetas compartidas |
| `pcap <archivo> [--limite N]` | Explica en español una captura de Wireshark |
| `gui` | Abre la ventana (`--minimized` para arrancar en la bandeja) |

## Cómo funciona «nuevo»

El primer escaneo de una red es el punto de partida: todo lo que hay se da por conocido.
A partir del segundo, cualquier MAC que no se haya visto antes sale como **Nuevo**.

## Tests

```powershell
cargo test --workspace
cd app; npm run check
```

Las pruebas de la versión Python (0.9.1) siguen en `tests/`: `py -m unittest discover -s tests -v`.

## Estructura

```
crates/wifiquien-core/      núcleo en Rust: escaneo, base de datos, seguridad, Aprender...
crates/wifiquien-gateway/   pasarela para Linux (control real con nftables)
crates/wifiquien-console/   lanzador de consola (wifiquien.com)
app/src-tauri/              aplicación de escritorio (Tauri 2) y órdenes de consola
app/src/                    interfaz en Svelte 5 y Tailwind 4; traducción en app/src/lib/i18n.json
packaging/                  instalador (Inno Setup) y scripts de compilación
```

Versión anterior en Python (0.9.1), que se queda como referencia:

```
wifiquien/
  net.py           detecta la red local (IP, máscara, MAC propia)
  scanner.py       ping (con latencia), ARP y puertos
  names.py         nombres por mDNS y NetBIOS
  classify.py      tipo de aparato e icono
  oui.py           fabricantes y MAC privadas
  ports.py         puertos comunes explicados en español
  router_check.py  revisión del router
  router_info.py   modelo y fabricante del router (UPnP y título del panel)
  wifi_quality.py  señal, banda, canal y redes vecinas
  monitor.py       estado de la conexión y latencia (red / Internet)
  speedtest.py     prueba de velocidad opcional (Cloudflare)
  dhcp.py          detección de servidores DHCP falsos
  dns_check.py     comprobación de DNS secuestrado
  ipv6.py          direcciones IPv6 propias y de los vecinos
  upnp.py          puertos abiertos hacia Internet por UPnP (solo lectura)
  security.py      alertas de suplantación del router y MAC duplicadas
  wol.py           Wake-on-LAN
  report.py        informe HTML y PDF de la red
  learn.py         fichas, test de repaso y glosario
  practice.py      práctica guiada y hoja de práctica (básica y ASIR)
  learn_asir.py    temario ASIR, banco de preguntas, casos prácticos y comandos (0.8.0)
  subnetting.py    calculadora IPv4/IPv6, VLSM y ejercicios reproducibles (0.8.0)
  learn_smr.py     temario SMR, preguntas, casos y ejercicios (0.8.1)
  study.py         itinerario SMR → ASIR filtrable por nivel y módulo (0.8.1)
  game.py          minijuego «Carrera de paquetes» (0.8.1)
  i18n.py          traducción (español / inglés); i18n_en.py con los textos en inglés
  util.py          utilidades compartidas («visto hace X»)
  db.py            SQLite: dispositivos, escaneos, historial, alertas, auditorías, tráfico y bloqueos
  alerts.py        motor central de alertas
  intrusion.py     detector de intrusos
  audit.py         auditoría de seguridad con puntuación
  traffic.py       contadores de tráfico (router por UPnP y este equipo)
  routers.py       adaptadores de router con capacidades declaradas
  access.py        control de acceso: bloqueo guiado y verificado
  linequality.py   pérdida, jitter y prueba de saturación (0.5.0)
  dns_bench.py     comparador de DNS con cliente propio (0.5.0)
  public_ip.py     IP pública opcional (0.5.0)
  isp_report.py    expediente para la operadora (0.5.0)
  privacy.py       modo privacidad de los informes (0.5.0)
  wifi_safety.py   redes gemelas, mesh, contraseña y QR de invitados (0.5.0)
  qr.py            generador de códigos QR sin dependencias (0.5.0)
  reservations.py  ayuda para reservar IP en el router (0.5.0)
  host_security.py seguridad de este equipo y carpetas compartidas de la red (0.5.0)
  lab.py           modo laboratorio con red simulada (0.5.0)
  pcap.py          lector de capturas .pcap/.pcapng explicado (0.5.0)
  teacher.py       modo profesor (0.5.0)
  mqtt.py          Home Assistant / MQTT (0.5.0)
  secret.py        secretos cifrados con DPAPI (0.5.0)
  analytics.py     Analytics Engine: mediciones con procedencia (0.6.0)
  performance.py   Network Performance (0.6.0)
  device_intel.py  Device Intelligence (0.6.0)
  anomaly.py       Anomaly Detection (0.6.0)
  diagnostics.py   hechos e hipótesis, Bottleneck Finder (0.6.0)
  netreport.py     informes de red programados (0.6.0)
  schedules.py     bloqueos programados y temporales (0.6.0)
  gateway_client.py cliente de WifiQuién Gateway (0.6.0)
  editions.py      ediciones preparadas, sin pagos (0.6.0)
  router_apis.py   Fritz!Box, MikroTik y UniFi, experimentales (0.7.0)
  wifi_optimizer.py canal recomendado, antes/después y mapa de cobertura (0.7.0)
  assistant.py     asistente IA opcional con resumen anónimo (0.7.0)
  updates.py       aviso de nuevas versiones, opcional (0.7.0)
  i18n_extra.py    catalán, gallego, euskera y portugués (0.5.0)
  startup.py       abrir al iniciar Windows
  paths.py         carpeta de datos del usuario
  cli.py           línea de comandos
  gui.py           arranque de la ventana
  ui/              interfaz gráfica (PySide6)
    theme.py         sistema de diseño: modo claro y oscuro
    icons.py         iconos vectoriales propios
    traffic_monitor.py  muestreo de tráfico
    common.py        tarjetas, avisos, tablas e hilos de trabajo
    charts.py        gráficos de líneas y barras
    netmap.py        mapa de la red
    dialogs.py       ficha de aparato y test
    window.py        ventana principal, menú lateral y bandeja
    pages_*.py       páginas (panel, red, conexión, tráfico, seguridad, aprender, ajustes)
wifiquien_gateway/ WifiQuién Gateway para Linux (nftables, dnsmasq, API con token, panel web y consumo) (0.6.0+)
tests/linux/      prueba real del gateway con network namespaces (GitHub Actions) (0.7.0)
packaging/         .exe, instalador de Windows, paquete de Linux e icono
```

Datos locales: `%LOCALAPPDATA%\WifiQuien\` en Windows y `~/.local/share/wifiquien/` en Linux. El modo
laboratorio usa `laboratorio.db` en la misma carpeta.

macOS: soporte **experimental y sin probar en un Mac real** (detección de red, ping, ARP, puerta de enlace y
cortafuegos). La calidad del wifi no está disponible en macOS.

## Licencia

MIT.
