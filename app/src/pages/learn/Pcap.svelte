<script lang="ts">
  // Analizar captura: abre un .pcap/.pcapng de Wireshark y explica cada paquete. No captura nada.
  import { errorText } from '../../lib/api'
  import { askOpen, learn, type Capture } from '../../lib/learn'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let cap = $state<Capture | null>(null)
  let selected = $state(0)
  let error = $state('')
  let loading = $state(false)

  async function open() {
    const [path] = await askOpen('Capturas', ['pcap', 'pcapng', 'cap'])
    if (!path) return
    loading = true
    error = ''
    try {
      cap = await learn.pcap(path)
      selected = 0
    } catch (e) {
      cap = null
      error = `No se pudo abrir: ${errorText(e)}`
    } finally {
      loading = false
    }
  }

  const packet = $derived(cap?.packets[selected])
  const protos = $derived(cap ? cap.stats.protocols.slice(0, 8).map(([p, n]) => `${p} (${n})`).join(', ') : '')
</script>

<div class="flex h-full min-h-0 flex-col gap-3">
  <div class="flex items-center gap-3">
    <p class="flex-1 text-[12.5px] text-muted">Abre una captura de Wireshark (.pcap o .pcapng) y WifiQuién te explica cada paquete. No captura nada: solo lee el archivo que elijas.</p>
    <Btn kind="primary" disabled={loading} onclick={open}>{loading ? 'Leyendo…' : 'Abrir captura…'}</Btn>
  </div>
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}
  {#if cap}
    <p class="text-[12.5px]">
      <b>{cap.stats.packets}</b> paquetes · {cap.stats.duration} s · {cap.stats.bytes} bytes · {protos}
      {#if cap.truncated}<span class="text-warn"> · se muestran solo los primeros 20.000</span>{/if}
    </p>
    <div class="min-h-0 flex-[3] overflow-y-auto rounded-xl border border-border bg-surface">
      <table class="w-full text-[12px]">
        <thead class="sticky top-0 bg-surface-2 text-left text-muted">
          <tr>{#each ['Nº', 'Tiempo (s)', 'Origen', 'Destino', 'Protocolo', 'Resumen'] as h (h)}<th class="px-3 py-1.5 font-medium">{h}</th>{/each}</tr>
        </thead>
        <tbody>
          {#each cap.packets as p, i (p.number)}
            <tr class="cursor-pointer border-t border-line {i === selected ? 'bg-accent-soft' : 'hover:bg-surface-2'}" onclick={() => (selected = i)}>
              <td class="px-3 py-1 tabular-nums">{p.number}</td>
              <td class="px-3 py-1 tabular-nums">{p.time.toFixed(3)}</td>
              <td class="px-3 py-1 font-mono">{p.src}</td>
              <td class="px-3 py-1 font-mono">{p.dst}</td>
              <td class="px-3 py-1">{p.protocol}</td>
              <td class="max-w-md truncate px-3 py-1">{p.summary}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {#if packet}
      <div class="min-h-0 flex-[2] overflow-y-auto rounded-xl border border-border bg-surface px-5 py-3 text-[13px]">
        <p><b>Paquete {packet.number}</b> · {packet.length} bytes · {packet.time.toFixed(6)} s</p>
        {#each packet.layers as l, i (i)}
          <p class="mt-2 font-semibold text-accent">{l.name}</p>
          <ul class="ml-5 list-disc select-text">{#each l.lines as line, j (j)}<li>{line}</li>{/each}</ul>
        {/each}
      </div>
    {/if}
  {/if}
</div>
