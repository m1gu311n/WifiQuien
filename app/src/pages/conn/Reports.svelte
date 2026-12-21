<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText } from '../../lib/api'
  import { when } from '../../lib/devices'
  import { askSave, openFile } from '../../lib/learn'
  import { reports, type ReportsView } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Check from '../../lib/ui/Check.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  const PERIODS = [['diario', 'Diario'], ['semanal', 'Semanal'], ['mensual', 'Mensual'], ['personalizado', 'Personalizado']]
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  const today = new Date()
  let period = $state('semanal')
  let from = $state(iso(new Date(today.getTime() - 7 * 86400e3)))
  let to = $state(iso(today))
  let view = $state<ReportsView | null>(null)
  let note = $state<[string, string] | null>(null)
  let saved = $state<string | null>(null)
  let busy = $state('')
  const field = 'rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px] disabled:opacity-50'

  const load = async () => (view = await reports.view())
  onMount(() => load().catch((e) => (note = ['riesgo', errorText(e)])))

  async function save(ext: string) {
    const path = await askSave(`${period}_${period === 'personalizado' ? to : iso(today)}.${ext}`, ext.toUpperCase(), [ext])
    if (!path) return
    busy = ext
    note = saved = null
    try {
      await reports.save(period, from, to, path)
      note = ['ok', `Informe guardado en ${path}`]
      saved = path
      await load()
    } catch (e) {
      note = ['riesgo', errorText(e)]
    } finally {
      busy = ''
    }
  }

  async function auto(p: string, on: boolean) {
    const now = new Set(view?.auto ?? [])
    if (on) now.add(p)
    else now.delete(p)
    busy = 'auto'
    try {
      await reports.auto([...now])
    } catch (e) {
      note = ['riesgo', errorText(e)]
    } finally {
      busy = ''
      await load()
    }
  }
</script>

<div class="mx-auto max-w-5xl space-y-5">
  <div>
    <h1 class="text-xl font-semibold">Informes</h1>
    <p class="text-[13px] text-muted">De un día, una semana, un mes o el periodo que elijas. Solo con los datos guardados en este equipo.</p>
  </div>
  {#if note}
    <Notice level={note[0]}>{note[1]}{#if saved} <button type="button" class="text-accent underline" onclick={() => openFile(saved!)}>Abrir</button>{/if}</Notice>
  {/if}

  <Card title="Generar un informe">
    <div class="flex flex-wrap items-end gap-3 text-[12.5px] text-muted">
      <label class="space-y-1"><span class="block">Periodo</span>
        <select bind:value={period} class={field}>{#each PERIODS as [id, l] (id)}<option value={id}>{l}</option>{/each}</select></label>
      <label class="space-y-1"><span class="block">Desde</span><input type="date" bind:value={from} disabled={period !== 'personalizado'} class={field} /></label>
      <label class="space-y-1"><span class="block">Hasta</span><input type="date" bind:value={to} disabled={period !== 'personalizado'} class={field} /></label>
      <div class="flex gap-2">
        <Btn kind="primary" onclick={() => save('pdf')} disabled={!!busy}>{busy === 'pdf' ? 'Creando el PDF…' : 'Guardar PDF'}</Btn>
        <Btn onclick={() => save('html')} disabled={!!busy}>Guardar HTML</Btn>
        <Btn onclick={() => save('csv')} disabled={!!busy}>Guardar CSV</Btn>
      </div>
    </div>
  </Card>

  <Card title="Informes programados" subtitle="Se generan solos cuando toca, mientras WifiQuién está abierto, y se guardan en la carpeta de informes.">
    {#snippet actions()}<Btn onclick={() => reports.openFolder()}>Abrir carpeta</Btn>{/snippet}
    <div class="flex gap-6">
      {#each PERIODS.slice(0, 3) as [id, l] (id)}
        <Check checked={view?.auto.includes(id) ?? false} disabled={busy === 'auto'} onchange={(on) => auto(id, on)}>{l}</Check>
      {/each}
    </div>
  </Card>

  <Card title="Informes generados" pad={false}>
    {#if !view?.rows.length}
      <p class="py-8 text-center text-[13px] text-muted">Todavía no has generado ningún informe.</p>
    {:else}
      <table class="w-full text-[13px]">
        <thead class="text-left text-[12px] text-faint"><tr><th class="px-5 py-2 font-normal">Generado</th><th class="font-normal">Periodo</th><th class="font-normal">Desde</th><th class="font-normal">Hasta</th><th class="px-5 font-normal">Archivo</th></tr></thead>
        <tbody>
          {#each view.rows as r, i (i)}
            <tr class="border-t border-line">
              <td class="px-5 py-2 whitespace-nowrap">{when(r.at)}</td><td>{r.label}</td>
              <td class="text-muted">{when(r.since)}</td><td class="text-muted">{when(r.until)}</td>
              <td class="max-w-72 truncate px-5" title={r.path}>
                {#if r.path && r.exists}<button type="button" class="text-accent hover:underline" onclick={() => openFile(r.path!)}>{r.path.split(/[\\/]/).pop()}</button>
                {:else}<span class="text-faint">{r.path ? 'movido o borrado' : '—'}</span>{/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </Card>
</div>
