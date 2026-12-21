<script lang="ts">
  import type { Snippet } from 'svelte'

  let {
    checked = $bindable(false),
    onchange,
    disabled = false,
    children,
  }: { checked?: boolean; onchange?: (on: boolean) => void; disabled?: boolean; children: Snippet } = $props()
</script>

<label class="flex items-start gap-3 text-[13px] leading-relaxed {disabled ? 'opacity-50' : ''}">
  <input type="checkbox" bind:checked {disabled} onchange={(e) => onchange?.(e.currentTarget.checked)} class="mt-1 accent-[var(--color-accent)]" />
  <span>{@render children()}</span>
</label>
