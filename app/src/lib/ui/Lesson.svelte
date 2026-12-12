<script lang="ts">
  // Una ficha del temario: texto y el comando para probarlo.
  import type { LessonCard } from '../learn'
  import Btn from './Btn.svelte'

  let { card, moduleName = '', showCommand = true }: { card: LessonCard; moduleName?: string; showCommand?: boolean } = $props()
  let copied = $state(false)

  async function copy() {
    await navigator.clipboard.writeText(card.command)
    copied = true
    setTimeout(() => (copied = false), 1500)
  }
</script>

<article class="space-y-4">
  <div class="lesson">
    {#if moduleName}<p class="!mt-0 text-[12px] text-faint">{moduleName}</p>{/if}
    <h2>{card.title}</h2>
    <!-- eslint-disable-next-line svelte/no-at-html-tags -- texto del temario, viene del propio programa -->
    {@html card.body}
  </div>
  {#if showCommand && card.command}
    <div class="rounded-lg border border-border bg-surface-2 px-4 py-3">
      <div class="mb-2 text-[12.5px]"><b>Pruébalo tú</b> <span class="text-muted">— abre PowerShell o una terminal y escribe:</span></div>
      <div class="flex items-center gap-2">
        <code class="min-w-0 flex-1 select-text rounded-md bg-bg px-3 py-2 font-mono text-[12.5px] text-accent">{card.command}</code>
        <Btn small onclick={copy}>{copied ? 'Copiado' : 'Copiar'}</Btn>
      </div>
      {#if card.hint}<p class="mt-2 text-[12px] text-muted">{card.hint}</p>{/if}
    </div>
  {/if}
</article>
