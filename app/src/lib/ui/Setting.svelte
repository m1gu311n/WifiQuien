<script lang="ts">
  // Casilla ligada a un ajuste guardado («1» o «0»).
  import type { Snippet } from 'svelte'
  import { api } from '../api'
  import Check from './Check.svelte'

  let { name, initial = false, onsaved, children }: { name: string; initial?: boolean; onsaved?: (on: boolean) => void; children: Snippet } = $props()
  let on = $state(false)

  $effect(() => {
    api.getSetting(name).then((v) => (on = v === null || v === '' ? initial : v === '1'))
  })

  async function save(value: boolean) {
    await api.setSetting(name, value ? '1' : '0')
    onsaved?.(value)
  }
</script>

<Check bind:checked={on} onchange={save}>{@render children()}</Check>
