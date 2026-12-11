<script lang="ts">
  // Gráfica de líneas sencilla en SVG. Los huecos (null) cortan la línea: no se inventan datos.
  export interface Series {
    label: string
    color: string
    values: (number | null)[]
  }

  let { labels, series, unit = '', height = 180 }: { labels: string[]; series: Series[]; unit?: string; height?: number } = $props()

  const W = 720
  const PAD = { l: 44, r: 12, t: 12, b: 24 }
  const all = $derived(series.flatMap((s) => s.values.filter((v): v is number => v !== null)))
  const max = $derived(all.length ? Math.max(...all) * 1.1 || 1 : 1)
  const n = $derived(Math.max(labels.length, 1))
  const x = (i: number) => PAD.l + (n === 1 ? 0 : (i / (n - 1)) * (W - PAD.l - PAD.r))
  const y = (v: number) => PAD.t + (1 - v / max) * (height - PAD.t - PAD.b)

  function paths(values: (number | null)[]): string {
    let d = ''
    let pen = false
    values.forEach((v, i) => {
      if (v === null) {
        pen = false
        return
      }
      d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `
      pen = true
    })
    return d
  }

  const ticks = $derived([0, 0.5, 1].map((f) => max * f))
  const xTicks = $derived(n <= 1 ? [0] : [0, Math.floor((n - 1) / 2), n - 1])
</script>

{#if all.length === 0}
  <p class="py-8 text-center text-[13px] text-muted">Aún no hay medidas para dibujar.</p>
{:else}
  <svg viewBox="0 0 {W} {height}" class="w-full" role="img" aria-label="Gráfica">
    {#each ticks as t (t)}
      <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} class="stroke-line" stroke-width="1" />
      <text x={PAD.l - 6} y={y(t) + 4} text-anchor="end" class="fill-faint text-[10px]">{Math.round(t)}{unit}</text>
    {/each}
    {#each xTicks as i (i)}
      <text x={x(i)} y={height - 6} text-anchor="middle" class="fill-faint text-[10px]">{labels[i] ?? ''}</text>
    {/each}
    {#each series as s (s.label)}
      <path d={paths(s.values)} fill="none" stroke={s.color} stroke-width="1.8" stroke-linejoin="round" />
      {#if n <= 40}
        {#each s.values as v, i (i)}
          {#if v !== null}<circle cx={x(i)} cy={y(v)} r="2.6" fill={s.color} />{/if}
        {/each}
      {/if}
    {/each}
  </svg>
  <div class="mt-2 flex gap-4 text-[12px] text-muted">
    {#each series as s (s.label)}
      <span class="flex items-center gap-1.5"><span class="h-2 w-2 rounded-full" style="background:{s.color}"></span>{s.label}</span>
    {/each}
  </div>
{/if}
