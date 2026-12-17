<script lang="ts">
  // Identificación: actividad de cada aparato según los escaneos.
  import { dev, when, type IntelRow } from '../lib/devices'
  import { app } from '../lib/state.svelte'
  import Notice from '../lib/ui/Notice.svelte'

  let days = $state(7)
  let rows = $state<IntelRow[]>([])
  let picked = $state<IntelRow | null>(null)

  $effect(() => {
    void [days, app.devices]
    dev.intel(days).then((r) => {
      rows = r
      picked = r.find((x) => x.device.key === picked?.device.key) ?? null
    })
  })

  const trust = (r: IntelRow) => r.device.trust ?? (r.device.known ? 'conocido' : 'sin reconocer')
  const osText = (r: IntelRow) =>
    !r.profile.os || r.profile.os.name === 'Desconocido' ? 'Desconocido' : `${r.profile.os.name} (${Math.round(r.profile.os.confidence * 100)} %)`
</script>

<div class="mx-auto flex h-full max-w-6xl flex-col gap-4">
  <div class="flex items-start gap-4">
    <div class="flex-1">
      <Notice level="info">
        El tiempo conectado es una estimación: entre dos escaneos no se sabe qué pasó. No hay datos de qué aplicaciones
        usa cada aparato ni de qué páginas visita, y WifiQuién no lo intenta averiguar.
      </Notice>
    </div>
    <select bind:value={days} class="rounded-lg border border-border bg-surface px-3 py-1.5 text-[13px]">
      <option value={7}>7 días</option>
      <option value={14}>14 días</option>
      <option value={30}>30 días</option>
    </select>
  </div>

  <section class="min-h-64 flex-1 overflow-auto rounded-xl border border-border bg-surface">
    <table class="w-full text-left text-[13px]">
      <thead class="sticky top-0 bg-surface text-[11.5px] tracking-wide text-faint uppercase">
        <tr class="border-b border-line">
          <th class="py-2.5 pr-2 pl-5 font-medium">Aparato</th>
          <th class="px-2 font-medium">Sistema (estimado)</th>
          <th class="px-2 font-medium">Presencia</th>
          <th class="px-2 font-medium">Tiempo conectado</th>
          <th class="px-2 font-medium">Sesiones</th>
          <th class="px-2 font-medium">Confianza</th>
          <th class="pr-5 pl-2 font-medium">Horario habitual</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-line">
        {#each rows as r (r.device.key)}
          <tr
            class="cursor-pointer {picked?.device.key === r.device.key ? 'bg-accent-soft/60' : 'hover:bg-surface-2'}"
            onclick={() => (picked = r)}
            ondblclick={() => app.openDevice(r.device.key)}
          >
            <td class="py-2 pr-2 pl-5">{r.device.icon} {r.device.name}</td>
            <td class="px-2">{osText(r)}</td>
            <td class="px-2 tabular-nums">{r.profile.presence_pct} %</td>
            <td class="px-2">{r.connected}</td>
            <td class="px-2 tabular-nums">{r.profile.sessions.length}</td>
            <td class="px-2 text-muted">{trust(r)}</td>
            <td class="pr-5 pl-2 text-muted">{r.profile.usual_hours.slice(0, 6).map((h) => `${h}h`).join(', ') || '—'}</td>
          </tr>
        {:else}
          <tr><td colspan="7" class="px-5 py-10 text-center text-muted">Aún no hay escaneos en este periodo.</td></tr>
        {/each}
      </tbody>
    </table>
  </section>

  {#if picked}
    {@const p = picked.profile}
    <section class="rounded-xl border border-border bg-surface px-5 py-4 text-[13px] leading-relaxed">
      <h3 class="text-[15px] font-semibold">{picked.device.name}</h3>
      <p>{p.pattern_text}</p>
      {#if p.os}
        <p class="mt-2"><b>Sistema operativo estimado:</b> {p.os.name} — confianza {Math.round(p.os.confidence * 100)} %</p>
        <ul class="list-disc pl-5 text-muted">{#each p.os.evidence as e (e)}<li>{e}</li>{/each}</ul>
      {/if}
      <p class="mt-2">
        <b>Visto en</b> {p.scans_seen} de {p.scans_total} escaneos. Primera vez en el periodo: {when(p.first_seen)} · última: {when(p.last_seen)}
      </p>
      <div class="mt-3 flex h-14 items-end gap-0.5" aria-label="Actividad por hora">
        {#each p.hours as n, h (h)}
          <div class="flex flex-1 flex-col items-center gap-0.5" title="{h}:00 · {n} escaneos">
            <div class="w-full rounded-sm bg-accent/70" style="height:{(n / Math.max(1, ...p.hours)) * 40}px"></div>
            {#if h % 3 === 0}<span class="text-[9px] text-faint">{h}</span>{/if}
          </div>
        {/each}
      </div>
      <p class="mt-3"><b>Últimas sesiones (estimadas)</b></p>
      <ul class="list-disc pl-5 text-muted">
        {#each p.sessions.slice(-8) as s, i (i)}
          <li>{when(s.start)} → {when(s.end)} ({Math.max(1, Math.round(s.minutes))} min)</li>
        {/each}
      </ul>
    </section>
  {:else if rows.length}
    <p class="text-[12.5px] text-faint">Pulsa una fila para ver su detalle; doble clic para abrir su ficha.</p>
  {/if}
</div>
