<script lang="ts">
  // Pestañas internas de una página (las del menú van en App.svelte).
  let { tabs, value = $bindable() }: { tabs: { id: string; label: string }[]; value: string } = $props()
</script>

<div class="flex gap-1 rounded-lg border border-border bg-surface-2 p-1">
  {#each tabs as t (t.id)}
    <button
      type="button"
      onclick={() => (value = t.id)}
      class="rounded-md px-3 py-1 text-[12.5px] {value === t.id ? 'bg-surface text-text shadow' : 'text-muted hover:text-text'}"
      >{t.label}</button
    >
  {/each}
</div>
