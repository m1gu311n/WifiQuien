<script lang="ts">
  // Mapa de la red: Internet arriba, el router en el centro y los aparatos alrededor. Es un dibujo para
  // entender la red de un vistazo (y explicarla en clase), no un mapa físico.
  import type { Device } from '../lib/api'
  import { dev } from '../lib/devices'
  import { app } from '../lib/state.svelte'

  let group = $state(false)
  let offline = $state(false)
  let all = $state<Device[]>([])
  let zoom = $state(1)
  let pan = $state({ x: 0, y: 0 })
  let drag: { x: number; y: number; px: number; py: number } | null = null

  $effect(() => {
    void [offline, app.devices]
    if (offline) dev.all().then((d) => (all = d))
  })

  const devices = $derived.by(() => {
    if (!offline) return app.devices.filter((d) => d.online || d.is_gateway)
    const on = new Set(app.devices.map((d) => d.key))
    return [...app.devices, ...all.filter((d) => !on.has(d.key) && !d.is_gateway)]
  })

  const NODE = 46
  const ROUTER = 74
  const short = (s: string, n = 16) => (s.length <= n ? s : s.slice(0, n - 1) + '…')
  const roomOf = (d: Device) => (group ? (d.room ?? 'Sin habitación') : '')

  function color(d: Device) {
    if (!d.online) return 'var(--color-faint)'
    if (d.is_new) return 'var(--color-danger)'
    if (d.type_id === 'camara' || !d.known) return 'var(--color-warn)'
    return 'var(--color-accent)'
  }

  const layout = $derived.by(() => {
    const gateway = devices.find((d) => d.is_gateway) ?? null
    const others = devices
      .filter((d) => d !== gateway)
      .sort(
        (a, b) =>
          Number(roomOf(a) === 'Sin habitación') - Number(roomOf(b) === 'Sin habitación') ||
          roomOf(a).toLowerCase().localeCompare(roomOf(b).toLowerCase()) ||
          a.type_id.localeCompare(b.type_id) ||
          a.name.toLowerCase().localeCompare(b.name.toLowerCase()),
      )
    const groups: [string, Device[]][] = []
    for (const d of others) {
      const last = groups[groups.length - 1]
      if (last && last[0] === roomOf(d)) last[1].push(d)
      else groups.push([roomOf(d), [d]])
    }
    const n = others.length
    const rings = Math.max(1, Math.ceil(n / 14))
    const gap = group && groups.length > 1 ? 0.35 : 0
    // arco disponible: se deja libre la zona de arriba (donde está Internet)
    const arcStart = (-60 * Math.PI) / 180
    const arcLen = (300 * Math.PI) / 180 - gap * groups.length
    const step = n > 1 ? arcLen / (n - 1) : 0
    const nodes: { d: Device; x: number; y: number }[] = []
    const labels: { text: string; x: number; y: number }[] = []
    let angle = arcStart
    let idx = 0
    for (const [room, members] of groups) {
      const first = angle
      for (const d of members) {
        const r = 190 + (idx % rings) * 95
        nodes.push({ d, x: r * Math.cos(angle), y: r * Math.sin(angle) })
        idx++
        angle += step
      }
      if (room) {
        const mid = (first + angle - step) / 2
        const r = 190 + rings * 95 - 20
        labels.push({ text: room, x: r * Math.cos(mid), y: r * Math.sin(mid) })
      }
      angle += gap
    }
    const extent = 190 + rings * 95 + 60
    return { gateway, nodes, labels, extent, inetY: n ? -230 : -150 }
  })

  function tip(d: Device) {
    const state = (d.is_new ? 'NUEVO' : d.known ? 'conocido' : 'desconocido') + ' · ' + (d.online ? 'conectado' : `desconectado (visto ${d.seen_ago})`)
    return `${d.name}  (${d.type_label})\nIP ${d.ip ?? '—'}\nMAC ${d.mac ?? '—'}\n${d.vendor ?? ''}\nEstado: ${state}` + (d.room ? `\nHabitación: ${d.room}` : '')
  }

  function wheel(e: WheelEvent) {
    e.preventDefault()
    zoom = Math.min(3, Math.max(0.4, zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1)))
  }
  function down(e: PointerEvent) {
    drag = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y }
  }
  function move(e: PointerEvent) {
    if (drag) pan = { x: drag.px + (e.clientX - drag.x) / zoom, y: drag.py + (e.clientY - drag.y) / zoom }
  }

  const LEGEND = [
    ['var(--color-accent)', 'Conocido'],
    ['var(--color-warn)', 'Sin identificar o cámara'],
    ['var(--color-danger)', 'Nuevo'],
    ['var(--color-faint)', 'Desconectado'],
  ]
</script>

<div class="mx-auto flex h-full max-w-6xl flex-col gap-3">
  <div class="flex flex-wrap items-center gap-4 text-[12.5px]">
    {#each LEGEND as [c, text] (text)}
      <span class="flex items-center gap-1.5 text-muted"><span class="text-[15px]" style="color:{c}">●</span>{text}</span>
    {/each}
    <span class="flex-1"></span>
    <label class="flex items-center gap-2"><input type="checkbox" class="accent-[var(--color-accent)]" bind:checked={group} /> Agrupar por habitación</label>
    <label class="flex items-center gap-2"><input type="checkbox" class="accent-[var(--color-accent)]" bind:checked={offline} /> Mostrar desconectados</label>
  </div>

  <div
    class="min-h-0 flex-1 cursor-grab overflow-hidden rounded-xl border border-border bg-surface active:cursor-grabbing"
    role="application"
    aria-label="Mapa de la red"
    onwheel={wheel}
    onpointerdown={down}
    onpointermove={move}
    onpointerup={() => (drag = null)}
    onpointerleave={() => (drag = null)}
  >
    {#if layout}
      {@const e = layout.extent}
      <svg viewBox="{-e} {-e} {2 * e} {2 * e}" class="h-full w-full select-none">
        <g transform="scale({zoom}) translate({pan.x} {pan.y})">
          <line x1="0" y1={layout.inetY + 27} x2="0" y2={-ROUTER / 2} stroke="var(--color-faint)" stroke-width="2" stroke-dasharray="6 5" />
          {#each layout.nodes as n (n.d.key)}
            <line x1="0" y1="0" x2={n.x} y2={n.y} stroke={n.d.online ? 'var(--color-border)' : 'var(--color-faint)'} stroke-width={n.d.is_self ? 2 : 1.4} stroke-dasharray={n.d.online ? '' : '2 4'} />
          {/each}
          {#each layout.labels as l (l.text)}
            <text x={l.x} y={l.y} text-anchor="middle" class="fill-[var(--color-faint)] text-[12px] italic">{l.text}</text>
          {/each}

          <g>
            <title>Internet: lo que hay fuera de tu casa</title>
            <circle cx="0" cy={layout.inetY} r="27" fill="var(--color-surface-2)" stroke="var(--color-faint)" stroke-width="2.4" />
            <text x="0" y={layout.inetY + 7} text-anchor="middle" class="text-[19px]">🌐</text>
            <text x="0" y={layout.inetY + 44} text-anchor="middle" class="fill-[var(--color-text)] text-[11px]">Internet</text>
          </g>

          {#if true}
            {@const gw = layout.gateway}
            <g class={gw ? 'cursor-pointer' : ''} role="button" tabindex="-1" onclick={() => gw && app.openDevice(gw.key)} onkeydown={() => {}}>
              <title>{gw ? `${gw.name}\nIP ${gw.ip}\nMAC ${gw.mac}\n${gw.vendor ?? ''}` : 'Router (no encontrado en el escaneo)'}</title>
              <circle r={ROUTER / 2} fill="var(--color-accent-soft)" stroke="var(--color-accent)" stroke-width="3" />
              <text y="9" text-anchor="middle" class="text-[26px]">📡</text>
              <text y={ROUTER / 2 + 16} text-anchor="middle" class="fill-[var(--color-text)] text-[11px] font-semibold">{short(gw?.name ?? 'Router', 20)}</text>
            </g>
          {/if}

          {#each layout.nodes as n (n.d.key)}
            <g transform="translate({n.x} {n.y})" class="cursor-pointer transition-transform hover:scale-110" role="button" tabindex="-1" onclick={() => app.openDevice(n.d.key)} onkeydown={() => {}}>
              <title>{tip(n.d)}</title>
              <circle r={NODE / 2} fill="var(--color-surface)" stroke={color(n.d)} stroke-width="2.4" />
              <text y="6" text-anchor="middle" class="text-[16px]">{n.d.icon}</text>
              <text y={NODE / 2 + 15} text-anchor="middle" class="fill-[var(--color-text)] text-[10.5px]">
                {short(n.d.name !== 'Sin nombre' ? n.d.name : (n.d.vendor ?? n.d.ip ?? '?'))}
              </text>
            </g>
          {/each}
        </g>
      </svg>
    {/if}
  </div>
  <p class="text-[12px] text-faint">
    Solo se dibuja la relación que se conoce de verdad (cada aparato con el router). Rueda: zoom · arrastrar: mover · clic: abrir su ficha.
  </p>
</div>
