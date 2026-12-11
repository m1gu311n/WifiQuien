<script lang="ts">
  import Icon from '../lib/Icon.svelte'
  import ScanButton from '../lib/ScanButton.svelte'
  import { app } from '../lib/state.svelte'
  import DeviceDetail from './DeviceDetail.svelte'

  type Filter = 'all' | 'online' | 'unknown' | 'new'
  let query = $state('')
  let filter = $state<Filter>('all')
  let selected = $state<string | null>(null)

  const filters: { id: Filter; label: string }[] = [
    { id: 'all', label: 'Todos' },
    { id: 'online', label: 'Conectados' },
    { id: 'unknown', label: 'Sin identificar' },
    { id: 'new', label: 'Nuevos' },
  ]

  const ipNum = (ip: string | null) => (ip ? ip.split('.').reduce((a, p) => a * 256 + Number(p), 0) : Infinity)

  const shown = $derived.by(() => {
    const q = query.trim().toLowerCase()
    return app.devices
      .filter((d) => {
        if (filter === 'online' && !d.online) return false
        if (filter === 'unknown' && (d.known || d.is_self || d.is_gateway)) return false
        if (filter === 'new' && !d.is_new) return false
        if (!q) return true
        return [d.name, d.ip, d.mac, d.vendor, d.hostname, d.type_label].some((v) => v?.toLowerCase().includes(q))
      })
      .sort((a, b) => Number(b.online) - Number(a.online) || ipNum(a.ip) - ipNum(b.ip))
  })
  const current = $derived(app.devices.find((d) => d.key === selected) ?? null)
</script>

<div class="mx-auto flex h-full max-w-6xl flex-col gap-4">
  <header class="flex items-center justify-between gap-4">
    <div class="relative w-80">
      <Icon name="search" class="absolute top-1/2 left-3 -translate-y-1/2 text-faint" size={16} />
      <input
        bind:value={query}
        placeholder="Buscar por nombre, IP, MAC o fabricante"
        class="w-full rounded-lg border border-border bg-surface py-2 pr-3 pl-9 text-[13.5px] placeholder:text-faint focus:border-accent focus:outline-none"
      />
    </div>
    <div class="flex items-center gap-3">
      <div class="flex rounded-lg border border-border bg-surface p-0.5">
        {#each filters as f (f.id)}
          <button
            type="button"
            onclick={() => (filter = f.id)}
            class="rounded-md px-3 py-1.5 text-[12.5px] {filter === f.id ? 'bg-accent-soft text-accent' : 'text-muted hover:text-text'}"
            >{f.label}</button
          >
        {/each}
      </div>
      <ScanButton />
    </div>
  </header>

  <div class="flex min-h-0 flex-1 gap-4">
    <section class="min-h-0 flex-1 overflow-auto rounded-xl border border-border bg-surface">
      <table class="w-full text-left text-[13px]">
        <thead class="sticky top-0 bg-surface text-[11.5px] tracking-wide text-faint uppercase">
          <tr class="border-b border-line">
            <th class="py-2.5 pr-2 pl-5 font-medium">Aparato</th>
            <th class="px-2 font-medium">IP</th>
            <th class="px-2 font-medium">Fabricante</th>
            <th class="px-2 font-medium">Visto</th>
            <th class="pr-5 pl-2 font-medium">Estado</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-line">
          {#each shown as d (d.key)}
            <tr
              class="cursor-pointer {selected === d.key ? 'bg-accent-soft/60' : 'hover:bg-surface-2'}"
              onclick={() => (selected = d.key)}
            >
              <td class="py-2.5 pr-2 pl-5">
                <div class="flex items-center gap-3">
                  <span class="text-lg" aria-hidden="true">{d.icon}</span>
                  <div class="min-w-0">
                    <div class="truncate font-medium {d.online ? '' : 'text-muted'}">
                      {d.name}
                      {#if d.is_new}<span class="ml-1 rounded bg-warn-soft px-1.5 text-[11px] text-warn">nuevo</span>{/if}
                    </div>
                    <div class="text-[11.5px] text-faint">{d.type_label}</div>
                  </div>
                </div>
              </td>
              <td class="px-2 font-mono text-[12.5px] text-muted">{d.ip ?? '—'}</td>
              <td class="max-w-56 truncate px-2 text-muted">{d.vendor ?? 'Desconocido'}</td>
              <td class="px-2 whitespace-nowrap text-muted">{d.online ? 'ahora' : d.seen_ago}</td>
              <td class="pr-5 pl-2">
                {#if d.is_self}
                  <span class="text-[12px] text-info">Este equipo</span>
                {:else if d.is_gateway}
                  <span class="text-[12px] text-info">Router</span>
                {:else if d.known}
                  <span class="text-[12px] text-accent">Conocido</span>
                {:else}
                  <span class="text-[12px] text-warn">Sin identificar</span>
                {/if}
              </td>
            </tr>
          {:else}
            <tr>
              <td colspan="5" class="px-5 py-10 text-center text-muted">
                {app.devices.length ? 'Ningún aparato coincide con la búsqueda.' : 'Todavía no hay aparatos: escanea la red.'}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </section>

    {#if current}
      <DeviceDetail device={current} onclose={() => (selected = null)} />
    {/if}
  </div>
</div>
