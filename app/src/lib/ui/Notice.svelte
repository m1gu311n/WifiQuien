<script lang="ts">
  import type { Snippet } from 'svelte'
  import Icon from '../Icon.svelte'

  let { level = 'info', children }: { level?: string; children: Snippet } = $props()
  const tone: Record<string, string> = {
    ok: 'border-accent/40 bg-accent-soft',
    ojo: 'border-warn/40 bg-warn-soft',
    riesgo: 'border-danger/40 bg-danger-soft',
    info: 'border-info/40 bg-info-soft',
    manual: 'border-border bg-surface-2',
  }
  const icon: Record<string, string> = { ok: 'check', ojo: 'alert', riesgo: 'alert', info: 'info', manual: 'edit' }
  const color: Record<string, string> = { ok: 'text-accent', ojo: 'text-warn', riesgo: 'text-danger', info: 'text-info', manual: 'text-muted' }
</script>

<div class="flex items-start gap-3 rounded-lg border px-4 py-3 text-[13px] leading-relaxed {tone[level] ?? tone.info}">
  <Icon name={icon[level] ?? 'spark'} class="mt-0.5 shrink-0 {color[level] ?? 'text-info'}" />
  <div class="min-w-0">{@render children()}</div>
</div>
