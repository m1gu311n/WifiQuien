<script lang="ts">
  import type { Snippet } from 'svelte'

  let {
    onclick,
    kind = 'secondary',
    disabled = false,
    small = false,
    children,
  }: {
    onclick?: () => void
    kind?: 'primary' | 'secondary' | 'ghost' | 'danger'
    disabled?: boolean
    small?: boolean
    children: Snippet
  } = $props()

  const styles = {
    primary: 'bg-accent text-on-accent hover:bg-accent-dark font-medium',
    secondary: 'border border-border bg-surface-2 text-text hover:border-accent/60',
    ghost: 'text-accent hover:bg-accent-soft',
    danger: 'border border-danger/50 text-danger hover:bg-danger/10',
  }
</script>

<button
  type="button"
  {onclick}
  {disabled}
  class="inline-flex items-center gap-1.5 rounded-lg {small ? 'px-2.5 py-1 text-[12px]' : 'px-3.5 py-1.5 text-[13px]'} transition-colors disabled:cursor-not-allowed disabled:opacity-50 {styles[kind]}"
>
  {@render children()}
</button>
