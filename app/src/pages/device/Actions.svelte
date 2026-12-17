<script lang="ts">
  import { errorText, type Device } from '../../lib/api'
  import { dev } from '../../lib/devices'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let { device }: { device: Device } = $props()
  let message = $state<[string, string] | null>(null)

  async function wake() {
    try {
      await dev.wake(device.key)
      message = [
        'ok',
        'Paquete de encendido enviado. Si el equipo tiene Wake-on-LAN activado y va por cable, debería encenderse en unos segundos.',
      ]
    } catch (e) {
      message = ['riesgo', errorText(e)]
    }
  }

  const blockable = $derived(!!device.mac && !device.is_self && !device.is_gateway)

  function block() {
    app.closeDevice()
    app.go('control', 'access')
    app.pendingBlock = device.key
  }
</script>

<div class="space-y-6 text-[13px]">
  <section class="space-y-2">
    <h3 class="font-semibold">Encender a distancia (Wake-on-LAN)</h3>
    <p class="text-muted">
      Envía un «paquete mágico» para encender este equipo. Solo funciona si lo tiene activado en la BIOS y en la tarjeta
      de red, y casi siempre solo por cable.
    </p>
    <Btn onclick={wake} disabled={!device.mac || app.lab}>Despertar este equipo</Btn>
    {#if message}<Notice level={message[0]}>{message[1]}</Notice>{/if}
  </section>

  <section class="space-y-2">
    <h3 class="font-semibold">Si no reconoces este aparato</h3>
    <ol class="list-decimal space-y-1 pl-5">
      <li>Cambia la contraseña del wifi en el panel del router (y usa WPA2 o WPA3).</li>
      <li>Vuelve a conectar tus aparatos con la contraseña nueva.</li>
      <li>
        Si tu router lo permite, bloquea su MAC con el filtro del router: WifiQuién te guía y comprueba después si ha
        funcionado.
      </li>
    </ol>
    <p class="text-muted">WifiQuién no expulsa aparatos con trucos de red: eso se hace desde tu router.</p>
    <Btn kind="danger" onclick={block} disabled={!blockable}>Bloquear este aparato…</Btn>
    {#if device.is_self || device.is_gateway}
      <p class="text-[12px] text-faint">Este equipo y el router están protegidos contra bloqueos.</p>
    {/if}
  </section>
</div>
