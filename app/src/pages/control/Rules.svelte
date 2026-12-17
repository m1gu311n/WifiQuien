<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { errorText, onEvent } from '../../lib/api'
  import { actionable, control, RULE_TONE, type ControlView } from '../../lib/control'
  import { when } from '../../lib/devices'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Modal from '../../lib/ui/Modal.svelte'
  import Notice from '../../lib/ui/Notice.svelte'
  import BlockDialog from './BlockDialog.svelte'

  let view = $state<ControlView | null>(null)
  let error = $state<string | null>(null)
  let message = $state<string | null>(null)
  let pausing = $state(false)
  let limiting = $state(false)
  let key = $state('')
  let kbit = $state(2000)
  let busy = $state(false)
  let off: (() => void) | undefined

  async function load() {
    try {
      view = await control.view()
    } catch (e) {
      error = errorText(e)
    }
  }
  onMount(async () => {
    off = await onEvent('control-changed', load)
    await load()
  })
  onDestroy(() => off?.())

  async function run(action: () => Promise<string | undefined>) {
    busy = true
    error = message = null
    try {
      message = (await action()) ?? null
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
      await load()
    }
  }

  const check = () =>
    run(async () => {
      const n = await control.verify()
      return n ? `${n === 1 ? 'Ha cambiado el estado de 1 regla' : `Ha cambiado el estado de ${n} reglas`}.` : 'Comprobado: ninguna regla ha cambiado de estado.'
    })

  const limit = (value: number | null) =>
    run(async () => {
      limiting = false
      const r = await app.admin(async () => (await control.limit(key, value), true))
      return r ? (value ? `Límite de ${value.toLocaleString('es-ES')} kbit/s aplicado.` : 'Límite quitado.') : undefined
    })

  const can = (cap: string) => !!view?.adapter.caps.find((c) => c.id === cap)?.ok
  const canPause = $derived(!!view?.adapter.scopes.some((s) => s.id === 'pausa'))
  const list = $derived(actionable(app.devices))
</script>

<div class="mx-auto max-w-6xl space-y-5">
  <div class="flex items-start justify-between gap-6">
    <p class="text-[13px] text-muted">
      Bloqueos y pausas de cada aparato, con su ámbito real y su estado comprobado. Pulsar un botón no significa que esté
      bloqueado: mira la columna Estado.
    </p>
    <div class="flex shrink-0 gap-2">
      <Btn kind="primary" disabled={!canPause} onclick={() => (pausing = true)}>Pausar Internet…</Btn>
      <Btn disabled={!can('limite_velocidad')} onclick={() => (limiting = true)}>Limitar velocidad…</Btn>
      <Btn disabled={busy} onclick={check}>Comprobar ahora</Btn>
    </div>
  </div>

  {#if error}<Notice level="riesgo">{error}</Notice>{/if}
  {#if message}<Notice level="info">{message}</Notice>{/if}

  {#if view && !canPause}
    <Notice level="manual">
      Tu método de control actual no puede pausar Internet de un aparato ni limitar su velocidad. Para pausar hace falta
      WifiQuién Gateway, OpenWrt, Fritz!Box o MikroTik; para limitar la velocidad, WifiQuién Gateway.
      <div class="mt-2"><Btn small onclick={() => app.go('router', 'gateway')}>Elegir método de control</Btn></div>
    </Notice>
  {/if}

  {#if view}
    <Card pad={false}>
      {#if view.rules.length === 0}
        <p class="px-5 py-8 text-center text-[13px] text-muted">No hay ninguna regla.</p>
      {:else}
        <table class="w-full text-left text-[13px]">
          <thead class="text-[11.5px] text-faint uppercase">
            <tr class="border-b border-line">
              {#each ['Aparato', 'Ámbito', 'Método', 'Estado', 'Caduca', 'Actualizado'] as h (h)}<th class="px-5 py-2.5 font-medium">{h}</th>{/each}
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            {#each view.rules as r (r.mac)}
              <tr>
                <td class="px-5 py-2.5">{r.name ?? 'Sin nombre'}<div class="font-mono text-[11.5px] text-faint">{r.mac}</div></td>
                <td class="px-5 text-[12.5px]">{r.scope_label}</td>
                <td class="px-5 text-[12.5px] text-muted">{r.backend ?? 'Guiado'}</td>
                <td class="px-5 {RULE_TONE[r.status]}">{r.status_label}</td>
                <td class="px-5 whitespace-nowrap">{when(r.expires_at)}</td>
                <td class="px-5 whitespace-nowrap text-muted">{when(r.updated_at)}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/if}
    </Card>
  {/if}

  <Notice level="info">
    <b>Pendiente</b>: registrado, falta aplicarlo. <b>Aplicado</b>: el router o gateway lo aceptó. <b>Verificado</b>: la regla está
    cargada o el aparato dejó de aparecer. <b>Fallido</b>: no se aplicó. <b>Sigue conectándose</b>: se aplicó, pero el aparato ha
    vuelto. Para quitar un bloqueo, usa la pestaña Control de acceso.
  </Notice>
</div>

{#if pausing}
  <BlockDialog
    pause
    onclose={() => (pausing = false)}
    ondone={(s) => {
      pausing = false
      message = s === 'fallido' ? 'El router no ha aplicado la pausa. Mira el registro en Control de acceso.' : 'Pausa aplicada.'
      load()
    }}
  />
{/if}

{#if limiting}
  <Modal title="Limitar velocidad" subtitle="Lo aplica WifiQuién Gateway al tráfico que pasa por él." width="max-w-lg" onclose={() => (limiting = false)}>
    <label class="block space-y-1">
      <span class="text-muted">Aparato</span>
      <select bind:value={key} class="w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5">
        <option value="" disabled>Elige un aparato</option>
        {#each list as d (d.key)}<option value={d.key}>{d.name} · {d.ip ?? 'sin IP'} · {d.mac}</option>{/each}
      </select>
    </label>
    <label class="flex items-center gap-2">
      Límite <input type="number" min="64" max="1000000" step="100" bind:value={kbit} class="w-32 rounded-lg border border-border bg-surface-2 px-3 py-1.5" /> kbit/s
    </label>
    {#snippet footer()}
      <Btn onclick={() => (limiting = false)}>Cancelar</Btn>
      <Btn disabled={!key} onclick={() => limit(null)}>Quitar límite</Btn>
      <Btn kind="primary" disabled={!key || !(kbit >= 64 && kbit <= 1000000)} onclick={() => limit(Math.round(kbit))}>Aplicar límite</Btn>
    {/snippet}
  </Modal>
{/if}
