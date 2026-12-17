<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { api, bytes, conn, errorText, onEvent, rate, type TrafficHistory, type TrafficNow } from '../../lib/api'
  import { control, type UsageRow } from '../../lib/control'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import LineChart from '../../lib/ui/LineChart.svelte'
  import Notice from '../../lib/ui/Notice.svelte'
  import Stat from '../../lib/ui/Stat.svelte'
  import Tabs from '../../lib/ui/Tabs.svelte'

  let now = $state<TrafficNow | null>(null)
  let scope = $state('internet')
  let hours = $state(24)
  let history = $state<TrafficHistory | null>(null)
  let usage = $state<UsageRow[]>([])
  let monitor = $state(false)
  let error = $state<string | null>(null)
  let timer: ReturnType<typeof setInterval> | undefined
  let off: (() => void) | undefined

  async function sample() {
    try {
      now = await conn.trafficNow()
    } catch (e) {
      error = errorText(e)
    }
  }

  async function load() {
    try {
      history = await conn.trafficHistory(scope, hours)
      usage = await control.usage(hours)
    } catch (e) {
      error = errorText(e)
    }
  }

  async function enable() {
    await api.setSetting('monitor', '1')
    monitor = true
  }

  onMount(async () => {
    monitor = (await api.getSetting('monitor')) === '1'
    await sample()
    await load()
    // mientras la página está abierta se mide cada 5 s (la primera lectura solo fija el punto de partida)
    timer = setInterval(sample, 5000)
    off = await onEvent('traffic', () => load())
  })
  onDestroy(() => {
    clearInterval(timer)
    off?.()
  })

  const cur = $derived(scope === 'internet' ? now?.internet : now?.equipo)
</script>

<div class="mx-auto max-w-6xl space-y-5">
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  <div class="flex items-center justify-between">
    <Tabs
      bind:value={scope}
      tabs={[
        { id: 'internet', label: 'Internet de toda la casa' },
        { id: 'equipo', label: 'Este equipo' },
      ]}
    />
    <select bind:value={hours} onchange={load} class="rounded-md border border-border bg-surface-2 px-2 py-1 text-[12.5px]">
      <option value={24}>24 horas</option>
      <option value={168}>7 días</option>
      <option value={720}>30 días</option>
    </select>
  </div>

  {#if scope === 'internet' && now?.router_error}
    <Notice level="manual">{now.router_error}</Notice>
  {/if}

  <div class="grid grid-cols-4 gap-4">
    <Stat label="Bajando ahora" value={rate(cur?.down_bps)} tone="text-accent" />
    <Stat label="Subiendo ahora" value={rate(cur?.up_bps)} />
    <Stat label="Descargado en el periodo" value={history ? bytes(history.rx_total) : '—'} />
    <Stat label="Subido en el periodo" value={history ? bytes(history.tx_total) : '—'} />
  </div>

  {#if !monitor}
    <Notice level="info">
      El historial solo se guarda con la vigilancia en segundo plano activada.
      <div class="mt-2"><Btn small onclick={enable}>Activar vigilancia</Btn></div>
    </Notice>
  {/if}

  <Card title="Consumo por {hours <= 24 ? 'hora' : 'día'}" subtitle={scope === 'internet' ? 'Contadores WAN del router (UPnP): todo el tráfico de Internet de la casa.' : 'Contadores de la tarjeta de red de este equipo.'}>
    {#if history}
      <LineChart
        labels={history.series.map((p) => (hours <= 24 ? p.at.slice(11, 13) + ' h' : p.at.slice(5, 10)))}
        unit=" MB"
        series={[
          { label: 'Descarga', color: 'var(--color-accent)', values: history.series.map((p) => p.rx / 1e6) },
          { label: 'Subida', color: 'var(--color-info)', values: history.series.map((p) => p.tx / 1e6) },
        ]}
      />
      {#if history.peaks.length}
        <p class="mt-3 text-[12.5px] text-muted">
          Momentos de más actividad: {history.peaks.map(([at, v]) => `${at.replace('T', ' ')} (${bytes(v)})`).join(' · ')}
        </p>
      {/if}
    {/if}
  </Card>

  {#if usage.length}
    <Card title="Consumo por aparato" subtitle="Medido por WifiQuién Gateway: solo el tráfico que pasa por él. La velocidad «ahora» es la media del último minuto." pad={false}>
      <table class="w-full text-left text-[13px]">
        <thead class="text-[11.5px] text-faint uppercase">
          <tr class="border-b border-line">
            {#each ['Aparato', 'Bajando ahora', 'Subiendo ahora', 'Descargado', 'Subido'] as h (h)}<th class="px-5 py-2.5 font-medium">{h}</th>{/each}
          </tr>
        </thead>
        <tbody class="divide-y divide-line tabular-nums">
          {#each usage as u (u.mac)}
            <tr>
              <td class="px-5 py-2.5">{u.name}<div class="font-mono text-[11.5px] text-faint">{u.mac}</div></td>
              <td class="px-5">{rate(u.live_down)}</td>
              <td class="px-5">{rate(u.live_up)}</td>
              <td class="px-5">{bytes(u.down)}</td>
              <td class="px-5">{bytes(u.up)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </Card>
  {:else}
    <p class="text-[12px] text-faint">
      El consumo de cada aparato solo se puede medir con WifiQuién Gateway: desde un PC normal haría falta capturar tráfico
      ajeno, y eso no se hace.
    </p>
  {/if}
</div>
