<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, type Device } from '../../lib/api'
  import { control, type DeviceControl, type RouterClient } from '../../lib/control'
  import Icon from '../../lib/Icon.svelte'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Modal from '../../lib/ui/Modal.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let { device }: { device: Device } = $props()
  let view = $state<DeviceControl | null>(null)
  let message = $state<[string, string] | null>(null)
  let confirming = $state(false)
  let busy = $state(false)
  let clients = $state<RouterClient[] | null>(null)

  onMount(async () => {
    try {
      view = await control.device(device.key)
    } catch (e) {
      message = ['riesgo', errorText(e)]
    }
  })

  function block() {
    app.pendingBlock = device.key
    app.closeDevice()
    app.go('control', 'access')
  }

  async function run(action: () => Promise<void>) {
    busy = true
    message = null
    try {
      await action()
    } catch (e) {
      message = ['riesgo', errorText(e)]
    } finally {
      busy = false
    }
  }

  const disconnect = () =>
    run(async () => {
      confirming = false
      const ok = await app.admin(async () => (await control.disconnect(device.key), true))
      if (ok) message = ['ok', 'Orden de desconexión enviada al router.']
    })

  const loadClients = () => run(async () => void (clients = await control.clients()))

  const PILL: Record<string, [string, string]> = {
    disponible: ['Disponible', 'bg-accent-soft text-accent'],
    guiado: ['Guiado, en el panel del router', 'bg-info-soft text-info'],
    no_disponible: ['No disponible', 'bg-surface-2 text-faint'],
  }
  const mine = $derived(clients?.find((c) => c.mac === device.mac))
</script>

<div class="space-y-4 text-[13px]">
  {#if message}<Notice level={message[0]}>{message[1]}</Notice>{/if}
  {#if view}
    <p class="text-muted">Método de control: <span class="text-text">{view.adapter.name}</span></p>
    {#if view.protected}
      <Notice level="info">Este equipo y el router están protegidos, y sin MAC conocida no se puede actuar: aquí no hay nada que bloquear.</Notice>
    {/if}
    {#each view.operations as o (o.id)}
      <section class="rounded-xl border border-border bg-surface px-5 py-4">
        <div class="flex items-center justify-between gap-4">
          <h3 class="font-semibold">{o.name}</h3>
          <span class="shrink-0 rounded-full px-2.5 py-0.5 text-[11.5px] {PILL[o.state][1]}">{PILL[o.state][0]}</span>
        </div>
        <p class="mt-1 text-muted">{o.what}</p>
        <p class="mt-1 text-[12.5px] text-faint">{o.how}</p>
        {#if o.state !== 'no_disponible' && !view.protected}
          <div class="mt-3">
            {#if o.id === 'desconexion'}
              <Btn small kind="danger" disabled={busy} onclick={() => (confirming = true)}>Desconectar ahora…</Btn>
            {:else}
              <Btn small kind="danger" onclick={block}>{o.state === 'guiado' ? 'Bloquear (guiado)…' : 'Bloquear…'}</Btn>
            {/if}
          </div>
        {/if}
      </section>
    {/each}

    <section>
      <h3 class="mb-2 font-semibold">Funciones de tu router en WifiQuién</h3>
      <ul class="space-y-1 text-[12.5px]">
        {#each view.adapter.caps as c (c.id)}
          <li class="flex items-center gap-2 {c.ok ? '' : 'text-faint'}"><Icon name={c.ok ? 'check' : 'close'} size={14} class={c.ok ? 'text-accent' : ''} />{c.label}</li>
        {/each}
      </ul>
    </section>

    {#if view.adapter.caps.find((c) => c.id === 'descubrimiento')?.ok}
      <Btn small disabled={busy} onclick={loadClients}>Ver clientes según el router</Btn>
      {#if clients}
        <Notice level={mine ? 'ok' : 'manual'}>
          {mine ? `Este aparato está conectado a ${mine.band ?? 'una red sin nombre'}.` : 'Este aparato no aparece ahora en la lista del router.'}
          <ul class="mt-2 font-mono text-[12px]">{#each clients.slice(0, 60) as c, i (i)}<li>{c.mac} · {c.ip ?? '—'} · {c.name ?? '—'} · {c.band ?? '—'}</li>{/each}</ul>
        </Notice>
      {/if}
    {/if}
    <p class="text-[12px] text-faint">Cada acción queda en el registro de Control de acceso.</p>
  {:else if !message}
    <p class="text-muted">Consultando el método de control…</p>
  {/if}
</div>

{#if confirming}
  <Modal title="Desconexión administrativa" width="max-w-md" onclose={() => (confirming = false)}>
    <p>¿Desconectar ahora <b>{device.name}</b> (<span class="font-mono">{device.mac}</span>)? No lo bloquea: puede volver a conectarse en segundos.</p>
    {#snippet footer()}
      <Btn onclick={() => (confirming = false)}>Cancelar</Btn>
      <Btn kind="danger" onclick={disconnect}>Desconectar</Btn>
    {/snippet}
  </Modal>
{/if}
