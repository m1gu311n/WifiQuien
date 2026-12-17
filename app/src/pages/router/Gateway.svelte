<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText } from '../../lib/api'
  import { control, type ApiOptions, type GatewayView } from '../../lib/control'
  import Icon from '../../lib/Icon.svelte'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let view = $state<GatewayView | null>(null)
  let error = $state<string | null>(null)
  let result = $state<[string, string] | null>(null)
  let busy = $state(false)
  // borradores de los formularios
  let backend = $state('router')
  let url = $state('')
  let secret = $state('')
  let user = $state('')
  let opts = $state<ApiOptions>({ url: '', site: 'default', https: true, insecure_tls: false, unifi_os: true })
  let dns = $state('')

  function show(v: GatewayView) {
    view = v
    backend = v.backend
    url = v.url
    user = v.user
    opts = { ...v.options }
    dns = v.dns.join('\n')
    secret = ''
  }

  async function run(action: () => Promise<void>) {
    busy = true
    error = result = null
    try {
      await action()
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
    }
  }
  onMount(() => run(async () => show(await control.gateway())))

  const change = () =>
    run(async () => {
      const wanted = backend
      backend = view!.backend // hasta que se confirme
      const v = await app.admin(() => control.setBackend(wanted))
      if (v) show(v)
    })

  const saveGateway = () =>
    run(async () => {
      const v = await app.admin(() => control.saveGateway(url, secret))
      if (v) show(v)
    })

  const saveApi = () =>
    run(async () => {
      const r = await app.admin(() => control.saveApi(view!.backend, user, secret, $state.snapshot(opts)))
      if (!r) return
      show(r.view)
      result = r.error ? ['riesgo', `Guardado, pero la prueba ha fallado: ${r.error}`] : ['ok', `Conectado. Reglas de bloqueo en el router: ${r.rules}.`]
    })

  const sendDns = () =>
    run(async () => {
      const domains = [...new Set(dns.split('\n').map((x) => x.trim()).filter(Boolean))]
      const n = await app.admin(() => control.dns(domains))
      if (n !== undefined) result = ['ok', n ? `Dominios filtrados: ${n}.` : 'El filtro se ha quedado vacío: no se bloquea ningún dominio.']
    })

  const api = $derived(!!view && !['router', 'gateway'].includes(view.backend))
  const dnsOk = $derived(!!view?.adapter.caps.find((c) => c.id === 'filtro_dns')?.ok)
  const field = 'w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5'
</script>

<div class="mx-auto max-w-5xl space-y-5 text-[13px]">
  <Notice level="ojo">
    Un programa en un PC normal <b>no puede</b> bloquear a los demás aparatos de la red: su tráfico no pasa por él. Para un
    control real hace falta que el router lo permita o un equipo Linux que haga de router (WifiQuién Gateway). WifiQuién nunca
    usa desautenticación wifi, ARP spoofing ni técnicas de interferencia.
  </Notice>

  {#if error}<Notice level="riesgo">{error}</Notice>{/if}
  {#if result}<Notice level={result[0]}>{result[1]}</Notice>{/if}

  {#if view}
    <Card title="Método de control de esta red">
      <select bind:value={backend} onchange={change} disabled={busy || view.lab} class={field} aria-label="Método de control">
        {#each view.backends as b (b.id)}<option value={b.id}>{b.label}</option>{/each}
      </select>
      {#if view.lab}<p class="mt-2 text-muted">En el laboratorio solo se usa el router guiado: la red es inventada.</p>{/if}
    </Card>

    {#if view.backend === 'gateway'}
      <Card title="WifiQuién Gateway" subtitle="Dirección y token del gateway. El token se ve en el gateway con «python -m wifiquien_gateway token» y aquí se guarda cifrado.">
        <div class="space-y-3">
          <label class="block space-y-1"><span class="text-muted">Dirección</span><input bind:value={url} placeholder="http://192.168.1.2:8787" class={field} /></label>
          <label class="block space-y-1"><span class="text-muted">Token</span><input type="password" autocomplete="off" bind:value={secret} placeholder={view.has_token ? '(sin cambios)' : ''} class={field} /></label>
          <Btn kind="primary" disabled={busy || !url} onclick={saveGateway}>{busy ? 'Probando…' : 'Guardar y probar'}</Btn>
          {#if view.status}
            <Notice level={view.status.problems?.length ? 'ojo' : 'ok'}>
              Conectado · versión {view.status.version} · {view.status.backend === 'simulacion' ? 'modo simulación: no bloquea de verdad' : view.status.backend} ·
              {view.status.rules} reglas, {view.status.schedules} horarios
              {#each view.status.problems ?? [] as p (p)}<div>{p}</div>{/each}
              {#if view.status.accounting_problem}<div class="text-muted">Consumo por aparato: {view.status.accounting_problem}</div>{/if}
            </Notice>
          {:else}
            <Notice level="manual">{view.error ?? 'Sin comprobar todavía.'}</Notice>
          {/if}
        </div>
      </Card>

      <Card title="Filtro DNS del gateway" subtitle="Un dominio por línea. Solo afecta a los aparatos que usan el gateway como DNS; quien use otro DNS o DNS cifrado no queda filtrado.">
        <textarea bind:value={dns} rows="6" disabled={!dnsOk} spellcheck="false" placeholder="anuncios.ejemplo.com" aria-label="Dominios filtrados" class="{field} font-mono text-[12.5px]"></textarea>
        <div class="mt-3 flex items-center gap-3">
          <Btn disabled={busy || !dnsOk} onclick={sendDns}>Enviar al gateway</Btn>
          {#if !dnsOk}<span class="text-faint">El gateway no está conectado o no tiene el filtro DNS configurado (--dnsmasq-file).</span>{/if}
        </div>
      </Card>
    {/if}

    {#if api}
      <Card title={view.backends.find((b) => b.id === view!.backend)?.label.split(' (')[0]} subtitle="Un usuario del router para WifiQuién. La contraseña se guarda cifrada en este equipo, nunca en texto plano.">
        <div class="space-y-3">
          <label class="block space-y-1"><span class="text-muted">Usuario</span><input bind:value={user} autocomplete="off" class={field} /></label>
          <label class="block space-y-1"><span class="text-muted">Contraseña</span><input type="password" autocomplete="off" bind:value={secret} placeholder={view.has_password ? '(sin cambios)' : ''} class={field} /></label>
          {#if view.backend === 'unifi'}
            <label class="block space-y-1"><span class="text-muted">Dirección de la controladora (vacío: la IP del router)</span><input bind:value={opts.url} placeholder="https://192.168.1.1" class={field} /></label>
            <label class="block space-y-1"><span class="text-muted">Sitio</span><input bind:value={opts.site} class={field} /></label>
            <label class="flex items-center gap-2"><input type="checkbox" bind:checked={opts.unifi_os} /> Consola UniFi OS (UDM, Cloud Key Gen2…)</label>
          {/if}
          {#if view.backend === 'mikrotik'}
            <label class="flex items-center gap-2"><input type="checkbox" bind:checked={opts.https} /> Usar HTTPS</label>
            {#if !opts.https}<p class="text-warn">Sin HTTPS, la contraseña del router viaja sin cifrar por tu red.</p>{/if}
          {/if}
          {#if view.backend === 'mikrotik' || view.backend === 'unifi'}
            <label class="flex items-center gap-2"><input type="checkbox" bind:checked={opts.insecure_tls} /> Certificado propio (no verificar su identidad; solo en tu red local)</label>
          {/if}
          <ul class="list-disc space-y-1 pl-5 text-[12.5px] text-muted">{#each view.notes as n (n)}<li>{n}</li>{/each}</ul>
          <Btn kind="primary" disabled={busy} onclick={saveApi}>{busy ? 'Probando…' : 'Guardar y probar'}</Btn>
        </div>
      </Card>
    {/if}

    <Card title="Lo que se puede hacer ahora con esta red">
      <ul class="grid grid-cols-2 gap-x-6 gap-y-1.5 text-[12.5px]">
        {#each view.adapter.caps as c (c.id)}
          <li class="flex items-center gap-2 {c.ok ? '' : 'text-faint'}"><Icon name={c.ok ? 'check' : 'close'} size={14} class={c.ok ? 'text-accent' : ''} />{c.label}</li>
        {/each}
      </ul>
      <p class="mt-4 text-muted">Ámbitos de bloqueo disponibles:</p>
      <ul class="mt-1 list-disc pl-5">{#each view.adapter.scopes as s (s.id)}<li>{s.label}</li>{:else}<li>Ninguno ahora mismo</li>{/each}</ul>
      {#if !view.adapter.tested}
        <p class="mt-3 text-warn">Este método está hecho según la documentación oficial, pero no se ha probado en un aparato real.</p>
      {/if}
    </Card>
  {:else if !error}
    <p class="text-muted">Consultando el método de control…</p>
  {/if}
</div>
