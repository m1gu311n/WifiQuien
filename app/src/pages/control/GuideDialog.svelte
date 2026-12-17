<script lang="ts">
  import { openUrl } from '@tauri-apps/plugin-opener'
  import type { Guide } from '../../lib/control'
  import Btn from '../../lib/ui/Btn.svelte'
  import Modal from '../../lib/ui/Modal.svelte'

  let { guide, mac = null, panelUrl = null, onclose }: { guide: Guide; mac?: string | null; panelUrl?: string | null; onclose: () => void } = $props()
</script>

<Modal title={guide.title} {onclose}>
  {#if mac}<p>MAC del aparato: <span class="font-mono select-text">{mac}</span></p>{/if}
  <ol class="list-decimal space-y-1.5 pl-5">{#each guide.steps as s (s)}<li>{s}</li>{/each}</ol>
  <ul class="space-y-2 text-[12.5px] text-muted">{#each guide.notes as n (n)}<li>{n}</li>{/each}</ul>
  {#snippet footer()}
    {#if panelUrl}<Btn onclick={() => openUrl(panelUrl)}>Abrir el panel del router</Btn>{/if}
    <Btn kind="primary" onclick={onclose}>Entendido</Btn>
  {/snippet}
</Modal>
