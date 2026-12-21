<script lang="ts">
  import { onMount } from 'svelte'
  import { api, onEvent } from './lib/api'
  import { findNav } from './lib/nav'
  import AuthRequest from './lib/AuthRequest.svelte'
  import Palette from './lib/Palette.svelte'
  import Sidebar from './lib/Sidebar.svelte'
  import { KIND_AUTH, type AgentMessage } from './lib/system'
  import { loadLang } from './lib/i18n'
  import { loadTheme } from './lib/theme'
  import Welcome from './lib/Welcome.svelte'
  import { app } from './lib/state.svelte'
  import Devices from './pages/Devices.svelte'
  import DeviceDialog from './pages/device/DeviceDialog.svelte'
  import History from './pages/History.svelte'
  import Home from './pages/Home.svelte'
  import Intel from './pages/Intel.svelte'
  import NetMap from './pages/NetMap.svelte'
  import Overview from './pages/Overview.svelte'
  import People from './pages/People.svelte'
  import Presence from './pages/Presence.svelte'
  import Pending from './pages/Pending.svelte'
  import Learn from './pages/learn/Learn.svelte'
  import Performance from './pages/conn/Performance.svelte'
  import Reports from './pages/conn/Reports.svelte'
  import Speed from './pages/conn/Speed.svelte'
  import Assistant from './pages/Assistant.svelte'
  import General from './pages/settings/General.svelte'
  import InstallDiag from './pages/settings/InstallDiag.svelte'
  import Networks from './pages/settings/Networks.svelte'
  import Preferences from './pages/settings/Preferences.svelte'
  import Privacy from './pages/settings/Privacy.svelte'
  import Traffic from './pages/conn/Traffic.svelte'
  import Alerts from './pages/guard/Alerts.svelte'
  import Anomalies from './pages/guard/Anomalies.svelte'
  import Audit from './pages/guard/Audit.svelte'
  import Intrusion from './pages/guard/Intrusion.svelte'
  import Security from './pages/guard/Security.svelte'
  import Access from './pages/control/Access.svelte'
  import Rules from './pages/control/Rules.svelte'
  import Schedules from './pages/control/Schedules.svelte'
  import Gateway from './pages/router/Gateway.svelte'
  import Router from './pages/router/Router.svelte'
  import PinDialog from './lib/ui/PinDialog.svelte'
  import Optimizer from './pages/wifi/Optimizer.svelte'
  import Quality from './pages/wifi/Quality.svelte'
  import type { AuditBundle } from './lib/api'

  let version = $state('')
  let audit = $state<AuditBundle | null>(null)

  let welcome = $state(false)
  let palette = $state(false)
  let requests = $state<AgentMessage[]>([])

  onMount(async () => {
    version = await api.version()
    await loadTheme()
    await loadLang()
    const first = !(await api.getSetting('notice_shown')) && !(await api.getSetting('wizard_done'))
    await onEvent<AgentMessage>('agent-message', (m) => m.kind === KIND_AUTH && requests.push(m))
    await app.init()
    if (first) welcome = true
    else if (!app.lab) await app.scan()
  })

  function shortcut(e: KeyboardEvent) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault()
      if (!welcome && !app.pinRequest) palette = !palette
    }
  }

  const item = $derived(findNav(app.page))
  const tab = $derived(app.tab ?? item?.tabs?.[0]?.id ?? null)
</script>

<svelte:window onkeydown={shortcut} />

<div class="flex h-full">
  <Sidebar {version} onsearch={() => (palette = true)} />

  <main class="flex min-w-0 flex-1 flex-col">
    {#if app.lab}
      <div class="flex items-center gap-3 bg-warn-soft px-8 py-2 text-[12.5px] text-warn">
        <span class="flex-1">🧪 <b>Modo laboratorio:</b> estás viendo una red inventada, no la tuya.</span>
        <button type="button" class="underline hover:text-text" onclick={() => app.go('learn', 'lab')}>Ver el guion</button>
        <button type="button" class="underline hover:text-text" disabled={app.scanning} onclick={() => app.exitLab()}>Volver a mi red real</button>
      </div>
    {/if}
    {#if item?.tabs}
      <div class="flex gap-1 border-b border-line px-8 pt-4">
        {#each item.tabs as t (t.id)}
          <button
            type="button"
            onclick={() => app.go(app.page, t.id)}
            class="-mb-px border-b-2 px-3 pb-2.5 text-[13px] {tab === t.id
              ? 'border-accent text-text'
              : 'border-transparent text-muted hover:text-text'}">{t.label}</button
          >
        {/each}
      </div>
    {/if}

    <div class="min-h-0 flex-1 overflow-y-auto px-8 py-6">
      {#if app.page === 'learn' && tab}
        <Learn {tab} />
      {:else if app.page === 'home' && tab === 'home'}
        <Home />
      {:else if app.page === 'devices' && tab === 'list'}
        <Devices />
      {:else if app.page === 'home' && tab === 'overview'}
        <Overview />
      {:else if app.page === 'devices' && tab === 'map'}
        <NetMap />
      {:else if app.page === 'devices' && tab === 'intel'}
        <Intel />
      {:else if app.page === 'devices' && tab === 'people'}
        <People />
      {:else if app.page === 'devices' && tab === 'presence'}
        <Presence />
      {:else if app.page === 'devices' && tab === 'history'}
        <History />
      {:else if app.page === 'connection' && tab === 'speed'}
        <Speed />
      {:else if app.page === 'connection' && tab === 'perf'}
        <Performance />
      {:else if app.page === 'connection' && tab === 'traffic'}
        <Traffic />
      {:else if app.page === 'connection' && tab === 'reports'}
        {#key app.lab}<Reports />{/key}
      {:else if app.page === 'settings'}
        {#key app.lab}
          {#if tab === 'prefs'}<Preferences />{:else if tab === 'privacy'}<Privacy />{:else if tab === 'networks'}<Networks />{:else if tab === 'diag'}<InstallDiag />{:else}<General />{/if}
        {/key}
      {:else if app.page === 'assistant'}
        <Assistant />
      {:else if app.page === 'wifi' && tab === 'quality'}
        <Quality />
      {:else if app.page === 'wifi' && tab === 'optimizer'}
        <Optimizer />
      {:else if app.page === 'alerts'}
        <Alerts />
      {:else if app.page === 'audit' && tab === 'audit'}
        <div class="mx-auto max-w-5xl"><Audit bind:bundle={audit} /></div>
      {:else if app.page === 'audit' && tab === 'security'}
        <div class="mx-auto max-w-5xl"><Security bundle={audit} onrun={() => app.go('audit', 'audit')} /></div>
      {:else if app.page === 'threats' && tab === 'intrusion'}
        <Intrusion />
      {:else if app.page === 'threats' && tab === 'anomalies'}
        <Anomalies />
      {:else if app.page === 'control'}
        {#key app.lab}
          {#if tab === 'access'}<Access />{:else if tab === 'rules'}<Rules />{:else}<Schedules />{/if}
        {/key}
      {:else if app.page === 'router'}
        {#key app.lab}
          {#if tab === 'router'}<Router />{:else}<Gateway />{/if}
        {/key}
      {:else}
        <Pending label={item?.tabs?.find((t) => t.id === tab)?.label ?? item?.label ?? ''} />
      {/if}
    </div>
  </main>
</div>

{#if app.deviceKey}
  {#key `${app.deviceKey}|${app.deviceTab}`}
    <DeviceDialog key={app.deviceKey} />
  {/key}
{/if}
{#if palette}<Palette onclose={() => (palette = false)} />{/if}
{#if welcome}<Welcome onclose={() => (welcome = false)} />{/if}
{#if requests.length}{#key requests[0].id}<AuthRequest message={requests[0]} onclose={() => requests.shift()} />{/key}{/if}
{#if app.pinRequest}<PinDialog onresult={app.pinRequest} />{/if}

