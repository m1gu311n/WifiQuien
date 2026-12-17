<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { errorText, onEvent } from '../../lib/api'
  import { actionable, control, type ControlView, type ScheduleRow } from '../../lib/control'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Modal from '../../lib/ui/Modal.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  const DAYS = ['L', 'M', 'X', 'J', 'V', 'S', 'D']
  const blank = () => ({ key: '', name: '', kind: '', start: '22:00', end: '07:00', days: [] as string[], from: '', to: '' })

  let view = $state<ControlView | null>(null)
  let error = $state<string | null>(null)
  let message = $state<string | null>(null)
  let formError = $state<string | null>(null)
  let adding = $state(false)
  let deleting = $state<ScheduleRow | null>(null)
  let busy = $state(false)
  let form = $state(blank())
  let off: (() => void) | undefined

  async function load() {
    try {
      view = await control.view()
    } catch (e) {
      error = errorText(e)
    }
  }
  onMount(async () => {
    off = await onEvent('control-changed', load)
    await load()
  })
  onDestroy(() => off?.())

  /** Desactiva, activa o borra. Si el bloqueo lo puso el usuario a mano, le recuerda que lo quite. */
  async function change(s: ScheduleRow, action: () => Promise<void>) {
    busy = true
    error = message = null
    try {
      const done = await app.admin(async () => (await action(), true))
      if (done && s.enabled && s.last_action === 'aviso_poner') {
        message = `Si bloqueaste ${s.mac} en el panel del router por este horario, quítalo allí: WifiQuién no puede hacerlo.`
      }
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
      await load()
    }
  }

  function open() {
    form = { ...blank(), kind: view?.adapter.default_scope ?? 'wifi' }
    formError = null
    adding = true
  }

  function remove() {
    const s = deleting!
    deleting = null
    change(s, () => control.deleteSchedule(s.id))
  }

  async function save() {
    busy = true
    formError = null
    try {
      const ok = await app.admin(async () => {
        await control.addSchedule({
          key: form.key,
          name: form.name,
          kind: form.kind,
          start: form.start,
          end: form.end,
          days: DAYS.filter((d) => form.days.includes(d)).join(','),
          date_from: form.from || null,
          date_to: form.to || null,
        })
        return true
      })
      if (ok) adding = false
    } catch (e) {
      formError = errorText(e)
    } finally {
      busy = false
      await load()
    }
  }

  const list = $derived(actionable(app.devices))
  const field = 'rounded-lg border border-border bg-surface-2 px-3 py-1.5'
</script>

<div class="mx-auto max-w-6xl space-y-5">
  <div class="flex items-start justify-between gap-6">
    <p class="text-[13px] text-muted">
      Franjas horarias por aparato (por ejemplo, sin Internet de 22:00 a 07:00). Se guardan y siguen ahí al cerrar la aplicación.
    </p>
    <div class="shrink-0"><Btn kind="primary" disabled={!view?.adapter.scopes.length} onclick={open}>Nuevo horario…</Btn></div>
  </div>

  {#if error}<Notice level="riesgo">{error}</Notice>{/if}
  {#if message}<Notice level="ojo">{message}</Notice>{/if}
  {#if view}
    <Notice level="info">{view.where_enforced}</Notice>
    {#if app.lab}<Notice level="manual">En el laboratorio puedes crear horarios para practicar, pero no se ejecutan.</Notice>{/if}
    <Card pad={false}>
      {#if view.schedules.length === 0}
        <p class="px-5 py-8 text-center text-[13px] text-muted">No hay ningún horario.</p>
      {:else}
        <ul class="divide-y divide-line">
          {#each view.schedules as s (s.id)}
            <li class="flex items-center gap-4 px-5 py-3 text-[13px] {s.enabled ? '' : 'opacity-60'}">
              <div class="min-w-0 flex-1">
                <div class="truncate font-medium">{s.name} <span class="ml-1 font-mono text-[12px] font-normal text-faint">{s.mac}</span></div>
                <div class="text-[12.5px]">{s.enabled ? s.text : 'Desactivado'}</div>
                <div class="text-[12px] text-faint">{s.scope_label} · {s.action_label === '—' ? 'Aún no ha actuado' : s.action_label}</div>
              </div>
              <Btn small disabled={busy} onclick={() => change(s, () => control.enableSchedule(s.id, !s.enabled))}>{s.enabled ? 'Desactivar' : 'Activar'}</Btn>
              <Btn small kind="danger" disabled={busy} onclick={() => (deleting = s)}>Borrar</Btn>
            </li>
          {/each}
        </ul>
      {/if}
    </Card>
  {/if}
</div>

{#if adding && view}
  <Modal title="Nuevo horario" subtitle={view.where_enforced} onclose={() => (adding = false)}>
    {#if formError}<Notice level="riesgo">{formError}</Notice>{/if}
    <label class="block space-y-1">
      <span class="text-muted">Aparato</span>
      <select bind:value={form.key} class="{field} w-full">
        <option value="" disabled>{list.length ? 'Elige un aparato' : 'Haz un escaneo primero'}</option>
        {#each list as d (d.key)}<option value={d.key}>{d.name} · {d.mac}</option>{/each}
      </select>
    </label>
    <label class="block space-y-1">
      <span class="text-muted">Qué se bloquea</span>
      <select bind:value={form.kind} class="{field} w-full">{#each view.adapter.scopes as s (s.id)}<option value={s.id}>{s.label}</option>{/each}</select>
    </label>
    <label class="block space-y-1">
      <span class="text-muted">Nombre (opcional)</span>
      <input bind:value={form.name} maxlength="80" placeholder="Por ejemplo: hora de dormir" class="{field} w-full" />
    </label>
    <div class="flex gap-4">
      <label class="space-y-1"><span class="block text-muted">Desde</span><input type="time" bind:value={form.start} class={field} /></label>
      <label class="space-y-1"><span class="block text-muted">Hasta</span><input type="time" bind:value={form.end} class={field} /></label>
    </div>
    {#if form.start > form.end}<p class="text-[12.5px] text-muted">Termina al día siguiente.</p>{/if}
    <fieldset>
      <legend class="mb-1 text-muted">Días en que empieza (ninguno = todos)</legend>
      <div class="flex gap-1.5">
        {#each DAYS as d (d)}
          <label class="cursor-pointer rounded-md border px-3 py-1 {form.days.includes(d) ? 'border-accent bg-accent-soft text-accent' : 'border-border text-muted'}">
            <input type="checkbox" value={d} bind:group={form.days} class="sr-only" />{d}
          </label>
        {/each}
      </div>
    </fieldset>
    <div class="flex gap-4">
      <label class="space-y-1"><span class="block text-muted">Primer día (opcional)</span><input type="date" bind:value={form.from} class={field} /></label>
      <label class="space-y-1"><span class="block text-muted">Último día (opcional)</span><input type="date" bind:value={form.to} class={field} /></label>
    </div>
    {#snippet footer()}
      <Btn onclick={() => (adding = false)}>Cancelar</Btn>
      <Btn kind="primary" disabled={busy || !form.key || !form.start || !form.end} onclick={save}>Guardar</Btn>
    {/snippet}
  </Modal>
{/if}

{#if deleting}
  {@const s = deleting}
  <Modal title="Borrar horario" width="max-w-md" onclose={() => (deleting = null)}>
    <p>¿Borrar «{s.name}»? Si ahora está bloqueando el aparato, se quitará ese bloqueo.</p>
    {#snippet footer()}
      <Btn onclick={() => (deleting = null)}>Cancelar</Btn>
      <Btn kind="danger" onclick={remove}>Borrar</Btn>
    {/snippet}
  </Modal>
{/if}
