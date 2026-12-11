<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, guard, LEVEL_TONE, type AuditBundle } from '../../lib/api'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  // Detalle técnico de la última auditoría: router, DHCP, DNS, UPnP y este equipo.
  let { bundle: given, onrun }: { bundle: AuditBundle | null; onrun: () => void } = $props()
  let stored = $state<AuditBundle | null>(null)
  let message = $state<string | null>(null)
  const bundle = $derived(given ?? stored)

  onMount(async () => {
    if (!given) stored = await guard.lastAudit()
  })

  async function trust() {
    try {
      await guard.trustGateway()
      message = 'Hecho: la MAC actual del router queda como la de confianza.'
    } catch (e) {
      message = errorText(e)
    }
  }

  const fw = $derived(Object.entries(bundle?.host.firewall ?? {}))
  const exposed = $derived(
    (bundle?.host.listeners ?? []).filter((l) => ['0.0.0.0', '::', '*', '[::]'].includes(l.address)).sort((a, b) => a.port - b.port),
  )
</script>

<div class="space-y-5">
  {#if !bundle}
    <Card>
      <div class="py-6 text-center">
        <p class="text-[13.5px] text-muted">Haz una auditoría para ver aquí el detalle del router, el DHCP, el DNS y este equipo.</p>
        <div class="mt-3"><Btn kind="primary" onclick={onrun}>Ir a la auditoría</Btn></div>
      </div>
    </Card>
  {:else}
    <div class="grid grid-cols-2 gap-5">
      <Card title="Router" subtitle="Puertos que el router tiene abiertos hacia tu red y lo que anuncia por UPnP.">
        <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[13px]">
          <dt class="text-muted">IP</dt><dd class="font-mono">{bundle.facts.gateway ?? '—'}</dd>
          <dt class="text-muted">Puertos abiertos</dt><dd class="font-mono">{bundle.facts.open_ports.join(', ') || 'ninguno de los revisados'}</dd>
          <dt class="text-muted">UPnP</dt><dd>{bundle.facts.upnp_server ?? 'no responde'}</dd>
          <dt class="text-muted">Wifi</dt><dd>{bundle.facts.wifi.ssid ?? '—'} · {bundle.facts.wifi.auth ?? '—'}</dd>
        </dl>
      </Card>

      <Card title="¿Ha cambiado tu router?" subtitle="Si la MAC del router cambia sin motivo puede ser una suplantación. Si de verdad has cambiado de router, confírmalo aquí.">
        <Btn onclick={trust}>He cambiado de router: es el mío</Btn>
        {#if message}<p class="mt-2 text-[12.5px] text-muted">{message}</p>{/if}
      </Card>
    </div>

    <div class="grid grid-cols-2 gap-5">
      <Card title="Servidores DHCP" subtitle="Se envía una petición normal y se escuchan las ofertas. No se acepta ninguna: tu IP no cambia.">
        <p class="text-[13px] {LEVEL_TONE[bundle.dhcp[0]]}">{bundle.dhcp[1]}</p>
        {#each bundle.dhcp_offers as o (o.server)}
          <p class="mt-2 font-mono text-[12px] text-muted">{o.server} → ofrece {o.offered_ip ?? '?'} · DNS {o.dns.join(', ') || '—'}</p>
        {/each}
      </Card>

      <Card title="DNS" subtitle="A quién pregunta tu equipo los nombres de las webs y si responde con honradez.">
        <ul class="space-y-2 text-[13px]">
          {#each bundle.dns as [level, text], i (i)}<li class={LEVEL_TONE[level]}>{text}</li>{/each}
        </ul>
      </Card>
    </div>

    <Card title="Puertos abiertos hacia Internet (UPnP)" subtitle="Aparatos de tu casa que han pedido al router abrir un puerto hacia Internet.">
      {#if bundle.upnp_error}
        <p class="text-[13px] text-muted">{bundle.upnp_error}</p>
      {:else if bundle.upnp.length === 0}
        <p class="text-[13px] text-accent">Ningún aparato ha abierto puertos hacia Internet.</p>
      {:else}
        <table class="w-full text-[13px]">
          <thead class="text-left text-[12px] text-faint"><tr><th class="py-1 font-normal">Puerto</th><th class="font-normal">Aparato</th><th class="font-normal">Descripción</th></tr></thead>
          <tbody>
            {#each bundle.upnp as m (m.protocol + m.external_port)}
              <tr class="border-t border-line">
                <td class="py-1.5 font-mono">{m.external_port}/{m.protocol}</td>
                <td class="font-mono">{m.internal_client}:{m.internal_port}</td>
                <td class="text-muted">{m.description || '—'}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/if}
    </Card>

    <Card title="Este equipo" subtitle="Cortafuegos, programas que escuchan en la red y carpetas compartidas. Solo se lee.">
      <div class="space-y-3 text-[13px]">
        {#each bundle.host.errors as e, i (i)}<Notice level="manual">{e}</Notice>{/each}
        {#if fw.length}
          <p>
            Cortafuegos:
            {#each fw as [p, on], i (p)}<span class={on ? 'text-accent' : on === false ? 'text-danger' : 'text-muted'}>{p} {on ? 'activado' : on === false ? 'desactivado' : 'desconocido'}</span>{i < fw.length - 1 ? ' · ' : ''}{/each}
          </p>
        {/if}
        <p>Carpetas compartidas: {bundle.host.shares.join(', ') || 'ninguna'}</p>
        {#if bundle.host.smb_devices.length}
          <p>Otros aparatos que comparten carpetas: {bundle.host.smb_devices.map(([ip, n]) => `${n} (${ip})`).join(', ')}</p>
        {/if}
        <details>
          <summary class="cursor-pointer text-muted">Programas que escuchan en toda la red ({exposed.length})</summary>
          <table class="mt-2 w-full text-[12.5px]">
            <tbody>
              {#each exposed as l, i (i)}
                <tr class="border-t border-line"><td class="py-1 font-mono">{l.port}</td><td class="font-mono text-muted">{l.address}</td><td>{l.process ?? '—'}</td></tr>
              {/each}
            </tbody>
          </table>
        </details>
      </div>
    </Card>
  {/if}
</div>
