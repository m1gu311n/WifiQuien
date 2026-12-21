<script lang="ts">
  import { onMount } from 'svelte'
  import { api, conn, errorText, fmt, onProgress, shortDate, type DnsBench, type PerfReport } from '../../lib/api'
  import DiagnosisCard from './DiagnosisCard.svelte'
  import Bar from '../../lib/ui/Bar.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'
  import Stat from '../../lib/ui/Stat.svelte'

  let report = $state<PerfReport | null>(null)
  let hours = $state(24)
  let targets = $state('1.1.1.1')
  let probeLines = $state<string[]>([])
  let probing = $state(false)
  let dns = $state<{ results: DnsBench[]; verdict: string } | null>(null)
  let dnsProgress = $state<number | null>(null)
  let error = $state<string | null>(null)

  async function load() {
    try {
      report = await conn.performance(hours)
    } catch (e) {
      error = errorText(e)
    }
  }

  async function probe() {
    probing = true
    error = null
    try {
      probeLines = (await conn.probe(targets)).lines
      await load()
    } catch (e) {
      error = errorText(e)
    } finally {
      probing = false
    }
  }

  async function benchDns() {
    dnsProgress = 0
    try {
      dns = await conn.dnsBench()
    } catch (e) {
      error = errorText(e)
    } finally {
      dnsProgress = null
    }
  }

  onMount(async () => {
    targets = (await api.getSetting('perf_targets')) || '1.1.1.1'
    await load()
    await onProgress('dns-progress', (p) => (dnsProgress = p.total ? p.done / p.total : 0))
  })

  const best = $derived(dns?.results.filter((r) => r.median_ms !== null).sort((a, b) => a.median_ms! - b.median_ms!)[0])
</script>

<div class="mx-auto max-w-6xl space-y-5">
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  <div class="flex items-center justify-between">
    <div>
      <h1 class="text-xl font-semibold">Rendimiento de la red</h1>
      <p class="text-[13px] text-muted">Disponibilidad, estabilidad y cortes calculados con las medidas reales guardadas.</p>
    </div>
    <select bind:value={hours} onchange={load} class="rounded-md border border-border bg-surface-2 px-2 py-1 text-[12.5px]">
      <option value={24}>Últimas 24 horas</option>
      <option value={168}>Últimos 7 días</option>
      <option value={720}>Últimos 30 días</option>
    </select>
  </div>

  {#if report}
    <Notice level={report.verdict[0]}>{report.verdict[1]}</Notice>
    <div class="grid grid-cols-4 gap-4">
      <Stat label="Disponibilidad de Internet" value={fmt(report.availability_internet, '%', 2)} hint="{report.samples} comprobaciones" tone="text-accent" />
      <Stat label="Disponibilidad de la red local" value={fmt(report.availability_local, '%', 2)} />
      <Stat label="Latencia media (p95)" value={fmt(report.latency_avg, "ms", 1)} hint="p95: {fmt(report.latency_p95, 'ms', 1)}" />
      <Stat label="Estabilidad" value={report.stability === null ? '—' : `${report.stability}/100`} hint="jitter {fmt(report.jitter_avg, 'ms', 1)} · pérdida {fmt(report.loss_avg, '%', 2)}" />
    </div>

    <DiagnosisCard {hours} tick={report} />

    <Card title="Incidencias detectadas" subtitle="Separadas entre la red local (wifi o router) y el proveedor de Internet.">
      {#if report.events.length === 0}
        <p class="py-4 text-center text-[13px] text-muted">Sin incidencias en el periodo.</p>
      {:else}
        <table class="w-full text-[13px]">
          <thead class="text-left text-[12px] text-faint"><tr><th class="py-1 font-normal">Qué</th><th class="font-normal">Dónde</th><th class="font-normal">Cuándo</th><th class="font-normal">Detalle</th></tr></thead>
          <tbody>
            {#each report.events as e, i (i)}
              <tr class="border-t border-line">
                <td class="py-1.5">{e.label}</td>
                <td class={e.scope === 'local' ? 'text-warn' : e.scope === 'dns' ? 'text-info' : 'text-danger'}>{e.scope_label}</td>
                <td class="text-muted">{shortDate(e.start)}</td>
                <td class="text-muted">{e.detail}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/if}
    </Card>
  {/if}

  <div class="grid grid-cols-2 gap-5">
    <Card title="Prueba activa" subtitle="5 pings al router y a los destinos que elijas, y una consulta a cada servidor DNS de este equipo.">
      <div class="space-y-3">
        <label class="block text-[12.5px] text-muted" for="targets">Destinos externos (IP o nombre, separados por comas)</label>
        <input id="targets" bind:value={targets} class="w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px]" />
        <Btn kind="primary" onclick={probe} disabled={probing}>{probing ? 'Probando…' : 'Probar ahora'}</Btn>
        {#if probeLines.length}
          <ul class="space-y-1 font-mono text-[12.5px]">
            {#each probeLines as l, i (i)}<li>{l}</li>{/each}
          </ul>
        {/if}
      </div>
    </Card>

    <Card title="¿Qué DNS es más rápido?" subtitle="Compara tu DNS actual con Cloudflare, Google y Quad9 preguntando por webs conocidas.">
      <div class="space-y-3">
        {#if dnsProgress !== null}
          <Bar value={dnsProgress} label="Preguntando a los servidores DNS…" />
        {:else}
          <Btn onclick={benchDns}>Comparar DNS</Btn>
        {/if}
        {#if dns}
          <table class="w-full text-[13px]">
            <tbody>
              {#each dns.results as r (r.server)}
                <tr class="border-t border-line">
                  <td class="py-1.5">{r.label}</td>
                  <td class="font-mono text-[12px] text-muted">{r.server}</td>
                  <td class="text-right tabular-nums {r === best ? 'text-accent' : ''}">{fmt(r.median_ms, 'ms', 1)}</td>
                  <td class="text-right text-[12px] text-faint">{r.failures ? `${r.failures} fallos` : ''}</td>
                </tr>
              {/each}
            </tbody>
          </table>
          <p class="text-[13px] text-muted">{dns.verdict}</p>
        {/if}
      </div>
    </Card>
  </div>
</div>
