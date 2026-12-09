# WifiQuién 0.8.3: auditoría completa y resolución

Fecha: 9 de diciembre de 2026 · Versión auditada: 0.8.2 · Versión con las correcciones: 0.8.3

## Resumen

Se ha revisado toda la aplicación: 105 archivos de Python (unas 26 000 líneas) del programa y del gateway, la
interfaz en español e inglés y en tema claro y oscuro, la línea de órdenes, el gateway para Linux, las promesas de
privacidad y la documentación.

| Resultado | Cantidad |
|---|---|
| Fallos encontrados y corregidos | 6 |
| Limpieza de código y documentación | 2 |
| Endurecimiento preventivo (sin fallo explotable) | 1 |
| Observaciones que no se cambian (decisión o tarea pendiente) | 4 |
| Pruebas nuevas | 10 (total: 290, todas correctas) |

Ningún fallo exponía datos de la red ni permitía entrar en el equipo. El más serio fue el **aviso de privacidad de
Ajustes**, que no coincidía con lo que hace la aplicación. No enviaba nada sin permiso, pero el texto debe ser exacto.

## Cómo se ha hecho

1. **Análisis estático propio.** No hay linters instalados y no se ha instalado nada nuevo. En su lugar, un
   comprobador con `ast` de la biblioteca estándar busca:
   - imports sin usar, `except:` sin tipo y valores por defecto mutables;
   - claves repetidas en diccionarios;
   - `eval`/`exec`, `shell=True`, `urlopen` sin `timeout`, SQL construido con f-strings y `subprocess` sin `timeout`.

   Cada hallazgo se revisó a mano.
2. **Recorrido de toda la interfaz sin pantalla.** Se abren las 31 páginas y todas sus pestañas con datos de prueba,
   en español claro, español oscuro e inglés, y en dos tamaños de ventana. Se registran:
   - las excepciones y los avisos de Qt;
   - **cualquier intento de conexión a la red**, que queda bloqueado y anotado;
   - los textos visibles que siguen en español con la interfaz en inglés.
3. **Línea de órdenes:** la ayuda de las 28 órdenes y entradas erróneas (red sin máscara, VLSM que no cabe, captura
   que no existe, MAC no válida).
4. **Pruebas con todos los avisos de Python activados** (`-X dev`, `PYTHONWARNINGS=always`), para detectar archivos
   o sockets sin cerrar y funciones obsoletas.
5. **Revisión manual dirigida:**
   - hilos y base de datos;
   - gateway: autenticación, tamaño de las peticiones e inyección en `nft` y `dnsmasq`;
   - comprobación de versiones;
   - almacenamiento de secretos;
   - hosts externos frente a lo que dicen los avisos de privacidad;
   - cifras de la documentación frente al código.

## Fallos corregidos

### F1. Interfaz en inglés incompleta · gravedad media

- **Síntoma:** el inglés figura como traducción «completa», pero al elegirlo seguían en español 134 textos: la
  pantalla de bienvenida y su consentimiento de privacidad, las páginas de la 0.7.0 (calidad de la línea, IP
  pública, expediente para reclamar, redes gemelas, wifi de invitados, personas, capturas, MQTT, modo profesor),
  el buscador Ctrl+K, los subtítulos de nueve páginas y mensajes de los módulos (veredicto de rendimiento,
  capacidades del router, dónde se aplican los horarios).
- **Causa:** textos marcados con `t()` sin entrada en el catálogo inglés, porque las versiones anteriores no
  comprobaban el catálogo completo.
- **Solución:** `wifiquien/i18n_en083.py`, con los 134 textos.
- **Prueba:** `TestEnglishCatalogComplete` recorre **todo** el código y falla si un texto que pasa por `t()` (o el
  título o subtítulo de una página) no tiene traducción. Así no puede volver a pasar sin que se note.
- **No cambia:** el temario de SMR y ASIR sigue en español a propósito, porque es el idioma de los ciclos. La
  interfaz lo indica.

### F2. El aviso de privacidad de Ajustes no era exacto · gravedad media

- **Síntoma:** decía «Solo sale algo a Internet en estos casos», pero la lista no incluía dos funciones que sí
  conectan (ambas opcionales y desactivadas por defecto):
  - el **aviso de nuevas versiones** (api.github.com);
  - el **asistente IA** (api.anthropic.com).

  Además afirmaba que «WifiQuién no guarda contraseñas del router». En realidad, la del router con API (OpenWrt,
  Fritz!Box, MikroTik, UniFi), el token del gateway y la clave del asistente se guardan cifradas con DPAPI. La
  página de Privacidad sí lo contaba bien, así que las dos se contradecían.
- **Solución:** el aviso enumera ahora todos los contactos externos y explica qué secretos se guardan y cómo.
- **Prueba:** `TestPrivacyNoticeAccurate`.
- **Comprobado también:** al abrir todas las páginas en los tres recorridos, la aplicación **no intentó ninguna
  conexión** externa.

### F3. Guardar credenciales en Linux y macOS dejaba la configuración a medias · gravedad media

- **Síntoma:** en Gateway, al guardar el token de WifiQuién Gateway o la contraseña de un router con API, en
  Linux/macOS saltaba una excepción sin capturar: el cifrado DPAPI solo existe en Windows. Antes de fallar ya se
  había cambiado el modo de control de la red, que quedaba apuntando a un servicio sin credenciales.
- **Solución:** primero se cifra y, si no se puede, se avisa y **no se cambia nada**
  (`_protect_or_warn` en `ui/pages_pro.py`). Nunca se guarda un secreto en claro. Es lo mismo que ya hacían el
  asistente IA y MQTT.
- **Prueba:** `TestWindowFixes.test_secret_save_fails_cleanly_without_dpapi`.

### F4. Minijuego: la barra espaciadora enviaba otro paquete en vez de pausar · gravedad baja

- **Síntoma:** tras pulsar con el ratón un botón de interfaz (eth0, eth1…), ese botón se quedaba con el foco y la
  barra espaciadora lo «pulsaba» otra vez. El paquete salía por esa interfaz, a menudo la equivocada, y costaba una
  vida.
- **Solución:** los botones del juego no toman el foco, que se queda en el juego.
- **Prueba:** `TestGameWidgetFixes.test_space_pauses_after_clicking_a_route`.

### F5. Minijuego: el récord se leía de la base de datos 30 veces por segundo · gravedad baja

- **Síntoma:** el marcador se actualiza en cada fotograma y cada vez hacía una consulta SQLite para el récord.
- **Solución:** el récord se lee una vez y se guarda en memoria; solo se escribe cuando se supera.
- **Prueba:** `test_record_not_read_every_frame` y `test_record_saved_once_beaten`.

### F6. El laboratorio quitaba la pestaña del minijuego en cada escaneo · gravedad baja

- **Síntoma:** con el modo laboratorio activo, cada escaneo simulado volvía a la pestaña del guion. Quien estaba
  jugando perdía la partida de vista, y se pausaba.
- **Solución:** solo se cambia de pestaña al **entrar** en el laboratorio.
- **Prueba:** `test_lab_refresh_does_not_steal_the_game_tab`.

## Limpieza

- **L1. Código:**
  - se quitan 20 imports sin usar en 9 archivos, después de comprobar que ningún otro módulo ni prueba los usa;
  - se quitan 2 claves repetidas en los catálogos de idiomas (tenían el mismo valor);
  - una prueba vigila que no vuelva a haber claves repetidas.
- **L2. Documentación:** `docs/ARQUITECTURA.md` decía «196 pruebas» y ahora hay 290. El resto de cifras de README
  y GUIA (fichas, preguntas, casos, tipos de ejercicio, glosario) se comprobó contra el código y coincide.

## Endurecimiento preventivo

- **E1. Validación en el gateway.** Las MAC y los dominios que llegan por la API se escriben en el script de
  `nftables` y en la configuración de `dnsmasq`. Ya eran seguros, porque se recortan los espacios antes de
  validarlos y una línea nueva añadida no llega a colarse. Ahora la comprobación usa `fullmatch` y no depende de
  ese recorte.
- **Prueba:** `TestGatewayValidators`, con intentos de inyección como `"aa:…:ff\ndrop"` o
  `"ejemplo.com\nserver=1.2.3.4"`.

## Revisado y correcto

| Área | Resultado |
|---|---|
| SQL | Todas las consultas con valores usan parámetros `?`. Los nombres de tabla o columna con f-string salen de listas fijas o de una lista blanca (`set_network_profile`). Sin inyección. |
| Órdenes del sistema | Todas pasan por `net.run` (lista de argumentos, sin `shell`, `timeout` de 10 s). `traffic.py` usa `timeout=5`. |
| Hilos | Las 27 tareas en segundo plano usan `run_in_thread` (señales de Qt) y **ninguna toca la base de datos** desde otro hilo. |
| Gateway | Token comparado en tiempo constante (`hmac.compare_digest`), cuerpo máximo de 1 MB, archivo del token con permisos 600, cabeceras fuera del registro, ámbitos y límites de velocidad validados, MAC protegidas. |
| Aviso de versiones | Compara versiones por números (0.8.10 > 0.8.9), solo enlaza a `github.com/m1gu311n/WifiQuien/` y está desactivado por defecto. |
| Avisos de Python | 0 avisos en modo desarrollo en las 280 pruebas que había antes de la auditoría. |
| Línea de órdenes | Las 28 órdenes muestran su ayuda. Las entradas erróneas dan un mensaje claro y código de salida 1, sin trazas. |
| Interfaz | 31 páginas y todas sus pestañas, en tres combinaciones de idioma y tema y dos tamaños, sin excepciones ni avisos de Qt. El único aviso, sobre fuentes, es del entorno de pruebas sin pantalla. |

## Observaciones que no se cambian

1. **Nombres en inglés en la interfaz en español:** «Traffic Intelligence», «Network Performance», «Device
   Intelligence», «Anomaly Detection» y «Network Reports». Es una decisión de producto de la 0.6.0 y README y GUIA
   los usan como títulos. Si se prefieren en español, es un cambio de textos y documentación, no un fallo.
2. **Versiones 0.8.0 a 0.8.2 en borrador en GitHub.** El aviso de nuevas versiones consulta `releases/latest`, que
   no ve los borradores. Hasta que se publiquen, quien tenga la 0.7.0 no recibirá el aviso. Se resuelve al
   publicarlas.
3. **Manifiesto de winget** (`packaging/winget/…installer.yaml`): el campo `InstallerSha256` es una plantilla. Hay
   que rellenarlo con el hash del instalador publicado antes de enviarlo a winget.
4. **Líneas de más de 120 caracteres** en algunos archivos de interfaz, anteriores a esta auditoría. Son de estilo
   y no se tocan para no mezclar cambios.

## Archivos modificados

- **Nuevos:**
  - `wifiquien/i18n_en083.py`: los 134 textos en inglés;
  - `tests/test_v083.py`: las 10 pruebas de regresión;
  - este documento.
- **Corregidos:**
  - `ui/game_widget.py` (F4, F5);
  - `ui/pages_extra.py` (F6);
  - `ui/pages_pro.py` (F3);
  - `ui/pages_settings.py` (F2);
  - `i18n.py` (registro del catálogo);
  - `wifiquien_gateway/state.py` (E1).
- **Limpieza:**
  - imports sin usar en `ui/netmap.py`, `ui/pages_conn.py`, `ui/pages_home.py`, `ui/pages_learn.py`,
    `ui/pages_net.py`, `ui/pages_pro.py`, `ui/pages_sec.py`, `ui/window.py` y `upnp.py`;
  - claves repetidas en `i18n_en04.py` e `i18n_extra.py`.
- **Versión 0.8.3:** `__init__.py` del programa y del gateway, `pyproject.toml`, instalador, manifiestos de winget,
  README, GUIA y ARQUITECTURA.
