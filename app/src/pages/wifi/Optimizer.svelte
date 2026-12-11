<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, fmt, shortDate, wifiApi, type Comparison, type SurveyView, type WifiView } from '../../lib/api'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let view = $state<WifiView | null>(null)
  let dfs = $state(false)
  let cmp = $state<Comparison | null>(null)
  let survey = $state<SurveyView | null>(null)
  let place = $state('')
  let busy = $state<string | null>(null)
  let error = $state<string | null>(null)

  async function act<T>(name: string, fn: () => Promise<T>): Promise<T | undefined> {
    busy = name
    error = null
    try {
      return await fn()
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = null
    }
  }

  const analyze = () => act('analyze', async () => (view = await wifiApi.overview(dfs)))
  const snap = (w: 'before' | 'after') => act(w, async () => (cmp = await wifiApi.snapshot(w)))
  const measure = () =>
    act('survey', async () => {
      survey = await wifiApi.surveyMeasure(place)
      place = ''
    })
  const clear = () => act('clear', async () => (survey = await wifiApi.surveyClear()))

  onMount(async () => {
    ;[cmp, survey] = await Promise.all([wifiApi.comparison(), wifiApi.survey()])
    await analyze()
  })

  const levelTone: Record<string, string> = { ok: 'text-accent', ojo: 'text-warn', riesgo: 'text-danger', info: 'text-muted' }
</script>

<div class="mx-auto max-w-6xl space-y-5">
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  <Card title="Canal recomendado" subtitle="WifiQuién no cambia el canal del router: te dice cuál poner. Cámbialo en el panel del router (Wifi → Canal) y luego compara el antes y el después.">
    {#snippet actions()}
      <label class="flex items-center gap-1.5 text-[12px] text-muted"><input type="checkbox" bind:checked={dfs} onchange={analyze} /> Permitir canales DFS</label>
      <Btn small onclick={analyze} disabled={busy === 'analyze'}>{busy === 'analyze' ? 'Analizando…' : 'Analizar'}</Btn>
    {/snippet}
    {#if view && !view.status.connected}
      <p class="text-[13px] text-muted">{view.advice[0]}</p>
    {:else if view}
      <div class="grid grid-cols-2 gap-4">
        {#each view.recommendations as r (r.band)}
          <div class="rounded-lg border border-border bg-surface-2 p-4">
            <div class="text-[12.5px] text-muted">{r.band}</div>
            <div class="mt-1 text-2xl font-semibold {r.worth_it ? 'text-accent' : ''}">Canal {r.best}</div>
            <div class="mt-1 text-[12px] text-faint">
              {#if r.current !== null}Ahora: canal {r.current} (ocupación {fmt(r.current_load, '', 2)}) ·{/if} ocupación del recomendado {fmt(r.best_load, '', 2)}
            </div>
            <p class="mt-2 text-[13px]">{r.reason}</p>
          </div>
        {/each}
      </div>
    {/if}
  </Card>

  <Card title="Antes y después" subtitle="Mide antes de cambiar el canal o mover el router, haz el cambio y vuelve a medir.">
    <div class="flex gap-2">
      <Btn onclick={() => snap('before')} disabled={busy !== null}>{busy === 'before' ? 'Midiendo…' : 'Medir «antes»'}</Btn>
      <Btn onclick={() => snap('after')} disabled={busy !== null || !cmp?.before}>{busy === 'after' ? 'Midiendo…' : 'Medir «después»'}</Btn>
    </div>
    {#if cmp?.before}
      <p class="mt-3 text-[12.5px] text-muted">
        «Antes» medido el {shortDate(cmp.before.at)}{cmp.after ? ` · «después» el ${shortDate(cmp.after.at)}` : ''}.
      </p>
    {/if}
    {#if cmp?.rows.length}
      <table class="mt-3 w-full text-[13px]">
        <tbody>
          {#each cmp.rows as [what, verdict] (what)}
            <tr class="border-t border-line">
              <td class="py-1.5 text-muted">{what}</td>
              <td class={verdict.includes('(mejor)') ? 'text-accent' : verdict.includes('(peor)') ? 'text-danger' : ''}>{verdict}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </Card>

  <Card title="Mapa de cobertura por habitaciones" subtitle="Ve por la casa con el portátil y en cada sitio pulsa «Medir aquí». Así sabes dónde llega mal el wifi.">
    {#snippet actions()}
      {#if survey?.points}<Btn small kind="danger" onclick={clear}>Borrar medidas</Btn>{/if}
    {/snippet}
    <div class="flex gap-2">
      <input
        bind:value={place}
        maxlength="40"
        placeholder="Nombre del sitio (Salón, Cocina…)"
        class="flex-1 rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px]"
        onkeydown={(e) => e.key === 'Enter' && place.trim() && measure()}
      />
      <Btn kind="primary" onclick={measure} disabled={!place.trim() || busy === 'survey'}>{busy === 'survey' ? 'Midiendo…' : 'Medir aquí'}</Btn>
    </div>
    {#if survey?.places.length}
      <table class="mt-4 w-full text-[13px]">
        <thead class="text-left text-[12px] text-faint"><tr><th class="py-1 font-normal">Sitio</th><th class="font-normal">Señal</th><th class="font-normal">Latencia al router</th><th class="font-normal">Medidas</th></tr></thead>
        <tbody>
          {#each survey.places as p (p.place)}
            <tr class="border-t border-line">
              <td class="py-1.5">{p.place}</td>
              <td class="tabular-nums {levelTone[p.level]}">{fmt(p.signal, '%')}</td>
              <td class="tabular-nums">{fmt(p.router_ms, 'ms', 1)}</td>
              <td class="tabular-nums text-muted">{p.count}</td>
            </tr>
          {/each}
        </tbody>
      </table>
      {#each survey.advice as a, i (i)}<p class="mt-3 text-[13px]">{a}</p>{/each}
    {/if}
  </Card>
</div>
