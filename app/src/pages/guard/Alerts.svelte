<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { errorText, guard, onEvent, SEVERITY_TONE, shortDate, type Alert, type AlertCategory } from '../../lib/api'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let list = $state<Alert[]>([])
  let cats = $state<AlertCategory[]>([])
  let onlyOpen = $state(true)
  let category = $state('')
  let minSeverity = $state('')
  let open = $state<number | null>(null)
  let showSettings = $state(false)
  let error = $state<string | null>(null)
  let off: (() => void) | undefined

  async function load() {
    try {
      list = await guard.alerts(onlyOpen, category || null, minSeverity || null)
    } catch (e) {
      error = errorText(e)
    }
  }

  async function review(a: Alert) {
    await guard.review(a.id, !a.reviewed)
    await load()
  }

  async function reviewAll() {
    await guard.reviewAll()
    await load()
  }

  async function setCat(c: AlertCategory) {
    await guard.setCategory(c.id, c.enabled, c.notify)
  }

  onMount(async () => {
    cats = await guard.categories()
    await load()
    off = await onEvent('alerts-new', load)
  })
  onDestroy(() => off?.())

  const catLabel = (id: string) => cats.find((c) => c.id === id)?.label ?? id
</script>

<div class="mx-auto max-w-5xl space-y-5">
  <div class="flex items-end justify-between">
    <div>
      <h1 class="text-xl font-semibold">Alertas</h1>
      <p class="text-[13px] text-muted">Todo lo que WifiQuién ha visto y conviene mirar, con el motivo y qué hacer.</p>
    </div>
    <div class="flex gap-2">
      <Btn onclick={() => (showSettings = !showSettings)}>{showSettings ? 'Ver alertas' : 'Qué avisar'}</Btn>
      <Btn kind="primary" onclick={reviewAll} disabled={!list.some((a) => !a.reviewed)}>Marcar todas como revisadas</Btn>
    </div>
  </div>
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  {#if showSettings}
    <Card title="Qué avisar" subtitle="Desactiva las categorías que no te interesen. «Notificar» la muestra también como notificación de Windows.">
      <table class="w-full text-[13px]">
        <thead class="text-left text-[12px] text-faint"><tr><th class="py-1 font-normal">Categoría</th><th class="font-normal">Activa</th><th class="font-normal">Notificar</th></tr></thead>
        <tbody>
          {#each cats as c (c.id)}
            <tr class="border-t border-line">
              <td class="py-2">{c.label}</td>
              <td><input type="checkbox" bind:checked={c.enabled} onchange={() => setCat(c)} /></td>
              <td><input type="checkbox" bind:checked={c.notify} disabled={!c.enabled} onchange={() => setCat(c)} /></td>
            </tr>
          {/each}
        </tbody>
      </table>
    </Card>
  {:else}
    <div class="flex flex-wrap items-center gap-3 text-[12.5px]">
      <label class="flex items-center gap-1.5 text-muted"><input type="checkbox" bind:checked={onlyOpen} onchange={load} /> Solo sin revisar</label>
      <select bind:value={category} onchange={load} class="rounded-md border border-border bg-surface-2 px-2 py-1">
        <option value="">Todas las categorías</option>
        {#each cats as c (c.id)}<option value={c.id}>{c.label}</option>{/each}
      </select>
      <select bind:value={minSeverity} onchange={load} class="rounded-md border border-border bg-surface-2 px-2 py-1">
        <option value="">Cualquier gravedad</option>
        <option value="baja">Baja o más</option>
        <option value="media">Media o más</option>
        <option value="alta">Alta o más</option>
      </select>
    </div>

    {#if list.length === 0}
      <Card><p class="py-8 text-center text-[13.5px] text-muted">{onlyOpen ? 'No hay alertas pendientes. 👍' : 'Aún no hay alertas.'}</p></Card>
    {:else}
      <ul class="space-y-2">
        {#each list as a (a.id)}
          <li class="rounded-xl border border-border bg-surface {a.reviewed ? 'opacity-60' : ''}">
            <button type="button" class="flex w-full items-center gap-3 px-5 py-3 text-left" onclick={() => (open = open === a.id ? null : a.id)}>
              <span class="w-20 shrink-0 text-[12px] font-medium {SEVERITY_TONE[a.severity]}">{a.severity_label}</span>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-[13.5px] font-medium">{a.title}</span>
                <span class="block text-[12px] text-faint">{catLabel(a.category)} · {shortDate(a.at)}</span>
              </span>
              {#if a.reviewed}<span class="text-[11.5px] text-faint">revisada</span>{/if}
            </button>
            {#if open === a.id}
              <div class="space-y-2 border-t border-line px-5 py-3 text-[13px] leading-relaxed">
                {#if a.detail}<p>{a.detail}</p>{/if}
                {#if a.reason}<p><span class="text-muted">Por qué:</span> {a.reason}</p>{/if}
                {#if a.advice}<p><span class="text-muted">Qué hacer:</span> {a.advice}</p>{/if}
                <Btn small onclick={() => review(a)}>{a.reviewed ? 'Marcar como pendiente' : 'Marcar como revisada'}</Btn>
              </div>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</div>
