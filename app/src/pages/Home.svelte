<script lang="ts">
  // Panel de control: estado general, tarjetas, gráficas, alertas y recomendaciones por orden de urgencia.
  import { onDestroy, onMount } from 'svelte'
  import {
    api, bytes, conn, EVENT_LABELS, fmt, guard, onEvent, rate, wifiApi,
    type Alert, type AuditBundle, type ConnState, type HistoryEvent, type LatencySample, type SpeedResult,
    type TrafficHistory, type TrafficNow, type WifiView,
  } from '../lib/api'
  import { control, type RouterView } from '../lib/control'
  import { when } from '../lib/devices'
  import Icon from '../lib/Icon.svelte'
  import ScanButton from '../lib/ScanButton.svelte'
  import { app } from '../lib/state.svelte'
  import Btn from '../lib/ui/Btn.svelte'
  import Card from '../lib/ui/Card.svelte'
  import LineChart from '../lib/ui/LineChart.svelte'

  type Tone = 'riesgo' | 'ojo' | 'ok' | 'manual'
  interface Advice { level: Tone; title: string; text: string; action: string; page: string; tab?: string }

  let cs = $state<ConnState | null>(null)
  let samples = $state<LatencySample[]>([])
  let speed = $state<SpeedResult | null>(null)
  let now = $state<TrafficNow | null>(null)
  let today = $state<TrafficHistory | null>(null)
  let audit = $state<AuditBundle | null>(null)
  let router = $state<RouterView | null>(null)
  let wifi = $state<WifiView | null>(null)
  let alerts = $state<Alert[]>([])
  let open = $state<Alert[]>([])
  let events = $state<HistoryEvent[]>([])
  let monitor = $state(true)
  let watching = $state(false)
  const offs: (() => void)[] = []

  // cada dato por su cuenta: si uno falla, los demás se ven igual
  const get = <T,>(p: Promise<T>, set: (v: T) => void) => p.then(set, () => {})
  function load() {
    get(conn.last(), (v) => (cs = v))
    get(conn.latency(6), (v) => (samples = v))
    get(conn.speeds(1), (v) => (speed = v[0] ?? null))
    get(conn.trafficNow(), (v) => (now = v))
    get(conn.trafficHistory('internet', 24), (v) => (today = v))
    get(guard.lastAudit(), (v) => (audit = v))
    get(control.router(), (v) => (router = v))
    get(guard.alerts(), (v) => (alerts = v.slice(0, 5)))
    get(guard.alerts(true), (v) => (open = v))
    get(api.events(6), (v) => (events = v))
    get(api.getSetting('monitor'), (v) => (monitor = v === '1'))
    get(guard.settings(), (v) => (watching = v.watching))
  }
  $effect(() => {
    void [app.devices, app.lab]
    if (app.network) load()
  })
  $effect(() => {
    if (app.lab) wifi = null
    else get(wifiApi.overview(), (v) => (wifi = v))
  })
  onMount(async () => {
    offs.push(await onEvent('conn-state', load))
    offs.push(await onEvent<TrafficNow>('traffic', (v) => (now = v)))
  })
  onDestroy(() => offs.forEach((f) => f()))

  const fresh = $derived(app.online.filter((d) => d.is_new))
  const unknown = $derived(app.unknown.filter((d) => !d.is_new))
  const badRouter = $derived(router?.checks.filter((c) => c.status === 'riesgo') ?? [])
  const signal = $derived(wifi?.status.connected ? wifi.status.signal : null)
  const serious = $derived(open.filter((a) => a.severity === 'critica' || a.severity === 'alta'))
  const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

  const advice = $derived.by(() => {
    const out: Advice[] = []
    if (fresh.length)
      out.push({ level: 'riesgo', title: plural(fresh.length, 'aparato nuevo en tu wifi', 'aparatos nuevos en tu wifi'), text: `${fresh.slice(0, 3).map((d) => d.name).join(', ')}. Si no lo reconoces, cambia la contraseña del wifi.`, action: 'Ver dispositivos', page: 'devices', tab: 'list' })
    if (audit?.dhcp[0] === 'riesgo') out.push({ level: 'riesgo', title: 'Hay más de un servidor DHCP', text: audit.dhcp[1], action: 'Ver seguridad', page: 'audit', tab: 'security' })
    if (cs && cs.status !== 'ok') out.push({ level: 'riesgo', title: 'Problema de conexión', text: cs.text, action: 'Ver conexión', page: 'connection', tab: 'speed' })
    if (badRouter.length) out.push({ level: 'riesgo', title: `Tu router tiene ${plural(badRouter.length, 'riesgo', 'riesgos')}`, text: badRouter.slice(0, 3).map((c) => c.title).join('; '), action: 'Ver router', page: 'router', tab: 'router' })
    if (serious.length) out.push({ level: 'riesgo', title: plural(serious.length, 'alerta importante sin revisar', 'alertas importantes sin revisar'), text: serious[0].title, action: 'Ver alertas', page: 'alerts' })
    if (unknown.length) out.push({ level: 'ojo', title: plural(unknown.length, 'aparato sin identificar', 'aparatos sin identificar'), text: 'Ponles nombre y márcalos como tuyos si los reconoces: así solo te avisará de lo que de verdad es nuevo.', action: 'Revisar', page: 'threats', tab: 'intrusion' })
    if (signal !== null && signal < 50) out.push({ level: 'ojo', title: 'La señal del wifi es floja', text: wifi?.advice[0] ?? '', action: 'Ver wifi', page: 'wifi', tab: 'quality' })
    if (!audit) out.push({ level: 'manual', title: 'Haz la auditoría de seguridad', text: 'Revisa el router, el wifi, el DHCP, el DNS y los puertos abiertos, y te da una nota. No cambia nada.', action: 'Auditar', page: 'audit', tab: 'audit' })
    else if (audit.result.score < 75) out.push({ level: 'ojo', title: `Seguridad: ${audit.result.score}/100`, text: 'La auditoría ha encontrado riesgos con solución.', action: 'Ver riesgos', page: 'audit', tab: 'audit' })
    if (!monitor) out.push({ level: 'manual', title: 'Activa la vigilancia de la conexión', text: 'Así sabrás cuándo se corta Internet y si es cosa tuya o de la operadora.', action: 'Activar', page: 'connection', tab: 'speed' })
    if (!speed) out.push({ level: 'manual', title: 'Mide la velocidad de tu conexión', text: 'Para saber si te llega lo que pagas (usa un servidor de Cloudflare).', action: 'Medir', page: 'connection', tab: 'speed' })
    return out
  })
  const worst = $derived<Tone>(advice.some((a) => a.level === 'riesgo') ? 'riesgo' : advice.some((a) => a.level === 'ojo') ? 'ojo' : 'ok')
  const headline = $derived(
    !app.network ? 'Preparando tu red…'
    : app.scanning && !app.devices.length ? 'Escaneando tu red…'
    : !app.devices.length ? 'Todavía no has escaneado tu red'
    : { riesgo: 'Hay algo que revisar en tu red', ojo: 'Tu red está bien, con algún detalle', ok: 'Tu red está bien', manual: '' }[worst],
  )
  const TONE: Record<string, string> = { riesgo: 'text-danger', ojo: 'text-warn', ok: 'text-accent', manual: 'text-faint' }
  const SEV: Record<string, string> = { critica: 'text-danger', alta: 'text-danger', media: 'text-warn', baja: 'text-warn', info: 'text-info' }
  const score = $derived(audit?.result.score ?? null)
  const okChecks = $derived(router?.checks.filter((c) => c.status === 'ok').length ?? 0)

  const cards = $derived([
    { label: 'Dispositivos', value: String(app.online.length), hint: fresh.length ? plural(fresh.length, 'nuevo', 'nuevos') : 'conectados ahora', tone: fresh.length ? 'riesgo' : 'ok', page: 'devices', tab: 'list' },
    { label: 'Desconocidos', value: String(app.unknown.length), hint: app.unknown.length ? 'sin marcar como conocidos' : 'todos identificados', tone: app.unknown.length ? 'ojo' : 'ok', page: 'threats', tab: 'intrusion' },
    wifi && !wifi.status.connected
      ? { label: 'Wifi', value: 'Cable', hint: 'Este equipo no usa wifi', tone: 'manual', page: 'wifi', tab: 'quality' }
      : { label: 'Señal wifi', value: fmt(signal, '%'), hint: signal === null ? (app.lab ? 'no se mide en el laboratorio' : 'midiendo…') : `${wifi?.signal_words} · canal ${wifi?.status.channel ?? '—'}`, tone: signal === null ? 'manual' : signal >= 50 ? 'ok' : signal >= 30 ? 'ojo' : 'riesgo', page: 'wifi', tab: 'quality' },
    { label: 'Latencia', value: cs ? (cs.internet_ms === null ? 'Sin Internet' : fmt(cs.internet_ms, 'ms')) : '—', hint: cs ? `router ${fmt(cs.router_ms, 'ms')}` : 'sin comprobar', tone: !cs ? 'manual' : cs.status === 'ok' ? 'ok' : 'riesgo', page: 'connection', tab: 'speed' },
    { label: 'Velocidad', value: speed ? fmt(speed.down_mbps, 'Mbit/s') : '—', hint: speed ? `subida ${fmt(speed.up_mbps, 'Mbit/s')} · ${when(speed.at)}` : 'sin medir', tone: speed ? 'ok' : 'manual', page: 'connection', tab: 'speed' },
    { label: 'Consumo en 24 h', value: today?.series.length ? bytes(today.rx_total + today.tx_total) : '—', hint: now?.internet ? `↓ ${rate(now.internet.down_bps)} ↑ ${rate(now.internet.up_bps)}` : 'según el router', tone: today?.series.length ? 'ok' : 'manual', page: 'connection', tab: 'traffic' },
    { label: 'Seguridad', value: score === null ? '—' : `${score}/100`, hint: audit?.result.grade ?? 'sin auditar', tone: score === null ? 'manual' : score >= 75 ? 'ok' : score >= 50 ? 'ojo' : 'riesgo', page: 'audit', tab: 'audit' },
    { label: 'Router', value: router?.checks.length ? `${okChecks}/${router.checks.length}` : '—', hint: router?.checks.length ? (router.model ?? 'comprobaciones bien') : 'sin revisar', tone: !router?.checks.length ? 'manual' : badRouter.length ? 'riesgo' : 'ok', page: 'router', tab: 'router' },
  ])
</script>

<div class="mx-auto max-w-6xl space-y-5">
  <header class="flex items-center justify-between gap-6 rounded-xl border border-border bg-surface px-6 py-5">
    <Icon name={worst === 'ok' ? 'shield' : 'alert'} size={36} class="shrink-0 {TONE[worst]}" />
    <div class="min-w-0 flex-1">
      <h1 class="text-xl font-semibold {worst === 'ok' ? '' : TONE[worst]}">{headline}</h1>
      <p class="mt-1 text-[13px] text-muted">
        {#if app.network}Red <span class="font-mono">{app.network.network}</span>{/if}
        · {watching ? 'vigilancia activa' : 'vigilancia en pausa'}{#if open.length}&nbsp;· {plural(open.length, 'alerta sin revisar', 'alertas sin revisar')}{/if}
      </p>
    </div>
    <ScanButton />
  </header>

  {#if app.error}
    <div class="flex items-start gap-3 rounded-xl border border-danger/40 bg-danger-soft px-4 py-3 text-[13.5px]"><Icon name="alert" class="mt-0.5 text-danger" /><span>{app.error}</span></div>
  {/if}

  <section class="grid grid-cols-4 gap-3">
    {#each cards as c (c.label)}
      <button type="button" onclick={() => app.go(c.page, c.tab)} class="rounded-xl border border-border bg-surface px-5 py-3.5 text-left transition-colors hover:border-accent/60">
        <div class="text-[12.5px] text-muted">{c.label}</div>
        <div class="mt-0.5 truncate text-2xl font-semibold tabular-nums {c.tone === 'ok' ? '' : TONE[c.tone]}">{c.value}</div>
        <div class="truncate text-[11.5px] text-faint">{c.hint}</div>
      </button>
    {/each}
  </section>

  <Card title="Lo que te recomendamos" subtitle="De más a menos importante.">
    {#each advice.slice(0, 6) as a (a.title)}
      <div class="flex items-center gap-3 border-t border-line py-2.5 first:border-0 first:pt-0 last:pb-0">
        <span class={TONE[a.level]} aria-hidden="true">●</span>
        <div class="min-w-0 flex-1 text-[13px]"><div class="font-medium">{a.title}</div>{#if a.text}<div class="text-[12.5px] text-muted">{a.text}</div>{/if}</div>
        <Btn small kind={a.level === 'riesgo' ? 'primary' : 'secondary'} onclick={() => app.go(a.page, a.tab ?? null)}>{a.action}</Btn>
      </div>
    {:else}<p class="text-[13px] text-muted">Nada pendiente. Tu red está en orden.</p>{/each}
  </Card>

  <div class="grid grid-cols-2 gap-5">
    <Card title="Latencia (últimas 6 horas)">
      <LineChart labels={samples.map((s) => s.at.slice(11, 16))} unit=" ms" height={150}
        series={[{ label: 'Internet', color: 'var(--color-accent)', values: samples.map((s) => s.internet_ms) }, { label: 'Router', color: 'var(--color-info)', values: samples.map((s) => s.router_ms) }]} />
    </Card>
    <Card title="Tráfico de la casa (24 horas)">
      <LineChart labels={today?.series.map((s) => s.at.slice(11, 16)) ?? []} unit=" MB" height={150}
        series={[{ label: 'Bajada', color: 'var(--color-accent)', values: today?.series.map((s) => s.rx / 1e6) ?? [] }, { label: 'Subida', color: 'var(--color-info)', values: today?.series.map((s) => s.tx / 1e6) ?? [] }]} />
    </Card>
    <Card title="Alertas recientes">
      {#snippet actions()}<Btn small kind="ghost" onclick={() => app.go('alerts')}>Ver todas</Btn>{/snippet}
      <ul class="space-y-1.5 text-[13px]">
        {#each alerts as a (a.id)}<li class="flex gap-3"><span class="w-14 shrink-0 {SEV[a.severity] ?? ''}">{a.severity_label}</span><span class="min-w-0 flex-1 truncate">{a.title}</span><span class="text-faint">{when(a.at)}</span></li>
        {:else}<li class="text-muted">Sin alertas.</li>{/each}
      </ul>
    </Card>
    <Card title="Actividad reciente">
      {#snippet actions()}<Btn small kind="ghost" onclick={() => app.go('devices', 'history')}>Ver historial</Btn>{/snippet}
      <ul class="space-y-1.5 text-[13px]">
        {#each events as e, i (i)}<li class="flex gap-3"><span class="min-w-0 flex-1 truncate"><b class="font-medium">{EVENT_LABELS[e.kind] ?? e.kind}</b> <span class="text-muted">{e.key ? e.name : (e.detail ?? '')}</span></span><span class="text-faint">{when(e.at)}</span></li>
        {:else}<li class="text-muted">Sin actividad todavía.</li>{/each}
      </ul>
    </Card>
  </div>
</div>
