<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import {
    api,
    conn,
    errorText,
    fmt,
    onEvent,
    onProgress,
    shortDate,
    type BloatResult,
    type ConnState,
    type LatencySample,
    type LineView,
    type OutageView,
    type SpeedResult,
  } from '../../lib/api'
  import OperatorCard from './OperatorCard.svelte'
  import PublicIpCard from './PublicIpCard.svelte'
  import Bar from '../../lib/ui/Bar.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import LineChart from '../../lib/ui/LineChart.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let cs = $state<ConnState | null>(null)
  let checking = $state(false)
  let monitor = $state(false)
  let samples = $state<LatencySample[]>([])
  let outages = $state<OutageView[]>([])
  let speeds = $state<SpeedResult[]>([])
  let speed = $state<SpeedResult | null>(null)
  let speedProgress = $state<number | null>(null)
  let line = $state<LineView | null>(null)
  let lineBusy = $state(false)
  let bloat = $state<BloatResult | null>(null)
  let bloatProgress = $state<number | null>(null)
  let error = $state<string | null>(null)
  let hours = $state(24)
  const offs: (() => void)[] = []

  async function load() {
    try {
      ;[samples, outages, speeds] = await Promise.all([conn.latency(hours), conn.outages(), conn.speeds()])
    } catch (e) {
      error = errorText(e)
    }
  }

  async function check() {
    checking = true
    error = null
    try {
      cs = await conn.check()
      await load()
    } catch (e) {
      error = errorText(e)
    } finally {
      checking = false
    }
  }

  async function toggleMonitor() {
    monitor = !monitor
    await api.setSetting('monitor', monitor ? '1' : '0')
    if (monitor && !cs) await check()
  }

  async function runSpeed() {
    speedProgress = 0
    error = null
    try {
      speed = await conn.speedTest()
      speeds = await conn.speeds()
    } catch (e) {
      error = errorText(e)
    } finally {
      speedProgress = null
    }
  }

  async function runLine() {
    lineBusy = true
    try {
      line = await conn.lineQuality(20)
    } catch (e) {
      error = errorText(e)
    } finally {
      lineBusy = false
    }
  }

  async function runBloat() {
    bloatProgress = 0
    try {
      bloat = await conn.bufferbloat()
    } catch (e) {
      error = errorText(e)
    } finally {
      bloatProgress = null
    }
  }

  onMount(async () => {
    monitor = (await api.getSetting('monitor')) === '1'
    cs = await conn.last()
    await load()
    offs.push(await onProgress('speed-progress', (p) => (speedProgress = p.total ? p.done / p.total : 0)))
    offs.push(await onProgress('bloat-progress', (p) => (bloatProgress = p.total ? p.done / p.total : 0)))
    offs.push(
      await onEvent<ConnState>('conn-state', (s) => {
        cs = s
        load()
      }),
    )
  })
  onDestroy(() => offs.forEach((f) => f()))

  const statusTone = $derived(
    !cs ? 'text-muted' : cs.status === 'ok' ? 'text-accent' : cs.status === 'sin_internet' ? 'text-warn' : 'text-danger',
  )
  const statusText = $derived(!cs ? 'Sin comprobar' : cs.status === 'ok' ? 'Funciona' : cs.status === 'sin_internet' ? 'Sin Internet' : 'Sin red')
  const labels = $derived(samples.map((s) => s.at.slice(11, 16)))
</script>

<div class="mx-auto max-w-6xl space-y-5">
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  <div class="grid grid-cols-[1.2fr_1fr] gap-5">
    <Card title="Estado de la conexión">
      {#snippet actions()}
        <Btn kind="primary" onclick={check} disabled={checking}>{checking ? 'Comprobando…' : 'Comprobar ahora'}</Btn>
      {/snippet}
      <div class="flex items-center gap-6">
        <div class="text-3xl font-semibold {statusTone}">{statusText}</div>
        {#if cs}
          <dl class="grid grid-cols-2 gap-x-6 gap-y-1 text-[13px]">
            <dt class="text-muted">Router</dt><dd class="tabular-nums">{fmt(cs.router_ms, 'ms', 1)}</dd>
            <dt class="text-muted">Internet</dt><dd class="tabular-nums">{fmt(cs.internet_ms, 'ms', 1)}</dd>
            <dt class="text-muted">Pérdida</dt><dd class="tabular-nums">{fmt(cs.loss_pct, '%')}</dd>
            <dt class="text-muted">Jitter</dt><dd class="tabular-nums">{fmt(cs.jitter_ms, 'ms', 1)}</dd>
          </dl>
        {/if}
      </div>
      {#if cs}<p class="mt-3 text-[13px] text-muted">{cs.text}</p>{/if}
    </Card>

    <Card title="Vigilancia en segundo plano">
      <label class="flex items-start gap-3 text-[13.5px]">
        <input type="checkbox" checked={monitor} onchange={toggleMonitor} class="mt-1 accent-[var(--color-accent)]" />
        <span>Comprobar la conexión cada minuto y apuntar los cortes</span>
      </label>
      <p class="mt-3 text-[12px] leading-relaxed text-faint">
        Privacidad: para saber si hay Internet se hace un <b>ping</b> a <b>1.1.1.1</b> (Cloudflare). No se envía nada
        más.
      </p>
    </Card>
  </div>

  <Card title="Tiempo de respuesta (latencia)" subtitle="Lo que tardan en contestar tu router y un servidor de Internet. Más bajo es mejor: por debajo de 50 ms va de sobra para videollamadas y juegos.">
    {#snippet actions()}
      <select bind:value={hours} onchange={load} class="rounded-md border border-border bg-surface-2 px-2 py-1 text-[12.5px]">
        <option value={6}>6 horas</option>
        <option value={24}>24 horas</option>
        <option value={168}>7 días</option>
      </select>
    {/snippet}
    {#if samples.length === 0}
      <p class="py-6 text-center text-[13px] text-muted">Aún no hay medidas. Activa la vigilancia o pulsa «Comprobar ahora».</p>
    {:else}
      <LineChart
        {labels}
        unit=" ms"
        series={[
          { label: 'Internet', color: 'var(--color-accent)', values: samples.map((s) => s.internet_ms) },
          { label: 'Router', color: 'var(--color-info)', values: samples.map((s) => s.router_ms) },
        ]}
      />
    {/if}
  </Card>

  <div class="grid grid-cols-2 gap-5">
    <Card title="Test de velocidad" subtitle="Opcional. Descarga y sube datos de relleno a speed.cloudflare.com durante unos 20 segundos.">
      <div class="space-y-4">
        {#if speedProgress !== null}
          <Bar value={speedProgress} label="Midiendo… no cierres la ventana (unos 20 segundos)." />
        {:else}
          <Btn kind="primary" onclick={runSpeed}>Hacer test de velocidad</Btn>
        {/if}
        {#if speed}
          <div class="grid grid-cols-3 gap-3 text-center">
            <div><div class="text-2xl font-semibold text-accent tabular-nums">{fmt(speed.down_mbps, '', 1)}</div><div class="text-[12px] text-muted">Mbit/s bajada</div></div>
            <div><div class="text-2xl font-semibold tabular-nums">{fmt(speed.up_mbps, '', 1)}</div><div class="text-[12px] text-muted">Mbit/s subida</div></div>
            <div><div class="text-2xl font-semibold tabular-nums">{fmt(speed.ping_ms, '', 0)}</div><div class="text-[12px] text-muted">ms de ping</div></div>
          </div>
          {#if speed.words}<p class="text-[13px] text-muted">{speed.words}</p>{/if}
        {/if}
        {#if speeds.length}
          <table class="w-full text-[12.5px]">
            <thead class="text-left text-faint"><tr><th class="py-1 font-normal">Fecha</th><th class="font-normal">Bajada</th><th class="font-normal">Subida</th><th class="font-normal">Ping</th></tr></thead>
            <tbody>
              {#each speeds.slice(0, 6) as s (s.at)}
                <tr class="border-t border-line"><td class="py-1 text-muted">{shortDate(s.at)}</td><td class="tabular-nums">{fmt(s.down_mbps, 'Mbit/s', 1)}</td><td class="tabular-nums">{fmt(s.up_mbps, 'Mbit/s', 1)}</td><td class="tabular-nums">{fmt(s.ping_ms, 'ms')}</td></tr>
              {/each}
            </tbody>
          </table>
        {/if}
      </div>
    </Card>

    <Card title="Cortes registrados">
      {#if outages.length === 0}
        <p class="py-6 text-center text-[13px] text-muted">Sin cortes registrados. 👍</p>
      {:else}
        <ul class="divide-y divide-line">
          {#each outages.slice(0, 12) as o (o.started_at)}
            <li class="flex items-center justify-between py-2 text-[13px]">
              <span class={o.scope === 'internet' ? 'text-warn' : 'text-danger'}>{o.label}</span>
              <span class="text-muted">{shortDate(o.started_at)} · {o.ended_at ? o.duration : 'sigue caído'}</span>
            </li>
          {/each}
        </ul>
      {/if}
    </Card>
  </div>

  <div class="grid grid-cols-2 gap-5">
    <Card title="Calidad de la línea" subtitle="20 pings seguidos a 1.1.1.1: latencia, estabilidad (jitter) y paquetes perdidos.">
      <div class="space-y-3">
        <Btn onclick={runLine} disabled={lineBusy}>{lineBusy ? 'Midiendo…' : 'Medir la línea'}</Btn>
        {#if line}
          <div class="grid grid-cols-3 gap-3 text-[13px]">
            <div><div class="text-muted">Media</div><div class="tabular-nums">{fmt(line.avg_ms, 'ms', 1)}</div></div>
            <div><div class="text-muted">Jitter</div><div class="tabular-nums">{fmt(line.jitter_ms, 'ms', 1)}</div></div>
            <div><div class="text-muted">Pérdida</div><div class="tabular-nums">{fmt(line.loss_pct, '%')}</div></div>
          </div>
          <Notice level={line.level}>{line.words}</Notice>
        {/if}
      </div>
    </Card>

    <Card title="Retraso con la línea llena (bufferbloat)" subtitle="Mide cuánto sube la latencia mientras se descarga a tope. Si sube mucho, las videollamadas van mal cuando alguien descarga.">
      <div class="space-y-3">
        {#if bloatProgress !== null}
          <Bar value={bloatProgress} label="Midiendo con la línea llena…" />
        {:else}
          <Btn onclick={runBloat}>Medir bufferbloat</Btn>
        {/if}
        {#if bloat}
          <div class="flex items-center gap-4">
            <div class="text-4xl font-semibold text-accent">{bloat.grade}</div>
            <div class="text-[13px] text-muted">
              En reposo {fmt(bloat.idle_ms, 'ms')} · con la línea llena {fmt(bloat.loaded_ms, 'ms')}
              {#if bloat.increase_ms !== null}(+{fmt(bloat.increase_ms, 'ms')}){/if}
            </div>
          </div>
          <p class="text-[13px]">{bloat.grade_text}</p>
        {/if}
      </div>
    </Card>
  </div>

  <div class="grid grid-cols-2 items-start gap-5">
    <OperatorCard />
    <PublicIpCard />
  </div>
</div>
