<script lang="ts">
  // Práctica guiada: una ficha de laboratorio que se corrige sola con los datos de tu red.
  import { errorText } from '../../lib/api'
  import { askSave, fileSafe, learn, type PracticeResult, type Step } from '../../lib/learn'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let level = $state('SMR')
  let steps = $state<Step[]>([])
  let answers = $state<Record<string, string>>({})
  let student = $state('')
  let result = $state<PracticeResult | null>(null)
  let message = $state<{ level: string; text: string } | null>(null)

  const byId = $derived(Object.fromEntries((result?.rows ?? []).map((r) => [r.id, r])))

  $effect(() => {
    learn.practiceSteps(level).then((s) => {
      steps = s
      answers = {}
      result = null
    })
  })

  async function grade() {
    result = await learn.practiceGrade(level, answers)
    return result
  }

  function clear() {
    answers = {}
    result = null
  }

  async function save() {
    const r = await grade()
    const path = await askSave(`practica-${level === 'ASIR' ? 'asir' : 'smr'}.html`, 'Página web', ['html'])
    if (!path) return
    await learn.saveWorksheet(r.rows, student, r.network, path)
    message = { level: 'ok', text: 'Hoja guardada. Se abre en cualquier navegador.' }
  }

  async function exportTeacher() {
    const r = await grade()
    if (!student.trim()) {
      message = { level: 'ojo', text: 'Escribe tu nombre arriba para que tu profesor/a sepa de quién es.' }
      return
    }
    const path = await askSave(`practica-${fileSafe(student)}.json`, 'JSON', ['json'])
    if (!path) return
    try {
      await learn.exportForTeacher(r.rows, student, r.network, path)
      message = { level: 'ok', text: 'Práctica exportada. Entrégale el archivo a tu profesor/a.' }
    } catch (e) {
      message = { level: 'riesgo', text: errorText(e) }
    }
  }
</script>

<div class="space-y-4">
  <div class="flex flex-wrap items-center gap-2 text-[12.5px]">
    <span class="text-muted">Nivel:</span>
    <select bind:value={level} class="rounded-md border border-border bg-surface-2 px-2 py-1">
      <option value="SMR">Nivel básico</option><option value="ASIR">Nivel avanzado</option>
    </select>
    <span class="ml-3 text-muted">Nombre del alumno/a:</span>
    <input bind:value={student} placeholder="Opcional, sale en la hoja" class="min-w-48 flex-1 rounded-md border border-border bg-surface-2 px-2 py-1" />
  </div>
  <p class="text-[12.5px] text-muted">
    Busca cada dato con el comando que se indica, escríbelo y pulsa «Corregir». WifiQuién lo compara con lo que ha
    medido en tu red. Al final puedes guardar la hoja para entregarla.
  </p>
  {#if message}<Notice level={message.level}>{message.text}</Notice>{/if}

  <ol class="space-y-2">
    {#each steps as st, i (st.id)}
      {@const r = byId[st.id]}
      <li class="rounded-xl border border-border bg-surface px-5 py-3">
        <div class="flex items-start gap-3">
          <p class="flex-1 text-[13.5px]"><b>{i + 1}.</b> {st.question}</p>
          {#if r?.ok === true}<span class="rounded-full bg-accent-soft px-2 py-0.5 text-[11.5px] text-accent">Bien</span>
          {:else if r?.ok === false}<span class="rounded-full bg-danger-soft px-2 py-0.5 text-[11.5px] text-danger">Revisa</span>
          {:else if r && r.expected === null}<span class="rounded-full bg-surface-2 px-2 py-0.5 text-[11.5px] text-muted">Sin datos</span>
          {:else}<span class="rounded-full bg-surface-2 px-2 py-0.5 text-[11.5px] text-muted">Sin responder</span>{/if}
        </div>
        <div class="mt-1.5 flex items-start gap-3 text-[12px]">
          <code class="shrink-0 select-text rounded bg-surface-2 px-2 py-0.5 font-mono text-accent">{st.command}</code>
          <span class="text-muted">{st.hint}</span>
        </div>
        <input
          bind:value={answers[st.id]}
          onkeydown={(e) => e.key === 'Enter' && grade()}
          placeholder="Tu respuesta"
          class="mt-2 w-full rounded-md border border-border bg-surface-2 px-3 py-1.5 font-mono text-[13px]"
        />
        {#if r && r.expected === null}
          <p class="mt-1.5 text-[12px] text-muted">Haz un escaneo (y mide el wifi / el DNS) para poder corregir esta pregunta.</p>
        {:else if r?.ok === false}
          <p class="mt-1.5 text-[12px] text-muted">WifiQuién ha medido: <b class="select-text font-mono text-text">{r.expected}</b></p>
        {/if}
      </li>
    {/each}
  </ol>

  <div class="sticky -bottom-6 flex flex-wrap items-center gap-2 border-t border-line bg-bg pt-3 pb-6">
    {#if result}<span class="text-[15px] font-semibold">Nota: {result.good} / {result.total}</span>{/if}
    <span class="flex-1"></span>
    <Btn small onclick={clear}>Borrar respuestas</Btn>
    <Btn small onclick={save}>Guardar hoja (HTML)</Btn>
    <Btn small onclick={exportTeacher}>Exportar para el profesor</Btn>
    <Btn small kind="primary" onclick={grade}>Corregir</Btn>
  </div>
</div>
