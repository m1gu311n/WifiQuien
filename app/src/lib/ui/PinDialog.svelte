<script lang="ts">
  // Pide el PIN de administración cuando una acción lo necesita (ver app.admin).
  import { errorText } from '../api'
  import { control } from '../control'
  import Btn from './Btn.svelte'
  import Modal from './Modal.svelte'

  let { onresult }: { onresult: (ok: boolean) => void } = $props()
  let pin = $state('')
  let error = $state<string | null>(null)
  let busy = $state(false)

  async function submit() {
    busy = true
    error = null
    try {
      if (await control.unlock(pin)) return onresult(true)
      error = 'PIN incorrecto.'
      pin = ''
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
    }
  }
</script>

<Modal title="PIN de administración" subtitle="Esta acción afecta a otros aparatos." width="max-w-sm" onclose={() => onresult(false)}>
  <form onsubmit={(e) => (e.preventDefault(), submit())}>
    <!-- svelte-ignore a11y_autofocus -->
    <input type="password" bind:value={pin} autofocus maxlength="32" autocomplete="off" aria-label="PIN" class="w-full rounded-lg border border-border bg-surface-2 px-3 py-2" />
  </form>
  {#if error}<p class="text-danger">{error}</p>{/if}
  {#snippet footer()}
    <Btn onclick={() => onresult(false)}>Cancelar</Btn>
    <Btn kind="primary" onclick={submit} disabled={busy || !pin}>Continuar</Btn>
  {/snippet}
</Modal>
