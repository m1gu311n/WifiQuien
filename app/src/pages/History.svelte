<script lang="ts">
  // Historial: actividad con filtros y exportación, y comparación de dos escaneos.
  import { api, errorText, EVENT_LABELS, type HistoryEvent } from '../lib/api'
  import { dev, when, type DiffView, type ScanInfo } from '../lib/devices'
  import { askSave } from '../lib/learn'
  import { app } from '../lib/state.svelte'
  import Btn from '../lib/ui/Btn.svelte'
  import Notice from '../lib/ui/Notice.svelte'
  import Tabs from '../lib/ui/Tabs.svelte'

  const TONE: Record<string, string> = {
    nuevo: 'text-danger',
    sale: 'text-info',
    puertos: 'text-warn',
    cambio_ip: 'text-info',
    cambio_mac: 'text-warn',
    bloqueo: 'text-danger',
    desbloqueo: 'text-accent',
  }
  const day = (d: Date) => d.toISOString().slice(0, 10)
  const monthAgo = new Date(Date.now() - 30 * 86400_000)

  let tab = $state('activity')
  let events = $state<HistoryEvent[]>([])
  let error = $state<string | null>(null)
  let note = $state<string | null>(null)
  let text = $state('')
  let kind = $state('')
  let from = $state(day(monthAgo))
  let to = $state(day(new Date()))

  let scans = $state<ScanInfo[]>([])
  let a = $state<number | null>(null)
  let b = $state<number | null>(null)
  let result = $state<DiffView | null>(null)
  let cmpNote = $state<string | null>(null)

  async function load() {
    try {
      events = await api.historyEvents(from || null, to ? `${to}T23:59:59` : null, kind || null, text)
      error = null
    } catch (e) {
      error = errorText(e)
    }
  }

  $effect(() => {
    void [text, kind, from, to, app.devices]
    load()
  })

  $effect(() => {
    void app.devices
    dev.scans().then((s) => {
      scans = s
      if (b === null || !s.some((x) => x.id === b)) b = s[0]?.id ?? null
      if (a === null || !s.some((x) => x.id === a)) a = s[1]?.id ?? s[0]?.id ?? null
    })
  })

  async function exportCsv() {
    if (!events.length) return (note = 'No hay eventos con esos filtros.')
    const path = await askSave('historial-red.csv', 'CSV', ['csv'])
    if (!path) return
    try {
      const n = await api.exportEventsCsv(events, path)
      note = `Exportados ${n} eventos.`
    } catch (e) {
      note = errorText(e)
    }
  }

  async function compare() {
    result = null
    cmpNote = null
    if (scans.length < 2 || a === null || b === null) return (cmpNote = 'Hacen falta al menos dos escaneos para comparar.')
    if (a === b) return (cmpNote = 'Has elegido el mismo escaneo dos veces.')
    const [x, y] = a < b ? [a, b] : [b, a]
    result = await dev.diff(x, y, null)
  }

  async function quick(hours: number) {
    cmpNote = null
    result = await dev.diff(null, null, hours)
    a = result.from?.id ?? a
    b = result.to?.id ?? b
    if (result.from?.id === result.to?.id) {
      result = null
      cmpNote = 'Hacen falta al menos dos escaneos para comparar.'
    }
  }

  const ipNum = (ip: string | null) => (ip ? ip.split('.').reduce((s, p) => s * 256 + Number(p), 0) : Infinity)
  const field = 'rounded-lg border border-border bg-surface px-3 py-1.5 text-[13px] focus:border-accent focus:outline-none'
</script>

<div class="mx-auto flex h-full max-w-6xl flex-col gap-4">
  <Tabs tabs={[{ id: 'activity', label: 'Actividad' }, { id: 'compare', label: 'Comparar escaneos' }]} bind:value={tab} />

  {#if tab === 'activity'}
    <div class="flex flex-wrap items-center gap-2">
      <input bind:value={text} placeholder="Buscar aparato, IP o detalle…" class="{field} min-w-56 flex-1" />
      <select bind:value={kind} class={field}>
        <option value="">Todos los eventos</option>
        {#each Object.entries(EVENT_LABELS) as [k, label] (k)}<option value={k}>{label}</option>{/each}
      </select>
      <label class="text-[12.5px] text-muted">Desde <input type="date" bind:value={from} class={field} /></label>
      <label class="text-[12.5px] text-muted">Hasta <input type="date" bind:value={to} class={field} /></label>
      <Btn onclick={exportCsv}>Exportar CSV…</Btn>
    </div>
    {#if note}<Notice level="info">{note}</Notice>{/if}
    {#if error}
      <p class="text-danger">{error}</p>
    {:else if events.length === 0}
      <Notice level="info">
        {text || kind
          ? 'No hay eventos con esos filtros.'
          : 'Todavía no hay cambios. Aparecerán a partir del segundo escaneo. Activa los avisos en Configuración para que WifiQuién vigile solo.'}
      </Notice>
    {:else}
      <section class="min-h-0 flex-1 overflow-auto rounded-xl border border-border bg-surface">
        <table class="w-full text-left text-[13px]">
          <thead class="sticky top-0 bg-surface text-[11.5px] tracking-wide text-faint uppercase">
            <tr class="border-b border-line">
              <th class="py-2.5 pr-2 pl-5 font-medium">Cuándo</th>
              <th class="px-2 font-medium">Qué pasó</th>
              <th class="px-2 font-medium">Aparato</th>
              <th class="px-2 font-medium">IP</th>
              <th class="pr-5 pl-2 font-medium">Detalle</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            {#each events as e, i (i)}
              <tr class={e.key ? 'cursor-pointer hover:bg-surface-2' : ''} ondblclick={() => e.key && app.openDevice(e.key)}>
                <td class="py-2 pr-2 pl-5 font-mono text-[12px] whitespace-nowrap text-faint">{e.at.replace('T', ' ').slice(0, 16)}</td>
                <td class="px-2 whitespace-nowrap {TONE[e.kind] ?? ''}">{EVENT_LABELS[e.kind] ?? e.kind}</td>
                <td class="max-w-56 truncate px-2">{e.key ? e.name : '—'}</td>
                <td class="px-2 font-mono text-[12px] text-muted">{e.ip ?? ''}</td>
                <td class="pr-5 pl-2 text-muted">{e.detail ?? ''}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </section>
      <p class="text-[12px] text-faint">Doble clic en una fila para abrir la ficha del aparato.</p>
    {/if}
  {:else}
    <p class="text-[13px] text-muted">Elige dos escaneos y WifiQuién te dice quién ha llegado y quién se ha ido entre medias.</p>
    <div class="flex flex-wrap items-center gap-2 text-[13px]">
      <span>Desde:</span>
      <select bind:value={a} class="{field} min-w-60">
        {#each scans as s (s.id)}<option value={s.id}>{when(s.at)} · {s.device_count} aparatos</option>{/each}
      </select>
      <span>Hasta:</span>
      <select bind:value={b} class="{field} min-w-60">
        {#each scans as s (s.id)}<option value={s.id}>{when(s.at)} · {s.device_count} aparatos</option>{/each}
      </select>
      <Btn kind="primary" onclick={compare}>Comparar</Btn>
    </div>
    <div class="flex items-center gap-1 text-[12.5px]">
      <span class="text-faint">Atajos:</span>
      <Btn small kind="ghost" onclick={() => quick(1)}>Desde hace 1 hora</Btn>
      <Btn small kind="ghost" onclick={() => quick(24)}>Desde ayer</Btn>
      <Btn small kind="ghost" onclick={() => quick(24 * 7)}>Desde hace una semana</Btn>
    </div>
    {#if cmpNote}<Notice level="info">{cmpNote}</Notice>{/if}
    {#if result}
      <div class="grid grid-cols-2 gap-4">
        {#each [['➕ Han llegado', result.added], ['➖ Se han ido', result.removed]] as const as [title, items] (title)}
          <section class="rounded-xl border border-border bg-surface px-5 py-4 text-[13px]">
            <h3 class="mb-2 font-semibold">{title} ({items.length})</h3>
            {#each [...items].sort((x, y) => ipNum(x.ip) - ipNum(y.ip)) as d (d.key)}
              <button type="button" class="block w-full truncate py-0.5 text-left hover:text-accent" onclick={() => app.openDevice(d.key)}>
                {d.icon} <b>{d.name}</b> · {d.ip ?? '—'} · <span class="text-muted">{d.vendor ?? ''}</span>
              </button>
            {:else}
              <p class="text-muted">Nadie.</p>
            {/each}
          </section>
        {/each}
      </div>
      <p class="text-[12.5px] text-muted">
        {result.stayed} aparatos siguen igual en los dos escaneos ({when(result.from?.at)} → {when(result.to?.at)}).
      </p>
    {/if}
  {/if}
</div>
