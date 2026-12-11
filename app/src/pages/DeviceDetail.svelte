<script lang="ts">
  import { onMount } from 'svelte'
  import { api, errorText, type Device, type PortInfo, type TypeOption } from '../lib/api'
  import Icon from '../lib/Icon.svelte'
  import { app } from '../lib/state.svelte'

  let { device, onclose }: { device: Device; onclose: () => void } = $props()

  let types = $state<TypeOption[]>([])
  let alias = $state('')
  let ports = $state<PortInfo[] | null>(null)
  let checking = $state(false)
  let message = $state<string | null>(null)

  onMount(async () => (types = await api.deviceTypes()))

  // Al cambiar de aparato, se recarga el formulario.
  $effect(() => {
    alias = device.alias ?? ''
    ports = null
    message = null
  })

  async function save<T>(job: () => Promise<T>) {
    try {
      await job()
      await app.refresh()
    } catch (e) {
      message = errorText(e)
    }
  }

  async function checkPorts() {
    checking = true
    message = null
    try {
      ports = await api.checkPorts(device.key)
      await app.refresh()
    } catch (e) {
      message = errorText(e)
    } finally {
      checking = false
    }
  }

  const RISK: Record<string, string> = { ok: 'text-accent', ojo: 'text-warn', riesgo: 'text-danger' }
</script>

<aside class="flex w-96 shrink-0 flex-col overflow-y-auto rounded-xl border border-border bg-surface">
  <div class="flex items-start gap-3 border-b border-line px-5 py-4">
    <span class="text-3xl" aria-hidden="true">{device.icon}</span>
    <div class="min-w-0 flex-1">
      <h2 class="truncate text-[16px] font-semibold">{device.name}</h2>
      <p class="text-[12.5px] text-muted">{device.online ? 'Conectado ahora' : `Visto ${device.seen_ago}`}</p>
    </div>
    <button type="button" onclick={onclose} class="rounded-md p-1 text-faint hover:bg-surface-2 hover:text-text" aria-label="Cerrar">
      <Icon name="close" />
    </button>
  </div>

  <div class="space-y-5 px-5 py-4 text-[13px]">
    <label class="block">
      <span class="mb-1 block text-[12px] text-muted">Nombre</span>
      <div class="flex gap-2">
        <input
          bind:value={alias}
          placeholder={device.hostname ?? 'Ponle un nombre'}
          class="min-w-0 flex-1 rounded-lg border border-border bg-surface-2 px-3 py-1.5 focus:border-accent focus:outline-none"
          onkeydown={(e) => e.key === 'Enter' && save(() => api.rename(device.key, alias))}
        />
        <button
          type="button"
          class="rounded-lg border border-border px-3 hover:border-accent hover:text-accent"
          onclick={() => save(() => api.rename(device.key, alias))}>Guardar</button
        >
      </div>
    </label>

    <label class="block">
      <span class="mb-1 block text-[12px] text-muted">Tipo de aparato</span>
      <select
        class="w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5 focus:border-accent focus:outline-none"
        value={device.type_id}
        onchange={(e) => save(() => api.setType(device.key, e.currentTarget.value))}
      >
        {#each types as t (t.id)}
          <option value={t.id}>{t.icon} {t.label}</option>
        {/each}
      </select>
    </label>

    {#if !device.is_self && !device.is_gateway}
      <label class="flex items-center justify-between rounded-lg border border-border bg-surface-2 px-3 py-2">
        <span>Es un aparato conocido</span>
        <input
          type="checkbox"
          class="size-4 accent-[var(--color-accent)]"
          checked={device.known}
          onchange={(e) => save(() => api.setKnown(device.key, e.currentTarget.checked))}
        />
      </label>
    {/if}

    <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 rounded-lg border border-border bg-surface-2 px-3 py-2.5">
      <dt class="text-muted">IP</dt>
      <dd class="font-mono">{device.ip ?? '—'}</dd>
      <dt class="text-muted">MAC</dt>
      <dd class="font-mono">
        {device.mac ?? '—'}
        {#if device.private_mac}<span class="ml-1 text-[11px] text-info">privada</span>{/if}
      </dd>
      <dt class="text-muted">Fabricante</dt>
      <dd>{device.vendor ?? 'Desconocido'}</dd>
      <dt class="text-muted">Nombre en la red</dt>
      <dd class="truncate">{device.hostname ?? '—'}</dd>
      <dt class="text-muted">Primera vez</dt>
      <dd>{device.first_seen.replace('T', ' ')}</dd>
    </dl>

    <div>
      <div class="mb-2 flex items-center justify-between">
        <span class="text-[12px] text-muted">Puertos abiertos</span>
        <button
          type="button"
          disabled={checking || !device.online}
          onclick={checkPorts}
          class="rounded-lg border border-border px-3 py-1 text-[12.5px] hover:border-accent hover:text-accent disabled:opacity-50"
          >{checking ? 'Revisando…' : 'Revisar puertos'}</button
        >
      </div>
      {#if ports}
        {#if ports.length === 0}
          <p class="text-muted">No tiene ninguno de los puertos habituales abierto. Bien.</p>
        {:else}
          <ul class="space-y-2">
            {#each ports as p (p.port)}
              <li class="rounded-lg border border-border bg-surface-2 px-3 py-2">
                <div class="font-medium {RISK[p.risk]}">{p.port} · {p.service}</div>
                <div class="text-[12px] text-muted">{p.explanation}</div>
              </li>
            {/each}
          </ul>
        {/if}
      {:else if device.open_ports}
        <p class="text-muted">
          Última revisión: {device.open_ports.length ? device.open_ports.join(', ') : 'ninguno abierto'}
        </p>
      {:else}
        <p class="text-faint">Solo se revisan cuando lo pides, y únicamente en tu red.</p>
      {/if}
    </div>

    {#if message}
      <p class="rounded-lg bg-danger-soft px-3 py-2 text-danger">{message}</p>
    {/if}
  </div>
</aside>
