<script lang="ts">
  import type { Snippet } from 'svelte'

  let {
    title,
    subtitle = '',
    width = 'max-w-xl',
    onclose,
    children,
    footer,
  }: { title: string; subtitle?: string; width?: string; onclose: () => void; children: Snippet; footer: Snippet } = $props()
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />

<div class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-6">
  <div class="flex max-h-[86vh] w-full {width} flex-col overflow-hidden rounded-2xl border border-border bg-bg text-[13px] shadow-2xl" role="dialog" aria-modal="true" aria-label={title}>
    <header class="border-b border-line px-6 py-4">
      <h2 class="text-[16px] font-semibold">{title}</h2>
      {#if subtitle}<p class="mt-1 text-muted">{subtitle}</p>{/if}
    </header>
    <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-4">{@render children()}</div>
    <footer class="flex justify-end gap-2 border-t border-line px-6 py-3">{@render footer()}</footer>
  </div>
</div>
