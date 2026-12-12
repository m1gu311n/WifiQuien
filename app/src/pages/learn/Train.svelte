<script lang="ts">
  // Ejercitarse: ejercicios, tests, casos prácticos y calculadoras.
  import { learn, type Overview } from '../../lib/learn'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import LevelFilter from '../../lib/ui/LevelFilter.svelte'
  import Quiz from '../../lib/ui/Quiz.svelte'
  import Tabs from '../../lib/ui/Tabs.svelte'
  import Calculators from './Calculators.svelte'
  import Cases from './Cases.svelte'
  import Exercises from './Exercises.svelte'

  let { overview }: { overview: Overview } = $props()

  let tab = $state('exercises')
  let level = $state<string | null>(null)
  let module = $state<string | null>(null)
  let count = $state(15)
  let quiz = $state<Quiz>()
</script>

<div class="space-y-4">
  <Tabs
    tabs={[
      { id: 'exercises', label: '📝 Ejercicios' },
      { id: 'tests', label: '✅ Tests' },
      { id: 'cases', label: '🔍 Casos prácticos' },
      { id: 'calc', label: '🧮 Calculadoras' },
    ]}
    bind:value={tab}
  />
  {#if tab === 'exercises'}
    <Exercises {overview} />
  {:else if tab === 'tests'}
    <LevelFilter modules={overview.modules} bind:level bind:module />
    <div class="flex items-center gap-2 text-[12.5px]">
      <span class="text-muted">Preguntas:</span>
      <input type="number" min="5" max={overview.bank_size} bind:value={count} class="w-16 rounded-md border border-border bg-surface-2 px-2 py-1" />
      <Btn small kind="primary" onclick={() => quiz?.restart()}>Nuevo test</Btn>
    </div>
    <div class="max-w-3xl">
      <Card><Quiz bind:this={quiz} load={() => learn.quiz(level, module, Math.max(5, count))} /></Card>
    </div>
  {:else if tab === 'cases'}
    <Cases modules={overview.modules} />
  {:else}
    <Calculators />
  {/if}
</div>
