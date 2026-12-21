<script lang="ts">
  import { onMount } from 'svelte'
  import { api, errorText, fmt } from '../../lib/api'
  import { askSave } from '../../lib/learn'
  import { reports, type IspSummary } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'

  let down = $state('')
  let up = $state('')
  let isp = $state('')
  let holder = $state('')
  let connection = $state('Por cable')
  let days = $state(30)
  let sum = $state<IspSummary | null>(null)
  let note = $state('')
  let busy = $state(false)
  const field = 'w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px] text-text'

  const load = async () => {
    try {
      sum = await reports.ispSummary(days)
    } catch (e) {
      note = errorText(e)
    }
  }
  onMount(async () => {
    const get = async (k: string) => (await api.getSetting(k)) ?? ''
    const speed = async (k: string) => String(Number.parseFloat(await get(k)) || '')
    ;[down, up, isp] = [await speed('contracted_down'), await speed('contracted_up'), await get('isp_name')]
    await load()
  })
  async function keep(key: string, value: string | number | null) {
    await api.setSetting(key, String(value ?? '').trim().slice(0, 60))
    await load()
  }

  async function save(ext: string) {
    const path = await askSave(`expediente-conexion.${ext}`, ext.toUpperCase(), [ext])
    if (!path) return
    busy = true
    note = ''
    try {
      await reports.ispSave(days, holder.trim(), connection, path)
      note = 'Expediente guardado.'
    } catch (e) {
      note = errorText(e)
    } finally {
      busy = false
    }
  }
</script>

<Card title="Expediente para la operadora" subtitle="Compara la velocidad medida con la contratada y reúne cortes, latencia y pérdidas en un documento para reclamar.">
  <div class="space-y-3 text-[12.5px] text-muted">
    <div class="grid grid-cols-2 gap-3">
      <label>Bajada contratada (Mbit/s)<input type="number" min="0" max="10000" bind:value={down} onchange={() => keep('contracted_down', down)} class={field} /></label>
      <label>Subida contratada (Mbit/s)<input type="number" min="0" max="10000" bind:value={up} onchange={() => keep('contracted_up', up)} class={field} /></label>
      <label>Operadora (opcional)<input bind:value={isp} maxlength="60" onchange={() => keep('isp_name', isp)} class={field} /></label>
      <label>Titular (opcional, no se guarda)<input bind:value={holder} maxlength="80" class={field} /></label>
      <label>Los test se hicieron
        <select bind:value={connection} class={field}>{#each ['Por cable', 'Por wifi', 'Mezcla de cable y wifi'] as c (c)}<option>{c}</option>{/each}</select></label>
      <label>Periodo
        <select bind:value={days} onchange={load} class={field}><option value={7}>Última semana</option><option value={30}>Último mes</option><option value={90}>Últimos 3 meses</option></select></label>
    </div>
    {#if sum}
      <p class="text-[13px]">
        {sum.tests} test de velocidad · bajada media {fmt(sum.down_avg, 'Mbit/s', 1)}{#if sum.pct_down !== null}&nbsp;({fmt(sum.pct_down)} % de lo contratado){/if}
        · {sum.outages} cortes ({fmt(sum.outage_minutes)} min) · latencia media {fmt(sum.latency_avg, 'ms', 1)} · {sum.samples} medidas
      </p>
    {/if}
    <div class="flex items-center gap-2">
      <Btn kind="primary" onclick={() => save('pdf')} disabled={busy}>{busy ? 'Guardando…' : 'Guardar PDF'}</Btn>
      <Btn onclick={() => save('html')} disabled={busy}>Guardar HTML</Btn>
      {#if note}<span>{note}</span>{/if}
    </div>
  </div>
</Card>
