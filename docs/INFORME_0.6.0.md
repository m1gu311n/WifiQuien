# Informe de desarrollo de la 0.6.0, fase por fase

Punto de partida: la 0.5.0, guardada como versión recuperable en el commit local `fb9137c`, con 155 pruebas en
verde. Al terminar la 0.6.0 hay **196 pruebas en verde**: 155 anteriores, 2 ajustadas y 41 nuevas. Ninguna toca
la red real; las de interfaz se ejecutan sin pantalla y las del gateway usan el backend de simulación en
127.0.0.1.

---

## Fase 1. Auditoría

1. **Analizado:** todos los módulos de la 0.5.0 y su estado real:
   - escaneo, alertas, auditoría y tráfico por UPnP: funcionan;
   - control de acceso: solo guiado;
   - routers: ningún adaptador con API.

   También la búsqueda de una API para los routers ZTE de operadora. No hay documentación pública, así que sigue en modo guiado.
2. **Implementado:** la versión recuperable (commit local `fb9137c`) y el plan de evolución.
3. **Archivos:** ninguno de código.
4. **Funciona:** la 0.5.0 completa (155 pruebas).
5. **Pruebas:** la batería completa: OK.
6. **Errores:** ninguno nuevo.
7. **Limitaciones:** los routers ZTE de operadora no permiten control automático.
8. **Pendiente:** nada de esta fase.

## Fase 2. Arquitectura común: Analytics Engine

1. **Analizado:** dónde se generaban métricas (tablas `latency`, `traffic` y escaneos) y qué faltaba: la
   procedencia y el tipo de dato.
2. **Implementado:**
   - `analytics.py`: `Measurement` con fuente, método, fiabilidad, unidad y tipo
     (medido / calculado / estimado / no disponible), el `Engine` y tres proveedores.
   - Esquema 7 de la base de datos: `metrics`, `metrics_hourly`, `anomalies`, `networks`, `schedules`,
     `reports`, columnas de ámbito en `access_rules`, y retención con resumen por horas.
3. **Archivos:** `wifiquien/analytics.py` (nuevo), `wifiquien/db.py`, `wifiquien/ui/window.py` y
   `wifiquien/ui/traffic_monitor.py`.
4. **Funciona:**
   - cada comprobación de conexión, cada escaneo y cada minuto de tráfico generan métricas;
   - lo «no disponible» nunca se guarda;
   - la retención resume y borra.
5. **Pruebas:** `TestAnalytics` (4) y la migración de una base antigua: OK.
6. **Errores:** ninguno.
7. **Limitaciones:** las métricas empiezan a acumularse desde que se instala la 0.6.0. Las gráficas
   antiguas siguen leyendo `latency`.
8. **Pendiente:** un proveedor de contadores por aparato cuando haya una fuente real (gateway).

## Fases 3 a 6. Traffic Intelligence, Network Performance, Device Intelligence y Anomaly Detection

1. **Analizado:** qué se puede medir de verdad:
   - por aparato: presencia en los escaneos;
   - total: tráfico de Internet del router por UPnP;
   - conexión: latencia, pérdida y jitter por ping.

   Qué no se puede medir: el consumo por aparato sin gateway, y las aplicaciones o webs visitadas.
2. **Implementado:**
   - `performance.py`:
     - prueba activa (router, destinos configurables y tiempo de respuesta DNS);
     - análisis: disponibilidad, p95, microcortes, caídas, latencia sostenida y pérdida recurrente;
     - distingue red local de proveedor.
   - `device_intel.py`:
     - sesiones, tiempo conectado (estimado), perfil horario y hora inusual;
     - sistema operativo **solo con pruebas** y su evidencia.
   - `anomaly.py`:
     - mediana y MAD, con mínimo 30 medidas de referencia;
     - evidencia, confianza, varias explicaciones y recomendación;
     - nunca usa la palabra «ataque».
   - Traffic Intelligence reutiliza la página de tráfico existente, que ahora también guarda métricas. Las
     anomalías de tráfico salen de ahí.
3. **Archivos:** `performance.py`, `device_intel.py` y `anomaly.py` (nuevos); `window.py` (detección tras
   cada escaneo y comprobación).
4. **Funciona:**
   - picos de latencia y pérdida, aparatos de más, tráfico anómalo;
   - nuevos de madrugada, muchos nuevos a la vez, hora inusual;
   - todo se guarda sin duplicados durante 24 h y genera una alerta de la categoría «anomalía».
5. **Pruebas:** `TestPerformance` (4), `TestDeviceIntel` (4) y `TestAnomaly` (4): OK.
6. **Errores encontrados y corregidos:** el formato del valor en la evidencia (`200.0 ms`).
7. **Limitaciones:**
   - el tiempo conectado es una estimación;
   - el sistema operativo solo se deduce con nombre, puertos o fabricante;
   - sin gateway no hay consumo por aparato.
8. **Pendiente:** consumo por aparato con el gateway (contadores de nftables).

## Fase 7. Smart Diagnostics

1. **Analizado:** qué señales hay: el informe de rendimiento, la señal wifi de este equipo, la velocidad
   frente a la contratada, los aparatos y el tráfico.
2. **Implementado:** `diagnostics.py`:
   - hechos con fuente;
   - hipótesis con confianza, evidencia, «en contra» y cómo comprobarlas;
   - tramo probable del cuello de botella, que es la base del Bottleneck Finder.
3. **Archivos:** `diagnostics.py` (nuevo) y la página Network Performance.
4. **Funciona:** con mala señal y un router lento apunta a «este equipo / su wifi». Sin datos no afirma nada.
5. **Pruebas:** `TestDiagnostics` (2): OK.
6. **Errores:** ninguno.
7. **Limitaciones:** reglas sencillas; no conoce repetidores ni el cableado.
8. **Pendiente:** Bottleneck Finder avanzado (tramos de cable, repetidores y gateway).

## Fase 8. Network Reports

1. **Analizado:** el informe HTML/PDF existente (`report.py`) y su exportación a PDF con Qt.
2. **Implementado:** `netreport.py`:
   - periodos diario, semanal, mensual y personalizado;
   - HTML, PDF y CSV;
   - las secciones sin datos dicen «Sin datos»;
   - tráfico estimado integrando la velocidad medida;
   - generación programada (`due`), comprobada al abrir la app y cada hora.
3. **Archivos:** `netreport.py` (nuevo), página Network Reports y `window.run_admin_tick`.
4. **Funciona:** genera y registra informes. El programado se crea solo cuando toca.
5. **Pruebas:** `TestReports` (2) y la prueba de interfaz (informe diario programado escrito a disco): OK.
6. **Errores encontrados y corregidos:** nombre de columna de `access_log` (`operation`).
7. **Limitaciones:** el informe programado solo se genera si WifiQuién está abierto.
8. **Pendiente:** enviar el informe por correo (requeriría consentimiento y configuración de correo).

## Fases 9 a 11. Router Control Manager, WifiQuién Gateway y administración avanzada

1. **Analizado:**
   - la documentación oficial de OpenWrt: ubus, rpcd y `uci apply` con reversión;
   - las limitaciones físicas: un PC normal no ve el tráfico ajeno;
   - la diferencia entre un filtro MAC del wifi y el cable.
2. **Implementado:**
   - **Ámbitos** de bloqueo:
     - sin wifi, sin Internet, sin red y pausa;
     - cada adaptador declara cuáles aplica de verdad y cuáles se pueden hacer a mano;
     - la guía avisa de que el filtro MAC no bloquea el cable ni siempre las dos bandas o la red de invitados.
   - **Estados:** pendiente / aplicado / verificado / **fallido** / sigue conectado / retirando. Los bloqueos
     de Internet se verifican preguntando al router/gateway, no con escaneos. El desbloqueo también se
     comprueba.
   - **OpenWrtAdapter**: login de sesión, regla de cortafuegos, `uci apply` con reversión + `confirm`.
     Marcado **experimental y sin probar**.
   - **WifiQuién Gateway** (`wifiquien_gateway/`, sin dependencias):
     - estado persistente;
     - nftables atómico, límite de velocidad y dnsmasq;
     - API HTTP con token;
     - MAC protegidas;
     - horarios y caducidades que se cumplen aunque la app esté cerrada;
     - orden `init|serve|check|token`.
   - **GatewayAdapter** y **cliente** (solo direcciones de la red local; token cifrado con DPAPI).
   - **Bloqueos programados y temporales** (`schedules.py`): ventanas que cruzan la medianoche, días y fechas.
     Cada minuto, según el método:
     - gateway: los cumple el gateway;
     - OpenWrt: los aplica la app y recupera el estado al abrirse;
     - router guiado: solo avisa.
3. **Archivos:**
   - nuevos: `routers.py` (ampliado), `access.py`, `schedules.py`, `gateway_client.py`;
   - nuevos en `wifiquien_gateway/`: `state.py`, `timewin.py`, `backends.py`, `server.py`, `__main__.py` y
     `README.md`;
   - páginas Gateway, Reglas y Bloqueos programados.
4. **Funciona:** lo siguiente está probado con el backend de simulación y respuestas ubus simuladas:
   - bloquear, verificar, desbloquear, pausar con caducidad;
   - horarios y límite;
   - filtro DNS, token obligatorio y MAC protegida.

   El servidor real del gateway, ejecutado con su orden `serve` en 127.0.0.1, también responde (401 sin token,
   403 con MAC protegida).
5. **Pruebas:** `TestScopedAccess` (4), `TestTimeWindows` (2), `TestSchedules` (2), `TestGatewayState` (3),
   `TestGatewayApi` (5), `TestOpenWrt` (2) y la integración en la interfaz: OK.
6. **Errores encontrados y corregidos:**
   - «Sin red» con el gateway se verificaba con escaneos, cuando el aparato sigue visible en la LAN: ahora se
     verifica con el gateway;
   - un error HTTP sin cerrar en el cliente.
7. **Limitaciones (importantes):**
   - **no se ha probado en un Linux real con nftables ni en un router OpenWrt real**;
   - los ZTE de operadora siguen solo en modo guiado;
   - una MAC aleatoria escapa a las reglas por MAC;
   - el filtro DNS no afecta a quien use otro DNS o DNS cifrado;
   - el límite de velocidad es una vigilancia simple.
8. **Pendiente:**
   - probar el gateway en una Raspberry Pi y OpenWrt en un router real;
   - QoS fino (tc/cake);
   - red de invitados gestionada.

## Fase 12. Multi-red

1. **Analizado:** los datos ya se guardaban por red, pero faltaba un perfil y una vista conjunta.
2. **Implementado:**
   - tabla `networks` (nombre, método de control, gateway);
   - página Multi-red: renombrar y borrar los datos de una red, con confirmación y aviso de que no se puede
     deshacer.
3. **Archivos:** `db.py` y `pages_pro.py`.
4. **Funciona:** listado con aparatos, escaneos, alertas y método de control.
5. **Pruebas:** `TestEditionsPrivacy.test_networks_and_delete`: OK.
6. **Errores:** ninguno.
7. **Limitaciones:** solo se escanea la red a la que está conectado el equipo.
8. **Pendiente:** multi-sitio (varias ubicaciones a la vez). Está preparado en la base de datos, sin interfaz.

## Fase 13. Producto comercial

1. **Analizado:** qué hace falta sin cobrar ni contactar con servidores.
2. **Implementado:**
   - `editions.py`:
     - mapa de funciones FREE / PRO / ADVANCED;
     - edición de desarrollo con todo desbloqueado;
     - sin pagos ni claves.
   - Página **Privacidad**: contactos externos, retención configurable y exportar todos los datos sin
     contraseñas ni tokens.
   - Página **Preferencias**: widgets del resumen, ediciones y funciones futuras. Estas se muestran como texto,
     sin botones decorativos.
   - Página **Diagnóstico** de la instalación.
   - Navegación reorganizada en Dashboard, Mi red, Analítica, Seguridad, Administración y Sistema, **sin
     quitar ninguna página**.
   - Versión 0.6.0, la orden `wifiquien-gateway` y la documentación.
3. **Archivos:** `editions.py`, `pages_pro.py`, `window.py`, `i18n*.py`, `README.md`, `docs/ARQUITECTURA.md`,
   `pyproject.toml` y `packaging/*`.
4. **Funciona:** todas las páginas se abren con datos y sin datos, en claro, oscuro y otros idiomas.
5. **Pruebas:** la prueba de humo de la interfaz, ajustada a los nombres nuevos de la navegación: OK.
6. **Errores:** ninguno.
7. **Limitaciones:** las traducciones de las páginas nuevas son parciales (navegación y títulos).
8. **Pendiente:**
   - licencias reales y pagos (fuera de alcance a propósito);
   - mapa 3D, asistente con IA y optimizador del wifi.

## Fase 14. Pruebas y optimización

1. **Analizado:** la cobertura de las funciones nuevas y su rendimiento. La línea de tiempo de los escaneos se
   lee con dos consultas.
2. **Implementado:** `tests/test_v060.py` (40 pruebas) y `tests/test_gui_v060.py` (1 prueba de integración
   completa); capturas de las páginas.
3. **Archivos:** las dos pruebas nuevas y el ajuste de `test_gui_smoke.py`.
4. **Funciona:** las 196 pruebas pasan, en 54 s.
5. **Pruebas:** la batería completa: OK. El `.exe` se ha construido (48 MB).
6. **Errores:** el `.exe` no se ha podido abrir en este PC porque lo bloquea el *Control inteligente de
   aplicaciones* de Windows (sin firma), igual que en la 0.5.0.
7. **Limitaciones:** las páginas nuevas no se han probado en tu red real, solo con datos simulados y la
   ventana sin pantalla.
8. **Pendiente:** firmar el `.exe` (SignPath) y probar en la red real.
