<script lang="ts">
  // Casos prácticos: averías reales para diagnosticar.
  import { learn, type Case, type Module } from '../../lib/learn'
  import Btn from '../../lib/ui/Btn.svelte'
  import LevelFilter from '../../lib/ui/LevelFilter.svelte'

  let { modules }: { modules: Module[] } = $props()

  let level = $state<string | null>(null)
  let module = $state<string | null>(null)
  let cases = $state<Case[]>([])
  let choice = $state<Record<string, number>>({})
  let checked = $state<Record<string, boolean>>({})
  let firstTry = $state<Record<string, boolean>>({})

  const moduleLabel = (code: string) => {
    const m = modules.find((x) => x.code === code)
    return m ? `${m.name} · ${m.level === 'SMR' ? 'Básico' : 'Avanzado'}` : code
  }
  const solved = $derived(cases.filter((c) => firstTry[c.id]).length)

  $effect(() => {
    learn.cases(level, module).then((c) => (cases = c))
  })

  function check(c: Case) {
    if (choice[c.id] === undefined) return
    checked[c.id] = true
    if (!(c.id in firstTry)) firstTry[c.id] = choice[c.id] === c.correct
  }
</script>

<div class="space-y-4">
  <p class="text-[12.5px] text-muted">Averías reales para diagnosticar como en un examen práctico o en tu primer trabajo. Lee los datos, elige la causa y comprueba.</p>
  <LevelFilter {modules} bind:level bind:module />
  <h3 class="text-[14px] font-semibold">Resueltos a la primera: {solved} / {cases.length}</h3>
  {#each cases as c (c.id)}
    {@const ok = choice[c.id] === c.correct}
    <section class="rounded-xl border border-border bg-surface">
      <header class="border-b border-line px-5 py-3">
        <h4 class="text-[14px] font-semibold">{c.title}</h4>
        <p class="text-[12px] text-faint">{moduleLabel(c.module)}</p>
      </header>
      <div class="space-y-3 px-5 py-4">
        <!-- eslint-disable-next-line svelte/no-at-html-tags -- texto del propio programa -->
        <div class="lesson rounded-lg bg-surface-2 px-4 py-3">{@html c.situation}</div>
        <div class="space-y-1.5">
          {#each c.options as opt, i (i)}
            <label class="flex cursor-pointer items-start gap-2 text-[13.5px]">
              <input type="radio" name={c.id} value={i} bind:group={choice[c.id]} onchange={() => (checked[c.id] = false)} class="mt-1" />
              <span>{opt}</span>
            </label>
          {/each}
        </div>
        <div class="flex justify-end"><Btn small kind="primary" disabled={choice[c.id] === undefined} onclick={() => check(c)}>Comprobar</Btn></div>
        {#if checked[c.id]}
          <p class="text-[13px] leading-relaxed">
            {#if ok}<span class="font-semibold text-accent">✅ Correcto.</span>{:else}<span class="font-semibold text-danger">❌ No era esa.</span>{/if}
            {c.explanation}<br /><b>Cómo se arregla:</b> {c.fix}
          </p>
        {/if}
      </div>
    </section>
  {:else}
    <p class="text-[13px] text-muted">No hay casos para lo que has elegido.</p>
  {/each}
</div>
