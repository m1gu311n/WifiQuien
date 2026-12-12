<script lang="ts">
  // Test de repaso: una pregunta cada vez, con corrección y explicación.
  import type { Question } from '../learn'
  import Btn from './Btn.svelte'

  let { load, onfinish }: { load: () => Promise<Question[]>; onfinish?: (score: number, total: number) => void } = $props()

  let questions = $state<Question[]>([])
  let index = $state(0)
  let score = $state(0)
  let selected = $state<number | null>(null)
  let answered = $state(false)
  let finished = $state(false)

  export async function restart() {
    questions = await load()
    index = 0
    score = 0
    selected = null
    answered = false
    finished = false
  }

  function next() {
    if (finished) return void restart()
    if (!answered) {
      answered = true
      if (selected === q.correct) score++
      return
    }
    if (index + 1 >= questions.length) {
      finished = true
      onfinish?.(score, questions.length)
      return
    }
    index++
    selected = null
    answered = false
  }

  const q = $derived(questions[index])
  const verdict = $derived(
    score === questions.length
      ? '¡Perfecto! Te sabes la red al dedillo.'
      : score >= questions.length * 0.6
        ? 'Muy bien. Repasa las fichas de lo que has fallado y lo clavas.'
        : 'Repasa las fichas de Aprender y vuelve a intentarlo.',
  )

  $effect(() => {
    void restart()
  })

  function style(i: number) {
    if (answered && i === q.correct) return 'border-accent bg-accent text-on-accent'
    if (answered && i === selected) return 'border-danger bg-danger text-white'
    if (i === selected) return 'border-accent bg-accent-soft'
    return 'border-border bg-surface-2 hover:border-accent/60'
  }
</script>

{#if questions.length === 0}
  <p class="py-6 text-center text-[13px] text-muted">No hay preguntas para lo que has elegido.</p>
{:else if finished}
  <div class="space-y-3 py-4">
    <h3 class="text-xl font-semibold">Has acertado {score} de {questions.length}</h3>
    <p class="text-[13.5px] text-muted">{verdict}</p>
    <Btn kind="primary" onclick={restart}>Repetir el test</Btn>
  </div>
{:else if q}
  <div class="space-y-4">
    <p class="text-[12.5px] text-muted">Pregunta {index + 1} de {questions.length} · aciertos: {score}</p>
    <h3 class="text-[16px] font-semibold leading-snug">{q.text}</h3>
    <div class="space-y-2">
      {#each q.options as opt, i (i)}
        <button
          type="button"
          disabled={answered}
          onclick={() => (selected = i)}
          class="block w-full rounded-lg border px-4 py-2.5 text-left text-[13.5px] transition-colors {style(i)}">{opt}</button
        >
      {/each}
    </div>
    {#if answered}
      <p class="text-[13.5px] leading-relaxed">
        {#if selected === q.correct}<span class="font-semibold text-accent">✅ Correcto.</span>
        {:else}<span class="font-semibold text-danger">❌ No era esa.</span>{/if}
        {q.why}
      </p>
    {/if}
    <div class="flex justify-end">
      <Btn kind="primary" disabled={selected === null} onclick={next}>
        {!answered ? 'Comprobar' : index === questions.length - 1 ? 'Ver resultado' : 'Siguiente →'}
      </Btn>
    </div>
  </div>
{/if}
