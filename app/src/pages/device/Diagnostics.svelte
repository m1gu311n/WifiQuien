<script lang="ts">
  // Pruebas de conectividad. Solo observan: no cambian nada en el aparato.
  import { onDestroy } from 'svelte'
  import { errorText, type Device } from '../../lib/api'
  import { dev, type PingResult, type PingStats } from '../../lib/devices'
  import { t } from '../../lib/i18n'
  import Btn from '../../lib/ui/Btn.svelte'

  let { device }: { device: Device } = $props()

  let target = $state('')
  let count = $state(20)
  let interval = $state(1)
  let hops = $state(15)
  let port = $state(80)
  let busy = $state(false)
  let lines = $state<string[]>([])
  let stats = $state<PingStats | null>(null)
  // ping continuo
  let session = $state<{ results: PingResult[]; count: number } | null>(null)
  let timer: ReturnType<typeof setTimeout> | null = null

  $effect(() => {
    target = device.ip ?? ''
  })

  const now = () => new Date().toLocaleTimeString('es-ES')
  function log(text: string) {
    lines = [...lines.slice(-1999), `[${now()}] ${t(text)}`]
  }

  async function run<T>(title: string, job: () => Promise<T>, done: (r: T) => void) {
    if (busy) return
    busy = true
    log(`${title}…`)
    try {
      done(await job())
    } catch (e) {
      log(`Error: ${errorText(e)}`)
    } finally {
      busy = false
    }
  }

  const pingLine = (r: PingResult) =>
    r.ok ? `Respuesta de ${r.target}: ${r.ms} ms (${r.elapsed.toFixed(2)} s)` : `${r.target}: ${r.error} (${r.elapsed.toFixed(2)} s)`

  const ping = () => run(`Ping ${target}`, () => dev.ping(target), (r) => log(pingLine(r)))

  function startContinuous() {
    if (session || busy) return
    const n = Math.max(1, Math.min(500, Math.round(count)))
    const every = Math.max(0.5, Math.min(60, interval))
    session = { results: [], count: n }
    stats = null
    log(`Ping continuo a ${target}: ${n} veces cada ${every} s`)
    const tick = async () => {
      if (!session || session.results.length >= session.count) return finish()
      try {
        const r = await dev.ping(target)
        if (!session) return // se pulsó «Detener» mientras esperaba
        session.results.push(r)
        log(pingLine(r))
        stats = await dev.stats(session.results)
      } catch (e) {
        log(`Error: ${errorText(e)}`)
        return finish()
      }
      timer = setTimeout(tick, every * 1000)
    }
    tick()
  }

  function finish() {
    if (timer) clearTimeout(timer)
    timer = null
    if (session && stats) log(`Ping continuo terminado: ${statsText(stats)}`)
    session = null
  }

  const f = (v: number | null) => (v === null ? '—' : String(v))
  const statsText = (s: PingStats) =>
    `${s.received}/${s.sent} respuestas · pérdida ${s.loss_pct} % · min ${f(s.min_ms)} / media ${f(s.avg_ms)} / max ${f(s.max_ms)} ms · jitter ${f(s.jitter_ms)} ms`

  const trace = () =>
    run(`Traceroute ${target}`, () => dev.trace(target, hops), (r) => {
      if (r.error) return log(r.error)
      for (const h of r.hops) log(`  ${String(h.n).padStart(2)}  ${h.ip ?? '*'}  ${h.times_ms.map((x) => `${x} ms`).join(', ') || '*'}`)
      log(`Traceroute terminado: ${r.hops.length} saltos, ${r.reached ? 'llega al destino' : 'no llega al destino'} (${r.elapsed.toFixed(1)} s)`)
    })

  const resolve = () =>
    run(`DNS ${target}`, () => dev.resolve(target), (r) =>
      log(`DNS ${r.query}: ${r.answers.length ? r.answers.join(', ') : r.error} (${Math.round(r.elapsed * 1000)} ms)`),
    )

  function hostname() {
    if (!device.ip) return log('Este aparato no tiene IP conocida.')
    run(`Nombre de ${device.ip}`, () => dev.reverse(device.ip!), (r) =>
      log(`Nombre de ${r.query}: ${r.answers.length ? r.answers.join(', ') : r.error} (${Math.round(r.elapsed * 1000)} ms)`),
    )
  }

  const tcp = () =>
    run(`TCP ${target}:${port}`, () => dev.tcp(target, port), (r) =>
      log(`TCP ${r.target}:${r.port} → ${r.state}${r.ms !== null ? ` ${r.ms} ms` : ''}${r.error ? ` · ${r.error}` : ''} (${r.elapsed.toFixed(2)} s)`),
    )

  function availability() {
    if (!device.ip) return log('Este aparato no tiene IP conocida.')
    run(`Disponibilidad de ${device.ip}`, () => dev.availability(device.ip!), (a) =>
      log(`Disponibilidad de ${a.target}: ${a.summary} (${a.elapsed.toFixed(1)} s)`),
    )
  }

  onDestroy(() => {
    session = null
    if (timer) clearTimeout(timer)
  })

  const num = 'w-24 rounded-lg border border-border bg-surface px-2 py-1 text-[12.5px] focus:border-accent focus:outline-none'
</script>

<div class="flex h-full flex-col gap-3 text-[13px]">
  <p class="text-muted">
    Pruebas de conectividad. Solo observan: no cambian nada en el aparato. Las pruebas TCP solo se permiten contra
    aparatos de tu red.
  </p>
  <label class="flex items-center gap-3">
    <span class="text-muted">Destino</span>
    <input
      bind:value={target}
      placeholder="IP o nombre (para ping, traceroute y DNS también vale uno de Internet)"
      class="flex-1 rounded-lg border border-border bg-surface px-3 py-1.5 font-mono text-[12.5px] focus:border-accent focus:outline-none"
    />
  </label>

  <div class="flex flex-wrap items-center gap-2">
    <Btn kind="primary" small onclick={ping} disabled={busy || !!session}>Ping</Btn>
    <Btn small onclick={startContinuous} disabled={busy || !!session}>Ping continuo</Btn>
    <label class="text-[12px] text-muted">Veces <input type="number" min="1" max="500" bind:value={count} class={num} /></label>
    <label class="text-[12px] text-muted">Cada <input type="number" min="0.5" max="60" step="0.5" bind:value={interval} class={num} /> s</label>
    <Btn small onclick={finish} disabled={!session}>Detener</Btn>
  </div>
  <div class="flex flex-wrap items-center gap-2">
    <Btn small onclick={trace} disabled={busy || !!session}>Traceroute</Btn>
    <label class="text-[12px] text-muted">Saltos <input type="number" min="1" max="30" bind:value={hops} class={num} /></label>
    <Btn small onclick={resolve} disabled={busy || !!session}>Resolver DNS</Btn>
    <Btn small onclick={hostname} disabled={busy || !!session}>Nombre del equipo</Btn>
  </div>
  <div class="flex flex-wrap items-center gap-2">
    <Btn small onclick={tcp} disabled={busy || !!session}>Prueba TCP</Btn>
    <label class="text-[12px] text-muted">Puerto <input type="number" min="1" max="65535" bind:value={port} class={num} /></label>
    <Btn small onclick={availability} disabled={busy || !!session}>Disponibilidad</Btn>
    {#if lines.length}<Btn small kind="ghost" onclick={() => (lines = [])}>Borrar</Btn>{/if}
  </div>

  {#if stats}<p class="font-semibold">{statsText(stats)}</p>{/if}
  <pre class="min-h-48 flex-1 overflow-auto rounded-lg border border-border bg-surface px-3 py-2 font-mono text-[12px] leading-relaxed whitespace-pre-wrap select-text">{lines.join('\n')}</pre>
</div>
