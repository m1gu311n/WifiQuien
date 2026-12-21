<script lang="ts">
  // Bienvenida del primer arranque: tema, privacidad y primer escaneo.
  import { api, guard } from './api'
  import { app } from './state.svelte'
  import { currentTheme, saveTheme, type Theme } from './theme'
  import Btn from './ui/Btn.svelte'
  import Check from './ui/Check.svelte'
  import Modal from './ui/Modal.svelte'
  import Notice from './ui/Notice.svelte'

  let { onclose }: { onclose: () => void } = $props()
  const TITLES = ['1 / 3 · Bienvenida', '2 / 3 · Tu privacidad', '3 / 3 · Primer escaneo']
  let step = $state(0)
  let theme = $state<Theme>(currentTheme())
  let monitor = $state(false)
  let alerts = $state(false)
  let ip = $state(false)

  /** Cerrar sin terminar no activa nada ni vuelve a preguntar. */
  async function skip() {
    await api.setSetting('notice_shown', '1')
    onclose()
  }
  async function finish(lab: boolean) {
    const g = await guard.settings()
    await guard.setSettings({ ...g, watching: alerts })
    await api.setSetting('monitor', monitor ? '1' : '0')
    await api.setSetting('public_ip_check', ip ? '1' : '0')
    await api.setSetting('wizard_done', '1')
    await skip()
    await (lab ? app.enterLab() : app.scan())
  }
</script>

<Modal title={TITLES[step]} onclose={skip}>
  {#if step === 0}
    <p>WifiQuién te enseña qué aparatos hay en tu red, si tu conexión va bien y si tu wifi es seguro. Es una herramienta para mirar tu propia red, no para entrar en otras.</p>
    <label class="flex items-center gap-3">Tema
      <select bind:value={theme} onchange={() => saveTheme(theme)} class="rounded-lg border border-border bg-surface-2 px-3 py-1.5"><option value="claro">Claro</option><option value="oscuro">Oscuro</option></select>
    </label>
  {:else if step === 1}
    <Notice level="ok">Todo se guarda solo en este ordenador: sin cuentas, sin servidor y sin telemetría. Estas opciones empiezan apagadas.</Notice>
    <Check bind:checked={alerts}>Avisarme de aparatos nuevos en segundo plano (no sale de tu red)</Check>
    <Check bind:checked={monitor}>Vigilar la conexión cada minuto (ping a 1.1.1.1, de Cloudflare)</Check>
    <Check bind:checked={ip}>Avisarme si cambia mi IP pública (consulta a Cloudflare cada 30 minutos)</Check>
    <p class="text-muted">Puedes cambiarlo cuando quieras en Configuración.</p>
  {:else}
    <p>Al pulsar «Empezar», WifiQuién pregunta a cada dirección de tu red local quién es (ARP y ping). Tarda unos segundos.</p>
    <p class="text-muted">Lo que encuentre ahora es el punto de partida: después te avisará de lo nuevo. Con Ctrl+K puedes buscar un aparato, una página o una acción.</p>
    <p class="text-muted">¿No estás en tu red? <button type="button" class="text-accent underline" onclick={() => finish(true)}>Prueba antes con una red inventada</button>.</p>
  {/if}
  {#snippet footer()}
    {#if step > 0}<Btn onclick={() => step--}>Anterior</Btn>{/if}
    {#if step < 2}<Btn kind="primary" onclick={() => step++}>Siguiente</Btn>{:else}<Btn kind="primary" onclick={() => finish(false)}>Empezar</Btn>{/if}
  {/snippet}
</Modal>
