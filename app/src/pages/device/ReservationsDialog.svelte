<script lang="ts">
  import { openUrl } from '@tauri-apps/plugin-opener'
  import type { Reservations } from '../../lib/devices'
  import Btn from '../../lib/ui/Btn.svelte'

  let { data, onclose }: { data: Reservations; onclose: () => void } = $props()
  let copied = $state(false)

  async function copy() {
    await navigator.clipboard.writeText(data.text)
    copied = true
  }
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />

<div class="fixed inset-0 z-40 flex items-center justify-center bg-black/50 p-6">
  <div class="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-2xl border border-border bg-bg text-[13px] shadow-2xl" role="dialog" aria-modal="true" aria-label="Reservar IP en el router">
    <header class="border-b border-line px-6 py-4">
      <h2 class="text-[16px] font-semibold">Reservar IP en el router</h2>
      <p class="mt-1 text-muted">
        Aparatos a los que conviene dar siempre la misma IP. WifiQuién no entra en el router: copia la lista y sigue los pasos.
      </p>
    </header>
    <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-4">
      {#if data.items.length}
        <table class="w-full text-left">
          <thead class="text-[11.5px] text-faint uppercase">
            <tr class="border-b border-line">
              {#each ['Aparato', 'MAC', 'IP actual', 'Por qué'] as h (h)}<th class="py-2 pr-3 font-medium">{h}</th>{/each}
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            {#each data.items as r (r.mac)}
              <tr>
                <td class="py-2 pr-3">{r.name}</td>
                <td class="pr-3 font-mono text-[12px]">{r.mac}</td>
                <td class="pr-3 font-mono text-[12px]">{r.ip}</td>
                <td>{r.reason}{#if r.warning}<div class="text-[12px] text-warn">{r.warning}</div>{/if}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      {:else}
        <p class="text-muted">No hay aparatos que lo necesiten. Marca alguno como imprescindible o revisa sus puertos.</p>
      {/if}
      <ol class="list-decimal space-y-1 pl-5">{#each data.steps as s (s)}<li>{s}</li>{/each}</ol>
    </div>
    <footer class="flex justify-end gap-2 border-t border-line px-6 py-3">
      <Btn onclick={copy} disabled={!data.items.length}>{copied ? 'Copiada' : 'Copiar lista'}</Btn>
      {#if data.panel_url}<Btn onclick={() => openUrl(data.panel_url!)}>Abrir el panel del router</Btn>{/if}
      <Btn kind="primary" onclick={onclose}>Cerrar</Btn>
    </footer>
  </div>
</div>
