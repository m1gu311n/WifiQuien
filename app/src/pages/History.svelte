<script lang="ts">
  import { api, errorText, EVENT_LABELS, type HistoryEvent } from '../lib/api'

  let events = $state<HistoryEvent[]>([])
  let error = $state<string | null>(null)

  $effect(() => {
    api.events(300).then((e) => (events = e)).catch((e) => (error = errorText(e)))
  })

  const TONE: Record<string, string> = { nuevo: 'text-warn', sale: 'text-muted', entra: 'text-accent' }
</script>

<div class="mx-auto max-w-6xl">
  {#if error}
    <p class="text-danger">{error}</p>
  {:else if events.length === 0}
    <p class="py-10 text-center text-muted">Todavía no hay historial. Aparecerá a partir del segundo escaneo.</p>
  {:else}
    <ol class="divide-y divide-line rounded-xl border border-border bg-surface">
      {#each events as e, i (i)}
        <li class="flex items-center gap-4 px-5 py-2.5 text-[13px]">
          <span class="w-36 shrink-0 font-mono text-[12px] text-faint">{e.at.replace('T', ' ')}</span>
          <span class="w-44 shrink-0 {TONE[e.kind] ?? 'text-info'}">{EVENT_LABELS[e.kind] ?? e.kind}</span>
          <span class="flex-1 truncate">{e.name}</span>
          <span class="truncate text-muted">{e.detail ?? e.ip ?? ''}</span>
        </li>
      {/each}
    </ol>
  {/if}
</div>
