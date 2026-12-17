<script lang="ts">
  // Confirmación de un bloqueo: elegir aparato (si no viene dado), avisos, ámbito, duración y motivo.
  import { onMount } from 'svelte'
  import { errorText } from '../../lib/api'
  import { actionable, control, type Precheck } from '../../lib/control'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Modal from '../../lib/ui/Modal.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let {
    deviceKey = null,
    pause = false,
    onclose,
    ondone,
  }: { deviceKey?: string | null; pause?: boolean; onclose: () => void; ondone: (status: string) => void } = $props()

  const list = $derived(actionable(app.devices))
  let key = $state('')
  let pc = $state<Precheck | null>(null)
  let scope = $state('')
  let minutes = $state(60)
  let temporary = $state(false)
  let reason = $state('')
  let error = $state<string | null>(null)
  let busy = $state(false)

  onMount(() => {
    key = deviceKey ?? ''
    temporary = pause
    if (key) check()
  })

  async function check() {
    error = null
    pc = null
    const asked = key
    try {
      const r = await control.precheck(asked)
      if (asked !== key) return
      pc = r
      scope = pause && r.adapter.scopes.some((s) => s.id === 'pausa') ? 'pausa' : r.adapter.default_scope
    } catch (e) {
      error = errorText(e)
    }
  }

  async function submit() {
    busy = true
    error = null
    try {
      const mins = temporary || scope === 'pausa' ? minutes : null
      const status = await app.admin(() => control.block(key, reason, pc!.automatic ? scope : null, mins))
      if (status !== undefined) ondone(status)
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
    }
  }

  const ready = $derived(!!pc && pc.problems.length === 0)
  const timed = $derived(temporary || scope === 'pausa')
  const valid = $derived(!timed || (Number.isInteger(minutes) && minutes >= 5 && minutes <= 43200))
  const field = 'rounded-lg border border-border bg-surface-2 px-3 py-1.5'
</script>

<Modal title={pause ? 'Pausar Internet de un aparato' : 'Bloquear aparato'} width="max-w-2xl" {onclose}>
  {#if !deviceKey}
    <label class="block space-y-1">
      <span class="text-muted">Aparato</span>
      <select bind:value={key} onchange={check} class="{field} w-full">
        <option value="" disabled>Elige un aparato</option>
        {#each list as d (d.key)}<option value={d.key}>{d.name} · {d.ip ?? 'sin IP'} · {d.mac}</option>{/each}
      </select>
      {#if !list.length}<span class="text-warn">No hay aparatos que se puedan bloquear. Haz un escaneo primero.</span>{/if}
    </label>
  {/if}

  {#if error}<Notice level="riesgo">{error}</Notice>{/if}
  {#if key && !pc && !error}<p class="text-muted">Comprobando…</p>{/if}

  {#if pc}
    {#if pc.device}
      <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-lg border border-border bg-surface px-4 py-3">
        <dt class="text-muted">Nombre</dt><dd>{pc.name}</dd>
        <dt class="text-muted">IP</dt><dd class="font-mono">{pc.device.ip ?? '—'}</dd>
        <dt class="text-muted">MAC</dt><dd class="font-mono select-text">{pc.device.mac ?? '—'}</dd>
        <dt class="text-muted">Fabricante</dt><dd>{pc.device.vendor ?? '—'}</dd>
      </dl>
    {/if}
    {#each pc.problems as p (p)}<Notice level="riesgo">{p}</Notice>{/each}
    {#if ready}
      {#each pc.warnings as w (w)}<Notice level="ojo">{w}</Notice>{/each}
      {#if pc.automatic}
        {#if pc.adapter.scopes.length > 1}
          <label class="block space-y-1">
            <span class="text-muted">Qué se bloquea</span>
            <select bind:value={scope} class="{field} w-full">{#each pc.adapter.scopes as s (s.id)}<option value={s.id}>{s.label}</option>{/each}</select>
          </label>
        {/if}
        <Notice level="ok">
          {pc.adapter.name} admite el bloqueo desde WifiQuién. Se aplicará y se comprobará.
          {#if !pc.adapter.tested}<div class="text-warn">Es experimental: no se ha probado en un aparato real.</div>{/if}
        </Notice>
      {:else if pc.adapter.is_gateway}
        <Notice level="riesgo">El gateway no responde ahora, así que no se puede bloquear. Compruébalo en Router y gateway.</Notice>
      {:else}
        <Notice level="manual">
          <b>Tu router no permite bloquear desde otro programa.</b> WifiQuién registra el bloqueo, te guía para aplicarlo en
          el router y comprueba después que el aparato deja de conectarse.
          <ol class="mt-2 list-decimal space-y-1 pl-5">{#each pc.guide.steps as s (s)}<li>{s}</li>{/each}</ol>
        </Notice>
      {/if}
      <div class="flex items-center gap-3">
        {#if scope !== 'pausa'}
          <label class="flex items-center gap-2"><input type="checkbox" bind:checked={temporary} /> Solo durante un tiempo</label>
        {/if}
        {#if timed}
          <label class="flex items-center gap-2">Duración <input type="number" min="5" max="43200" bind:value={minutes} class="{field} w-24" /> minutos</label>
        {/if}
      </div>
      <label class="block space-y-1">
        <span class="text-muted">Motivo (opcional, queda en el registro)</span>
        <input bind:value={reason} maxlength="200" placeholder="Por ejemplo: no lo reconozco" class="{field} w-full" />
      </label>
    {/if}
  {/if}

  {#snippet footer()}
    <Btn onclick={onclose}>Cancelar</Btn>
    <Btn kind="danger" onclick={submit} disabled={!ready || busy || !valid || (pc?.adapter.is_gateway && !pc.automatic)}>
      {busy ? 'Aplicando…' : pc && !pc.automatic ? 'Registrar bloqueo' : pause ? 'Pausar' : 'Bloquear'}
    </Btn>
  {/snippet}
</Modal>
