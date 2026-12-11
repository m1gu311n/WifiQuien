<script lang="ts">
  import Icon from '../lib/Icon.svelte'
  import ScanButton from '../lib/ScanButton.svelte'
  import { app } from '../lib/state.svelte'

  const stats = $derived([
    { label: 'Conectados ahora', value: app.online.length, tone: 'text-accent' },
    { label: 'Conocidos en total', value: app.devices.length, tone: 'text-text' },
    { label: 'Sin identificar', value: app.unknown.length, tone: app.unknown.length ? 'text-warn' : 'text-text' },
    { label: 'Nuevos en el último escaneo', value: app.lastNew, tone: app.lastNew ? 'text-warn' : 'text-text' },
  ])
  const recent = $derived(app.online.slice(0, 8))
</script>

<div class="mx-auto max-w-6xl space-y-6">
  <header class="flex items-end justify-between gap-4">
    <div>
      <h1 class="text-2xl font-semibold tracking-tight">¿Quién está en tu wifi?</h1>
      <p class="mt-1 text-[13.5px] text-muted">
        {#if app.network}
          Red <span class="font-mono text-text">{app.network.network}</span> · este equipo es
          <span class="font-mono text-text">{app.network.ip}</span>
        {:else}
          Buscando tu red…
        {/if}
      </p>
    </div>
    <ScanButton />
  </header>

  {#if app.error}
    <div class="flex items-start gap-3 rounded-xl border border-danger/40 bg-danger-soft px-4 py-3 text-[13.5px]">
      <Icon name="alert" class="mt-0.5 text-danger" />
      <span>{app.error}</span>
    </div>
  {/if}

  <section class="grid grid-cols-4 gap-4">
    {#each stats as s (s.label)}
      <div class="rounded-xl border border-border bg-surface px-5 py-4">
        <div class="text-3xl font-semibold tabular-nums {s.tone}">{s.value}</div>
        <div class="mt-1 text-[12.5px] text-muted">{s.label}</div>
      </div>
    {/each}
  </section>

  {#if app.unknown.length > 0}
    <section class="flex items-center justify-between rounded-xl border border-warn/40 bg-warn-soft px-5 py-4">
      <div class="flex items-center gap-3">
        <Icon name="alert" class="text-warn" />
        <div>
          <div class="text-[14px] font-medium">
            Hay {app.unknown.length} aparato{app.unknown.length === 1 ? '' : 's'} que todavía no conoces
          </div>
          <div class="text-[12.5px] text-muted">Revísalos y márcalos como conocidos si son tuyos.</div>
        </div>
      </div>
      <button
        type="button"
        class="rounded-lg border border-warn/50 px-3 py-1.5 text-[13px] text-warn hover:bg-warn/10"
        onclick={() => app.go('devices', 'list')}>Revisar</button
      >
    </section>
  {/if}

  <section class="rounded-xl border border-border bg-surface">
    <div class="flex items-center justify-between border-b border-line px-5 py-3">
      <h2 class="text-[14px] font-semibold">Conectados ahora</h2>
      <button type="button" class="text-[12.5px] text-accent hover:underline" onclick={() => app.go('devices', 'list')}>
        Ver todos
      </button>
    </div>
    {#if recent.length === 0}
      <p class="px-5 py-8 text-center text-[13.5px] text-muted">
        {app.scanning ? 'Escaneando la red…' : 'Pulsa «Escanear ahora» para ver quién está conectado.'}
      </p>
    {:else}
      <ul class="divide-y divide-line">
        {#each recent as d (d.key)}
          <li class="flex items-center gap-3 px-5 py-2.5">
            <span class="text-xl" aria-hidden="true">{d.icon}</span>
            <div class="min-w-0 flex-1">
              <div class="truncate text-[13.5px] font-medium">
                {d.name}
                {#if d.is_new}<span class="ml-1.5 rounded bg-warn-soft px-1.5 text-[11px] text-warn">nuevo</span>{/if}
              </div>
              <div class="truncate text-[12px] text-faint">{d.type_label} · {d.vendor ?? 'Desconocido'}</div>
            </div>
            <span class="font-mono text-[12.5px] text-muted">{d.ip}</span>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
</div>
