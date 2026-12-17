<script lang="ts">
  // Resumen de red: las cifras clave del periodo elegido. Qué se ve se elige en Configuración → Preferencias.
  import { dev, type Overview } from '../lib/devices'
  import { app } from '../lib/state.svelte'
  import Card from '../lib/ui/Card.svelte'
  import LineChart from '../lib/ui/LineChart.svelte'
  import Stat from '../lib/ui/Stat.svelte'

  const RANGES = [
    ['Últimas 24 horas', 24],
    ['Últimos 7 días', 24 * 7],
    ['Últimos 30 días', 24 * 30],
  ] as const
  let hours = $state<number>(24)
  let data = $state<Overview | null>(null)

  $effect(() => {
    void [hours, app.devices]
    dev.overview(hours).then((d) => (data = d))
  })

  const on = (k: string) => data?.widgets.includes(k) ?? false
  const fmt = (v: number | null, unit: string) => (v === null ? 'sin datos' : `${v}${unit ? ' ' + unit : ''}`)
  const TONE: Record<string, string> = { ok: 'text-accent', ojo: 'text-warn', info: 'text-info' }
  const label = (at: string) => (hours <= 24 ? at.slice(11, 16) : `${at.slice(8, 10)}/${at.slice(5, 7)}`)
</script>

<div class="mx-auto max-w-6xl space-y-4">
  <div class="flex items-center justify-between">
    <p class="text-[13px] text-muted">Las cifras clave del periodo elegido. Elige qué ver en Configuración → Preferencias.</p>
    <select bind:value={hours} class="rounded-lg border border-border bg-surface px-3 py-1.5 text-[13px]">
      {#each RANGES as [text, h] (h)}<option value={h}>{text}</option>{/each}
    </select>
  </div>

  {#if data}
    <div class="grid grid-cols-3 gap-3">
      {#if on('aparatos')}
        <Stat label="Aparatos" value={String(data.online)} hint="{data.unknown} sin reconocer" tone={TONE[data.unknown ? 'ojo' : 'ok']} />
      {/if}
      {#if on('disponibilidad')}
        <Stat
          label="Disponibilidad de Internet"
          value={fmt(data.availability, '%')}
          hint="{data.checks} comprobaciones"
          tone={TONE[data.availability === null ? 'info' : data.availability >= 99 ? 'ok' : 'ojo']}
        />
      {/if}
      {#if on('latencia')}
        <Stat
          label="Latencia media"
          value={fmt(data.latency_avg, 'ms')}
          hint="p95 {fmt(data.latency_p95, 'ms')}"
          tone={TONE[data.latency_avg === null ? 'info' : data.latency_avg < 60 ? 'ok' : 'ojo']}
        />
      {/if}
      {#if on('anomalias')}
        <Stat label="Anomalías abiertas" value={String(data.open_anomalies)} hint="pendientes de revisar" tone={TONE[data.open_anomalies ? 'ojo' : 'ok']} />
      {/if}
      {#if on('bloqueos')}
        <Stat label="Bloqueos activos" value={String(data.blocks)} hint="{data.blocks_verified} verificados" tone={TONE.info} />
      {/if}
    </div>

    {#if on('grafica_latencia')}
      <Card title="Latencia a Internet (media por hora)">
        {#if data.latency_series.length}
          <LineChart
            unit="ms"
            labels={data.latency_series.map(([at]) => label(at))}
            series={[{ label: 'Internet', color: 'var(--color-accent)', values: data.latency_series.map(([, v]) => v) }]}
          />
        {:else}
          <p class="text-[13px] text-muted">Sin medidas: activa la vigilancia de la conexión.</p>
        {/if}
      </Card>
    {/if}
    {#if on('grafica_aparatos')}
      <Card title="Aparatos conectados en cada escaneo">
        {#if data.device_series.length}
          <LineChart
            labels={data.device_series.map(([at]) => label(at))}
            series={[{ label: 'Aparatos', color: 'var(--color-accent)', values: data.device_series.map(([, v]) => v) }]}
          />
        {:else}
          <p class="text-[13px] text-muted">Sin escaneos en este periodo.</p>
        {/if}
      </Card>
    {/if}
  {/if}
</div>
