# WifiQuién 0.1.0 (beta)

Mira quién está en tu wifi. Gratis, sin cuentas y sin anuncios.

WifiQuién escanea **solo la red a la que está conectado tu equipo**, enseña cada
dispositivo con su tipo y fabricante, te avisa cuando aparece uno nuevo, revisa la
seguridad de tu router y te enseña cómo funciona tu red. Todo se guarda en tu
ordenador (SQLite); no hay servidor ni telemetría.

> Úsalo solo en redes tuyas o con permiso de su dueño. Es una herramienta para mirar, no para entrar.

¿Solo quieres usarlo? Lee [Leeme.txt](Leeme.txt).

## Qué hace

**Dispositivos**
- Detecta tu red local sola (nunca acepta rangos de IP ajenos).
- Barrido de ping en paralelo + tabla ARP del sistema, sin permisos de administrador.
- Fabricante por la base OUI del IEEE y aviso de «MAC privada» en móviles.
- Nombre por mDNS, NetBIOS y DNS inverso.
- **Tipo de aparato con icono** (router, ordenador, móvil, tele, consola, impresora, altavoz,
  cámara, NAS, domótica), deducido del fabricante, el nombre y los puertos. Se puede corregir a mano.
- Reconoce todas las IPs de tu propio equipo (wifi y cable a la vez).
- Renombrar, marcar como conocido, puertos comunes bajo demanda explicados en español.
- Exportar a CSV (separado por `;`, se abre bien en Excel).

**Alertas** (nuevo en 0.1.0)
- Historial de aparatos nuevos, que entran y que se van.
- Avisos en segundo plano: WifiQuién se queda en la bandeja del sistema, escanea cada
  5, 15, 30 o 60 minutos y lanza una notificación cuando entra un aparato nuevo.
- Opción de abrirse al iniciar Windows.
- Los móviles que cambian de MAC privada pero mantienen el nombre no dan falsas alertas.

**Revisión del router** (nuevo en 0.1.0)
- Comprobaciones automáticas: cifrado del wifi (WPA/WPA2/WPA3), nombre de wifi de fábrica,
  Telnet, FTP, panel web sin cifrar, UPnP y gestión remota de la operadora.
- Checklist guiado para lo que no se puede ver desde fuera: contraseña del panel, WPS,
  firmware y red de invitados. Nunca prueba contraseñas ni cambia nada.

**Aprender** (nuevo en 0.1.0)
- 9 fichas para SMR/ASIR con tu propia red como ejemplo: IP y subred, puerta de enlace,
  ARP, MAC y OUI, MAC privada, DHCP, puertos, DNS/mDNS/NetBIOS y ping/ICMP.
- Cada ficha propone un comando para comprobarlo tú.

## Probarlo (Windows o Linux, Python 3.10+)

```powershell
py -m pip install PySide6
py -m wifiquien update-oui      # una vez: descarga la base de fabricantes
py -m wifiquien gui             # la ventana
```

## Crear el .exe (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

Sale `dist\WifiQuien.exe` (un solo archivo, unos 47 MB, con la base de fabricantes dentro).
No está firmado: SmartScreen avisará, y los equipos con *Control inteligente de aplicaciones*
lo bloquean. Para la beta, ver [BETA.md](BETA.md).

## Comandos

| Comando | Qué hace |
| --- | --- |
| `scan` | Escanea la red (es el comando por defecto). `--json` para salida JSON |
| `devices` | Lista los dispositivos guardados de esta red |
| `history` | Historial de aparatos nuevos, que entran y que salen |
| `router` | Revisa la seguridad de tu router |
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
  scanner.py       ping, ARP y puertos
  names.py         nombres por mDNS y NetBIOS
  classify.py      tipo de aparato e icono
  oui.py           fabricantes y MAC privadas
  ports.py         puertos comunes explicados en español
  router_check.py  revisión del router
  learn.py         fichas del modo Aprender
  db.py            SQLite: dispositivos, escaneos, historial y ajustes
  startup.py       abrir al iniciar Windows
  paths.py         carpeta de datos del usuario
  cli.py           línea de comandos
  gui.py           ventana PySide6 con pestañas y bandeja del sistema
packaging/         .exe, icono y lanzador
```

Datos locales: `%LOCALAPPDATA%\WifiQuien\` en Windows y `~/.local/share/wifiquien/` en Linux.

## Licencia

MIT.
