<script lang="ts">
  // Ruta de aprendizaje por temas, con progreso, test de cada tema y certificado.
  import { onMount } from 'svelte'
  import { errorText } from '../../lib/api'
  import { askSave, learn, openFile, type LessonCard, type Progress, type Topic } from '../../lib/learn'
  import Bar from '../../lib/ui/Bar.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Lesson from '../../lib/ui/Lesson.svelte'
  import { t } from '../../lib/i18n'
  import Notice from '../../lib/ui/Notice.svelte'
  import Quiz from '../../lib/ui/Quiz.svelte'

  let { topics, onlab }: { topics: Topic[]; onlab: () => void } = $props()

  let progress = $state<Progress | null>(null)
  let current = $state(0)
  let lessons = $state<LessonCard[]>([])
  let testing = $state(false)
  let lastResult = $state<{ score: number; total: number } | null>(null)
  let certOpen = $state(false)
  let certName = $state('')
  let message = $state<{ level: string; text: string; path?: string } | null>(null)
  let scroller = $state<HTMLElement>()

  const topic = $derived(topics[current])
  const done = (t: Topic) => progress?.done.includes(t.id) ?? false

  async function show(i: number) {
    current = i
    testing = false
    lastResult = null
    lessons = await learn.lessons(topics[i].id)
    scroller?.scrollTo({ top: 0 })
  }

  async function finished(score: number, total: number) {
    lastResult = { score, total }
    progress = await learn.topicResult(topic.id, score, total)
  }

  async function reset() {
    if (!confirm(t('¿Seguro que quieres borrar tu progreso de la ruta de aprendizaje?'))) return
    progress = await learn.resetProgress()
  }

  async function openCert() {
    certName = await learn.certName()
    certOpen = true
  }

  async function saveCert() {
    if (!certName.trim()) return
    const path = await askSave('Certificado-WifiQuien.html', 'Página web', ['html'])
    if (!path) return
    try {
      const saved = await learn.saveCertificate(certName, path)
      certOpen = false
      message = { level: 'ok', text: `Certificado guardado en ${saved}. Ábrelo y usa «Imprimir → Guardar como PDF» si lo quieres en PDF.`, path: saved }
    } catch (e) {
      message = { level: 'riesgo', text: errorText(e) }
    }
  }

  onMount(async () => {
    progress = await learn.progress()
    if (topics.length) await show(0)
  })
</script>

<div class="flex h-full min-h-0 flex-col gap-4">
  <div class="rounded-xl border border-border bg-surface px-5 py-4">
    <div class="flex items-center gap-4">
      <h3 class="text-[14px] font-semibold">Tu progreso</h3>
      <div class="flex-1"><Bar value={(progress?.percent ?? 0) / 100} /></div>
      <span class="text-[12.5px] text-muted">{progress?.topics_done ?? 0}/{progress?.topics_total ?? topics.length} temas completados · {progress?.percent ?? 0}%</span>
    </div>
    <div class="mt-3 flex flex-wrap items-center gap-2 text-[12.5px]">
      <span class="text-muted">Práctica de laboratorio:</span>
      {#if progress?.lab_done}
        <span class="rounded-full bg-accent-soft px-2 py-0.5 text-accent">Hecha</span>
      {:else}
        <span class="rounded-full bg-warn-soft px-2 py-0.5 text-warn">Pendiente</span>
        <Btn small onclick={onlab}>Ir al laboratorio</Btn>
      {/if}
      <span class="flex-1"></span>
      <Btn small onclick={reset}>Reiniciar progreso</Btn>
      <span title={progress?.complete ? '' : 'Completa todos los temas y la práctica de laboratorio para desbloquearlo.'}>
        <Btn small kind="primary" disabled={!progress?.complete} onclick={openCert}>🎓 Descargar certificado</Btn>
      </span>
    </div>
    {#if certOpen}
      <div class="mt-3 flex items-center gap-2 border-t border-line pt-3 text-[13px]">
        <span class="text-muted">¿A nombre de quién lo emitimos?</span>
        <input bind:value={certName} maxlength="80" class="flex-1 rounded-md border border-border bg-surface-2 px-2 py-1" />
        <Btn small kind="primary" disabled={!certName.trim()} onclick={saveCert}>Guardar</Btn>
        <Btn small kind="ghost" onclick={() => (certOpen = false)}>Cancelar</Btn>
      </div>
    {/if}
  </div>

  {#if message}
    <Notice level={message.level}>
      {message.text}
      {#if message.path}<button type="button" class="ml-1 text-accent underline" onclick={() => openFile(message!.path!)}>Abrir</button>{/if}
    </Notice>
  {/if}

  <div class="flex min-h-0 flex-1 gap-4">
    <nav class="w-72 shrink-0 space-y-1 overflow-y-auto">
      {#each topics as t, i (t.id)}
        <button
          type="button"
          onclick={() => show(i)}
          class="flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-[13.5px] {i === current ? 'bg-accent-soft text-text' : 'text-muted hover:bg-surface hover:text-text'}"
        >
          <span>{t.icon}</span><span class="flex-1">{t.name}</span><span>{done(t) ? '✅' : '⭕'}</span>
        </button>
      {/each}
    </nav>

    {#if topic}
      <section class="flex min-w-0 flex-1 flex-col rounded-xl border border-border bg-surface">
        <header class="flex items-center gap-3 border-b border-line px-5 py-3">
          <h2 class="flex-1 text-[16px] font-semibold">{topic.icon} {topic.name}</h2>
          <span class="rounded-full px-2 py-0.5 text-[12px] {done(topic) ? 'bg-accent-soft text-accent' : 'bg-surface-2 text-muted'}">{done(topic) ? 'Completado' : 'Pendiente'}</span>
          {#if testing}
            <Btn small onclick={() => (testing = false)}>Volver a las lecciones</Btn>
          {:else}
            <Btn small kind="primary" onclick={() => ((testing = true), (lastResult = null))}>{done(topic) ? '🔁 Repetir el test del tema' : '✅ Hacer el test del tema'}</Btn>
          {/if}
        </header>
        <div bind:this={scroller} class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          {#if testing}
            <div class="mx-auto max-w-2xl space-y-4">
              <p class="text-[13px] text-muted">Acierta al menos el 80% para dar el tema por superado.</p>
              {#if lastResult}
                <Notice level={lastResult.score / lastResult.total >= 0.8 ? 'ok' : 'ojo'}>
                  {lastResult.score / lastResult.total >= 0.8 ? '¡Tema superado!' : 'Aún no llega al 80 %. Repasa las lecciones y vuelve a intentarlo.'}
                </Notice>
              {/if}
              <Quiz load={() => learn.topicQuiz(topic.id)} onfinish={finished} />
            </div>
          {:else}
            <p class="mb-5 text-[14px] text-muted">{topic.summary}</p>
            <div class="space-y-8">
              {#each lessons as c (c.title)}<Lesson card={c} showCommand={false} />{/each}
            </div>
            {#if topic.needs_lab}
              <p class="mt-6 text-[12.5px] text-muted">
                {progress?.lab_done ? '✅' : '⚠️'} Este tema también pide completar la práctica de laboratorio (red simulada).
                {progress?.lab_done ? '' : 'Aún está pendiente.'}
              </p>
            {/if}
          {/if}
        </div>
      </section>
    {/if}
  </div>
</div>
