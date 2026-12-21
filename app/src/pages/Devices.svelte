<script lang="ts">
  import { saveNetworkReport } from '../lib/report'
  import { api, errorText, type Device } from '../lib/api'
  import { dev, type Reservations } from '../lib/devices'
  import Icon from '../lib/Icon.svelte'
  import { askSave } from '../lib/learn'
  import ScanButton from '../lib/ScanButton.svelte'
  import { app } from '../lib/state.svelte'
  import Btn from '../lib/ui/Btn.svelte'
  import Notice from '../lib/ui/Notice.svelte'
  import ReservationsDialog from './device/ReservationsDialog.svelte'

  const trusted = (d: Device) => !!d.trust || d.is_self || d.is_gateway
  const FILTERS: [string, string, (d: Device) => boolean][] = [
    ['all', 'Todos', () => true],
    ['active', 'Activos', (d) => d.online],
    ['inactive', 'Inactivos', (d) => !d.online],
    ['new', 'Nuevos', (d) => d.is_new],
    ['unknown', 'Sin identificar', (d) => !d.known && !d.is_self && !d.is_gateway],
    ['known', 'Conocidos', (d) => d.known],
    ['trusted', 'De confianza', trusted],
    ['untrusted', 'Sin confianza', (d) => !trusted(d)],
    ['camera', 'Cámaras', (d) => d.type_id === 'camara'],
    ['watch', 'Vigilados (presencia)', (d) => d.watch],
  ]
  const ipNum = (ip: string | null) => (ip ? ip.split('.').reduce((a, p) => a * 256 + Number(p), 0) : Infinity)

  type Col = { id: string; label: string; key: (d: Device) => string | number }
  const COLS: Col[] = [
    { id: 'name', label: 'Aparato', key: (d) => d.name.toLowerCase() },
    { id: 'state', label: 'Estado', key: (d) => stateOf(d)[2] },
    { id: 'ip', label: 'IP', key: (d) => ipNum(d.ip) },
    { id: 'mac', label: 'MAC', key: (d) => d.mac ?? '' },
    { id: 'vendor', label: 'Fabricante', key: (d) => (d.vendor ?? '').toLowerCase() },
    { id: 'tags', label: 'Etiquetas', key: (d) => [...d.tags, d.room ?? ''].join(' ').toLowerCase() },
    { id: 'trust', label: 'Confianza', key: (d) => trustOf(d)[0] },
    { id: 'first', label: 'Primera vez', key: (d) => d.first_seen },
    // lo visto más recientemente, primero
    { id: 'seen', label: 'Visto', key: (d) => (d.online ? 0 : 1e15 - Number(d.last_seen.replace(/\D/g, '').slice(0, 14))) },
  ]

  let query = $state('')
  let filter = $state('all')
  let room = $state('')
  let offline = $state(true)
  let sort = $state<{ id: string; dir: 1 | -1 } | null>(null)
  let menu = $state<{ d: Device; x: number; y: number } | null>(null)
  let reservations = $state<Reservations | null>(null)
  let note = $state<[string, string] | null>(null)

  function trustOf(d: Device): [string, string] {
    if (d.trust === 'propio' || d.is_self || d.is_gateway) return ['Propio', 'text-accent']
    if (d.trust === 'confianza') return ['De confianza', 'text-accent']
    return d.known ? ['Conocido', ''] : ['Desconocido', 'text-warn']
  }
  function stateOf(d: Device): [string, string, number] {
    if (d.is_new) return ['Nuevo', 'text-danger', 0]
    if (!d.online) return ['Inactivo', 'text-faint', 3]
    const named = d.alias || d.hostname || (d.vendor && d.vendor !== 'Desconocido')
    return named ? ['Activo', 'text-accent', 2] : ['No identificado', 'text-warn', 1]
  }

  const rooms = $derived([...new Set(app.devices.map((d) => d.room).filter((r): r is string => !!r))].sort())
  const pool = $derived(offline || filter === 'inactive' ? app.devices : app.devices.filter((d) => d.online))
  const shown = $derived.by(() => {
    const q = query.trim().toLowerCase()
    const test = FILTERS.find((f) => f[0] === filter)![2]
    const list = pool.filter((d) => {
      if (!test(d) || (room && rooms.includes(room) && d.room !== room)) return false
      return !q || [d.name, d.ip, d.mac, d.vendor, d.hostname, d.type_label, d.notes, d.room, ...d.tags].some((v) => v?.toLowerCase().includes(q))
    })
    const col = COLS.find((c) => c.id === sort?.id)
    if (!col || !sort) return list.sort((a, b) => Number(b.online) - Number(a.online) || ipNum(a.ip) - ipNum(b.ip))
    const dir = sort.dir
    return list.sort((a, b) => {
      const [x, y] = [col.key(a), col.key(b)]
      return dir * (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y)))
    })
  })

  function sortBy(id: string) {
    if (sort?.id !== id) sort = { id, dir: 1 }
    else sort = sort.dir === 1 ? { id, dir: -1 } : null
  }

  async function act(job: () => Promise<unknown>) {
    menu = null
    try {
      await job()
      await app.refresh()
    } catch (e) {
      note = ['riesgo', errorText(e)]
    }
  }

  const items = $derived.by((): [string, () => void][] => {
    if (!menu) return []
    const d = menu.d
    const fixed = d.is_self || d.is_gateway
    const out: [string, () => void][] = [['Abrir ficha', () => app.openDevice(d.key)]]
    if (!fixed) {
      out.push(['Marcar como propio', () => act(() => dev.update(d.key, 'trust', 'propio'))])
      out.push(['Marcar como de confianza', () => act(() => dev.update(d.key, 'trust', 'confianza'))])
      if (d.trust) out.push(['Quitar confianza', () => act(() => dev.update(d.key, 'trust', ''))])
      out.push([d.known ? 'Marcar como desconocido' : 'Marcar como conocido', () => act(() => api.setKnown(d.key, !d.known))])
    }
    if (d.ip) out.push(['Copiar IP', () => navigator.clipboard.writeText(d.ip!)])
    if (d.mac) out.push(['Copiar MAC', () => navigator.clipboard.writeText(d.mac!)])
    out.push(['Diagnóstico (ping, traceroute…)', () => app.openDevice(d.key, 'diag')])
    if (!fixed && d.mac) {
      out.push(['Bloquear…', () => {
        app.pendingBlock = d.key
        app.go('control', 'access')
      }])
    }
    return out
  })

  function openMenu(e: MouseEvent, d: Device) {
    e.preventDefault()
    menu = { d, x: Math.min(e.clientX, window.innerWidth - 270), y: Math.min(e.clientY, window.innerHeight - 340) }
  }

  async function exportCsv() {
    const path = await askSave('dispositivos.csv', 'CSV', ['csv'])
    if (!path) return
    try {
      note = ['ok', `Exportados ${await dev.exportCsv(path)} aparatos.`]
    } catch (e) {
      note = ['riesgo', errorText(e)]
    }
  }
  async function saveReport(ext: 'pdf' | 'html') {
    try {
      const path = await saveNetworkReport(ext)
      if (path) note = ['ok', `Informe guardado en ${path}`]
    } catch (e) {
      note = ['riesgo', errorText(e)]
    }
  }
  async function openReservations() {
    try {
      reservations = await dev.reservations()
    } catch (e) {
      note = ['riesgo', errorText(e)]
    }
  }

  const field = 'rounded-lg border border-border bg-surface px-3 py-2 text-[13px] focus:border-accent focus:outline-none'
</script>

<svelte:window onclick={() => (menu = null)} onkeydown={(e) => e.key === 'Escape' && (menu = null)} />

<div class="mx-auto flex h-full max-w-7xl flex-col gap-3">
  <header class="flex flex-wrap items-center gap-2">
    <div class="relative min-w-64 flex-1">
      <Icon name="search" class="absolute top-1/2 left-3 -translate-y-1/2 text-faint" size={16} />
      <input bind:value={query} placeholder="Buscar por nombre, IP, MAC, fabricante o notas" class="{field} w-full pl-9 placeholder:text-faint" />
    </div>
    <Btn onclick={() => saveReport('pdf')}>Informe PDF…</Btn>
    <Btn onclick={() => saveReport('html')}>Informe HTML…</Btn>
    <Btn onclick={exportCsv}>Exportar CSV…</Btn>
    <Btn onclick={openReservations}>Reservar IP</Btn>
    <ScanButton />
  </header>
  <div class="flex flex-wrap items-center gap-3 text-[13px]">
    <select bind:value={filter} class={field} aria-label="Filtro">
      {#each FILTERS as [id, label] (id)}<option value={id}>{label}</option>{/each}
    </select>
    {#if rooms.length}
      <select bind:value={room} class={field} aria-label="Habitación">
        <option value="">Todas las habitaciones</option>
        {#each rooms as r (r)}<option value={r}>{r}</option>{/each}
      </select>
    {/if}
    <label class="flex items-center gap-2">
      <input type="checkbox" class="size-4 accent-[var(--color-accent)]" bind:checked={offline} /> Incluir desconectados
    </label>
    <span class="ml-auto text-muted">{shown.length === pool.length ? `${pool.length} aparatos` : `${shown.length} de ${pool.length}`}</span>
  </div>
  {#if note}<Notice level={note[0]}>{note[1]}</Notice>{/if}

  <section class="min-h-0 flex-1 overflow-auto rounded-xl border border-border bg-surface">
    <table class="w-full text-left text-[13px]">
      <thead class="sticky top-0 z-10 bg-surface text-[11.5px] tracking-wide text-faint">
        <tr class="border-b border-line">
          {#each COLS as c (c.id)}
            <th class="px-2 py-2.5 font-medium whitespace-nowrap first:pl-5 last:pr-5 {c.id === 'first' ? 'max-[1500px]:hidden' : ''}" aria-sort={sort?.id === c.id ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'}>
              <button type="button" class="uppercase hover:text-text" onclick={() => sortBy(c.id)}>
                {c.label}{sort?.id === c.id ? (sort.dir === 1 ? ' ▲' : ' ▼') : ''}
              </button>
            </th>
          {/each}
        </tr>
      </thead>
      <tbody class="divide-y divide-line">
        {#each shown as d (d.key)}
          {@const [trust, trustTone] = trustOf(d)}
          {@const [state, stateTone] = stateOf(d)}
          <tr class="cursor-pointer hover:bg-surface-2 {d.online ? '' : 'text-faint'}" title={d.notes ?? ''} onclick={() => app.openDevice(d.key)} oncontextmenu={(e) => openMenu(e, d)}>
            <td class="max-w-60 py-2 pr-2 pl-5">
              <div class="flex items-center gap-3">
                <span class="text-lg" aria-hidden="true">{d.icon}</span>
                <div class="min-w-0">
                  <div class="truncate font-medium">{d.name}{d.watch ? ' 👁' : ''}</div>
                  <div class="text-[11.5px] text-faint">{d.type_label}{d.is_self ? ' · este equipo' : ''}</div>
                </div>
              </div>
            </td>
            <td class="px-2 whitespace-nowrap {stateTone}">● {state}</td>
            <td class="px-2 font-mono text-[12px]">{d.ip ?? '—'}</td>
            <td class="px-2 font-mono text-[12px] whitespace-nowrap">{d.mac ?? '—'}</td>
            <td class="max-w-44 truncate px-2">{d.vendor ?? 'Desconocido'}</td>
            <td class="max-w-36 truncate px-2">{[d.tags.join(', '), d.room].filter(Boolean).join(' · ')}</td>
            <td class="px-2 whitespace-nowrap {trustTone}">{trust}</td>
            <td class="px-2 whitespace-nowrap max-[1500px]:hidden">{d.first_seen.slice(0, 10)}</td>
            <td class="pr-5 pl-2 whitespace-nowrap">{d.online ? 'ahora' : d.seen_ago}</td>
          </tr>
        {:else}
          <tr>
            <td colspan={COLS.length} class="px-5 py-10 text-center text-muted">
              {app.devices.length ? 'Ningún aparato coincide con la búsqueda.' : 'Todavía no hay aparatos: escanea la red.'}
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
  </section>
</div>

{#if menu}
  <div class="fixed z-30 w-64 rounded-lg border border-border bg-surface py-1 text-[13px] shadow-2xl" style="left:{menu.x}px; top:{menu.y}px" role="menu">
    {#each items as [label, run] (label)}
      <button type="button" role="menuitem" class="block w-full px-4 py-1.5 text-left hover:bg-surface-2" onclick={run}>{label}</button>
    {/each}
  </div>
{/if}
{#if reservations}<ReservationsDialog data={reservations} onclose={() => (reservations = null)} />{/if}
