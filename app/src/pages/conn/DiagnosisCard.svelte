<script lang="ts">
  import { errorText } from '../../lib/api'
  import { reports, type Diagnosis } from '../../lib/system'
  import Card from '../../lib/ui/Card.svelte'

  let { hours, tick }: { hours: number; tick: unknown } = $props()
  let d = $state<Diagnosis | null>(null)
  let error = $state('')

  $effect(() => {
    void tick
    reports.diagnosis(hours).then((r) => (d = r), (e) => (error = errorText(e)))
  })
</script>

<Card title="Diagnóstico inteligente" subtitle="Separa lo que se ha medido de lo que solo es una posible causa.">
  {#if error}<p class="text-[13px] text-danger">{error}</p>
  {:else if !d}<p class="text-[13px] text-muted">Analizando…</p>
  {:else}
    <div class="space-y-4 text-[13px]">
      <p>{d.summary}</p>
      {#if d.bottleneck}<p><b>Cuello de botella probable: {d.bottleneck}.</b> <span class="text-muted">{d.bottleneck_reason}</span></p>{/if}
      <div class="grid grid-cols-2 gap-6">
        <div>
          <h3 class="mb-1.5 text-[12.5px] font-semibold text-muted">Hechos medidos</h3>
          <ul class="space-y-1">{#each d.facts as f, i (i)}<li>{f.text} <span class="text-faint">({f.source})</span></li>{:else}<li class="text-muted">Sin medidas todavía.</li>{/each}</ul>
        </div>
        <div>
          <h3 class="mb-1.5 text-[12.5px] font-semibold text-muted">Posibles causas</h3>
          <ul class="space-y-3">
            {#each d.hypotheses as h (h.title)}
              <li>
                <b>{h.title}</b> <span class="text-muted">· confianza {Math.round(h.confidence * 100)} %</span>
                <div class="text-muted">Lo apoya: {h.evidence.join('; ')}</div>
                {#if h.against.length}<div class="text-muted">En contra: {h.against.join('; ')}</div>{/if}
                <div class="text-info">Cómo comprobarlo: {h.how_to_check}</div>
              </li>
            {:else}<li class="text-muted">Ninguna: las medidas no apuntan a un problema.</li>{/each}
          </ul>
        </div>
      </div>
    </div>
  {/if}
</Card>
