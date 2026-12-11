<script lang="ts">
  import { onMount } from 'svelte'
  import { guard, shortDate, type AnomalyRow } from '../../lib/api'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let list = $state<AnomalyRow[]>([])
  let days = $state(30)
  let onlyOpen = $state(false)
  let open = $state<number | null>(null)

  async function load() {
    list = await guard.anomalies(days, onlyOpen)
  }

  async function review(a: AnomalyRow) {
    await guard.reviewAnomaly(a.id)
    await load()
  }

  onMount(load)
</script>

<div class="mx-auto max-w-5xl space-y-5">
  <Notice level="info">
    Una anomalía es algo que se sale de lo normal en <b>tu</b> red (comparado con sus propias medidas), no un ataque.
    Cada una trae las posibles explicaciones, empezando por las inocentes. Hacen falta al menos 30 medidas para tener
    referencia.
  </Notice>

  <div class="flex items-center gap-3 text-[12.5px]">
    <select bind:value={days} onchange={load} class="rounded-md border border-border bg-surface-2 px-2 py-1">
      <option value={7}>Últimos 7 días</option>
      <option value={30}>Últimos 30 días</option>
      <option value={365}>Último año</option>
    </select>
    <label class="flex items-center gap-1.5 text-muted"><input type="checkbox" bind:checked={onlyOpen} onchange={load} /> Solo sin revisar</label>
  </div>

  {#if list.length === 0}
    <Card><p class="py-8 text-center text-[13.5px] text-muted">No se ha detectado nada fuera de lo normal.</p></Card>
  {:else}
    <ul class="space-y-2">
      {#each list as a (a.id)}
        <li class="rounded-xl border border-border bg-surface {a.reviewed ? 'opacity-60' : ''}">
          <button type="button" class="flex w-full items-center gap-3 px-5 py-3 text-left" onclick={() => (open = open === a.id ? null : a.id)}>
            <span class="min-w-0 flex-1">
              <span class="block truncate text-[13.5px] font-medium">{a.title}</span>
              <span class="block text-[12px] text-faint">{shortDate(a.at)} · confianza {Math.round(a.confidence * 100)} %</span>
            </span>
            {#if a.reviewed}<span class="text-[11.5px] text-faint">revisada</span>{/if}
          </button>
          {#if open === a.id}
            <div class="space-y-3 border-t border-line px-5 py-3 text-[13px] leading-relaxed">
              <p>{a.reason}</p>
              <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-lg bg-surface-2 px-4 py-2 text-[12.5px]">
                {#each Object.entries(a.evidence) as [k, v] (k)}
                  <dt class="text-muted">{k.replaceAll('_', ' ')}</dt><dd class="font-mono">{String(v)}</dd>
                {/each}
              </dl>
              <div>
                <div class="text-muted">Posibles explicaciones:</div>
                <ul class="mt-1 space-y-0.5">{#each a.explanations as e, i (i)}<li>• {e}</li>{/each}</ul>
              </div>
              <p><span class="text-muted">Qué hacer:</span> {a.advice}</p>
              {#if !a.reviewed}<Btn small onclick={() => review(a)}>Marcar como revisada</Btn>{/if}
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</div>
