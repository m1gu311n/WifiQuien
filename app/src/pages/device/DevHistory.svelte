<script lang="ts">
  import { EVENT_NAMES, when, type DeviceFull } from '../../lib/devices'

  let { full }: { full: DeviceFull } = $props()
</script>

<div class="space-y-3 text-[13px]">
  <p class="text-muted">Presente en {full.seen} de los últimos {full.total} escaneos.</p>
  {#if full.events.length}
    <table class="w-full text-left">
      <thead class="text-[11.5px] tracking-wide text-faint uppercase">
        <tr class="border-b border-line">
          <th class="py-2 pr-3 font-medium">Fecha</th>
          <th class="pr-3 font-medium">Evento</th>
          <th class="font-medium">Detalle</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-line">
        {#each full.events as e, i (i)}
          <tr>
            <td class="py-1.5 pr-3 whitespace-nowrap text-muted">{when(e.at)}</td>
            <td class="pr-3 whitespace-nowrap">{EVENT_NAMES[e.kind] ?? e.kind}</td>
            <td class="text-muted">{e.detail ?? ''}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  {:else}
    <p class="text-faint">Sin eventos registrados para este aparato.</p>
  {/if}
</div>
