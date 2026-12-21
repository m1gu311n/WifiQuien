<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText } from '../../lib/api'
  import { when } from '../../lib/devices'
  import { reports, type PublicIp } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Setting from '../../lib/ui/Setting.svelte'

  let data = $state<PublicIp | null>(null)
  let busy = $state(false)
  let error = $state('')

  onMount(async () => (data = await reports.publicIp()))

  async function check() {
    busy = true
    error = ''
    try {
      data = await reports.checkPublicIp()
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
    }
  }
</script>

<Card title="IP pública" subtitle="Solo importa si entras a casa desde fuera (puertos abiertos, DNS dinámico, VPN): cuando la operadora la cambia, eso deja de funcionar.">
  <div class="space-y-3">
    <div class="flex items-center justify-between gap-3">
      <div><span class="font-mono text-[16px] select-text">{data?.ip ?? '—'}</span>{#if data?.ip && data.since} <span class="text-[12px] text-muted">desde {when(data.since)}</span>{/if}</div>
      <Btn onclick={check} disabled={busy}>{busy ? 'Consultando…' : 'Consultar ahora'}</Btn>
    </div>
    {#if error}<p class="text-[13px] text-danger">{error}</p>{/if}
    <Setting name="public_ip_check" onsaved={(on) => on && check()}>Vigilarla y avisarme si cambia (como mucho cada 30 minutos)</Setting>
    <p class="text-[12px] leading-relaxed text-faint">Para saberla hay que preguntar fuera: se consulta 1.1.1.1/cdn-cgi/trace (Cloudflare), solo con esta opción activada o al pulsar el botón.</p>
  </div>
</Card>
