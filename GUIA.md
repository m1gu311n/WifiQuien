# Guía de WifiQuién 0.9.1

Guía detallada de cómo funciona todo: de lo más básico a lo más avanzado. Cada apartado indica dónde está en el
menú lateral, para qué sirve, cómo se usa y qué limitaciones tiene.

> **Regla de oro:** WifiQuién es una herramienta para **mirar, no para entrar**. Úsala solo en redes tuyas o con
> permiso de su dueño. Nunca echa a nadie de la red con trucos (desautenticación wifi, ARP spoofing…), no prueba
> contraseñas y no captura el tráfico de otros.

---

## Índice

1. [Primeros pasos](#1-primeros-pasos)
2. [La pantalla principal](#2-la-pantalla-principal)
3. [Dashboard](#3-dashboard)
4. [Mi red](#4-mi-red)
5. [Analítica](#5-analítica)
6. [Seguridad](#6-seguridad)
7. [Administración (control de aparatos)](#7-administración-control-de-aparatos)
8. [Sistema](#8-sistema)
9. [Extras: laboratorio, capturas, modo profesor, Home Assistant](#9-extras)
10. [WifiQuién Gateway](#10-wifiquién-gateway)
11. [Línea de órdenes](#11-línea-de-órdenes)
12. [Recetas: qué hacer según lo que quieras conseguir](#12-recetas)
13. [Qué es real, qué es estimación y qué no se puede saber](#13-qué-es-real-qué-es-estimación-y-qué-no-se-puede-saber)
14. [Privacidad y datos](#14-privacidad-y-datos)
15. [Problemas frecuentes](#15-problemas-frecuentes)

---

## 1. Primeros pasos

### Instalar y abrir

- **Windows:** abre `WifiQuien.exe` o instala con `WifiQuien-<versión>-instalador.exe`.
  - El ejecutable aún no está firmado, así que Windows puede avisar (SmartScreen) o bloquearlo (*Control
    inteligente de aplicaciones*). En ese caso, ejecútalo desde Python (abajo).
- **Desde el código** (Windows o Linux, Python 3.10 o superior):

```powershell
py -m pip install PySide6
py -m wifiquien gui
```

### El asistente de bienvenida

La primera vez se abre un asistente que te explica qué hace la app y te ofrece:
1. Hacer el primer escaneo.
2. Activar la vigilancia de la conexión (un ping por minuto).
3. Activar el aviso de aparatos nuevos.

Lo puedes volver a abrir desde **Configuración**.

### El primer escaneo

Pulsa **«Escanear ahora»**, arriba a la derecha. WifiQuién:
1. Detecta tu red (IP, máscara y puerta de enlace).
2. Hace ping a todas las direcciones y lee la tabla ARP.
3. Pregunta nombres por mDNS y NetBIOS.
4. Busca el fabricante por la MAC y deduce el tipo de aparato.

Tarda unos segundos. Todos los aparatos del primer escaneo salen como «nuevos». Márcalos como conocidos para que,
a partir de ahí, «nuevo» signifique de verdad «no lo había visto antes».

---

## 2. La pantalla principal

- **Barra superior:** cuántos aparatos hay, cuántos son nuevos, la red, este equipo, el último escaneo, el botón
  de búsqueda (**Ctrl+K**) y «Escanear ahora».
- **Menú lateral**, corto y ordenado por propósito (0.9.0). Cada entrada agrupa en **pestañas** las páginas
  relacionadas; no se ha quitado ninguna. Al pasar el ratón por una pestaña ves para qué sirve.

| Sección | Entrada → pestañas |
| --- | --- |
| APRENDIZAJE | **Aprender** → Ruta de aprendizaje, Estudiar, Ejercitarse, Laboratorio, Modo profesor |
| MI RED | **Inicio** → Panel, Resumen del periodo · **Dispositivos** → Lista, Mapa, Identificación, Personas, Presencia, Historial |
| RENDIMIENTO | **Conexión** → Velocidad y cortes, Rendimiento, Tráfico, Informes · **Wifi** → Calidad del wifi, Optimizador y cobertura |
| SEGURIDAD | **Alertas** · **Auditoría** · **Intrusos y anomalías** → Detector de intrusos, Anomalías |
| CONTROL | **Control de acceso** → Control de acceso, Reglas, Bloqueos programados · **Router y gateway** → Router, Gateway |
| SISTEMA | **Configuración** → General, Preferencias, Privacidad, Redes guardadas, Diagnóstico · **Asistente IA** |

- **Modo oscuro / claro:** botón al pie del menú. Se recuerda. Desde la 0.9.0 el **oscuro** (estética de ciberseguridad: fondo azul marino y cian) es la experiencia principal; el claro sigue a un clic.
- **Bandeja del sistema:** si cierras la ventana con la vigilancia activada, WifiQuién sigue en la bandeja,
  escaneando y avisando.
- **Búsqueda global (Ctrl+K):** escribe un nombre, una IP, una MAC o el nombre de una función y salta
  directamente.

---

## 3. Dashboard

### Inicio

El vistazo rápido:
- aparatos conectados y sin reconocer;
- estado de la conexión (router e Internet);
- última velocidad;
- alertas abiertas;
- nota de la auditoría;
- actividad reciente.

Las tarjetas se pueden pulsar para ir a la página correspondiente.

### Resumen de red

Cifras clave de un periodo (selector **24 h / 7 días / 30 días**, arriba a la derecha):
- aparatos (y cuántos sin reconocer);
- disponibilidad de Internet;
- latencia media y p95;
- anomalías abiertas y bloqueos activos;
- gráficas de latencia por hora y de aparatos conectados en cada escaneo.

**Personalizar:** en **Sistema → Preferencias → Widgets del Resumen de red** eliges qué tarjetas y gráficas se
ven.

Si una cifra no tiene datos, pone «sin datos». Nunca se inventa.

---

## 4. Mi red

### Dispositivos

La lista de todos los aparatos que se han visto en esta red.

- **Columnas:** estado (conectado / visto hace X), nombre, tipo, IP, MAC, fabricante, primera y última vez.
- **Filtros y búsqueda** por texto, tipo y estado.
- **Doble clic → ficha del aparato.** En la ficha puedes:
  - poner **alias**, **tipo** (si se equivocó al deducirlo), **habitación**, **notas** y **etiquetas**;
  - asignar la **persona** dueña (para la página Personas);
  - marcar la **confianza**: *propio* o *de confianza*. Lo que marques deja de contar como desconocido;
  - marcar **«vigilar»**, para avisarte cuando entre o salga;
  - marcar **«imprescindible»**, para avisarte si deja de responder (cámara, alarma, NAS…);
  - **comprobar puertos** abiertos, explicados en español;
  - **despertar (Wake-on-LAN)**, si es un PC que lo admite;
  - **reservar IP** en el router (te prepara la lista y los pasos);
  - ver su **historial**;
  - **bloquear** (lleva al flujo de Control de acceso).

**MAC privada (aleatoria):** muchos móviles cambian su MAC por cada red. WifiQuién lo indica y, cuando puede,
fusiona el aparato por su nombre.

### Ficha del aparato: Diagnóstico, Mensajes y Control (0.9.0)

Doble clic en un aparato (o botón derecho → *Diagnóstico*, *Enviar aviso* o *Control*). Al seleccionar uno en la
lista, el **panel lateral** muestra IP, MAC, fabricante, estado, un ping rápido y accesos a cada pestaña.

- **Diagnóstico** (solo observa): *Ping*, *Ping continuo* (elige veces e intervalo; *Detener* para cortar),
  *Traceroute*, *Resolver DNS*, *Nombre del equipo*, *Prueba TCP* a un puerto y *Disponibilidad* (ping, puertos
  comunes y tabla ARP). Las pruebas TCP solo se permiten contra aparatos de tu red.
- **Mensajes:** pulsa *Buscar agente*; si el otro equipo tiene el agente encendido, pide en ese equipo el código
  (Ajustes → Recibir avisos → *Mostrar código de emparejamiento*), escríbelo y pulsa *Emparejar*. Después elige el
  tipo de aviso y *Enviar aviso*. En las solicitudes de autorización, *Comprobar respuesta* dice si la aceptaron.
- **Control:** cada tipo de acción con su explicación y si tu router lo permite. *Bloquear…* abre el flujo de
  Control de acceso; *Desconectar ahora…* (solo OpenWrt/UniFi) expulsa una vez sin bloquear. Todo pide
  confirmación (y el PIN si lo pusiste) y queda en el historial de Control de acceso.

### Mapa de red

Dibujo con el router en el centro y los aparatos alrededor, por colores:
- conectado;
- nuevo;
- desconocido;
- desconectado.

Clic en un aparato para abrir su ficha.

Solo dibuja la relación que se conoce (aparato ↔ router): no inventa repetidores ni cables.

### Multi-red

Todas las redes en las que has usado WifiQuién desde este equipo (casa, trabajo, segunda residencia…).

- Columnas: red, nombre, aparatos, último escaneo, escaneos, alertas abiertas y método de control.
- **Renombrar:** ponle un nombre fácil («Casa», «Pueblo»).
- **Borrar datos de la red:** elimina todo lo guardado de esa red. Pide confirmación porque no se puede deshacer.
- Para ver otra red, conéctate a ella y escanea: cada red guarda sus datos por separado.

### Historial

Todo lo que ha pasado:
- entradas y salidas de aparatos, aparatos nuevos;
- cambios de IP y de MAC;
- cambios de ajustes, auditorías, bloqueos y desbloqueos.

Filtros por fecha, tipo y texto. **Exportar a CSV.**

### Presencia

Quién está ahora en casa y desde cuándo, según qué aparatos responden. Puedes activar avisos de llegada y salida
de los aparatos que vigilas.

### Personas

Los aparatos agrupados por dueño (lo asignas en la ficha, campo «Persona»).

- La presencia por persona está **desactivada por defecto**: es información personal. Úsala solo con el
  conocimiento de la gente de tu casa.
- No es exacta: un móvil en reposo o con MAC privada puede salir como «fuera».

---

## 5. Analítica

### Traffic Intelligence

El consumo de Internet:
- **total de la casa**, leído de los contadores del router por UPnP (si tu router los ofrece);
- **de este equipo**, leído de su tarjeta de red.

Incluye velocidad en tiempo real, gráfica e historial por periodos.

Limitaciones:
- no hay consumo por aparato: el router no lo da de forma estándar, y WifiQuién no captura tráfico ajeno;
- no se sabe qué aplicaciones se usan ni qué webs se visitan;
- el historial solo cubre el tiempo en que WifiQuién estaba abierto.

Con **WifiQuién Gateway** el tráfico pasa por un equipo propio, y eso permite controlarlo (el consumo por aparato
está pendiente).

### Network Performance

La salud de tu conexión con las medidas guardadas. Elige el periodo (24 h / 7 días / 30 días).

- **Veredicto:** si hubo problemas y si la mayoría son de tu red local (wifi o router) o del proveedor.
- **Tarjetas:**
  - disponibilidad (Internet y red local);
  - latencia media y p95;
  - jitter y pérdida;
  - latencia al router;
  - estabilidad (puntuación 0-100).
- **Gráfica** de la latencia a Internet y al router.
- **Incidencias detectadas:**
  - *Microcorte:* una comprobación sin respuesta (≈1 minuto);
  - *Caída:* varias comprobaciones seguidas sin respuesta;
  - *Latencia elevada:* 3 o más medidas seguidas por encima de 100 ms;
  - *Pérdida recurrente:* más del 20 % de las comprobaciones con paquetes perdidos;
  - *Problemas de DNS:* más del 10 % de fallos o más de 200 ms de media.

  Cada incidencia indica dónde ocurrió: **red local** si ni el router respondía, **proveedor** si el router
  respondía pero Internet no.
- **Prueba activa ahora:** 4 pings al router y a cada destino, y una consulta DNS a tus servidores. Los destinos
  se configuran abajo (por defecto `1.1.1.1`; puedes poner hasta 8 IPs o nombres separados por comas).
- **Diagnóstico inteligente** (al final de la página):
  - **Hechos (medidos):** cada uno con su fuente («Ping periódico», «Test de velocidad»…);
  - **Hipótesis (posibles causas):** con su confianza, lo que la apoya, lo que la contradice y **cómo
    comprobarla** (por ejemplo, «conecta por cable y repite»);
  - **Cuello de botella probable (Bottleneck Finder):** el tramo donde están los síntomas: este equipo y su wifi,
    el router o la red local, el proveedor, o los DNS.

  Una hipótesis **no es una certeza**: la app siempre lo dice.

**Para que tenga datos:** activa la vigilancia de la conexión (Velocidad y cortes, o Configuración). Mide una vez
por minuto mientras la app está abierta o en la bandeja.

### Device Intelligence

La actividad de cada aparato según los escaneos. Elige el periodo (7, 14 o 30 días).

- **Sistema (estimado):** solo si hay pruebas, con confianza y evidencia:
  - el nombre tiene el formato por defecto de Windows (`DESKTOP-…`) o de Android (`android-…`);
  - el nombre contiene iPhone, iPad o MacBook;
  - tiene puertos típicos abiertos;
  - el fabricante es Apple.

  Si no hay pruebas pone **«Desconocido»**, y si usa MAC aleatoria lo indica.
- **Presencia:** en qué porcentaje de escaneos se vio.
- **Tiempo conectado y sesiones:** son **estimaciones**. Entre dos escaneos se supone que siguió conectado si el
  hueco es menor que 3 intervalos de escaneo.
- **Confianza:** propio, de confianza, conocido o sin reconocer.
- **Horario habitual:** las horas en que suele estar conectado.

Clic en una fila para ver el detalle: su patrón («siempre conectado», «suele estar hacia las 18:00…»), la
evidencia del sistema operativo y las últimas sesiones.

### Anomaly Detection

Lo que se sale de lo habitual. **Una anomalía no es un ataque.**

Qué detecta (solo con referencia suficiente, al menos 30 medidas):
- latencia a Internet mucho más alta de lo normal;
- pérdida de paquetes por encima de lo normal;
- más aparatos conectados de lo habitual;
- descarga o subida mucho mayor de lo habitual;
- un aparato conectado a una hora en la que casi nunca lo está;
- un aparato nuevo y desconocido conectado de madrugada (1:00-6:00);
- 5 o más aparatos desconocidos a la vez.

Cada anomalía muestra:
- **evidencia** (valor actual, valor habitual, número de medidas, desviaciones);
- **motivo** y **confianza**;
- **posibles explicaciones**, empezando por las inocentes;
- **recomendación**.

Uso:
- **Clic** en una fila para ver el detalle.
- **«Marcar como revisada»** cuando la hayas mirado.
- **«Solo sin revisar»** para filtrar.

También generan una alerta de la categoría «Posible anomalía en la red». No se repite la misma anomalía en 24 h.

Cómo funciona por dentro: compara con la **mediana** y la **desviación absoluta mediana** (estadística robusta),
para que un pico aislado no estropee la referencia.

### Network Reports

Informes de tu red con los datos guardados.

1. Elige el **periodo**: diario, semanal, mensual o personalizado (con fechas *Desde* y *Hasta*).
2. Pulsa **Guardar PDF**, **Guardar HTML** o **Guardar CSV**.

Contenido:
- resumen (aparatos, disponibilidad, latencia, pérdida, cortes, anomalías, alertas, tráfico estimado);
- aparatos nuevos, cortes, tests de velocidad, anomalías, alertas, bloqueos y accesos.

Lo que no tiene datos dice «Sin datos en este periodo».

**Informes programados:** marca *diario*, *semanal* y/o *mensual*. Se generan solos cuando toca (al abrir la app
y cada hora mientras está abierta) en la carpeta de informes (`%LOCALAPPDATA%\WifiQuien\informes`). Botón **«Abrir
carpeta de informes»**. Si la app está cerrada, se generan la próxima vez que la abras.

### Velocidad y cortes

- **Test de velocidad:** bajada, subida y ping con los servidores de prueba de Cloudflare. Solo cuando lo pulsas.
- **Vigilancia de la conexión:** activa o desactiva el ping de cada minuto al router y a `1.1.1.1`. Mide latencia,
  pérdida y jitter, y registra los cortes (de red o de Internet).
- **Calidad de la línea:**
  - *Prueba de saturación (bufferbloat):* mide cómo sube la latencia cuando la línea está llena, con nota de A a F;
  - *Comparar DNS:* tiempo de respuesta de Cloudflare, Google, Quad9 y el tuyo.
- **IP pública** (opcional): la consulta como mucho cada 30 minutos y avisa si cambia.
- **Expediente para la operadora:** rellena la velocidad contratada, la operadora y el titular, y genera un PDF
  con disponibilidad, cortes, velocidades y latencias para reclamar.

### Calidad del wifi

- Tu conexión: red, señal, banda (2,4 / 5 GHz), canal, velocidad de enlace y tipo de seguridad.
- **Redes vecinas** y ocupación de canales, con consejo de canal.
- **Seguridad del wifi:**
  - *Redes gemelas:* avisa si aparece una red con tu mismo nombre pero otra seguridad, o un punto de acceso
    nuevo. Puede ser un repetidor tuyo: márcalo como conocido;
  - *Puntos de acceso (mesh):* los que ve este equipo de tu red;
  - *¿Es segura mi contraseña?:* estimación de fortaleza. Nunca se guarda;
  - *QR para invitados:* genera un QR para que se conecten sin decirles la contraseña. Se puede imprimir o guardar.

En macOS no está disponible.

---

### Optimizador y cobertura

Novedad de la 0.7.0. Tres herramientas que usan solo lo que mide la tarjeta wifi de este equipo:

- **Canal recomendado.** Para 2,4 GHz (canales 1, 6 y 11, los únicos que no se pisan) y 5 GHz, calcula la ocupación
  de cada canal con las redes vecinas que se ven (las que se oyen fuerte pesan más; en 2,4 GHz también cuentan las
  solapadas). Si tu canal está bastante más ocupado que el mejor, te dice cuál poner. Los canales DFS de 5 GHz
  (52–144) solo se proponen si marcas la casilla: pueden tardar en arrancar o cambiar solos por los radares.
  Tus propios puntos de acceso (los que tienen tu mismo nombre de red) no cuentan como vecinos.
- **Antes y después.** Pulsa «Guardar “antes”», cambia el canal (o mueve el router) y luego «Medir “después” y
  comparar». Compara canal, señal, velocidad de enlace, latencia al router y ocupación, todo medido.
- **Mapa de cobertura por habitaciones.** Ve con el portátil a cada sitio, escribe su nombre («Salón», «Dormitorio»)
  y pulsa «Medir aquí». La tabla ordena los sitios de peor a mejor señal y marca la cobertura como buena (70 % o
  más), justa (45–69 %) o débil (menos de 45 %), con un consejo si alguna es débil.

WifiQuién **no cambia el canal del router** (no hay una forma estándar de hacerlo): tú lo cambias en su panel.

## 6. Seguridad

### Auditoría

Revisión de seguridad con **nota de 0 a 100**. Tiene tres pestañas.

1. **Riesgos y puntuación:**
   - router: cifrado del wifi, Telnet, FTP, panel por HTTP, UPnP, TR-069, puertos abiertos hacia Internet por
     UPnP;
   - DHCP y DNS;
   - aparatos con servicios peligrosos.

   Cada riesgo tiene explicación y solución, y puedes marcarlo como *resuelto* o *aceptado*.
2. **Seguridad de la red:** suplantaciones, MAC duplicadas, DHCP falsos, DNS secuestrados, IPv6.
3. **Este equipo:** cortafuegos, programas que escuchan en la red (avisa de RDP, VNC, bases de datos…), carpetas
   compartidas propias y aparatos de la red con carpetas compartidas (SMB).

Lo que no se puede comprobar desde fuera (WPS, contraseña del panel, firmware, red de invitados) sale como
**lista guiada** y no resta puntos.

**Guardar auditoría** la registra en el historial para ver la evolución.

### Detector de intrusos

Analiza cada escaneo:
- aparatos nuevos o desconocidos;
- suplantación del router (cambia la MAC del router: posible ARP spoofing de alguien);
- MAC duplicadas y **conflictos de IP** (la misma IP con varias MAC);
- aparatos imprescindibles que dejan de responder.

**Sensibilidad:** baja, normal o alta.

### Alertas

El centro único de avisos. Categorías:
- aparato nuevo, desconocido, desaparecido o con cambios;
- posible anomalía, seguridad, conexión, control de acceso.

Gravedades: info, baja, media, alta y crítica.

- Cada alerta tiene detalle, motivo y recomendación. Puedes marcarla como revisada y filtrar.
- En **Configuración** eliges qué categorías te notifica Windows y las **horas de silencio**.
- No se repiten: cada alerta tiene una clave de duplicado.

### Control de acceso

El flujo seguro para bloquear un aparato.

1. **Bloquear un aparato** → eliges cuál.
2. **Comprobaciones:**
   - nunca este equipo ni el router;
   - aviso si usa MAC privada (puede cambiarla y volver);
   - aviso si está marcado de confianza o si ahora no está conectado.
3. Escribes el **motivo** (opcional).
4. **Según tu router:**
   - *Router guiado* (ZTE, TP-Link, ASUS, Huawei…): queda **pendiente**. Te enseña la guía para aplicarlo en su
     panel. Cuando lo hayas hecho, pulsa **«Ya lo he aplicado en el router»**;
   - *OpenWrt o Gateway:* se aplica directamente y se comprueba que la regla está cargada.
5. **Verificación:**
   - bloqueo de wifi: si el aparato no vuelve a aparecer en 2 escaneos, queda **verificado**; si aparece,
     **«sigue conectándose»**;
   - bloqueo de Internet: se pregunta al router o gateway si la regla sigue cargada.
6. **Desbloquear:** igual, al revés («Ya lo he quitado»).

Extras:
- **listas negra y blanca** para copiar al router;
- **guía de recuperación** por si te bloqueas algo por error;
- registro de todas las operaciones.

> El filtro MAC es un control sencillo, no una barrera: un aparato puede cambiar su MAC. Si sospechas de un
> intruso, **lo eficaz es cambiar la contraseña del wifi**.

---

## 7. Administración (control de aparatos)

### Router

- Modelo y fabricante (UPnP).
- Qué puede hacer WifiQuién con tu router.
- Revisión de su seguridad.
- **Reservar IP:** sugiere qué aparatos deberían tener IP fija y te da la lista y los pasos para el panel.

El recuadro del modelo muestra también el **número de serie** si el router lo anuncia por UPnP. Si no lo anuncia
(muchos de operadora no lo hacen), pulsa *Escribirlo a mano…* y cópialo de la pegatina; *Copiar* lo deja en el
portapapeles. No se incluye en los informes.

### Gateway (Gateway y control)

Aquí eliges **cómo controla WifiQuién los aparatos de esta red**.

> Un programa en un PC normal **no puede** bloquear a los demás aparatos: su tráfico no pasa por él. Para un
> control real hace falta que el router lo permita (OpenWrt) o un Linux que haga de router (WifiQuién Gateway).

| Método | Qué puede hacer | Notas |
| --- | --- | --- |
| **Router (guiado)** | Bloqueo de wifi a mano en el panel, con verificación | Los routers de operadora (ZTE y similares) están aquí: no tienen API pública |
| **OpenWrt** | Sin Internet y pausa, automático | Experimental: hecho con la API oficial (ubus), sin probar en un router real |
| **WifiQuién Gateway** | Sin Internet, sin red, pausa, límite de velocidad, filtro DNS y horarios que se cumplen aunque la app esté cerrada | Ver [apartado 10](#10-wifiquién-gateway) |

Configuración de cada método:
- **OpenWrt:** usuario y contraseña de un usuario con permisos de uci → «Guardar y probar». La contraseña se
  guarda cifrada.
- **Gateway:** dirección (`http://192.168.1.2:8787`) y token → «Guardar y probar». Muestra la versión, el
  backend, el número de reglas y los problemas.
- **Filtro DNS del gateway:** un dominio por línea → «Enviar al gateway». Solo afecta a quien use el gateway como
  DNS.

Abajo, **«Lo que se puede hacer ahora con esta red»**: lista con ✓/✗ de cada capacidad y los ámbitos de bloqueo
disponibles.

### Reglas

Todos los bloqueos, pausas y límites, con su **ámbito real** y su **estado**.

**Ámbitos** (no son equivalentes):

| Ámbito | Qué hace |
| --- | --- |
| Sin wifi | Filtro MAC del router. **No afecta al cable**, y algunos routers no lo aplican a las dos bandas ni a la red de invitados |
| Sin Internet | Sigue en la red local, pero sin salida a Internet |
| Sin red | Tampoco puede hablar con el router o gateway |
| Pausa | Como «sin Internet», temporal |

**Estados:**

| Estado | Significado |
| --- | --- |
| Pendiente | Registrado, falta aplicarlo en el router |
| Aplicado | El router o gateway lo aceptó; comprobando |
| Verificado | Comprobado: la regla está cargada o el aparato dejó de aparecer |
| Fallido | El router o gateway no lo aplicó, o la regla desapareció |
| Sigue conectándose | El bloqueo de wifi no funciona |
| Retirando | Pendiente de quitar en el router |

La app **nunca** pone «bloqueado» solo porque hayas pulsado un botón.

Botones:
- **Pausar Internet de un aparato:** eliges aparato y duración (5 min a 24 h). Se quita sola al acabar. Requiere
  OpenWrt o Gateway.
- **Limitar velocidad:** en kbit/s. Solo con el Gateway.
- **Comprobar ahora:** vuelve a verificar todas las reglas.

### Bloqueos programados

Franjas horarias por aparato, por ejemplo «la tablet sin Internet de 22:00 a 07:00 de lunes a viernes».

**Nuevo horario:**
1. Elige aparato, ámbito y nombre.
2. Escribe las horas de inicio y fin.
3. Escribe los días: `L,M,X,J,V,S,D` (vacío = todos).
4. Opcional: fechas de inicio y fin (`AAAA-MM-DD`).

Una franja como 22:00-07:00 **cruza la medianoche**: el tramo de después de las 00:00 pertenece al día en que
empezó.

**Dónde se cumple** (la página lo indica arriba):
- **Gateway:** lo cumple el gateway, **aunque WifiQuién esté cerrado o el PC apagado**.
- **OpenWrt:** lo aplica WifiQuién cada minuto mientras está abierto. Al volver a abrirlo recupera el estado
  correcto. Si estaba cerrado al acabar la franja, el aparato sigue bloqueado hasta que lo abras.
- **Router guiado:** WifiQuién te **avisa** cuando toca poner o quitar el bloqueo, y lo haces tú en el panel.

Botones: **Activar / desactivar** y **Borrar**.

Los horarios se guardan en la base de datos y siguen ahí al cerrar la app.

---

## 8. Sistema

### Configuración

- Tema y **idioma**: español, inglés, catalán, gallego, euskera y portugués. La traducción es parcial en los cuatro
  últimos.
- **Vigilancia en segundo plano:** escanear cada X minutos y avisar.
- **Vigilancia de la conexión.**
- Alertas: qué categorías activar y notificar, sensibilidad y horas de silencio.
- Abrir al iniciar Windows.
- Velocidad contratada (para el diagnóstico y el expediente).
- **Privacidad de los informes:** oculta parte de las MAC y los nombres al exportar.
- **MQTT / Home Assistant.**
- Actualizar la base de fabricantes (IEEE).

### Recibir avisos, PIN de administración y actualizar (0.9.0)

- **Recibir avisos de esta red:** activa la casilla para encender el agente (puerto 8791, solo red local).
  *Mostrar código de emparejamiento* da un código de 6 cifras que vale 5 minutos y una sola vez. Puedes activar
  *No molestar*, ver los avisos recibidos y *Revocar* remitentes. Las solicitudes de autorización te preguntan si
  las aceptas.
- **PIN de administración:** *Poner o cambiar PIN*. Con PIN, bloquear, desconectar y los avisos de administración
  lo piden (queda desbloqueado 5 minutos). Cinco fallos seguidos lo bloquean un minuto.
- **Actualizar ahora** (Preferencias → Nuevas versiones): en la versión instalada descarga el instalador oficial,
  comprueba su SHA256, cierra WifiQuién, instala y lo vuelve a abrir. En la portátil o desde Python te dice cómo
  hacerlo a mano.

### Privacidad

- **Contactos externos:** lista de todo lo que puede conectarse a Internet y cuándo. Nada sale sin que lo actives.
- **Retención de datos:**
  - *Detalle minuto a minuto* (por defecto 14 días): después se resume por horas;
  - *Historial completo* (por defecto 400 días): después se borra.

  Se aplica cada día; también con «Guardar y aplicar ahora».
- **Exportar todos mis datos (JSON):** todo lo guardado, **sin contraseñas ni tokens**.
- **Lo que hay guardado:** número de filas de cada tabla.

### Preferencias

- **Widgets del Resumen de red.**
- **Edición:** Free, Pro y Advanced están **preparadas pero sin pagos ni licencias**. Esta versión es la de
  desarrollo, con todo desbloqueado. La tabla muestra qué función pertenece a cada edición.
- **En preparación:** mapa 3D, asistente con IA (con consentimiento antes de enviar nada), Bottleneck Finder
  avanzado, optimizador del wifi y multi-sitio. Son solo informativos: aún no existen.

### Asistente IA

Opcional y **desactivado por defecto** (0.7.0). Explica el diagnóstico de tu red en lenguaje sencillo usando la API
de Claude (Anthropic) con **tu propia clave**.

1. Instala el paquete opcional: `pip install "wifiquien[ia]"` (o `pip install anthropic`). El `.exe` no lo incluye.
2. Crea una clave en console.anthropic.com (el uso se factura en tu cuenta) y guárdala: se cifra con DPAPI.
3. Marca «Activar el asistente».
4. Pulsa «Preparar resumen anónimo» y **lee el texto**: es exactamente lo que se enviaría. Solo lleva números y
   categorías (latencias, pérdida, señal, canal, número de aparatos, hechos e hipótesis del diagnóstico). Se quitan
   MACs, IPs, el nombre de tu red y de las vecinas, y los nombres de aparatos y personas.
5. Si te parece bien, pulsa «Enviar este texto» y confirma.

La respuesta es una explicación generada por IA, no una medida: puede equivocarse. Nada sale del equipo sin los
pasos 3 y 5.

### Diagnóstico

Estado de la instalación:
- versión, Python, PySide6 y sistema;
- carpeta de datos;
- versión e **integridad** de la base de datos;
- si el cifrado de secretos (DPAPI) está disponible;
- método de control;
- si están las órdenes del sistema necesarias (ping, arp, netsh / ip).

**Copiar** para enviarlo si pides ayuda.

### Aprender

Para entender tu red:
- una **ruta de aprendizaje por temas** con progreso y certificado (ver abajo);
- material a fondo, test y glosario;
- práctica guiada y hoja de práctica (útil para clase).

#### Ruta de aprendizaje y certificado (0.9.0)

La pestaña principal de **Aprender → Ruta de aprendizaje** organiza las redes **por temas**, no por ciclos: Fundamentos de redes, Cableado y conexión, Direccionamiento IP y subredes, Conmutación y enrutamiento, Servicios de red, Redes wifi, y Seguridad y mantenimiento. Cada tema trae sus lecciones y un **test**; aciertas el 80% y el tema queda superado. Arriba ves tu **progreso** y, al completar **todos los temas** y la **práctica de laboratorio** (modo laboratorio, red simulada), se activa **Descargar certificado**: un certificado de WifiQuién en «Conocimientos en Redes y su mantenimiento», que puedes guardar como **PDF** o como página web, a tu nombre y con un código de verificación. El progreso se guarda en tu equipo y puedes reiniciarlo cuando quieras. No es un título oficial.

#### Material y ejercicios

La pestaña **Aprender → Material y ejercicios** reúne el temario completo, los ejercicios que se corrigen solos, las prácticas, los casos de avería, los tests, las calculadoras y los comandos. En casi todos los apartados hay dos desplegables, **Nivel** (básico o avanzado) y **Tema**, para estudiar solo una parte o todo.

Lo que hay dentro:

- **Temario**: 24 fichas de SMR y 22 de ASIR. Elige nivel y módulo arriba. Las fichas usan tus datos reales
  (tu IP en binario, tus subredes al prestar 2 bits, la EUI-64 de tu MAC, tus servidores DNS…) y terminan con un
  comando para comprobarlo en PowerShell, Linux o Cisco IOS.
- **Subnetting**: escribe `192.168.1.130/26` (o pulsa **Mi red**) y verás red, broadcast, rango, wildcard, tipo y
  el cálculo en binario; **Dividir** parte la red en subredes del prefijo que elijas. El **planificador VLSM** reparte
  una red entre departamentos de mayor a menor. La **herramienta IPv6** comprime, expande y calcula la EUI-64.
- **Ejercicios**: elige el tipo, el número de examen y cuántos quieres, y pulsa **Generar**. **Corregir** pone nota y
  da una pista en los fallos; **Ver soluciones** enseña todo. Con el mismo número salen siempre los mismos
  ejercicios: el profesor reparte un número y el alumnado entrega el `.json` («Exportar para el profesor»), que se
  corrige en **Modo profesor** como las prácticas guiadas.
- **Prácticas**: la práctica guiada SMR (datos básicos de tu red) o la ASIR (binario, subredes, EUI-64).
- **Calculadoras**: conversor binario/decimal/hexadecimal, calculadora IPv4, VLSM e IPv6.
- **Casos prácticos**: veinte averías (diez de SMR y diez de ASIR) con los datos que verías en la realidad; eliges
  la causa y te explica por qué y cómo se arregla.
- **Exámenes tipo test**: preguntas al azar del nivel y módulo que quieras (98 en total).
- **Comandos**: equivalencias Windows / Linux / Cisco IOS; doble clic para copiar.

Nada de esto escanea ni envía nada: es cálculo local.

#### Minijuego «Carrera de paquetes» (0.8.1)

En **Aprender → Modo laboratorio**, la primera pestaña es un minijuego para practicar sin entrar todavía en el laboratorio. Pulsa **Jugar** (o la barra espaciadora). Tú eres el router: los paquetes avanzan por la cinta y tienes que mandar el marcado con ▶ por la interfaz correcta de la tabla de rutas, con las teclas **1–5** o pulsando el botón. Gana la ruta con el **prefijo más largo**; si ninguna coincide, la **ruta por defecto**. Cada 8 aciertos subes de nivel: el juego se para 1,8 segundos para avisarte, cambia la tabla (redes /24, ruta por defecto, rutas solapadas, subredes, VLSM) y los paquetes van más rápido. Tienes tres vidas; un fallo o un paquete que se escapa te quita una y te explica por qué. Tu récord se guarda en este equipo.

---

## 9. Extras

Están en **Aprender** y en **Auditoría**.

- **Modo laboratorio:**
  - una red simulada (`192.168.50.0/24`) con 7 pasos: llega un intruso, alguien suplanta al router, un conflicto
    de IP…;
  - sirve para practicar sin tocar tu red;
  - usa otra base de datos (`laboratorio.db`) y una franja amarilla avisa de que estás en él.
- **Analizar captura:** abre un archivo `.pcap` o `.pcapng` de Wireshark y te explica en español qué hay (ARP,
  DHCP, DNS, SSDP, HTTP…). Solo lee el archivo; no captura nada.
- **Modo profesor:** exporta los resultados de los alumnos con huella SHA-256, los carga de varios alumnos y saca
  estadísticas de las preguntas más falladas y un CSV.
- **Home Assistant / MQTT:**
  - publica en tu bróker el número de aparatos, los desconocidos y el estado de la conexión, con
    autodescubrimiento de Home Assistant;
  - la contraseña se guarda cifrada.
- **Ctrl+K:** búsqueda global de aparatos, IPs, MACs y funciones.

---

## 10. WifiQuién Gateway

Un programa aparte (carpeta `wifiquien_gateway/`) para un **Linux que hace de router**, por ejemplo una Raspberry Pi
con dos interfaces (una hacia el router de la operadora y otra hacia un punto de acceso wifi).

**Qué hace:**
- bloquea Internet, la red completa o pausa, por MAC (nftables);
- limita la velocidad;
- filtra dominios (dnsmasq);
- cumple los horarios y los bloqueos temporales **él solo**, aunque WifiQuién esté cerrado;
- guarda su estado y lo reaplica al reiniciarse;
- tiene una API protegida con token y MAC protegidas que nunca se pueden bloquear.

**Puesta en marcha** (resumen; detalles en [wifiquien_gateway/README.md](wifiquien_gateway/README.md)):

```sh
sudo python3 -m wifiquien_gateway check --backend nftables
sudo python3 -m wifiquien_gateway init --protect <MAC-de-tu-PC>
sudo python3 -m wifiquien_gateway serve --listen <IP-LAN-del-gateway> --lan-if br-lan
sudo python3 -m wifiquien_gateway token        # cópialo en WifiQuién → Gateway
```

Después, en WifiQuién: **Administración → Gateway → WifiQuién Gateway**, escribe la dirección y el token y pulsa
«Guardar y probar».

**Limitaciones honestas:**
- Solo controla el tráfico que **pasa por él**. Si lo instalas en un PC cualquiera, no bloquea a nadie.
- Un aparato que cambie su MAC escapa a las reglas.
- El filtro DNS no afecta a quien use otro DNS o DNS cifrado.
- **Aún no se ha probado en un Linux real**, solo en modo simulación (`--backend simulacion`).
- No lo abras nunca hacia Internet: la API va por HTTP en la red local.

---

### Consumo por aparato y panel web (0.7.0)

Si arrancas el gateway con `--lan-if`, crea una tabla aparte (`inet wifiquien_acct`) que cuenta los bytes que sube
y baja cada IP de la LAN; la IP se traduce a MAC con la tabla de vecinos del gateway. WifiQuién lo lee cada minuto
y lo enseña en **Traffic Intelligence → Consumo por aparato** (velocidad «ahora» y total de 24 h). Solo cuenta lo
que pasa por el gateway; el tráfico entre dos aparatos de la misma red no pasa por él.

El gateway sirve además un **panel web** para el móvil en `http://<IP del gateway>:8787/`. Escribe el token
(`python -m wifiquien_gateway token`) y verás el estado, el consumo, las reglas (con «Verificado» si están cargadas
en nftables) y los horarios, y podrás pausar o bloquear. La página no contiene datos ni el token; el token se
guarda solo mientras la pestaña está abierta. Como la API, no usa HTTPS: úsalo solo dentro de tu red.

### Routers con API: Fritz!Box, MikroTik y UniFi (0.7.0, experimentales)

En **Administración → Gateway**, elige el método de control de la red:

| Router | Cómo controla WifiQuién | Ámbito |
|---|---|---|
| Fritz!Box | TR-064 (`X_AVM-DE_HostFilter`), usuario del Fritz!Box con TR-064 activado | Sin Internet / pausa |
| MikroTik (RouterOS 7.1+) | API REST: regla `drop` en `/ip/firewall/filter` con comentario `wifiquien:<MAC>` | Sin Internet / pausa |
| UniFi Network | API de la controladora: `block-sta` / `unblock-sta` | Sin wifi (no afecta a un cable) |

Los tres siguen la documentación oficial y se han probado con respuestas simuladas, **no en un aparato real**: la
app lo avisa. La contraseña se guarda cifrada con DPAPI. La verificación lee el estado en el propio router.

## 11. Línea de órdenes

```powershell
py -m wifiquien scan          # escanear y listar aparatos
py -m wifiquien gui           # abrir la ventana
py -m wifiquien devices       # aparatos guardados
py -m wifiquien velocidad     # test de velocidad
py -m wifiquien cortes        # cortes de Internet y de la red
py -m wifiquien auditoria     # auditoría con puntuación
py -m wifiquien alertas       # alertas sin revisar
py -m wifiquien informe       # informe .html o .pdf
py -m wifiquien equipo        # seguridad de este equipo
py -m wifiquien calidad       # pérdida y jitter de la línea
py -m wifiquien pcap archivo.pcap   # explicar una captura
py -m wifiquien subred 192.168.1.130/26 --dividir 28   # calculadora de subredes
py -m wifiquien subred 192.168.10.0/24 --vlsm Ventas:60 Direccion:12   # reparto VLSM
py -m wifiquien --help        # todas las órdenes
```

---

## 12. Recetas

**«Quiero saber si alguien usa mi wifi sin permiso»**
1. Escanea y marca como *propio* o *de confianza* todo lo que reconozcas (ficha del aparato).
2. Activa la vigilancia en segundo plano (Configuración) y las alertas de aparato nuevo y desconocido.
3. Mira Detector de intrusos y Anomaly Detection de vez en cuando.
4. Si aparece algo que no reconoces, lo más eficaz es **cambiar la contraseña del wifi** (y desactivar WPS en el
   router).

**«Internet me va mal y quiero saber de quién es la culpa»**
1. Activa la vigilancia de la conexión y déjala un día o más.
2. Abre **Network Performance**: mira el veredicto, las incidencias (local o proveedor) y el diagnóstico.
3. Haz un test de velocidad por cable y otro por wifi.
4. Si es del proveedor, genera el **expediente para la operadora** (Velocidad y cortes) y llámales con las fechas.

**«Quiero que la tablet de los niños no tenga Internet por la noche»**
- Con un router guiado (por ejemplo, un ZTE de operadora): crea un horario en **Bloqueos programados** con ámbito «Sin wifi». WifiQuién te
  avisará para bloquearla y desbloquearla en el panel del router.
- Para que sea automático y se cumpla con la app cerrada, hace falta **WifiQuién Gateway** (u OpenWrt).

**«Quiero un informe semanal de mi red»**
- **Network Reports → Informes programados → Semanal.** Cada semana tendrás un PDF, un HTML y un CSV en la
  carpeta de informes.

**«Quiero revisar la seguridad de mi casa»**
- **Auditoría:** sigue los riesgos de más grave a menos grave; luego la lista guiada (WPS, contraseña del panel,
  firmware).

**«Quiero aprender o enseñar redes»**
- **Aprender** (fichas, test, práctica), **Modo laboratorio** y **Modo profesor**.

---

## 13. Qué es real, qué es estimación y qué no se puede saber

| Dato | Tipo |
| --- | --- |
| Aparatos, IP, MAC, fabricante, nombre | **Real** (ARP, ping, mDNS, NetBIOS, base IEEE) |
| Tipo de aparato | Deducido (se puede corregir) |
| Sistema operativo | **Estimado solo con pruebas**; si no, «Desconocido» |
| Latencia, pérdida, jitter, cortes | **Real** (ping) |
| Velocidad | **Real** (test con Cloudflare) |
| Tráfico total de Internet | **Real** si el router da contadores por UPnP |
| Tráfico por aparato | **No disponible** sin gateway |
| Aplicaciones o webs visitadas | **No disponible**: WifiQuién no lo intenta |
| Tiempo conectado y sesiones | **Estimado** a partir de los escaneos |
| Anomalías | Deducción estadística con evidencia y confianza |
| Hipótesis del diagnóstico | Deducción con confianza (no son certezas) |
| Tráfico en informes | Estimado (velocidad × tiempo) |
| Presencia de personas | Deducida, inexacta con móviles en reposo |
| Bloqueo con router guiado | Lo aplicas tú; WifiQuién lo verifica |
| Bloqueo con OpenWrt o Gateway | Real para el tráfico que pasa por ellos (sin probar aún en aparatos reales) |

La interfaz indica en cada dato si es medido, calculado o estimado.

---

## 14. Privacidad y datos

- Todo se guarda **en tu ordenador**, en SQLite (`%LOCALAPPDATA%\WifiQuien\wifiquien.db` en Windows,
  `~/.local/share/wifiquien/` en Linux). No hay servidor, cuentas ni telemetría.
- Solo se conecta a Internet en estos casos, todos a petición tuya:
  - base de fabricantes;
  - vigilancia de la conexión (ping a `1.1.1.1`);
  - test de velocidad, prueba de saturación y comparador de DNS;
  - IP pública (opcional);
  - MQTT a tu bróker;
  - gateway u OpenWrt en tu red local.
- Contraseñas y tokens (MQTT, OpenWrt, gateway): **cifrados con DPAPI**. Solo tu usuario de Windows en este equipo
  puede leerlos. Nunca en texto plano.
- La contraseña del wifi que compruebas y la del QR de invitados solo están en memoria.
- Puedes exportar o borrar tus datos en **Privacidad** y **Multi-red**.

---

## 15. Problemas frecuentes

**Windows bloquea `WifiQuien.exe`**
- El ejecutable aún no está firmado. Usa el instalador o ejecútalo con Python (`py -m wifiquien gui`).
- La firma gratuita con SignPath está explicada en [docs/DISTRIBUCION.md](docs/DISTRIBUCION.md).

**No salen todos los aparatos**
- Algunos no responden al ping cuando duermen (móviles en reposo). Escanea varias veces o activa la vigilancia.
- Los aparatos conectados a otra red (por ejemplo, la de invitados) no se ven desde la principal.

**Network Performance dice «sin datos»**
- Activa la vigilancia de la conexión y espera unos minutos. Mide cada minuto mientras la app está abierta o en la
  bandeja.

**Anomaly Detection no muestra nada**
- Necesita al menos 30 medidas de referencia. Con poco historial no marca nada a propósito.

**Traffic Intelligence no muestra el consumo total**
- Tu router no ofrece contadores por UPnP, o tiene el UPnP desactivado.

**No puedo pausar Internet de un aparato**
- Con un router guiado (como el ZTE) no se puede hacer automáticamente. Hace falta OpenWrt o WifiQuién Gateway.

**El bloqueo sale como «Sigue conectándose»**
- El filtro del router no funciona, el aparato cambió de MAC, o está conectado por cable (el filtro MAC del wifi no
  afecta al cable). Cambia la contraseña del wifi.

**El gateway dice «token no válido»**
- Copia de nuevo el token con `sudo python3 -m wifiquien_gateway token` y pégalo en Administración → Gateway.

---

Más información técnica: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) · Novedades de cada fase:
[docs/INFORME_0.6.0.md](docs/INFORME_0.6.0.md) · Distribución: [docs/DISTRIBUCION.md](docs/DISTRIBUCION.md).
