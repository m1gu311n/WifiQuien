<script lang="ts">
  // Modo profesor: importa las prácticas exportadas por el alumnado y las corrige de una vez.
  import { askOpen, askSave, learn, type TeacherImport } from '../../lib/learn'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let paths = $state<string[]>([])
  let data = $state<TeacherImport | null>(null)
  let message = $state('')

  async function importFiles() {
    const picked = await askOpen('JSON', ['json'], true)
    if (!picked.length) return
    paths = picked
    data = await learn.teacherImport(picked)
    message = ''
  }

  async function exportCsv() {
    const path = await askSave('notas-practica.csv', 'CSV', ['csv'])
    if (!path) return
    await learn.teacherCsv(paths, path)
    message = 'Notas exportadas.'
  }

  const grade = (g: number | null) => (g === null ? '—' : g.toFixed(1).replace('.', ','))
</script>

<div class="space-y-4">
  <p class="text-[12.5px] text-muted">
    El alumnado exporta su práctica o su hoja de ejercicios («Exportar para el profesor») y tú importas todos los
    archivos .json para corregirlos de una vez. También valen los archivos de alumnos que usen la versión 0.9.1.
  </p>
  <div class="flex gap-2">
    <Btn kind="primary" onclick={importFiles}>Importar prácticas…</Btn>
    <Btn disabled={!data?.subs.length} onclick={exportCsv}>Exportar notas (CSV)</Btn>
  </div>
  {#if message}<Notice level="ok">{message}</Notice>{/if}
  {#if data}
    {#if data.errors.length}
      <Notice level="riesgo">{#each data.errors as e (e)}<div>{e}</div>{/each}</Notice>
    {/if}
    <div class="overflow-hidden rounded-xl border border-border bg-surface">
      <table class="w-full text-[12.5px]">
        <thead class="bg-surface-2 text-left text-muted">
          <tr>{#each ['Alumno/a', 'Grupo', 'Fecha', 'Aciertos', 'Nota', 'Archivo'] as h (h)}<th class="px-4 py-2 font-medium">{h}</th>{/each}</tr>
        </thead>
        <tbody>
          {#each data.subs as s (s.file)}
            <tr class="border-t border-line">
              <td class="px-4 py-2">{s.student}</td>
              <td class="px-4 py-2">{s.group}</td>
              <td class="px-4 py-2 tabular-nums">{s.date.replace('T', ' ').slice(0, 16)}</td>
              <td class="px-4 py-2 tabular-nums">{s.ok}/{s.total}</td>
              <td class="px-4 py-2 font-semibold tabular-nums {s.grade10 === null ? '' : s.grade10 >= 5 ? 'text-accent' : 'text-danger'}">{grade(s.grade10)}</td>
              <td class="px-4 py-2">{s.file}{#if !s.intact}<span class="ml-2 text-warn">⚠ modificado</span>{/if}</td>
            </tr>
          {:else}
            <tr><td colspan="6" class="px-4 py-6 text-center text-muted">Ningún archivo válido.</td></tr>
          {/each}
        </tbody>
      </table>
    </div>
    {#if data.stats.length}
      <div class="rounded-xl border border-border bg-surface px-5 py-4 text-[13px]">
        <p class="font-semibold">Preguntas que más fallan:</p>
        <ul class="mt-1 ml-5 list-disc">
          {#each data.stats.slice(0, 5) as q (q.id)}<li>{q.question}: <b>{q.right}/{q.answered}</b> aciertos</li>{/each}
        </ul>
      </div>
    {/if}
  {/if}
</div>
