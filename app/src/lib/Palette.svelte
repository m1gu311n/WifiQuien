<script lang="ts">
  // Ctrl+K: busca páginas, acciones y aparatos sin fijarse en los acentos.
  import { errorText } from './api'
  import { saveNetworkReport } from './report'
  import { NAV } from './nav'
  import { app } from './state.svelte'
  import { currentTheme, saveTheme } from './theme'

  let { onclose }: { onclose: () => void } = $props()
  interface Entry { title: string; extra: string; kind: string; run: () => unknown }

  const fold = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
  const go = (page: string, tab?: string) => () => app.go(page, tab ?? null)
  const entries: Entry[] = [
    ...NAV.flatMap((s) => s.items).flatMap((i) =>
      (i.tabs ?? [{ id: '', label: i.label }]).map((t) => ({
        title: t.label,
        extra: i.tabs && t.label !== i.label ? i.label : '',
        kind: 'Página',
        run: go(i.id, t.id || undefined),
      })),
    ),
    ...(
      [
        ['Escanear ahora', () => app.scan()],
        ['Cambiar tema claro u oscuro', () => saveTheme(currentTheme() === 'claro' ? 'oscuro' : 'claro')],
        ['Guardar informe de la red (PDF)', () => saveNetworkReport('pdf')],
        ['Hacer test de velocidad', go('connection', 'speed')],
        ['Expediente para la operadora', go('connection', 'speed')],
        ['Código QR para invitados', go('wifi', 'quality')],
        ['Auditoría de seguridad', go('audit', 'audit')],
        ['Exportar lista de aparatos (CSV)', go('devices', 'list')],
        ['Reservar IP en el router', go('devices', 'list')],
        ['Modo laboratorio', go('learn', 'lab')],
        ['Analizar una captura (.pcap)', go('learn', 'lab')],
      ] as [string, () => unknown][]
    ).map(([title, run]) => ({ title, extra: '', kind: 'Acción', run })),
    ...app.devices.map((d) => ({
      title: d.name,
      extra: [d.ip, d.mac, d.vendor, d.owner].filter(Boolean).join(' · '),
      kind: 'Aparato',
      run: () => app.openDevice(d.key),
    })),
  ]
  let query = $state('')
  let index = $state(0)
  let list = $state<HTMLUListElement>()

  const found = $derived.by(() => {
    const words = fold(query).split(/\s+/).filter(Boolean)
    return entries.filter((e) => {
      const hay = fold(`${e.title} ${e.extra} ${e.kind}`)
      return words.every((w) => hay.includes(w))
    }).slice(0, 60)
  })

  async function open(e: Entry | undefined) {
    if (!e) return
    onclose()
    try {
      await e.run()
    } catch (x) {
      app.error = errorText(x)
    }
  }
  function key(e: KeyboardEvent) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      index = Math.max(0, Math.min(found.length - 1, index + (e.key === 'ArrowDown' ? 1 : -1)))
      list?.children[index]?.scrollIntoView({ block: 'nearest' })
    } else if (e.key === 'Enter') {
      e.preventDefault()
      open(found[index])
    } else if (e.key === 'Escape') {
      e.stopPropagation()
      onclose()
    }
  }
</script>

<div class="fixed inset-0 z-50 flex items-start justify-center bg-black/50 p-6 pt-[12vh]" role="presentation" onclick={(e) => e.target === e.currentTarget && onclose()}>
  <div class="w-full max-w-xl overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl" role="dialog" aria-modal="true" aria-label="Buscar">
    <!-- svelte-ignore a11y_autofocus -->
    <input bind:value={query} oninput={() => (index = 0)} onkeydown={key} autofocus placeholder="Busca un aparato (nombre, IP, MAC), una página o una acción…" class="w-full border-b border-line bg-transparent px-5 py-3.5 text-[14px] outline-none placeholder:text-faint" />
    <ul bind:this={list} class="max-h-[46vh] overflow-y-auto p-1.5">
      {#each found as e, i (i)}
        <li>
          <button type="button" tabindex="-1" onclick={() => open(e)} onmousemove={() => (index = i)} class="flex w-full items-center gap-3 rounded-lg px-3.5 py-2 text-left text-[13px] {i === index ? 'bg-accent-soft' : ''}">
            <span class="min-w-0 flex-1 truncate">{e.title}{#if e.extra}<span class="ml-2 text-[12px] text-muted">{e.extra}</span>{/if}</span>
            <span class="text-[11.5px] text-faint">{e.kind}</span>
          </button>
        </li>
      {:else}<li class="px-4 py-6 text-center text-[13px] text-muted">Nada coincide con «{query}».</li>{/each}
    </ul>
    <p class="border-t border-line px-5 py-2 text-[11.5px] text-faint">Intro para abrir · Esc para cerrar · ↑ ↓ para moverte</p>
  </div>
</div>
