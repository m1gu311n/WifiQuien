<script lang="ts">
  // Ejercicios que se corrigen solos. Con el mismo número de examen salen los mismos ejercicios.
  import { errorText } from '../../lib/api'
  import { askSave, fileSafe, learn, type Exercise, type Overview, type ResultRow } from '../../lib/learn'
  import { t } from '../../lib/i18n'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let { overview }: { overview: Overview } = $props()

  const newSeed = () => 1 + Math.floor(Math.random() * 999999)
  let level = $state('SMR')
  let setIndex = $state(0)
  let seed = $state(newSeed())
  let count = $state(10)
  let student = $state('')
  let exercises = $state<Exercise[]>([])
  let answers = $state<Record<string, string>>({})
  let rows = $state<ResultRow[]>([])
  let showSolutions = $state(false)
  let message = $state<{ level: string; text: string } | null>(null)

  const sets = $derived(overview.exercise_sets[level] ?? [])
  const graded = $derived(Object.fromEntries(rows.map((r) => [r.id, r])))
  const good = $derived(rows.filter((r) => r.ok).length)

  async function generate() {
    const kinds = sets[setIndex]?.kinds ?? sets[0]?.kinds ?? []
    try {
      exercises = await learn.exam(seed, kinds, count)
    } catch (e) {
      message = { level: 'riesgo', text: errorText(e) }
      return
    }
    answers = {}
    rows = []
    showSolutions = false
  }

  async function grade() {
    rows = await learn.gradeExam(exercises, answers)
  }

  const tag = () => `${level} · examen nº ${seed}`

  async function save() {
    await grade()
    const path = await askSave(`ejercicios-${level.toLowerCase()}-${seed}.html`, 'Página web', ['html'])
    if (!path) return
    await learn.saveWorksheet(rows, student, tag(), path)
    message = { level: 'ok', text: 'Hoja guardada. Se abre en cualquier navegador.' }
  }

  async function exportTeacher() {
    await grade()
    if (!student.trim()) {
      message = { level: 'ojo', text: 'Escribe tu nombre arriba para que tu profesor/a sepa de quién es.' }
      return
    }
    const path = await askSave(`ejercicios-${level.toLowerCase()}-${seed}-${fileSafe(student)}.json`, 'JSON', ['json'])
    if (!path) return
    try {
      await learn.exportForTeacher(rows, student, tag(), path)
      message = { level: 'ok', text: 'Práctica exportada. Entrégale el archivo a tu profesor/a.' }
    } catch (e) {
      message = { level: 'riesgo', text: errorText(e) }
    }
  }

  $effect(() => {
    void [level, setIndex]
    void generate()
  })
</script>

<div class="space-y-4">
  <p class="text-[12.5px] text-muted">
    Ejercicios que se corrigen solos, separados por nivel y tema. Con el mismo número de examen salen los mismos
    ejercicios: el profesor puede dar un número y corregir con «Modo profesor».
  </p>
  <div class="flex flex-wrap items-center gap-2 text-[12.5px]">
    <span class="text-muted">Nivel:</span>
    <select bind:value={level} onchange={() => (setIndex = 0)} class="rounded-md border border-border bg-surface-2 px-2 py-1">
      <option value="SMR">Básico</option><option value="ASIR">Avanzado</option>
    </select>
    <span class="ml-2 text-muted">Tema:</span>
    <select bind:value={setIndex} class="min-w-80 rounded-md border border-border bg-surface-2 px-2 py-1">
      {#each sets as s, i (s.name)}<option value={i}>{s.name}</option>{/each}
    </select>
  </div>
  <div class="flex flex-wrap items-center gap-2 text-[12.5px]">
    <span class="text-muted">Nº de examen:</span>
    <input type="number" min="1" max="999999" bind:value={seed} class="w-24 rounded-md border border-border bg-surface-2 px-2 py-1" />
    <span class="ml-2 text-muted">Ejercicios:</span>
    <input type="number" min="3" max="30" bind:value={count} class="w-16 rounded-md border border-border bg-surface-2 px-2 py-1" />
    <Btn small kind="primary" onclick={generate}>Generar</Btn>
    <Btn small onclick={() => ((seed = newSeed()), generate())}>Otro número</Btn>
    <span class="ml-2 text-muted">Nombre del alumno/a:</span>
    <input bind:value={student} placeholder="Opcional, sale en la hoja" class="min-w-48 flex-1 rounded-md border border-border bg-surface-2 px-2 py-1" />
  </div>

  {#if message}<Notice level={message.level}>{message.text}</Notice>{/if}

  <ol class="space-y-2">
    {#each exercises as ex, n (ex.id)}
      {@const r = graded[ex.id]}
      <li class="rounded-xl border border-border bg-surface px-5 py-3">
        <div class="flex items-start gap-3">
          <p class="flex-1 text-[13.5px] leading-relaxed">
            <b>{n + 1}.</b> <span class="text-faint">[{overview.kinds[ex.kind] ?? ex.kind}]</span> {ex.question}
          </p>
          {#if r && !r.answer.trim()}<span class="rounded-full bg-surface-2 px-2 py-0.5 text-[11.5px] text-muted">Sin responder</span>
          {:else if r?.ok}<span class="rounded-full bg-accent-soft px-2 py-0.5 text-[11.5px] text-accent">Bien</span>
          {:else if r}<span class="rounded-full bg-danger-soft px-2 py-0.5 text-[11.5px] text-danger">Revisa</span>{/if}
        </div>
        <input
          bind:value={answers[ex.id]}
          onkeydown={(e) => e.key === 'Enter' && grade()}
          placeholder="Tu respuesta"
          class="mt-2 w-full rounded-md border border-border bg-surface-2 px-3 py-1.5 font-mono text-[13px]"
        />
        {#if showSolutions}
          <p class="mt-2 text-[12.5px] text-muted">Solución: <b class="font-mono text-text">{ex.expected}</b> — {ex.how}</p>
        {:else if r && r.answer.trim() && !r.ok}
          <p class="mt-2 text-[12.5px] text-muted">Pista: {ex.how}</p>
        {/if}
      </li>
    {/each}
  </ol>

  <div class="sticky -bottom-6 flex flex-wrap items-center gap-2 border-t border-line bg-bg pt-3 pb-6">
    {#if rows.length}
      <span class="text-[15px] font-semibold">Nota: {good} / {rows.length} · {(Math.round((100 * good) / rows.length) / 10).toString().replace('.', ',')}</span>
    {/if}
    <span class="flex-1"></span>
    <Btn small onclick={() => confirm(t('¿Enseñar todas las soluciones? Hazlo cuando hayas terminado.')) && (showSolutions = true)}>Ver soluciones</Btn>
    <Btn small onclick={save}>Guardar hoja (HTML)</Btn>
    <Btn small onclick={exportTeacher}>Exportar para el profesor</Btn>
    <Btn small kind="primary" onclick={grade}>Corregir</Btn>
  </div>
</div>
