<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, fmt, wifiApi, type PasswordCheck, type WifiView } from '../../lib/api'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'
  import Stat from '../../lib/ui/Stat.svelte'

  let view = $state<WifiView | null>(null)
  let busy = $state(false)
  let error = $state<string | null>(null)
  let pw = $state('')
  let pwCheck = $state<PasswordCheck | null>(null)
  let showPw = $state(false)
  let qrPassword = $state('')
  let qrHidden = $state(false)
  let qrSvg = $state('')
  let qrError = $state<string | null>(null)

  async function measure() {
    busy = true
    error = null
    try {
      view = await wifiApi.overview()
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
    }
  }

  async function trust(bssid: string | null) {
    if (!view?.status.ssid || !bssid) return
    await wifiApi.trustBssid(view.status.ssid, bssid)
    await measure()
  }

  async function evaluate() {
    pwCheck = pw ? await wifiApi.checkPassword(pw) : null
  }

  async function makeQr() {
    qrError = null
    qrSvg = ''
    try {
      qrSvg = (await wifiApi.qr(view?.status.ssid ?? '', qrPassword, view?.status.auth ?? 'WPA2', qrHidden)).svg
    } catch (e) {
      qrError = errorText(e)
    }
  }

  onMount(measure)

  const st = $derived(view?.status)
  const sorted = $derived([...(st?.neighbors ?? [])].sort((a, b) => (b.signal ?? 0) - (a.signal ?? 0)))
  const channels = $derived(
    Object.entries(view?.load ?? {})
      .map(([c, v]) => [Number(c), v] as [number, number])
      .filter(([c]) => (st?.channel ?? 0) <= 14 ? c <= 14 : c > 14)
      .sort((a, b) => a[0] - b[0]),
  )
  const maxLoad = $derived(Math.max(1, ...channels.map(([, v]) => v)))
  const signalTone = $derived((st?.signal ?? 0) >= 50 ? 'text-accent' : (st?.signal ?? 0) >= 30 ? 'text-warn' : 'text-danger')
  const scoreColors = ['bg-danger', 'bg-danger', 'bg-warn', 'bg-accent', 'bg-accent']
</script>

<div class="mx-auto max-w-6xl space-y-5">
  <div class="flex items-center justify-between">
    <div>
      <h1 class="text-xl font-semibold">Calidad del wifi</h1>
      <p class="text-[13px] text-muted">Señal, banda, canal y redes vecinas vistas desde este equipo.</p>
    </div>
    <Btn kind="primary" onclick={measure} disabled={busy}>{busy ? 'Midiendo…' : 'Volver a medir'}</Btn>
  </div>
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  {#if st && !st.connected}
    <Notice level="manual">{view?.advice[0]}</Notice>
  {:else if st}
    <div class="grid grid-cols-4 gap-4">
      <Stat label="Señal" value={fmt(st.signal, '%')} hint={view?.signal_words} tone={signalTone} />
      <Stat label="Red" value={st.ssid ?? '—'} hint={st.auth ?? ''} />
      <Stat label="Banda y canal" value="{st.band ?? '—'} · {st.channel ?? '—'}" hint={st.radio ?? ''} />
      <Stat label="Velocidad de enlace" value={fmt(st.rx_mbps, 'Mbit/s')} hint="{view?.same_channel ?? 0} vecinos en tu canal" />
    </div>

    {#if view?.advice.length}
      <Card title="Consejos">
        <ul class="space-y-2 text-[13.5px] leading-relaxed">
          {#each view.advice as a, i (i)}<li>• {a}</li>{/each}
        </ul>
      </Card>
    {/if}

    {#each view?.twins ?? [] as t (t.bssid)}
      <Notice level={t.level}>
        <b>{t.title}.</b>
        {t.detail}
        {#if t.level === 'ojo'}<div class="mt-2"><Btn small onclick={() => trust(t.bssid)}>Es mío (repetidor o mesh)</Btn></div>{/if}
      </Notice>
    {/each}

    {#if view?.mesh && view.mesh.points.length}
      <Notice level={view.mesh.better ? 'ojo' : 'ok'}>{view.mesh.advice}</Notice>
    {/if}

    <div class="grid grid-cols-[1fr_1.3fr] gap-5">
      <Card title="¿Cómo de ocupados están los canales?" subtitle="Ocupación estimada con las redes vecinas. La barra resaltada es tu canal.">
        {#if channels.length === 0}
          <p class="py-4 text-center text-[13px] text-muted">No se ven redes vecinas en tu banda.</p>
        {:else}
          <div class="space-y-1.5">
            {#each channels as [c, v] (c)}
              <div class="flex items-center gap-2 text-[12px]">
                <span class="w-8 text-right tabular-nums text-muted">{c}</span>
                <div class="h-3 flex-1 rounded bg-surface-2">
                  <div class="h-full rounded {c === st.channel ? 'bg-accent' : 'bg-border'}" style="width:{(v / maxLoad) * 100}%"></div>
                </div>
                <span class="w-10 tabular-nums text-faint">{v}</span>
              </div>
            {/each}
          </div>
        {/if}
      </Card>

      <Card title="Redes vecinas" pad={false}>
        <div class="max-h-80 overflow-y-auto">
          <table class="w-full text-[12.5px]">
            <thead class="sticky top-0 bg-surface text-left text-faint">
              <tr><th class="px-5 py-2 font-normal">Nombre</th><th class="font-normal">Canal</th><th class="font-normal">Señal</th><th class="font-normal">Seguridad</th></tr>
            </thead>
            <tbody>
              {#each sorted as n, i (n.bssid ?? i)}
                <tr class="border-t border-line {n.channel === st.channel ? 'text-warn' : ''}">
                  <td class="px-5 py-1.5">{n.ssid}{n.ssid === st.ssid ? ' (tu red)' : ''}</td>
                  <td class="tabular-nums">{n.channel ?? '—'}</td>
                  <td class="tabular-nums">{fmt(n.signal, '%')}</td>
                  <td class="text-muted">{n.auth ?? '—'}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  {/if}

  <div class="grid grid-cols-2 gap-5">
    <Card title="¿Es buena la contraseña de tu wifi?" subtitle="Se comprueba aquí mismo, en memoria. No se guarda ni se envía a ningún sitio.">
      <div class="space-y-3">
        <div class="flex gap-2">
          <input
            type={showPw ? 'text' : 'password'}
            bind:value={pw}
            oninput={evaluate}
            autocomplete="off"
            placeholder="Escribe la contraseña"
            class="flex-1 rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px]"
          />
          <Btn small kind="ghost" onclick={() => (showPw = !showPw)}>{showPw ? 'Ocultar' : 'Ver'}</Btn>
        </div>
        {#if pwCheck}
          <div class="flex items-center gap-3">
            <div class="flex flex-1 gap-1">
              {#each [0, 1, 2, 3, 4] as i (i)}
                <div class="h-1.5 flex-1 rounded {i <= pwCheck.score ? scoreColors[pwCheck.score] : 'bg-surface-2'}"></div>
              {/each}
            </div>
            <span class="text-[13px] font-medium">{pwCheck.label}</span>
          </div>
          <p class="text-[12.5px] text-muted">Tiempo estimado para adivinarla: <b class="text-text">{pwCheck.crack_time}</b></p>
          <ul class="space-y-1 text-[12.5px]">
            {#each pwCheck.issues as issue, i (i)}<li>• {issue}</li>{/each}
          </ul>
        {/if}
      </div>
    </Card>

    <Card title="Código QR para invitados" subtitle="Las visitas lo escanean con la cámara y se conectan sin teclear. La contraseña no se guarda.">
      <div class="flex gap-4">
        <div class="flex-1 space-y-3">
          <p class="text-[13px]">Red: <b>{st?.ssid ?? '—'}</b></p>
          <input type="password" bind:value={qrPassword} autocomplete="off" placeholder="Contraseña del wifi" class="w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px]" />
          <label class="flex items-center gap-2 text-[12.5px] text-muted"><input type="checkbox" bind:checked={qrHidden} /> Red oculta</label>
          <Btn onclick={makeQr} disabled={!st?.ssid}>Crear QR</Btn>
          {#if qrError}<p class="text-[12.5px] text-danger">{qrError}</p>{/if}
        </div>
        {#if qrSvg}
          <div class="w-44 shrink-0 rounded-lg bg-white p-1">{@html qrSvg}</div>
        {/if}
      </div>
    </Card>
  </div>
</div>
