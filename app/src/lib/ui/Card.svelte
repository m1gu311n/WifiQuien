<script lang="ts">
  import type { Snippet } from 'svelte'

  let {
    title,
    subtitle = '',
    actions,
    children,
    pad = true,
  }: { title?: string; subtitle?: string; actions?: Snippet; children: Snippet; pad?: boolean } = $props()
</script>

<section class="rounded-xl border border-border bg-surface">
  {#if title || actions}
    <header class="flex items-start justify-between gap-4 border-b border-line px-5 py-3">
      <div class="min-w-0">
        {#if title}<h2 class="text-[14px] font-semibold">{title}</h2>{/if}
        {#if subtitle}<p class="mt-0.5 text-[12.5px] leading-relaxed text-muted">{subtitle}</p>{/if}
      </div>
      {#if actions}<div class="flex shrink-0 items-center gap-2">{@render actions()}</div>{/if}
    </header>
  {/if}
  <div class={pad ? 'px-5 py-4' : ''}>{@render children()}</div>
</section>
