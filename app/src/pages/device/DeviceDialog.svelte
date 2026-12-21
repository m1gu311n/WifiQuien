<script lang="ts">
  // Ficha de un aparato (como el diálogo de la 0.9.1): resumen, puertos, historial, diagnóstico y acciones.
  import { errorText } from '../../lib/api'
  import { dev, type DeviceFull } from '../../lib/devices'
  import Icon from '../../lib/Icon.svelte'
  import { app } from '../../lib/state.svelte'
  import Tabs from '../../lib/ui/Tabs.svelte'
  import Control from './Control.svelte'
  import Actions from './Actions.svelte'
  import Diagnostics from './Diagnostics.svelte'
  import DevHistory from './DevHistory.svelte'
  import Messages from './Messages.svelte'
  import Ports from './Ports.svelte'
  import Summary from './Summary.svelte'

  let { key }: { key: string } = $props()
  let full = $state<DeviceFull | null>(null)
  let error = $state<string | null>(null)
  let tab = $state(app.deviceTab ?? 'summary')

  const TABS = [
    { id: 'summary', label: 'Resumen' },
    { id: 'ports', label: 'Puertos' },
    { id: 'history', label: 'Historial' },
    { id: 'diag', label: 'Diagnóstico' },
    { id: 'messages', label: 'Mensajes' },
    { id: 'control', label: 'Control' },
    { id: 'actions', label: 'Acciones' },
  ]

  async function load() {
    try {
      full = await dev.full(key)
      error = null
    } catch (e) {
      error = errorText(e)
    }
  }

  $effect(() => {
    void key
    load()
  })

  /** Tras un cambio: vuelve a leer la ficha y la lista de aparatos. */
  async function changed() {
    await load()
    await app.refresh()
  }

  const d = $derived(full?.device)
  const pill = $derived.by(() => {
    if (!d) return null
    if (d.is_new) return ['Nuevo', 'bg-danger-soft text-danger']
    if (d.trust || d.is_self || d.is_gateway) return ['De confianza', 'bg-accent-soft text-accent']
    if (d.known) return ['Conocido', 'bg-accent-soft text-accent']
    return ['Desconocido', 'bg-warn-soft text-warn']
  })
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && app.closeDevice()} />

<div class="fixed inset-0 z-40 flex items-center justify-center bg-black/50 p-6" role="presentation" onclick={(e) => e.target === e.currentTarget && app.closeDevice()}>
  <div class="flex h-[86vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-border bg-bg shadow-2xl" role="dialog" aria-modal="true" aria-label="Ficha del aparato">
    <header class="flex items-start gap-4 border-b border-line px-6 py-4">
      <span class="text-4xl" aria-hidden="true">{d?.icon ?? '❔'}</span>
      <div class="min-w-0 flex-1">
        <h2 class="truncate text-[18px] font-semibold">{d?.name ?? 'Cargando…'}</h2>
        {#if d}
          <p class="text-[12.5px] text-muted">{d.type_label} · {d.vendor ?? 'Fabricante desconocido'}</p>
        {/if}
      </div>
      {#if pill}<span class="rounded-full px-2.5 py-0.5 text-[12px] {pill[1]}">{pill[0]}</span>{/if}
      <button type="button" onclick={() => app.closeDevice()} class="rounded-md p-1 text-faint hover:bg-surface-2 hover:text-text" aria-label="Cerrar">
        <Icon name="close" />
      </button>
    </header>

    {#if d?.type_id === 'camara'}
      <div class="mx-6 mt-4 rounded-lg border border-warn/40 bg-warn-soft px-4 py-2.5 text-[12.5px]">
        📷 Parece una <b>cámara</b>. Mira solo las cámaras que sean tuyas o de una red en la que tengas permiso. Si no la
        reconoces, cambia la contraseña del wifi y averigua quién la puso.
      </div>
    {/if}

    <div class="px-6 pt-4"><Tabs tabs={TABS} bind:value={tab} /></div>

    <div class="min-h-0 flex-1 overflow-y-auto px-6 py-4">
      {#if error}
        <p class="rounded-lg bg-danger-soft px-3 py-2 text-[13px] text-danger">{error}</p>
      {:else if full}
        {#if tab === 'summary'}
          <Summary {full} {changed} />
        {:else if tab === 'ports'}
          <Ports {full} {changed} />
        {:else if tab === 'history'}
          <DevHistory {full} />
        {:else if tab === 'diag'}
          <Diagnostics device={full.device} />
        {:else if tab === 'messages'}
          <Messages device={full.device} />
        {:else if tab === 'control'}
          <Control device={full.device} />
        {:else}
          <Actions device={full.device} />
        {/if}
      {/if}
    </div>

    <footer class="flex justify-end border-t border-line px-6 py-3">
      <button type="button" class="rounded-lg bg-accent px-4 py-1.5 text-[13px] font-medium text-on-accent hover:bg-accent-dark" onclick={() => app.closeDevice()}>Cerrar</button>
    </footer>
  </div>
</div>
