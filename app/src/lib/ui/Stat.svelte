<script lang="ts">
  let { label, value, hint = '', tone = 'text-text' }: { label: string; value: string; hint?: string; tone?: string } = $props()
</script>

<div class="rounded-xl border border-border bg-surface px-5 py-4">
  <div class="text-2xl font-semibold tabular-nums {tone}">{value}</div>
  <div class="mt-1 text-[12.5px] text-muted">{label}</div>
  {#if hint}<div class="mt-0.5 text-[11.5px] text-faint">{hint}</div>{/if}
</div>
