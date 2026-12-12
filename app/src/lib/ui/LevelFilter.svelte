<script lang="ts">
  // Nivel (básico / avanzado) y módulo, enlazados.
  import type { Module } from '../learn'

  let {
    modules,
    level = $bindable(null),
    module = $bindable(null),
    allLevels = true,
    onchange,
  }: {
    modules: Module[]
    level?: string | null
    module?: string | null
    allLevels?: boolean
    onchange?: () => void
  } = $props()

  const shown = $derived(modules.filter((m) => !level || m.level === level))
  const label = (m: Module) => `${m.level === 'SMR' ? 'Básico' : 'Avanzado'} · ${m.name}`

  function levelChanged() {
    if (module && !shown.some((m) => m.code === module)) module = null
    onchange?.()
  }
</script>

<div class="flex flex-wrap items-center gap-2 text-[12.5px]">
  <span class="text-muted">Nivel:</span>
  <select bind:value={level} onchange={levelChanged} class="rounded-md border border-border bg-surface-2 px-2 py-1">
    {#if allLevels}<option value={null}>Todos los temas</option>{/if}
    <option value="SMR">Básico</option>
    <option value="ASIR">Avanzado</option>
  </select>
  <span class="ml-2 text-muted">Módulo:</span>
  <select bind:value={module} onchange={() => onchange?.()} class="min-w-72 rounded-md border border-border bg-surface-2 px-2 py-1">
    <option value={null}>Todos los módulos</option>
    {#each shown as m (m.code)}<option value={m.code}>{label(m)}</option>{/each}
  </select>
</div>
