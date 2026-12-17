<script lang="ts">
  import { api, errorText, type PortInfo } from '../../lib/api'
  import { dev, when, type DeviceFull } from '../../lib/devices'
  import Btn from '../../lib/ui/Btn.svelte'

  let { full, changed }: { full: DeviceFull; changed: () => Promise<void> } = $props()

  let ports = $state<PortInfo[] | null>(null)
  let checking = $state(false)
  let message = $state<string | null>(null)

  $effect(() => {
    const saved = full.device.open_ports
    if (saved) dev.explainPorts(saved).then((p) => (ports = p))
    else ports = null
  })

  async function check() {
    checking = true
    message = null
    try {
      ports = await api.checkPorts(full.device.key)
      await changed()
    } catch (e) {
      message = errorText(e)
    } finally {
      checking = false
    }
  }

  const RISK: Record<string, string> = { ok: 'text-accent', ojo: 'text-warn', riesgo: 'text-danger' }
</script>

<div class="space-y-4 text-[13px]">
  <p class="text-muted">
    Los puertos son las «puertas» de un aparato: cada servicio escucha en uno. Cuantos menos haya abiertos, mejor.
  </p>
  <div class="flex items-center gap-3">
    <Btn kind="primary" onclick={check} disabled={checking}>{checking ? 'Revisando los puertos más comunes…' : 'Revisar puertos'}</Btn>
    {#if full.device.ports_checked_at}<span class="text-[12px] text-faint">Revisado: {when(full.device.ports_checked_at)}</span>{/if}
  </div>

  {#if ports === null}
    <p class="text-faint">Pulsa «Revisar puertos» para ver qué servicios tiene abiertos. Solo se revisa cuando lo pides, y únicamente en tu red.</p>
  {:else if ports.length === 0}
    <p class="text-accent"><b>No hay puertos comunes abiertos.</b> Bien: cuantas menos puertas abiertas, mejor.</p>
  {:else}
    <ul class="space-y-2">
      {#each ports as p (p.port)}
        <li class="rounded-lg border border-border bg-surface px-4 py-2.5">
          <div class="font-medium {RISK[p.risk]}">{p.port} · {p.service}</div>
          <div class="text-[12.5px] text-muted">{p.explanation}</div>
        </li>
      {/each}
    </ul>
  {/if}
  {#if message}<p class="rounded-lg bg-danger-soft px-3 py-2 text-danger">{message}</p>{/if}
</div>

