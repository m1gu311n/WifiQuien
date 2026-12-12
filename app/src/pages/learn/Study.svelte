<script lang="ts">
  // Estudiar: el temario completo por nivel y módulo, el glosario y la chuleta de comandos.
  import { learn, type LessonCard, type Module, type Term } from '../../lib/learn'
  import Lesson from '../../lib/ui/Lesson.svelte'
  import LevelFilter from '../../lib/ui/LevelFilter.svelte'
  import Tabs from '../../lib/ui/Tabs.svelte'

  let { modules }: { modules: Module[] } = $props()

  let tab = $state('syllabus')
  let level = $state<string | null>(null)
  let module = $state<string | null>(null)
  let cards = $state<LessonCard[]>([])
  let index = $state(0)
  let gq = $state('')
  let terms = $state<Term[]>([])
  let cq = $state('')
  let rows = $state<[string, string, string, string][]>([])
  let scroller = $state<HTMLElement>()

  const moduleName = (code: string) => {
    const m = modules.find((x) => x.code === code)
    return m ? `${m.name} · ${m.level === 'SMR' ? 'Básico' : 'Avanzado'}` : ''
  }

  const levelOf = (code: string) => (modules.find((x) => x.code === code)?.level === 'ASIR' ? 'Avanzado' : 'Básico')

  async function loadCards() {
    cards = await learn.cards(level, module)
    index = 0
  }

  function go(i: number) {
    index = Math.max(0, Math.min(cards.length - 1, i))
    scroller?.scrollTo({ top: 0 })
  }

  $effect(() => {
    void loadCards()
  })
  $effect(() => {
    learn.glossary(gq).then((t) => (terms = t))
  })
  $effect(() => {
    learn.commands(cq).then((r) => (rows = r))
  })

  async function copy(text: string) {
    await navigator.clipboard.writeText(text)
  }
</script>

<div class="flex h-full min-h-0 flex-col gap-4">
  <Tabs tabs={[{ id: 'syllabus', label: '📚 Temario' }, { id: 'glossary', label: '🔤 Glosario' }, { id: 'commands', label: '⌨️ Comandos' }]} bind:value={tab} />

  {#if tab === 'syllabus'}
    <LevelFilter {modules} bind:level bind:module />
    <div class="flex min-h-0 flex-1 gap-4">
      <nav class="w-80 shrink-0 space-y-0.5 overflow-y-auto">
        {#each cards as c, i (c.title)}
          <button
            type="button"
            title={c.title}
            onclick={() => go(i)}
            class="block w-full truncate rounded-md px-3 py-1.5 text-left text-[12.5px] {i === index ? 'bg-accent-soft text-text' : 'text-muted hover:bg-surface hover:text-text'}"
            >{i + 1}. {c.title} <span class="text-faint">· {levelOf(c.module)}</span></button
          >
        {/each}
      </nav>
      <section bind:this={scroller} class="min-w-0 flex-1 overflow-y-auto rounded-xl border border-border bg-surface px-6 py-5">
        {#if cards[index]}
          <Lesson card={cards[index]} moduleName={moduleName(cards[index].module)} />
          <div class="mt-5 flex items-center justify-between text-[12.5px] text-muted">
            <button type="button" class="hover:text-text disabled:opacity-40" disabled={index === 0} onclick={() => go(index - 1)}>← Anterior</button>
            <span>Ficha {index + 1} de {cards.length}</span>
            <button type="button" class="hover:text-text disabled:opacity-40" disabled={index >= cards.length - 1} onclick={() => go(index + 1)}>Siguiente →</button>
          </div>
        {:else}
          <p class="text-[13px] text-muted">No hay fichas para lo que has elegido.</p>
        {/if}
      </section>
    </div>
  {:else if tab === 'glossary'}
    <input bind:value={gq} placeholder="🔎  Busca una palabra: DHCP, MAC, latencia…" class="rounded-lg border border-border bg-surface-2 px-3 py-2 text-[13px]" />
    <div class="min-h-0 flex-1 overflow-y-auto rounded-xl border border-border bg-surface px-6 py-4">
      {#each terms as t (t.term + t.level)}
        <div class="border-b border-line py-2.5 last:border-0">
          <div class="text-[14px] font-semibold text-accent">{t.term}{#if t.level}<span class="ml-2 text-[11.5px] font-normal text-faint">{t.level}</span>{/if}</div>
          <div class="mt-0.5 select-text text-[13px] leading-relaxed">{t.text}</div>
        </div>
      {:else}
        <p class="text-[13px] text-muted">No hay ninguna palabra con eso.</p>
      {/each}
    </div>
  {:else}
    <p class="text-[12.5px] text-muted">Equivalencias de comandos entre Windows, Linux y Cisco IOS. Haz clic en un comando para copiarlo.</p>
    <input bind:value={cq} placeholder="🔎  Busca: rutas, DNS, VLAN, cortafuegos…" class="rounded-lg border border-border bg-surface-2 px-3 py-2 text-[13px]" />
    <div class="min-h-0 flex-1 overflow-y-auto rounded-xl border border-border bg-surface">
      <table class="w-full text-[12.5px]">
        <thead class="sticky top-0 bg-surface-2 text-left text-muted">
          <tr><th class="px-4 py-2 font-medium">Tarea</th><th class="px-4 py-2 font-medium">Windows</th><th class="px-4 py-2 font-medium">Linux</th><th class="px-4 py-2 font-medium">Cisco IOS</th></tr>
        </thead>
        <tbody>
          {#each rows as r (r[0])}
            <tr class="border-t border-line align-top">
              <td class="px-4 py-2">{r[0]}</td>
              {#each r.slice(1) as c, i (i)}
                <td class="px-4 py-2">
                  {#if c === '—'}<span class="text-faint">—</span>{:else}<button type="button" title="Copiar" onclick={() => copy(c)} class="text-left font-mono text-[12px] text-accent hover:underline">{c}</button>{/if}
                </td>
              {/each}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</div>
