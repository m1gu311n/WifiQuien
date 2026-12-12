<script lang="ts">
  // Calculadoras: bases numéricas, IPv4 y subredes, VLSM e IPv6.
  import { errorText } from '../../lib/api'
  import { learn, type Ipv4Info, type Ipv6Info, type SubnetRow, type VlsmPlan } from '../../lib/learn'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'

  const dots = (n: number | string) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.')

  // --- bases
  let conv = $state('')
  let convOut = $state<{ n: number; bin: string; hex: string } | null>(null)
  let convErr = $state('')
  function convert() {
    const t = conv.trim().toLowerCase().replaceAll(' ', '')
    let n = NaN
    if (/^0b[01]+$/.test(t)) n = parseInt(t.slice(2), 2)
    else if (/^(0x|#)[0-9a-f]+$/.test(t)) n = parseInt(t.replace(/^(0x|#)/, ''), 16)
    else if (/^\d+$/.test(t)) n = parseInt(t, 10)
    if (!Number.isFinite(n) || n < 0 || n > 2 ** 32 - 1) {
      convOut = null
      convErr = 'Número no válido'
      return
    }
    convErr = ''
    let bits = n.toString(2)
    bits = bits.padStart(Math.ceil(bits.length / 8) * 8, '0')
    convOut = { n, bin: bits.match(/.{8}/g)!.join(' '), hex: n.toString(16).toUpperCase() }
  }

  // --- IPv4
  let v4 = $state('')
  let info = $state<Ipv4Info | null>(null)
  let subs = $state<SubnetRow[]>([])
  let splitPrefix = $state(26)
  let v4Err = $state('')
  async function calc() {
    try {
      info = await learn.ipv4(v4)
      subs = []
      v4Err = ''
      if (splitPrefix < info.prefix) splitPrefix = Math.min(32, info.prefix + 2)
    } catch (e) {
      info = null
      v4Err = errorText(e)
    }
  }
  async function mine() {
    const f = await learn.facts()
    if (f.local_ip && f.network) {
      v4 = `${f.local_ip}/${f.network.split('/')[1]}`
      await calc()
    } else v4Err = 'Haz un escaneo primero para usar los datos de tu red.'
  }
  async function split() {
    if (!info) await calc()
    if (!info) return
    try {
      subs = await learn.split(`${info.network}/${info.prefix}`, splitPrefix)
    } catch (e) {
      v4Err = errorText(e)
    }
  }

  // --- VLSM
  let base = $state('192.168.10.0/24')
  let needs = $state([
    { name: 'Administración', hosts: '50' },
    { name: 'Ventas', hosts: '20' },
    { name: 'Wifi invitados', hosts: '10' },
  ])
  let plan = $state<VlsmPlan | null>(null)
  let vlErr = $state('')
  async function runVlsm() {
    try {
      const list: { name: string; hosts: number }[] = []
      needs.forEach((r, i) => {
        if (!r.name.trim() && !r.hosts.trim()) return
        if (!/^\d+$/.test(r.hosts.trim()) || +r.hosts < 1) throw new Error(`Fila ${i + 1}: escribe un número de equipos`)
        list.push({ name: r.name.trim() || `Subred ${i + 1}`, hosts: +r.hosts })
      })
      plan = await learn.vlsm(base, list)
      vlErr = ''
    } catch (e) {
      plan = null
      vlErr = e instanceof Error ? e.message : errorText(e)
    }
  }

  // --- IPv6
  let v6 = $state('')
  let v6Out = $state<{ eui64: string | null; info: Ipv6Info } | null>(null)
  let v6Err = $state('')
  async function runV6() {
    try {
      v6Out = await learn.ipv6(v6)
      v6Err = ''
    } catch (e) {
      v6Out = null
      v6Err = errorText(e)
    }
  }
  async function myMac() {
    const f = await learn.facts()
    if (f.local_mac) {
      v6 = f.local_mac
      await runV6()
    } else v6Err = 'Haz un escaneo primero para usar los datos de tu red.'
  }

  const input = 'rounded-md border border-border bg-surface-2 px-3 py-1.5 font-mono text-[13px]'
</script>

<div class="grid gap-5 xl:grid-cols-2">
  <Card title="Bases numéricas" subtitle="Decimal, binario (0b…) o hexadecimal (0x…).">
    <div class="flex gap-2">
      <input bind:value={conv} onkeydown={(e) => e.key === 'Enter' && convert()} placeholder="200 · 0b11001000 · 0xC8" class="flex-1 {input}" />
      <Btn kind="primary" onclick={convert}>Convertir</Btn>
    </div>
    {#if convErr}<p class="mt-3 text-[13px] text-danger">{convErr}</p>{/if}
    {#if convOut}
      <dl class="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[13px]">
        <dt class="text-muted">Decimal</dt><dd class="select-text font-mono">{convOut.n}</dd>
        <dt class="text-muted">Binario</dt><dd class="select-text font-mono">{convOut.bin}</dd>
        <dt class="text-muted">Hexadecimal</dt><dd class="select-text font-mono">{convOut.hex}</dd>
      </dl>
    {/if}
  </Card>

  <Card title="IPv6 y EUI-64" subtitle="Una dirección IPv6 (con o sin /prefijo) o una MAC para sacar su enlace local.">
    <div class="flex gap-2">
      <input bind:value={v6} onkeydown={(e) => e.key === 'Enter' && runV6()} placeholder="2001:db8::1:0:0:5/64 · 00:1A:2B:3C:4D:5E" class="min-w-0 flex-1 {input}" />
      <Btn onclick={myMac}>Mi MAC</Btn>
      <Btn kind="primary" onclick={runV6}>Analizar</Btn>
    </div>
    {#if v6Err}<p class="mt-3 text-[13px] text-danger">{v6Err}</p>{/if}
    {#if v6Out}
      <dl class="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[13px]">
        {#if v6Out.eui64}<dt class="text-muted">Enlace local EUI-64</dt><dd class="select-text font-mono">{v6Out.eui64}</dd>{/if}
        <dt class="text-muted">Comprimida</dt><dd class="select-text font-mono">{v6Out.info.compressed}</dd>
        <dt class="text-muted">Expandida</dt><dd class="select-text break-all font-mono">{v6Out.info.exploded}</dd>
        <dt class="text-muted">Tipo</dt><dd>{v6Out.info.kind}</dd>
        {#if v6Out.info.network}
          <dt class="text-muted">Red</dt><dd class="select-text font-mono">{v6Out.info.network}</dd>
          {#if v6Out.info.subnets_64}<dt class="text-muted">Redes /64 que contiene</dt><dd class="font-mono">{dots(v6Out.info.subnets_64)}</dd>{/if}
        {/if}
      </dl>
    {/if}
  </Card>

  <div class="xl:col-span-2">
    <Card title="Calculadora IPv4 y subredes" subtitle="IP con su máscara: 192.168.1.130/26 o 192.168.1.130 255.255.255.192.">
      <div class="flex flex-wrap gap-2">
        <input bind:value={v4} onkeydown={(e) => e.key === 'Enter' && calc()} placeholder="192.168.1.130/26" class="min-w-60 flex-1 {input}" />
        <Btn onclick={mine}>Mi red</Btn>
        <Btn kind="primary" onclick={calc}>Calcular</Btn>
        <span class="ml-3 self-center text-[12.5px] text-muted">Dividir en subredes /</span>
        <input type="number" min={info?.prefix ?? 0} max="32" bind:value={splitPrefix} class="w-16 {input}" />
        <Btn onclick={split}>Dividir</Btn>
      </div>
      {#if v4Err}<p class="mt-3 text-[13px] text-danger">{v4Err}</p>{/if}
      {#if info}
        <div class="mt-4 grid gap-6 lg:grid-cols-2">
          <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[13px]">
            <dt class="text-muted">Dirección de red</dt><dd class="select-text font-mono">{info.network}</dd>
            <dt class="text-muted">Máscara</dt><dd class="select-text font-mono">{info.netmask} (/{info.prefix})</dd>
            <dt class="text-muted">Wildcard</dt><dd class="select-text font-mono">{info.wildcard}</dd>
            <dt class="text-muted">Broadcast</dt><dd class="select-text font-mono">{info.broadcast}</dd>
            <dt class="text-muted">Rango de equipos</dt><dd class="select-text font-mono">{info.first} – {info.last}</dd>
            <dt class="text-muted">Equipos utilizables</dt><dd class="font-mono">{dots(info.hosts)}</dd>
            <dt class="text-muted">Direcciones en total</dt><dd class="font-mono">{dots(info.total)}</dd>
            <dt class="text-muted">Tipo</dt><dd>{info.kind}</dd>
            <dt class="text-muted">Clase histórica</dt><dd>{info.klass}</dd>
          </dl>
          <div class="space-y-2 text-[13px]">
            <p><b>En binario</b> <span class="text-muted">(cian: red, naranja: equipo)</span></p>
            <pre class="select-text rounded-md bg-surface-2 px-3 py-2 font-mono text-[12.5px]">IP       {info.ip_bits}
Máscara  {info.mask_bits}</pre>
            <p class="select-text break-all font-mono text-[12.5px]"><span class="text-accent">{info.net_bits}</span><span class="text-warn">{info.host_bits}</span></p>
          </div>
        </div>
      {/if}
      {#if subs.length}
        <p class="mt-4 text-[13px] font-semibold">{subs.length} subredes</p>
        <div class="mt-2 max-h-72 overflow-y-auto rounded-lg border border-line">
          <table class="w-full text-[12.5px]">
            <thead class="sticky top-0 bg-surface-2 text-left text-muted"><tr><th class="px-3 py-1.5">#</th><th class="px-3 py-1.5">Subred</th><th class="px-3 py-1.5">Broadcast</th></tr></thead>
            <tbody>
              {#each subs.slice(0, 256) as s, i (s.network)}
                <tr class="border-t border-line font-mono"><td class="px-3 py-1">{i + 1}</td><td class="select-text px-3 py-1">{s.network}</td><td class="select-text px-3 py-1">{s.broadcast}</td></tr>
              {/each}
            </tbody>
          </table>
        </div>
        {#if subs.length > 256}<p class="mt-1 text-[12px] text-muted">… y {subs.length - 256} más</p>{/if}
      {/if}
    </Card>
  </div>

  <div class="xl:col-span-2">
    <Card title="Planificador VLSM" subtitle="Reparte una red entre departamentos: de mayor a menor, cada uno en el primer hueco alineado.">
      <div class="flex items-center gap-2 text-[12.5px]">
        <span class="text-muted">Red base:</span>
        <input bind:value={base} class="w-48 {input}" />
      </div>
      <table class="mt-3 w-full max-w-xl text-[12.5px]">
        <thead class="text-left text-muted"><tr><th class="py-1 font-medium">Subred</th><th class="py-1 font-medium">Equipos</th><th></th></tr></thead>
        <tbody>
          {#each needs as r, i (i)}
            <tr>
              <td class="py-0.5 pr-2"><input bind:value={r.name} class="w-full {input}" /></td>
              <td class="w-28 py-0.5 pr-2"><input bind:value={r.hosts} class="w-full {input}" /></td>
              <td class="w-8"><button type="button" title="Quitar fila" class="text-faint hover:text-danger" onclick={() => needs.splice(i, 1)}>✕</button></td>
            </tr>
          {/each}
        </tbody>
      </table>
      <div class="mt-2 flex gap-2">
        <Btn small onclick={() => needs.push({ name: '', hosts: '' })}>Añadir fila</Btn>
        <Btn small kind="primary" onclick={runVlsm}>Calcular VLSM</Btn>
      </div>
      {#if vlErr}<p class="mt-3 text-[13px] text-danger">{vlErr}</p>{/if}
      {#if plan}
        <table class="mt-4 w-full text-[12.5px]">
          <thead class="bg-surface-2 text-left text-muted">
            <tr>{#each ['Subred', 'Pide', 'Red', 'Rango', 'Broadcast', 'Caben', 'Sobran'] as h (h)}<th class="px-3 py-1.5 font-medium">{h}</th>{/each}</tr>
          </thead>
          <tbody>
            {#each plan.rows as x (x.name + x.network)}
              <tr class="border-t border-line">
                <td class="px-3 py-1">{x.name}</td><td class="px-3 py-1">{x.needed}</td>
                <td class="select-text px-3 py-1 font-mono">{x.network}/{x.prefix}</td>
                <td class="select-text px-3 py-1 font-mono">{x.first} – {x.last}</td>
                <td class="select-text px-3 py-1 font-mono">{x.broadcast}</td>
                <td class="px-3 py-1">{x.capacity}</td><td class="px-3 py-1">{x.waste}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        <p class="mt-2 text-[12.5px] text-muted">Libre para crecer: <span class="select-text font-mono text-text">{plan.free.join(', ') || 'ninguna'}</span></p>
      {/if}
    </Card>
  </div>
</div>
