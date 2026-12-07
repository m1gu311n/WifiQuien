# WifiQuién 0.4.0 (beta)

Mira quién está en tu wifi. Gratis, sin cuentas y sin anuncios.

WifiQuién escanea **solo la red a la que está conectado tu equipo**, enseña cada
dispositivo con su tipo y fabricante, dibuja el mapa de tu red, te avisa cuando aparece uno
nuevo, mide la calidad del wifi y de la conexión, vigila los cortes, detecta suplantaciones
del router, DHCP falsos y DNS secuestrados, revisa la seguridad del router y te enseña cómo
funciona tu red. Desde la 0.4.0 es además un centro de seguridad de la red de casa: detector de
intrusos, centro de alertas, auditoría con puntuación, monitor de tráfico real y control de acceso
guiado y verificado. Todo se guarda en tu ordenador (SQLite); no hay servidor ni telemetría.

> **Privacidad:** WifiQuién no envía nada a Internet salvo en estos casos, todos opcionales y
> siempre a petición tuya:
> - la descarga de la base de fabricantes del IEEE (cuando la pides);
> - la vigilancia de la conexión, si la activas: un *ping* a `1.1.1.1` (Cloudflare) cada minuto;
> - la prueba de velocidad, cuando pulsas «Medir»: descarga y sube datos de prueba a `speed.cloudflare.com`;
> - la comprobación de DNS: resuelve unos pocos nombres conocidos con el DNS que ya usa tu equipo.
>
> Cada una lo explica en pantalla antes de usarse. Nada más sale de tu ordenador.

> Úsalo solo en redes tuyas o con permiso de su dueño. Es una herramienta para mirar, no para entrar:
> no echa a nadie de la red con trucos (desautenticación, ARP spoofing…), no prueba contraseñas y no
> captura el tráfico de nadie. Los bloqueos se hacen con las herramientas del propio router.

¿Solo quieres usarlo? Lee [Leeme.txt](Leeme.txt).

## Qué hace

Interfaz con identidad propia, **modo claro y modo oscuro** (cada uno con su paleta, se recuerda) y un menú
lateral en cinco secciones: Inicio, Mi red, Monitorización, Seguridad y Sistema. Detalles técnicos y la lista de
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

**Aprender** (pensado para SMR/ASIR)
- 14 fichas con tu propia red como ejemplo (nuevas en 0.3.0: NAT, DNS a fondo, IPv6, VLAN y
  bandas/canales del wifi), cada una con un comando para comprobarlo tú.
- **Práctica guiada** (nuevo en 0.3.0): 11 preguntas que se responden mirando tu propia red
  (tu IP, máscara, puerta de enlace, broadcast…) con corrección y **hoja de práctica** para entregar.
- Test de repaso y **glosario** con buscador (34 términos).

**Informes**
- Informe completo de la red en **PDF** o HTML (nuevo en 0.3.0: velocidad, latencia, DHCP, DNS,
  IPv6, modelo de router y nombre del alumno), y exportación a CSV con habitación y notas.

**Avisos en segundo plano:** WifiQuién se queda en la bandeja del sistema, escanea cada
5, 15, 30 o 60 minutos y avisa de aparatos nuevos, alertas de seguridad y (si lo activas)
de la presencia de los aparatos que vigiles. Opción de abrirse al iniciar Windows.

**Idioma:** español (por defecto) o inglés, cambiable en caliente desde Ajustes.

## Probarlo (Windows o Linux, Python 3.10+)

```powershell
py -m pip install PySide6
py -m wifiquien update-oui      # una vez: descarga la base de fabricantes
py -m wifiquien gui             # la ventana
```

## Crear los ejecutables

**Windows (.exe portable):**

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

Sale `dist\WifiQuien.exe` (un solo archivo, con la base de fabricantes dentro).

**Windows (instalador):** necesita [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(`winget install JRSoftware.InnoSetup`). Después de crear el .exe:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1
```

Sale `dist\WifiQuien-0.4.0-instalador.exe` (instalación por usuario, sin administrador,
en español o inglés; al desinstalar quita también el arranque con Windows).

**Linux:** en una máquina Linux con Python 3 y PySide6:

```bash
bash packaging/linux/build_linux.sh
```

Sale un `.tar.gz` con el programa, el icono, la entrada de menú y `install.sh`
(instala en `~/.local`, sin sudo; `./install.sh --uninstall` para quitarlo).

Los ejecutables no están firmados: SmartScreen avisará, y los equipos con *Control inteligente
de aplicaciones* los bloquean. Para la beta, ver [BETA.md](BETA.md).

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
| `gui` | Abre la ventana (`--minimized` para arrancar en la bandeja) |

## Cómo funciona «nuevo»

El primer escaneo de una red es el punto de partida: todo lo que hay se da por conocido.
A partir del segundo, cualquier MAC que no se haya visto antes sale como **Nuevo**.

## Tests

```powershell
py -m unittest discover -s tests -v
```

## Estructura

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
  practice.py      práctica guiada y hoja de práctica
  i18n.py          traducción (español / inglés); i18n_en.py con los textos en inglés
  util.py          utilidades compartidas («visto hace X»)
  db.py            SQLite: dispositivos, escaneos, historial, alertas, auditorías, tráfico y bloqueos
  alerts.py        motor central de alertas
  intrusion.py     detector de intrusos
  audit.py         auditoría de seguridad con puntuación
  traffic.py       contadores de tráfico (router por UPnP y este equipo)
  routers.py       adaptadores de router con capacidades declaradas
  access.py        control de acceso: bloqueo guiado y verificado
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
packaging/         .exe, instalador de Windows, paquete de Linux e icono
```

Datos locales: `%LOCALAPPDATA%\WifiQuien\` en Windows y `~/.local/share/wifiquien/` en Linux.

## Licencia

MIT.
