# WifiQuién 0.3.0 (beta)

Mira quién está en tu wifi. Gratis, sin cuentas y sin anuncios.

WifiQuién escanea **solo la red a la que está conectado tu equipo**, enseña cada
dispositivo con su tipo y fabricante, dibuja el mapa de tu red, te avisa cuando aparece uno
nuevo, mide la calidad del wifi y de la conexión, vigila los cortes, detecta suplantaciones
del router, DHCP falsos y DNS secuestrados, revisa la seguridad del router y te enseña cómo
funciona tu red. Todo se guarda en tu ordenador (SQLite); no hay servidor ni telemetría.

> **Privacidad:** WifiQuién no envía nada a Internet salvo en estos casos, todos opcionales y
> siempre a petición tuya:
> - la descarga de la base de fabricantes del IEEE (cuando la pides);
> - la vigilancia de la conexión, si la activas: un *ping* a `1.1.1.1` (Cloudflare) cada minuto;
> - la prueba de velocidad, cuando pulsas «Medir»: descarga y sube datos de prueba a `speed.cloudflare.com`;
> - la comprobación de DNS: resuelve unos pocos nombres conocidos con el DNS que ya usa tu equipo.
>
> Cada una lo explica en pantalla antes de usarse. Nada más sale de tu ordenador.

> Úsalo solo en redes tuyas o con permiso de su dueño. Es una herramienta para mirar, no para entrar:
> no echa a nadie de la red, no prueba contraseñas y no captura el tráfico de nadie.

¿Solo quieres usarlo? Lee [Leeme.txt](Leeme.txt).

## Qué hace

La ventana está organizada en un menú lateral con cuatro apartados. La página **Inicio**
resume el estado de la red en seis tarjetas (dispositivos, wifi, Internet, velocidad,
seguridad y router) y una lista de recomendaciones ordenadas, cada una con su botón para ir directo.

**Mi red**
- **Dispositivos:** barrido de ping en paralelo + tabla ARP, sin permisos de administrador.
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

**Conexión**
- **Calidad del wifi:** señal, banda y canal, gráfico de ocupación de canales, redes vecinas y consejos.
- **Velocidad y cortes:** distingue un corte de tu red de uno de Internet, gráfico de **latencia**
  (6 h, 24 h, 7 días) con los cortes marcados, **prueba de velocidad opcional** con historial.

**Seguridad**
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

Sale `dist\WifiQuien-0.3.0-instalador.exe` (instalación por usuario, sin administrador,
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
  db.py            SQLite: dispositivos, escaneos, historial, cortes, latencia y velocidad
  startup.py       abrir al iniciar Windows
  paths.py         carpeta de datos del usuario
  cli.py           línea de comandos
  gui.py           arranque de la ventana
  ui/              interfaz gráfica (PySide6)
    theme.py         colores y estilo
    common.py        tarjetas, avisos, tablas e hilos de trabajo
    charts.py        gráficos de líneas y barras
    netmap.py        mapa de la red
    dialogs.py       ficha de aparato y test
    window.py        ventana principal, menú lateral y bandeja
    pages_*.py       páginas (inicio, red, conexión, seguridad, aprender, ajustes)
packaging/         .exe, instalador de Windows, paquete de Linux e icono
```

Datos locales: `%LOCALAPPDATA%\WifiQuien\` en Windows y `~/.local/share/wifiquien/` en Linux.

## Licencia

MIT.
