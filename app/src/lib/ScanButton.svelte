<script lang="ts">
  import Icon from './Icon.svelte'
  import { app } from './state.svelte'

  const pct = $derived(app.progress.total ? Math.round((app.progress.done / app.progress.total) * 100) : 0)
  const label = $derived(
    !app.scanning ? 'Escanear ahora' : app.progress.done < app.progress.total ? `Buscando… ${pct} %` : 'Leyendo nombres…',
  )
</script>

<button
  type="button"
  onclick={() => app.scan()}
  disabled={app.scanning}
  class="relative inline-flex items-center gap-2 overflow-hidden rounded-lg bg-accent px-4 py-2 text-[13.5px] font-semibold
    text-on-accent shadow-[0_0_24px_-6px_var(--color-accent)] transition hover:bg-accent-dark disabled:cursor-wait"
>
  {#if app.scanning}
    <span class="absolute inset-y-0 left-0 bg-white/20 transition-[width] duration-200" style="width: {pct}%"></span>
  {/if}
  <Icon name="scan" class="relative {app.scanning ? 'animate-pulse' : ''}" />
  <span class="relative tabular-nums">{label}</span>
</button>
