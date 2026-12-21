<script lang="ts">
  // Otro equipo emparejado pide autorización: hay que contestar sí o no.
  import { agent, type AgentMessage } from './system'
  import Btn from './ui/Btn.svelte'
  import Modal from './ui/Modal.svelte'

  let { message, onclose }: { message: AgentMessage; onclose: () => void } = $props()

  async function answer(accept: boolean) {
    await agent.answer(message.id, accept).catch(() => false)
    onclose()
  }
</script>

<!-- Cerrar sin contestar la deja pendiente en Configuración -->
<Modal title="Solicitud de {message.sender_name || 'otro equipo'}" width="max-w-md" {onclose}>
  {#if message.title}<p class="font-semibold">{message.title}</p>{/if}
  {#if message.text}<p class="break-words whitespace-pre-wrap">{message.text}</p>{/if}
  <p class="text-muted">¿Lo autorizas?</p>
  {#snippet footer()}
    <Btn onclick={() => answer(false)}>Rechazar</Btn>
    <Btn kind="primary" onclick={() => answer(true)}>Autorizar</Btn>
  {/snippet}
</Modal>
