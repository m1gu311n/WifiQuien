# WifiQuién: arquitectura técnica (0.9.0)

## Tecnología

| Pieza | Elección | Por qué |
| --- | --- | --- |
| Lenguaje | Python 3.10+ | Ya era la base del proyecto; multiplataforma |
| Interfaz | PySide6 (QtWidgets + QtSvg) | Nativa en Windows y Linux; los iconos son SVG propios |
| Persistencia | SQLite (módulo estándar `sqlite3`) | Local, sin servidor; esquema migrable |
| Red | Biblioteca estándar (sockets, `urllib`, `ctypes`) y órdenes del sistema (`ping`, `arp`, `netsh`, `ip`) | Sin dependencias ni permisos de administrador |
| Empaquetado | PyInstaller (.exe), Inno Setup (instalador), tar.gz (Linux) | |

La única dependencia de terceros sigue siendo **PySide6**. La 0.5.0 tampoco añade ninguna: el generador de QR, el
cliente DNS, el cliente MQTT y el lector de capturas están escritos con la biblioteca estándar.

## Capas

```
                ┌────────────────────────── interfaz (wifiquien/ui) ──────────────────────────┐
                │ window.py (navegación, bandeja, orquestación)                                │
                │ pages_home · pages_net · pages_conn · pages_traffic · pages_guard · pages_sec │
                │ pages_learn · pages_settings · dialogs · netmap · charts · icons · theme     │
                └───────────────┬───────────────────────────────────────────────┬──────────────┘
                                │ llama a                                        │ hilos (run_in_thread)
 lógica de negocio  ┌───────────▼──────────┐  ┌─────────────┐  ┌────────────┐  ┌─▼───────────────────┐
 (sin Qt, probada)  │ intrusion · alerts   │  │ audit       │  │ access     │  │ traffic · monitor   │
                    │ (detector y motor    │  │ (nota y     │  │ (bloqueo   │  │ speedtest · dhcp    │
                    │  de alertas)         │  │  riesgos)   │  │  verificado)│  │ dns_check · ipv6    │
                    └───────────┬──────────┘  └──────┬──────┘  └─────┬──────┘  └─┬───────────────────┘
                                │                    │               │ routers.py (adaptadores por marca)
 descubrimiento     scanner · net · names · oui · classify · router_check · router_info · upnp · security
 persistencia       db.py (Store, SQLite) ── data_dir(): %LOCALAPPDATA%\WifiQuien  /  ~/.local/share/wifiquien
```

Reglas que sigue el código:
- La lógica de negocio no importa Qt: se prueba con `unittest` sin pantalla.
- Todo el trabajo de red va en hilos (`ui/common.run_in_thread`); el resultado se procesa en el hilo de la
  ventana, que es el único que toca SQLite.
- Los colores se leen del tema activo (`theme.ACCENT`, …) al pintar; cambiar de tema reconstruye la interfaz
  (`MainWindow.rebuild_ui`) sin perder el estado.

## Estructura de carpetas

```
wifiquien/
  alerts.py         motor central de alertas (gravedad, categorías, duplicados, revisión)
  intrusion.py      detector de intrusos (nuevos, desconocidos, desaparecidos, cambios de IP/MAC, anomalías)
  audit.py          auditoría de seguridad con puntuación 0-100 y riesgos clasificados
  traffic.py        contadores de tráfico: router (UPnP) y este equipo (GetIfTable2 / /proc/net/dev)
  routers.py        adaptadores de router con capacidades declaradas (ZTE, TP-Link, ASUS, Huawei, genérico)
  access.py         flujo de bloqueo y desbloqueo con protecciones y verificación posterior
  linequality.py    pérdida de paquetes, jitter y prueba de saturación (0.5.0)
  dns_bench.py      comparador de DNS con cliente UDP propio (0.5.0)
  public_ip.py      IP pública opcional (0.5.0)
  isp_report.py     expediente para la operadora (0.5.0)
  privacy.py        modo privacidad de los informes (0.5.0)
  wifi_safety.py    redes gemelas, puntos de acceso, contraseña y QR de invitados (0.5.0)
  qr.py             generador QR ISO/IEC 18004, modo byte, versiones 1-10 (0.5.0)
  reservations.py   ayuda para reservar IP (0.5.0)
  host_security.py  cortafuegos, puertos en escucha y carpetas compartidas; SMB en la red (0.5.0)
  lab.py            red simulada para clase (0.5.0)
  pcap.py           lector de .pcap/.pcapng con explicación en español (0.5.0)
  teacher.py        exportar, importar y corregir prácticas (0.5.0)
  subnetting.py     calculadora IPv4/IPv6, VLSM y ejercicios con semilla (0.8.0)
  learn_asir.py     temario ASIR (PAR, SRI, SAD), preguntas, casos y comandos (0.8.0)
  learn_smr.py      temario SMR (RL, SR, SI), preguntas, casos y ejercicios (0.8.1)
  curriculum.py     ruta de aprendizaje por temas: progreso y requisitos (0.9.0)
  certificate.py    certificado de WifiQuién en redes (HTML/PDF) (0.9.0)
  study.py          itinerario SMR → ASIR: filtros por nivel y módulo, exámenes y corrección (0.8.1)
  game.py           lógica del minijuego «Carrera de paquetes» (0.8.1)
  mqtt.py           cliente MQTT 3.1.1 mínimo y mensajes de Home Assistant (0.5.0)
  secret.py         secretos cifrados con DPAPI en Windows (0.5.0)
  i18n_extra.py     catalán, gallego, euskera y portugués (0.5.0, parcial)
  db.py             SQLite: dispositivos, escaneos, eventos, alertas, auditorías, tráfico, bloqueos…
  … (resto de módulos de versiones anteriores: scanner, net, names, oui, classify, ports, router_check,
     router_info, wifi_quality, monitor, speedtest, dhcp, dns_check, ipv6, upnp, security, wol, report,
     learn, practice, i18n, cli)
  ui/
    theme.py        sistema de diseño: paletas clara y oscura, tipografía, hoja de estilos
    icons.py        iconos SVG propios (trazo 1,8 px, rejilla 24)
    common.py       componentes: Card, StatCard, Pill, SeverityPill, ScoreRing, Notice, tablas, hilos
    traffic_monitor.py  muestreo de tráfico cada 5 s y volcado por minuto a SQLite
    window.py       ventana principal
    pages_*.py      páginas
    pages_extra.py  piezas de la 0.5.0 (tarjetas, Personas, laboratorio, pcap, profesor, MQTT, asistente, Ctrl+K)
docs/ARQUITECTURA.md  este documento
tests/            pruebas automáticas (336), incluida una prueba de humo de la interfaz sin pantalla
.github/workflows pruebas en Windows/Linux/macOS y publicación de versiones (con firma opcional)
packaging/        .exe, instalador de Windows y paquete de Linux
```

## Base de datos (esquema 7)

Se migra sola desde cualquier versión anterior (`Store._migrate`, `EXTRA_COLUMNS`). Tablas nuevas en la 0.4.0:

| Tabla | Contenido |
| --- | --- |
| `alerts` | fecha, categoría, gravedad, aparato, título, detalle, motivo, recomendación, clave de duplicado, revisada |
| `audits` | fecha, puntuación y riesgos (JSON) de cada auditoría guardada |
| `risk_status` | estado elegido por el usuario para cada riesgo (resuelto / aceptado) |
| `traffic` | bytes recibidos/enviados y segundos medidos, por minuto, para «internet» y «equipo» |
| `access_rules` | bloqueos registrados y su estado (pendiente, aplicado, verificado, sigue conectado, retirando) |
| `access_log` | registro de cada operación de control de acceso |

Columnas nuevas en `devices`: `tags` (etiquetas) y `trust` (propio / confianza).

Esquema 6 (0.5.0): `devices.owner` (persona) y `devices.critical` (imprescindible); `latency.loss_pct` y
`latency.jitter_ms`; tabla `ip_claims` (qué MAC tenía cada IP en cada escaneo, 48 h, para deducir conflictos de
IP). La latencia se guarda ahora 31 días (antes 7) para el expediente de la operadora. El modo laboratorio usa otro
archivo (`laboratorio.db`) con el mismo esquema. Tipos de evento nuevos en
`events`: `cambio_ip`, `cambio_mac`, `config`, `auditoria`, `bloqueo`, `desbloqueo`.

Esquema 7 (0.6.0):

| Tabla | Contenido |
| --- | --- |
| `metrics` | cada medición del Analytics Engine: red, fecha, métrica, valor, unidad, aparato, fuente, método, tipo (medido / calculado / estimado) y fiabilidad |
| `metrics_hourly` | resumen por hora (n, suma, mínimo, máximo) de las métricas pasados N días |
| `anomalies` | anomalías con evidencia (JSON), motivo, confianza, puntuación, explicaciones (JSON), recomendación y si está revisada |
| `networks` | perfil de cada red: nombre, método de control (router / openwrt / gateway), dirección del gateway, notas |
| `schedules` | horarios de bloqueo: MAC, ámbito, horas, días, fechas, activo, última acción |
| `reports` | informes generados (periodo, desde, hasta, archivo) |

Columnas nuevas en `access_rules`: `scope` (wifi / internet / red_completa / pausa), `backend` (qué lo aplicó) y
`expires_at` (bloqueos temporales). Retención: las métricas en bruto se resumen por hora pasados 14 días
(configurable) y todo se borra pasados 400 días (configurable en Sistema → Privacidad).

Duplicados: la clave de un aparato es su MAC por red; los móviles con MAC privada se fusionan por nombre de red
(y se registra un evento `cambio_mac`). Las alertas tienen una clave de duplicado y una ventana de silencio.

## Analytics Engine (0.6.0)

`analytics.py` es el único camino de entrada de las métricas. Cada `Measurement` lleva valor, fecha, aparato,
fuente (`escaneo`, `ping`, `router`, `gateway`, `este_equipo`, `prueba_activa`), método, fiabilidad (0-1),
unidad y tipo de dato:

- **medido**: directamente de una fuente (ping, contadores);
- **calculado**: a partir de medidas (medias, jitter, disponibilidad);
- **estimado**: con supuestos (tiempo conectado a partir de escaneos);
- **no disponible**: no hay fuente. No se guarda nunca y la interfaz lo dice así.

Los proveedores (`LatencyProvider`, `ScanProvider`, `TrafficDeltaProvider`) leen las fuentes que ya existían;
añadir una fuente es añadir un proveedor. Sobre el motor:

| Módulo | Qué hace |
| --- | --- |
| `performance.py` | prueba activa (router, destinos configurables, tiempo de respuesta DNS) y análisis: disponibilidad, p95, microcortes, caídas, latencia elevada sostenida, pérdida recurrente, DNS, y si el problema es local o del proveedor |
| `device_intel.py` | línea de tiempo de escaneos, sesiones y tiempo conectado (estimados), perfil horario, hora inusual y sistema operativo **solo con pruebas** (nombre, puertos, fabricante), con su evidencia |
| `anomaly.py` | estadística robusta (mediana y MAD), mínimo 30 medidas de referencia; latencia, pérdida, aparatos de más, tráfico, nuevos de madrugada, muchos nuevos a la vez, hora inusual. Nunca lo llama «ataque»; siempre da varias explicaciones |
| `diagnostics.py` | separa hechos (con fuente) de hipótesis (con confianza, evidencia y cómo comprobarlas) y apunta el tramo probable del cuello de botella (base del Bottleneck Finder) |
| `netreport.py` | informes diario, semanal, mensual o de un periodo en HTML, PDF y CSV, y generación programada |

## Centro de control del aparato (0.9.0)

Separación en tres capas, también en la interfaz (`ui/device_tools.py`):

| Capa | Módulo | Qué hace | Límites |
| --- | --- | --- | --- |
| Observación / diagnóstico | `netdiag.py` | ping único y continuo (`PingSession`, estadísticas de pérdida, min/media/max, jitter), traceroute (`tracert`/`traceroute`), DNS directo e inverso, prueba TCP, disponibilidad | hasta 500 pings, intervalo 0,5–60 s, 30 saltos, TCP solo a la red local (`OutOfScope`), destino validado (nada que empiece por «-») |
| Comunicación voluntaria | `messenger.py` | agente HTTP en el puerto 8791 (`/hello`, `/pair`, `/message`, `/reply/<id>`), cliente remitente | solo IPs privadas/locales, emparejamiento con código de 6 cifras de un solo uso (5 min, 5 intentos), HMAC-SHA256 con hora (±2 min) y nonce, 10 avisos/min por remitente, 1000 caracteres, «No molestar» y revocación; tokens solo cifrados (DPAPI) |
| Administración | `routers.py`, `router_apis.py`, `access.py`, `adminauth.py` | `operations()` distingue bloqueo de asociación wifi, de Internet, de tráfico LAN y desconexión administrativa; `disconnect()` en OpenWrt (`hostapd del_client`, `ban_time 0`) y UniFi (`kick-sta`) | confirmación siempre; PIN opcional (PBKDF2-HMAC-SHA256, 200 000 iteraciones, 5 min, bloqueo tras 5 fallos); todo en `access_log` |

Avisos enviados: tabla `messages` (red, hora, MAC, tipo, título, texto, fecha prevista, estado). El receptor guarda su
bandeja y emparejamientos en `agente.json` de la carpeta de datos.

**Actualización (`updater.py`):** última versión por la API de GitHub; solo se descargan recursos de
`github.com/m1gu311n/WifiQuien/releases/download/` (redirecciones solo a hosts de GitHub), se verifica el SHA256
contra `SHA256SUMS.txt` (si no coincide se borra) y se lanza el instalador Inno Setup con
`/SILENT /CLOSEAPPLICATIONS /RELANZAR=1`; el instalador reabre la app. Solo en la versión instalada de Windows.

**Número de serie del router:** `router_info.parse_description` lee `<serialNumber>` de la descripción UPnP y lo
limpia (`clean_serial`: descarta valores de relleno y caracteres no alfanuméricos). Si no llega, el usuario puede
escribirlo (ajuste `router_serial:<red>`). No se incluye en informes.

**ZTE F6640:** sin API oficial; ver [ZTE_F6640.md](ZTE_F6640.md).

## Integración con routers

`routers.py` define `RouterAdapter` y una subclase por marca. Cada adaptador **declara solo capacidades
comprobadas**:

| Capacidad | Cómo se obtiene | Router ZTE de operadora (probado) |
| --- | --- | --- |
| Información (modelo) | Descripción UPnP estándar | Sí: fabricante y modelo |
| Consumo total de Internet | UPnP `WANCommonInterfaceConfig` (GetTotalBytesReceived/Sent) | Sí |
| Estado de la conexión | ping al router | Sí |
| Lista de clientes del router | — | No (se usa el escaneo ARP propio) |
| Bloquear / desbloquear | — | No: no hay API documentada |

**Por qué no se automatiza el bloqueo.** Ni ZTE ni las demás marcas soportadas publican una API para filtrar
MAC desde otro programa. Los paneles web no están documentados, cambian con cada firmware y piden la contraseña de
administrador; automatizarlos sería inventar una API que nadie garantiza (y que podría dejar el router mal
configurado). Además, en los ZTE de operadora el filtrado MAC puede no existir en algunas versiones de firmware, y
la propia operadora indica que no es una medida de seguridad.

**Alternativa legítima implementada (`access.py`):** WifiQuién registra el bloqueo, protege este equipo y el router,
avisa si la MAC es privada, guía paso a paso para aplicarlo en el panel (o en la app de la operadora), y
**verifica** después con los escaneos si el aparato ha dejado de aparecer. Todo queda en `access_log` y en el
historial. Hay listas negra y blanca para copiar al router y una guía de recuperación.

Para añadir una marca con API documentada: subclase de `RouterAdapter`, implementar `capabilities()` (incluyendo
`ACCESS`), `block`, `unblock` y `blocked`. El flujo de `access.py` ya aplica y comprueba el bloqueo en ese caso (hay
un adaptador de prueba en `tests/test_v040.py`).

### 0.6.0: ámbitos, OpenWrt y WifiQuién Gateway

Un bloqueo tiene **ámbito**, y no son equivalentes:

| Ámbito | Qué significa | Cómo se verifica |
| --- | --- | --- |
| `wifi` | filtro MAC del wifi en el router. **No afecta al cable** y puede no aplicarse a las dos bandas ni a la red de invitados | con los escaneos (deja de aparecer) |
| `internet` / `pausa` | sin salida a Internet; el aparato **sigue en la red local** | preguntando al router/gateway si la regla está cargada; los escaneos no sirven |
| `red_completa` | tampoco puede hablar con el router/gateway | adaptador automático; si no, escaneos |

Estados: `pendiente`, `aplicado`, `verificado`, `fallido`, `sigue_conectado`, `retirando`. La interfaz nunca
muestra «bloqueado» por haber pulsado un botón.

| Adaptador | Ámbitos | Estado |
| --- | --- | --- |
| ZTE, TP-Link, ASUS, Huawei, genérico | `wifi` (guiado, a mano) | Sin API documentada |
| `OpenWrtAdapter` | `internet`, `pausa` | ubus/rpcd documentado (`session.login`, `uci add/delete`, `uci apply` con reversión + `uci confirm`). **Sin probar en un router real**; marcado experimental |
| `GatewayAdapter` | `internet`, `red_completa`, `pausa`, límite de velocidad, filtro DNS, horarios remotos | Probado con el backend de simulación; sin probar en Linux real |

`schedules.py` ejecuta los horarios cada minuto: con el gateway los cumple el propio gateway (aunque la app
esté cerrada); con OpenWrt los aplica la app mientras está abierta y recupera el estado al abrirse; con un
router guiado solo avisa. El paquete `wifiquien_gateway/` (independiente, sin dependencias) está documentado
en su [README](../wifiquien_gateway/README.md).

Nunca se usan desautenticación wifi, ARP spoofing, inundación ni explotación de fallos.

### 0.7.0: consumo por aparato, panel web y routers con API

- **Contabilidad en el gateway** (`wifiquien_gateway/backends.py`): tabla `inet wifiquien_acct`, independiente de
  la de reglas para que reaplicar no ponga los contadores a cero. Cadena `forward` con prioridad 10 (después de la
  de bloqueos, prioridad −10: lo descartado no cuenta) y dos conjuntos dinámicos `up4` / `down4` con
  `update @set { ip saddr|daddr counter }`. Se leen con `nft -j list set` y se cruzan con `ip -j neigh`.
  `GET /api/v1/usage` devuelve `[{ip, mac, up_bytes, down_bytes}]`.
- **Analítica**: `GatewayUsageProvider` convierte dos lecturas seguidas en `bytes_*_aparato` (medido, diferencia
  de contadores) y `bajada/subida_aparato` (calculado, bit/s). Si un contador baja (gateway reiniciado) el intervalo
  se descarta.
- **Panel web**: `/`, `/panel` y `/panel.js` sin token y sin datos, con `Content-Security-Policy: default-src
  'self'`, `frame-ancestors 'none'`, `nosniff` y `no-store`. El JS solo usa `textContent`.
- **Routers con API** (`router_apis.py`): Fritz!Box por SOAP/TR-064 con Digest; MikroTik por REST con Basic sobre
  HTTPS; UniFi con sesión por cookie y CSRF (UniFi OS o controladora clásica). Todos `tested = False`. El Fritz!Box
  no lista sus bloqueos: se consultan los aparatos que tienen regla o horario en WifiQuién.
- **Optimizador** (`wifi_optimizer.py`), **asistente** (`assistant.py`, SDK oficial `anthropic` opcional, modelo
  `claude-opus-5-5`, *fallback* de servidor por defecto, resumen anonimizado con `scrub`) y **aviso de versiones**
  (`updates.py`, solo enlaza a `github.com/m1gu311n/WifiQuien`).
- **Prueba en Linux real**: `.github/workflows/gateway-linux.yml` + `tests/linux/gateway_netns.sh`.

### 0.8.0: Aprender a nivel ASIR

- **`subnetting.py`**: todo con `ipaddress` de la biblioteca estándar. `ipv4_info` (incluye /31 según RFC 3021 y
  /32), `vlsm` (de mayor a menor, cada subred alineada a su tamaño, `ValueError` si no cabe), `eui64_link_local`
  (EUI-64 modificado, RFC 4291) e `ipv6_info` (forma canónica RFC 5952). Los ejercicios se generan con
  `random.Random(semilla)`: misma semilla y tipos → mismo examen. `grade` acepta formatos equivalentes (/24 o
  255.255.255.0, «65.534», «Sí»/«si»…), salvo en IPv6 comprimida, donde se exige la forma canónica.
- **`learn_asir.py`**: `cards(ctx)` usa los datos reales de `LearnContext` (subredes, EUI-64, DNS), `BANK` de
  preguntas con módulo, `CASES` de averías, `COMMANDS` y `GLOSSARY_ASIR`. Las pruebas comprueban que las preguntas
  de cálculo coinciden con la calculadora.
- **`practice.asir_steps()`** reutiliza el motor de la práctica guiada; los ejercicios y la práctica se exportan con
  el mismo formato de `teacher.py`, así que el modo profesor los corrige sin cambios.
- **Interfaz**: `ui/pages_asir.py` (pestaña ASIR con siete subpestañas). `QuizWidget` acepta ahora una fuente de
  preguntas. Textos de interfaz en inglés en `i18n_en08.py`; el temario se queda en español, que es el idioma del
  ciclo.
- **CLI**: `wifiquien subred` (calculadora, `--dividir`, `--vlsm`).

### 0.8.1: de SMR a ASIR y minijuego

- **`learn_smr.py`** sigue el mismo esquema que `learn_asir.py`: `cards(ctx)`, `BANK`, `CASES`, `GLOSSARY_SMR` y
  ejercicios propios (`KINDS`, `COMPARE`, `make_exercise`) que reutilizan `subnetting.Exercise`.
- **`study.py`** une los dos niveles: `LEVELS`, `MODULE_LEVEL`, `cards/bank/quiz/cases` con filtro por nivel y
  módulo, `EXERCISE_SETS` por tema y `exam/grade` que despachan al generador de cada nivel con la misma semilla.
- **Interfaz**: `ui/pages_asir.py` pasa a ser el apartado «SMR · ASIR» (`StudyTab`, con el alias `AsirTab`) y usa
  el componente `LevelFilter` (nivel + módulo enlazados) en temario, casos y tests.
- **Minijuego**: `game.RouterGame` es lógica pura (tabla de rutas por nivel, coincidencia de prefijo más largo,
  destinos que salen de verdad por la interfaz elegida, vidas, puntos, rachas y niveles), reproducible con semilla.
  `ui/game_widget.py` lo pinta con `QPainter` y un `QTimer` a unos 30 fps; se pausa al cambiar de pestaña. Las
  pruebas juegan partidas completas con un jugador perfecto y uno que no hace nada.

## Qué es real, qué es estimación y qué no está disponible

| Función | Estado |
| --- | --- |
| Aparatos, IP, MAC, fabricante, nombre | Real (ARP, ping, mDNS, NetBIOS, base OUI) |
| Tipo de aparato | Deducción a partir de fabricante, nombre y puertos; se puede corregir a mano |
| Sistema operativo de otros aparatos | Estimación solo con pruebas (nombre por defecto, puertos, fabricante), con confianza y evidencia; si no hay, «Desconocido» |
| Tipo de conexión (wifi/cable) | Real solo para este equipo; para los demás se muestra «No determinado» |
| Primera detección, última actividad, cambios de IP/MAC | Real (base de datos) |
| Mapa de red | Real, pero solo dibuja la relación conocida (aparato ↔ router); no inventa topología |
| Tráfico total de Internet | Real, contadores del router por UPnP (si el router los ofrece) |
| Tráfico de este equipo | Real, contadores de la tarjeta de red |
| Consumo por aparato | No disponible (el router no lo ofrece de forma estándar; no se captura tráfico ajeno) |
| Histórico de tráfico | Real, pero solo del tiempo en que WifiQuién estaba abierto (se indica el tiempo medido) |
| Latencia | Real (ping) |
| Velocidad | Real, prueba opcional con Cloudflare |
| Auditoría: cifrado, Telnet, FTP, panel, UPnP, TR-069, DHCP, DNS, puertos UPnP | Real (comprobado) |
| Auditoría: WPS, contraseña del panel, firmware, red de invitados | No verificable desde fuera: lista guiada, no resta puntos |
| Actualizaciones de firmware disponibles | No disponible (no hay fuente oficial consultable) |
| Bloqueo desde WifiQuién | No disponible en los routers soportados; flujo guiado y verificado |
| Pérdida de paquetes y jitter | Real (4 pings a 1.1.1.1 por comprobación) |
| Bufferbloat | Real (ping a 1.1.1.1 con descarga de Cloudflare en paralelo); nota orientativa |
| Comparador de DNS | Real (consultas UDP); la primera ronda puede no estar en caché |
| Redes gemelas | Deducción: mismo nombre con otra seguridad o punto de acceso nuevo. Puede ser un repetidor tuyo |
| Puntos de acceso (mesh) | Real para lo que ve este equipo (`netsh` / `nmcli`) |
| Fuerza de la contraseña | Estimación (entropía con penalizaciones), nunca se guarda |
| Conflictos de IP | Deducción («posible») a partir de los escaneos |
| Presencia por persona | Deducción a partir de si sus aparatos responden; inexacta con móviles en reposo |
| Este equipo (cortafuegos, puertos, carpetas) | Real (órdenes del sistema, solo lectura) |
| Carpetas compartidas en la red | Real (puertos 445/139 abiertos); no se comprueba SMBv1 ni contraseñas |
| Tiempo conectado y sesiones | Estimación a partir de los escaneos (hueco máximo = 3 intervalos) |
| Anomalías | Deducción estadística con evidencia y confianza; no se etiquetan como ataque |
| Hechos / hipótesis del diagnóstico | Hechos medidos; hipótesis deducidas con confianza |
| Tráfico de Internet en informes | Estimación integrando la velocidad medida en el tiempo |
| Aplicaciones usadas o webs visitadas | No disponible: no se captura tráfico ajeno ni se deduce |
| Bloqueo de Internet / pausa / límite | Real solo con OpenWrt (experimental) o WifiQuién Gateway, y solo para el tráfico que pasa por ellos |
| Ediciones FREE / PRO / ADVANCED | Solo el mapa de funciones; edición de desarrollo con todo desbloqueado; sin pagos |
| macOS | Experimental, sin probar en un Mac real |

## Seguridad interna

- Contraseñas guardadas, siempre cifradas con DPAPI (solo las descifra tu usuario de Windows en este equipo): la
  del bróker MQTT, la del usuario de OpenWrt y el token del gateway. La exportación de datos las excluye.
- La API del gateway exige token (comparación en tiempo constante), valida MAC, ámbitos, dominios y tamaños, y
  protege las MAC indicadas. Solo acepta direcciones de gateway privadas o de la red local.
- La contraseña del wifi que se comprueba y la del QR de invitados solo están en memoria y se borran al salir de
  la página.
- Entradas validadas: MAC (`access.normalize_mac`), niveles de confianza, gravedades, estados, etiquetas (longitud
  y caracteres), motivos (longitud máxima), consultas SQL siempre con parámetros.
- Operaciones administrativas protegidas: confirmación explícita, nunca este equipo ni el router, nada automático.
- Errores: los fallos de red se muestran con mensajes claros, sin trazas; no hay registro en disco con datos.
- Datos solo locales; las únicas salidas a Internet son opcionales y están listadas en Ajustes → Privacidad.

## Desarrollo

```powershell
py -m pip install PySide6
py -m wifiquien gui                       # la ventana
py -m unittest discover -s tests -v       # 336 pruebas (las de interfaz se ejecutan sin pantalla)
```

Configuración (tabla `settings`): `theme` (claro/oscuro), `language`, `alerts` e `interval` (vigilancia en
segundo plano), `sensitivity` (baja/normal/alta), `alert_cat:<categoría>` y `alert_notify:<categoría>`, `monitor`.
0.5.0: `wizard_done`, `public_ip_check` / `public_ip` / `public_ip_since`, `contracted_down` / `contracted_up`,
`isp_name`, `people_presence`, `report_private`, `bssids:<ssid>` (puntos de acceso conocidos), `mqtt_*`
(`mqtt_password` cifrada con DPAPI) y `lab_step` (solo en `laboratorio.db`).

0.6.0: `perf_targets`, `dashboard_widgets`, `auto_reports`, `retention_raw_days`, `retention_days`,
`gateway_token:<red>` y `openwrt_pass:<red>` (cifrados), `openwrt_user:<red>`.

Distribución (firma con SignPath, winget, macOS): [DISTRIBUCION.md](DISTRIBUCION.md).
