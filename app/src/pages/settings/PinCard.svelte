<script lang="ts">
  import { errorText } from '../../lib/api'
  import { system } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Modal from '../../lib/ui/Modal.svelte'

  let { has, changed }: { has: boolean; changed: () => void } = $props()
  let mode = $state<'set' | 'remove' | null>(null)
  let current = $state('')
  let pin = $state('')
  let again = $state('')
  let error = $state('')
  let busy = $state(false)
  const field = 'w-full rounded-lg border border-border bg-surface-2 px-3 py-2'

  function open(m: 'set' | 'remove') {
    mode = m
    current = pin = again = error = ''
  }
  async function save() {
    if (mode === 'set' && !pin) return (error = 'Escribe el PIN nuevo.')
    if (mode === 'set' && pin !== again) return (error = 'Los dos PIN no coinciden.')
    busy = true
    try {
      await system.changePin(current, mode === 'set' ? pin : '')
      mode = null
      changed()
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
    }
  }
</script>

<Card title="PIN de administración" subtitle="Opcional. Con PIN, bloquear o desconectar aparatos y enviar avisos de administración lo piden. Al escribirlo queda desbloqueado 5 minutos. Se guarda un hash, nunca el PIN.">
  <div class="flex items-center justify-between gap-4 text-[13px]">
    <span class="text-muted">{has ? 'PIN puesto: las acciones administrativas lo piden.' : 'Sin PIN: las acciones administrativas solo piden confirmación.'}</span>
    <div class="flex shrink-0 gap-2">
      <Btn onclick={() => open('set')}>{has ? 'Cambiar PIN' : 'Poner PIN'}</Btn>
      {#if has}<Btn onclick={() => open('remove')}>Quitar PIN</Btn>{/if}
    </div>
  </div>
</Card>

{#if mode}
  <Modal title={mode === 'remove' ? 'Quitar el PIN' : has ? 'Cambiar el PIN' : 'Poner un PIN'} width="max-w-sm" onclose={() => (mode = null)}>
    <form class="space-y-3" onsubmit={(e) => (e.preventDefault(), save())}>
      {#if has}<label class="block">PIN actual<input type="password" bind:value={current} maxlength="32" autocomplete="off" class={field} /></label>{/if}
      {#if mode === 'set'}
        <label class="block">PIN nuevo (de 4 a 32 caracteres)<input type="password" bind:value={pin} maxlength="32" autocomplete="off" class={field} /></label>
        <label class="block">Repite el PIN nuevo<input type="password" bind:value={again} maxlength="32" autocomplete="off" class={field} /></label>
      {/if}
      <button type="submit" hidden aria-label="Guardar"></button>
    </form>
    {#if error}<p class="text-danger">{error}</p>{/if}
    {#snippet footer()}
      <Btn onclick={() => (mode = null)}>Cancelar</Btn>
      <Btn kind="primary" onclick={save} disabled={busy}>{mode === 'remove' ? 'Quitar' : 'Guardar'}</Btn>
    {/snippet}
  </Modal>
{/if}
