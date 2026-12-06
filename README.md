# WifiQuién 0.0.1 (beta)

Mira quién está en tu wifi. Gratis, sin cuentas y sin anuncios.

WifiQuién escanea **solo la red a la que está conectado tu equipo**, enseña cada
dispositivo con su fabricante y te avisa cuando aparece uno nuevo. Todo se guarda
en tu ordenador (SQLite); no hay servidor ni telemetría.

> Úsalo solo en redes tuyas o con permiso de su dueño. Es una herramienta para mirar, no para entrar.

## Qué hace la 0.0.1

- Detecta tu red local sola (nunca acepta rangos de IP ajenos).
- Barrido de ping en paralelo + tabla ARP del sistema, sin permisos de administrador.
- Fabricante por la base OUI del IEEE y aviso de «MAC privada» en móviles.
- Nombre del equipo por mDNS, NetBIOS y DNS inverso.
- Reconoce todas las IPs de tu propio equipo (por ejemplo wifi y cable a la vez).
- Marca los dispositivos nuevos desde el escaneo anterior.
- Renombrar y marcar como conocido.
- Puertos comunes bajo demanda, explicados en español.
- Exportar a CSV (separado por `;`, se abre bien en Excel).

## Probarlo (Windows o Linux, Python 3.10+)

```powershell
cd wifiquien
py -m wifiquien update-oui      # una vez: descarga la base de fabricantes (unos MB)
py -m wifiquien scan            # escanea tu red
```

Para la ventana:

```powershell
py -m pip install PySide6
py -m wifiquien gui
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
| `rename <IP o MAC> <nombre>` | Pone nombre a un dispositivo |
| `known <IP o MAC>` | Lo marca como conocido (`--unset` para lo contrario) |
| `ports <IP>` | Revisa los puertos comunes de un equipo de tu red |
| `export <archivo.csv>` | Exporta los dispositivos |
| `update-oui` | Descarga la base de fabricantes del IEEE |
| `gui` | Abre la ventana (necesita PySide6) |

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
  net.py      detecta la red local (IP, máscara, MAC propia)
  scanner.py  ping, ARP y puertos
  names.py    nombres por mDNS y NetBIOS
  paths.py    carpeta de datos del usuario
  oui.py      fabricantes y MAC privadas
  ports.py    puertos comunes explicados en español
  db.py       SQLite: dispositivos, escaneos y ajustes
  cli.py      línea de comandos
  gui.py      ventana PySide6
```

Datos locales: `%LOCALAPPDATA%\WifiQuien\wifiquien.db` en Windows y
`~/.local/share/wifiquien/wifiquien.db` en Linux.

## Licencia

MIT.
