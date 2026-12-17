<script lang="ts">
  import { openUrl } from '@tauri-apps/plugin-opener'
  import { onMount } from 'svelte'
  import { errorText, guard, LEVEL_TONE } from '../../lib/api'
  import { control, type RouterCheck, type RouterView } from '../../lib/control'
  import { when } from '../../lib/devices'
  import Icon from '../../lib/Icon.svelte'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let view = $state<RouterView | null>(null)
  let error = $state<string | null>(null)
  let busy = $state(false)
  let editing = $state(false)
  let serial = $state('')
  let copied = $state(false)

  async function run(action: () => Promise<RouterView>) {
    busy = true
    error = null
    try {
      view = await action()
      return true
    } catch (e) {
      error = errorText(e)
      return false
    } finally {
      busy = false
    }
  }
  onMount(() => run(control.router))

  async function toggle(c: RouterCheck, done: boolean) {
    await guard.setRiskStatus(c.id, done ? 'resuelto' : null, true)
    await run(control.router)
  }
  async function saveSerial() {
    if (await run(() => control.setSerial(serial))) editing = false
  }
  async function copy() {
    await navigator.clipboard.writeText(view!.serial!)
    copied = true
    setTimeout(() => (copied = false), 2000)
  }

  const level = (c: RouterCheck) => (view?.done.includes(c.id) && c.status === 'manual' ? 'ok' : c.status)
  const ORDER: Record<string, number> = { riesgo: 0, ojo: 1, manual: 2, ok: 3 }
  const ICON: Record<string, string> = { ok: 'check', ojo: 'alert', riesgo: 'alert', manual: 'edit' }
  const sorted = $derived([...(view?.checks ?? [])].sort((a, b) => ORDER[level(a)] - ORDER[level(b)]))
  const count = (l: string) => sorted.filter((c) => level(c) === l).length
</script>

<div class="mx-auto max-w-5xl space-y-5">
  <div class="flex items-start justify-between gap-6">
    <p class="text-[13px] text-muted">
      Comprobaciones automáticas de tu router y una lista guiada de lo que solo puedes mirar tú. Nunca se prueban contraseñas ni
      se cambia nada.
    </p>
    <div class="shrink-0"><Btn kind="primary" disabled={busy || app.lab} onclick={() => run(control.review)}>{busy && view ? 'Revisando…' : 'Revisar mi router'}</Btn></div>
  </div>

  {#if error}<Notice level="riesgo">{error}</Notice>{/if}
  {#if app.lab}<Notice level="manual">La revisión mira tu router de verdad: no está disponible en el laboratorio.</Notice>{/if}

  {#if view}
    <section class="rounded-xl border border-border bg-surface px-5 py-4 text-[13px]">
      <div class="flex items-start gap-4">
        <Icon name="router" size={30} class="mt-0.5 shrink-0 text-accent" />
        <div class="min-w-0 flex-1">
          <h2 class="text-[16px] font-semibold">{view.model ?? 'Modelo sin identificar'}</h2>
          <p class="mt-1 leading-relaxed text-muted">{view.advice || 'Pulsa «Revisar mi router» para empezar. Tarda unos segundos.'}</p>
          {#if view.reviewed_at}<p class="mt-1 text-[12px] text-faint">Última revisión: {when(view.reviewed_at)}</p>{/if}
        </div>
        {#if view.panel_url}<Btn small onclick={() => openUrl(view!.panel_url!)}>Abrir el panel</Btn>{/if}
      </div>
      <div class="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
        {#if editing}
          <input bind:value={serial} maxlength="64" placeholder="Viene en la pegatina (vacío para borrarlo)" aria-label="Número de serie" class="w-80 rounded-lg border border-border bg-surface-2 px-3 py-1" />
          <Btn small kind="primary" disabled={busy} onclick={saveSerial}>Guardar</Btn>
          <Btn small onclick={() => (editing = false)}>Cancelar</Btn>
        {:else}
          <span class="text-muted">Número de serie:</span>
          {#if view.serial}
            <span class="font-mono select-text">{view.serial}</span>
            <span class="text-[12px] text-faint">({view.serial_source === 'router' ? 'lo anuncia el propio router' : 'escrito a mano'})</span>
            <Btn small onclick={copy}>{copied ? 'Copiado' : 'Copiar'}</Btn>
          {:else}
            <span class="text-[12.5px] text-faint">{view.reviewed_at ? 'tu router no lo publica; viene en la pegatina de debajo' : 'sin comprobar'}</span>
          {/if}
          {#if view.serial_source !== 'router'}
            <Btn small kind="ghost" onclick={() => ((serial = view?.serial ?? ''), (editing = true))}>Escribirlo a mano</Btn>
          {/if}
        {/if}
      </div>
    </section>

    {#if sorted.length}
      <p class="text-[13.5px] font-medium">
        <span class="text-accent">{count('ok')} bien</span> · <span class="text-warn">{count('ojo')} a revisar</span> ·
        <span class="text-danger">{count('riesgo')} de riesgo</span> · <span class="text-info">{count('manual')} por comprobar tú</span>
      </p>
      <ul class="space-y-2.5">
        {#each sorted as c (c.id)}
          <li class="flex gap-4 rounded-xl border border-border bg-surface px-5 py-3.5 text-[13px]">
            <Icon name={ICON[level(c)]} class="mt-0.5 shrink-0 {level(c) === 'manual' ? 'text-info' : LEVEL_TONE[level(c)]}" />
            <div class="min-w-0 flex-1">
              <h3 class="font-semibold">{c.title}</h3>
              <p class="mt-0.5 leading-relaxed text-muted">{c.detail}</p>
              {#if c.fix}<p class="mt-1 leading-relaxed"><span class="text-faint">{c.status === 'ok' ? 'Consejo' : 'Cómo arreglarlo'}:</span> {c.fix}</p>{/if}
              {#if c.status === 'manual'}
                <label class="mt-2 inline-flex items-center gap-2"><input type="checkbox" checked={view.done.includes(c.id)} onchange={(e) => toggle(c, e.currentTarget.checked)} /> Ya lo he comprobado</label>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</div>
