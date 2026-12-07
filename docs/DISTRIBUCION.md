# Distribución: pruebas automáticas, firma del .exe, winget y macOS

## Pruebas automáticas (GitHub Actions)

`.github/workflows/tests.yml` ejecuta todas las pruebas en cada `push` a `main` y en cada *pull request*:

| Sistema | Estado |
| --- | --- |
| Windows (windows-latest) | Obligatorio |
| Linux (ubuntu-latest) | Obligatorio |
| macOS (macos-latest) | Experimental: si falla no bloquea |

La prueba de la interfaz se ejecuta sin pantalla (`QT_QPA_PLATFORM=offscreen`). Ninguna prueba toca la red real.

`.github/workflows/gateway-linux.yml` prueba el **WifiQuién Gateway en Linux real** cada vez que cambia el gateway:
crea tres *network namespaces* (cliente, gateway e «Internet») dentro de la máquina de GitHub, arranca el gateway
con nftables y comprueba con tráfico real (ping e iperf3) bloqueos, límite de velocidad, pausa temporal y
contadores por aparato. El resultado sale en el resumen de la ejecución. Todo queda dentro de la máquina virtual.

## Publicar una versión

`.github/workflows/release.yml` se lanza al subir una etiqueta:

```powershell
git tag v0.5.0
git push origin v0.5.0
```

Construye `WifiQuien.exe`, el instalador (`WifiQuien-<versión>-instalador.exe`, con Inno Setup en el servidor de
GitHub), el paquete de Linux (`.tar.gz`) y, de forma experimental, la app de macOS (`.zip`). Después crea un
**borrador** de versión en GitHub con los archivos y un `SHA256SUMS.txt`. Revisa el borrador y publícalo a mano.

## Firma gratuita del .exe con SignPath Foundation

Sin firma, Windows SmartScreen avisa y el *Control inteligente de aplicaciones* bloquea el programa. SignPath
Foundation firma gratis proyectos de código abierto. Requisitos que pide (comprueba las condiciones actuales en su
web antes de solicitarlo):

- El repositorio tiene que ser **público** y con licencia de código abierto aprobada por la OSI (WifiQuién usa MIT).
- El ejecutable se construye en un servidor de integración continua (GitHub Actions) a partir del código público.
- El proyecto tiene que estar mantenido y no puede incluir software malicioso ni «potencialmente no deseado».

Pasos (los tienes que hacer tú: crear cuentas y aceptar condiciones es cosa del titular del proyecto):

1. Haz público el repositorio en GitHub (Settings → General → Danger Zone → Change visibility).
2. Solicita el alta en SignPath Foundation para proyectos de código abierto desde su web y espera la aprobación.
3. En SignPath, crea el proyecto conectado a este repositorio y una política de firma (por ejemplo
   `release-signing`). Anota el identificador de la organización y los *slugs* del proyecto y de la política.
4. En GitHub → Settings → Secrets and variables → Actions:
   - **Secret** `SIGNPATH_API_TOKEN`: el token de API de SignPath.
   - **Variables** `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG` y `SIGNPATH_SIGNING_POLICY_SLUG`.
5. Sube una etiqueta `vX.Y.Z`. Con el secreto configurado, el flujo envía el .exe a SignPath, espera la firma y
   usa el .exe firmado para el instalador. Sin el secreto, publica el .exe sin firmar como hasta ahora.

El paso usa la acción oficial `signpath/github-action-submit-signing-request@v1`. Si SignPath cambia sus
parámetros, ajústalos en `release.yml` según su documentación.

Nota: aunque el .exe esté firmado, SmartScreen puede seguir avisando las primeras semanas hasta que el
certificado gane reputación.

## winget

Plantillas en `packaging/winget/` (esquema 1.6.0). Para publicar en el repositorio oficial de winget:

1. Publica la versión en GitHub (mejor con el instalador firmado).
2. Rellena en las plantillas la URL del instalador y su SHA256 (está en `SHA256SUMS.txt`).
3. Valida con `winget validate --manifest packaging\winget` y prueba con
   `winget install --manifest packaging\winget`.
4. Envía los tres archivos como *pull request* a `microsoft/winget-pkgs` en
   `manifests/w/WifiQuien/WifiQuien/<versión>/` (a mano o con la herramienta `wingetcreate`).

Cuando lo acepten, cualquiera podrá instalarlo con:

```powershell
winget install WifiQuien.WifiQuien
```

## macOS (experimental)

El código detecta macOS y usa sus órdenes (`ifconfig`, `arp -an`, `route -n get default`, `ping -W` en
milisegundos, `socketfilterfw` y `lsof`), y hay pruebas que comprueban que se entienden sus salidas. **No se ha
probado en un Mac real.** Limitaciones conocidas:

- La calidad del wifi (señal, canal, redes vecinas) no está disponible en macOS.
- El tráfico de este equipo no se mide en macOS.
- `packaging/macos/build_macos.sh` crea una `.app` sin firmar ni notarizar: macOS pedirá permiso para abrirla
  (clic derecho → Abrir). Firmar y notarizar requiere una cuenta de desarrollador de Apple (de pago).
