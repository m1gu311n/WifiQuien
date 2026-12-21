# WifiQuién Gateway

Control **real** de acceso (bloquear, pausar, limitar la velocidad, filtrar dominios y horarios) para los
aparatos cuyo tráfico **pasa por** este equipo Linux.

> **Lo que no puede hacer.** El gateway solo controla el tráfico que lo atraviesa. Si lo instalas en un PC
> cualquiera de tu red, no bloquea a nadie: el tráfico de los demás aparatos va directo al router. Tiene que
> ser el router de la red (o estar en medio, como puente). Nunca usa desautenticación wifi, ARP spoofing ni
> ninguna técnica de interferencia.

## Montajes que funcionan

1. **Linux como router**: una Raspberry Pi o un mini-PC con dos interfaces (WAN hacia el router de la
   operadora, LAN hacia un punto de acceso wifi o un switch). Los aparatos se conectan a ese wifi/switch.
2. **Router con OpenWrt**: OpenWrt es Linux con nftables. Se puede instalar el gateway (un único ejecutable,
   sin dependencias) o usar el adaptador OpenWrt de la aplicación, que habla con la API ubus/rpcd del router
   (experimental).

En ambos casos, comprueba que el reenvío está activo: `sysctl net.ipv4.ip_forward` debe valer 1.

## Instalación

Requisitos: Linux, `nftables`, permisos de root (o `CAP_NET_ADMIN`). Opcional: `dnsmasq` sirviendo DNS a la
red, para el filtro de dominios. Desde la 0.9.3 el gateway es un único ejecutable escrito en Rust (ya no hace
falta Python). Se compila con:

```sh
cargo build --release -p wifiquien-gateway      # resultado: target/release/wifiquien-gateway
# para una Raspberry Pi de 64 bits: --target aarch64-unknown-linux-gnu
sudo install -m 755 target/release/wifiquien-gateway /usr/local/bin/
```

```sh
sudo wifiquien-gateway check --backend nftables
sudo wifiquien-gateway init --protect AA:BB:CC:DD:EE:FF   # MAC que nunca se podrán bloquear
sudo wifiquien-gateway serve --listen 192.168.1.2 --port 8787 --lan-if br-lan \
     --dnsmasq-file /etc/dnsmasq.d/wifiquien-bloqueos.conf
```

`--listen` debe ser la IP de la **LAN** del gateway. No abras nunca ese puerto hacia Internet: la API va por
HTTP (sin TLS) y está pensada para la red local.

En WifiQuién: **Administración → Gateway**, elige «WifiQuién Gateway», escribe la dirección
(`http://192.168.1.2:8787`) y el token (`sudo wifiquien-gateway token`). El token se guarda cifrado con
DPAPI en Windows.

El estado (`/var/lib/wifiquien-gateway/estado.json`) y el token tienen el mismo formato que en el gateway en
Python de la 0.9.1: se puede cambiar de uno a otro sin perder reglas ni volver a emparejar.

### Servicio systemd (ejemplo)

```ini
[Unit]
Description=WifiQuién Gateway
After=network-online.target nftables.service

[Service]
ExecStart=/usr/local/bin/wifiquien-gateway serve --listen 192.168.1.2 --lan-if br-lan
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

## Qué hace exactamente

| Acción | Cómo se aplica | Cómo se verifica |
| --- | --- | --- |
| Sin Internet (`internet`) / pausa (`pausa`) | nftables, cadena `forward`: se descarta lo que entra por la LAN con esa MAC | `nft list table inet wifiquien` contiene la regla |
| Sin red (`red_completa`) | además, cadena `input`: tampoco puede usar el DNS/DHCP del gateway | igual |
| Límite de velocidad | la conexión se marca (`ct mark`) y se descarta lo que supera la tasa (bajada y subida juntas) | igual |
| Filtro DNS | `address=/dominio/0.0.0.0` y `::` en un archivo de dnsmasq, y se recarga dnsmasq | — |
| Horarios | se guardan en el gateway y se reevalúan cada 30 s; **se cumplen aunque WifiQuién esté cerrado** | — |
| Bloqueos temporales | caducan solos en el gateway | — |

La tabla `inet wifiquien` se carga de forma atómica (`nft -f -`), así que nunca queda a medias y no toca
otras tablas del sistema. Al arrancar, el gateway relee `estado.json` y vuelve a aplicar todo.

Limitaciones honestas:
- Un aparato que cambie su MAC (MAC aleatoria) escapa a las reglas por MAC.
- El filtro DNS no afecta a quien use otro servidor DNS o DNS cifrado (DoH/DoT).
- El límite de velocidad es una vigilancia simple (descarta paquetes): funciona, pero no es un QoS fino.
- Las pruebas automáticas usan el backend de **simulación** (`--backend simulacion`); la prueba con nftables
  real es la de *network namespaces* de abajo, no un router físico.

## Consumo por aparato y panel web

Con `--lan-if` el gateway crea la tabla `inet wifiquien_acct` (no se borra al reaplicar reglas) con contadores por
IP: subida = lo que entra por la LAN hacia fuera; bajada = lo que sale por la LAN. La IP se traduce a MAC con
`ip neigh`. Solo cuenta el tráfico que atraviesa el gateway y que no se ha descartado.

En `http://<IP>:8787/` hay un panel web para el móvil. No contiene datos: pide el token y lo guarda solo en la
sesión del navegador. Cabeceras: CSP `default-src 'self'`, `frame-ancestors 'none'`, `nosniff`, `no-store`.

## Prueba en Linux real

`tests/linux/gateway_netns.sh` (lo ejecuta GitHub Actions en cada cambio del gateway) monta tres *network
namespaces* (cliente, gateway, «Internet») y comprueba con tráfico real: bloqueo de Internet, red completa,
reaplicar tras reiniciar, desbloqueo, límite de velocidad con iperf3, pausa que caduca sola, contadores por aparato
y `/verify`. Sustituye a probarlo en una Raspberry Pi; no cubre wifi real ni dnsmasq.

## API

Todas las rutas exigen `Authorization: Bearer <token>`. Prefijo `/api/v1`.

| Método y ruta | Cuerpo | Respuesta |
| --- | --- | --- |
| `GET /status` | — | versión, backend, problemas, última aplicación |
| `GET /rules` | — | reglas, horarios, dominios, lo efectivo ahora y lo realmente cargado |
| `POST /block` | `{mac, scope, minutes?, name?}` | regla y si se aplicó |
| `POST /unblock` | `{mac}` | si se quitó |
| `POST /limit` | `{mac, kbit|null}` | si se aplicó |
| `PUT /dns` | `{domains: [...]}` | número de dominios |
| `POST /schedules` | `{mac, scope, start, end, days?, date_from?, date_to?, name?}` | horario creado |
| `DELETE /schedules/<id>` | — | — |
| `GET /usage` | — | `[{ip, mac, up_bytes, down_bytes}]` desde que arrancó, y `note` |
| `GET /verify/<mac>` | — | ámbito esperado, reglas cargadas y `verified` |

Los días se escriben `L,M,X,J,V,S,D` (vacío = todos). Una franja como `22:00`–`07:00` cruza la medianoche.
