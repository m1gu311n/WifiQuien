<script lang="ts">
  // Presencia: quién está en casa, según los móviles conectados al wifi.
  import { api, type Device } from '../lib/api'
  import { dev, type PresenceRow } from '../lib/devices'
  import { app } from '../lib/state.svelte'
  import Btn from '../lib/ui/Btn.svelte'
  import Notice from '../lib/ui/Notice.svelte'

  let rows = $state<PresenceRow[]>([])
  let alerts = $state(false)
  let picking = $state(false)
  let choices = $state<Device[]>([])
  let chosen = $state<Record<string, boolean>>({})

  $effect(() => {
    api.getSetting('presence_alerts').then((v) => (alerts = v === '1'))
  })
  $effect(() => {
    void app.devices
    dev.presence().then((r) => (rows = r))
  })

  async function setAlerts(on: boolean) {
    alerts = on
    await api.setSetting('presence_alerts', on ? '1' : '0')
  }

  async function pick() {
    choices = (await dev.all()).filter((d) => !d.is_gateway && !d.is_self)
    chosen = Object.fromEntries(choices.map((d) => [d.key, d.watch]))
    picking = true
  }

  async function save() {
    for (const d of choices) if (chosen[d.key] !== d.watch) await dev.update(d.key, 'watch', chosen[d.key])
    picking = false
    await app.refresh()
  }

  async function unwatch(key: string) {
    await dev.update(key, 'watch', false)
    await app.refresh()
  }

  const today = new Date().toISOString().slice(0, 10)
  function whenText(p: PresenceRow) {
    if (!p.at_home) return p.since ? `Fuera · se fue ${p.since_ago}` : 'Fuera'
    if (!p.since) return 'En casa'
    if (p.since.slice(0, 10) !== today) return `En casa desde el ${p.since.slice(8, 10)}/${p.since.slice(5, 7)} ${p.since.slice(11, 16)}`
    return `En casa desde ${p.since.slice(11, 16)}`
  }
</script>

<div class="mx-auto max-w-4xl space-y-4">
  <div class="flex items-center justify-between">
    <p class="text-[13px] text-muted">Quién está en casa, según los móviles conectados al wifi.</p>
    <Btn kind="primary" onclick={pick}>Elegir aparatos…</Btn>
  </div>
  <Notice level="ojo">
    Úsalo solo con aparatos de tu casa y con el conocimiento de quienes los usan. WifiQuién no localiza a nadie: solo
    mira si su móvil está conectado a tu wifi. Un móvil dormido puede desconectarse un rato aunque su dueño siga en casa.
  </Notice>
  <label class="flex items-center gap-2.5 text-[13px]">
    <input type="checkbox" class="size-4 accent-[var(--color-accent)]" checked={alerts} onchange={(e) => setAlerts(e.currentTarget.checked)} />
    Avisarme cuando alguien llegue o se vaya (necesita los avisos en segundo plano)
  </label>

  {#each rows as p (p.device.key)}
    <div class="flex items-center gap-4 rounded-xl border border-border bg-surface px-5 py-3.5">
      <span class="text-3xl" aria-hidden="true">{p.device.icon}</span>
      <div class="min-w-0 flex-1">
        <button type="button" class="truncate text-[14.5px] font-semibold hover:text-accent" onclick={() => app.openDevice(p.device.key)}>{p.device.name}</button>
        <p class="text-[12.5px] text-muted">{whenText(p)}</p>
      </div>
      <span class="rounded-full px-2.5 py-0.5 text-[12px] {p.at_home ? 'bg-accent-soft text-accent' : 'bg-info-soft text-info'}">{p.at_home ? 'En casa' : 'Fuera'}</span>
      <Btn small kind="ghost" onclick={() => unwatch(p.device.key)}>Dejar de vigilar</Btn>
    </div>
  {:else}
    <div class="rounded-xl border border-border bg-surface px-8 py-10 text-center">
      <div class="text-3xl">👥</div>
      <h3 class="mt-2 font-semibold">Todavía no vigilas ningún aparato</h3>
      <p class="text-[13px] text-muted">Pulsa «Elegir aparatos…» y marca los móviles de casa.</p>
    </div>
  {/each}
</div>

{#if picking}
  <div class="fixed inset-0 z-40 flex items-center justify-center bg-black/50 p-6" role="presentation">
    <div class="flex max-h-[80vh] w-full max-w-lg flex-col rounded-2xl border border-border bg-bg shadow-2xl" role="dialog" aria-modal="true">
      <p class="border-b border-line px-6 py-4 text-[13.5px]">Marca los aparatos que quieras vigilar (normalmente los móviles de casa):</p>
      <div class="min-h-0 flex-1 overflow-y-auto px-6 py-3">
        {#each choices as d (d.key)}
          <label class="flex items-center gap-3 py-1.5 text-[13px]">
            <input type="checkbox" class="size-4 accent-[var(--color-accent)]" bind:checked={chosen[d.key]} />
            <span>{d.icon}</span>
            <span class="flex-1 truncate">{d.name}</span>
            <span class="font-mono text-[12px] text-faint">{d.ip ?? ''}</span>
          </label>
        {/each}
      </div>
      <div class="flex justify-end gap-2 border-t border-line px-6 py-3">
        <Btn onclick={() => (picking = false)}>Cancelar</Btn>
        <Btn kind="primary" onclick={save}>Guardar</Btn>
      </div>
    </div>
  </div>
{/if}
