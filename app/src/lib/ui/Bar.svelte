<script lang="ts">
  // Barra de progreso (0-1) con texto opcional.
  let { value, label = '' }: { value: number; label?: string } = $props()
</script>

<div class="space-y-1.5">
  <div class="h-1.5 overflow-hidden rounded-full bg-surface-2">
    <div class="h-full rounded-full bg-accent transition-all" style="width: {Math.max(0, Math.min(1, value)) * 100}%"></div>
  </div>
  {#if label}<p class="text-[12px] text-muted">{label}</p>{/if}
</div>
