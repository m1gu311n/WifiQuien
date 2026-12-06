# Beta cerrada de WifiQuién 0.1.0

Gracias por probarla. Son dos semanas y nos ayudas muchísimo.

## Instalar

**Opción A — el .exe (lo más fácil)**

1. Descarga `WifiQuien.exe` del enlace que te hemos pasado.
2. Haz doble clic.
3. Si Windows enseña «Windows protegió su PC», pulsa **Más información → Ejecutar de todas formas**.
   Sale porque la beta todavía no está firmada; la versión de la Microsoft Store no tendrá este aviso.

> Si sale **«Una directiva de Control de aplicaciones bloqueó este archivo»**, tu Windows tiene
> activado *Control inteligente de aplicaciones*, que no deja abrir programas sin firmar.
> **No lo desactives**: es una protección de tu equipo. Usa la opción B.

**Opción B — con Python (Windows o Linux)**

```powershell
py -m pip install PySide6
py -m wifiquien gui
```

(desde la carpeta del proyecto; en Linux, `python3` en lugar de `py`)

## Qué probar

1. **Primer escaneo en casa.** ¿Salen todos tus aparatos? ¿Falta alguno que sepas que está conectado?
2. **Pon nombre** a tus dispositivos (doble clic → Renombrar).
3. **Vuelve a escanear otro día.** Si se ha conectado algo nuevo (la tele, el móvil de una visita), ¿sale como «Nuevo»?
4. **Revisa los puertos** del router y de algún otro aparato. ¿Se entiende la explicación?
5. **Revisa tu router** (pestaña «Revisión del router»). ¿Entiendes qué tienes que arreglar?
6. **Activa los avisos** en Ajustes, cierra la ventana y espera a que alguien se conecte. ¿Te llega la notificación?
7. **Haz las fichas de Aprender** y prueba los comandos. ¿Coinciden con lo que ves?
8. **Prueba en clase** (con permiso del profesor) y en otra red que sea tuya.

## Contarnos qué pasa

Abre un *issue* en GitHub (plantillas «Fallo» o «No lo entiendo») o rellena el formulario del grupo.
Nos interesa sobre todo:

- Qué falla, y si se repite.
- Qué pantalla o palabra **no entiendes**. No hay preguntas tontas: si no se entiende, es culpa nuestra.
- Qué aparato sale con el nombre o el fabricante mal.

Recuerda: escanea solo redes tuyas o con permiso de su dueño.
