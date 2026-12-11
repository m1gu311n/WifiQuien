<script lang="ts">
  import { onMount } from 'svelte'
  import { api } from './lib/api'
  import { findNav } from './lib/nav'
  import Sidebar from './lib/Sidebar.svelte'
  import { app } from './lib/state.svelte'
  import Devices from './pages/Devices.svelte'
  import History from './pages/History.svelte'
  import Home from './pages/Home.svelte'
  import Pending from './pages/Pending.svelte'

  let version = $state('')

  onMount(async () => {
    version = await api.version()
    await app.init()
  })

  const item = $derived(findNav(app.page))
  const tab = $derived(app.tab ?? item?.tabs?.[0]?.id ?? null)
</script>

<div class="flex h-full">
  <Sidebar {version} />

  <main class="flex min-w-0 flex-1 flex-col">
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
      {#if app.page === 'home' && tab === 'home'}
        <Home />
      {:else if app.page === 'devices' && tab === 'list'}
        <Devices />
      {:else if app.page === 'devices' && tab === 'history'}
        <History />
      {:else}
        <Pending label={item?.tabs?.find((t) => t.id === tab)?.label ?? item?.label ?? ''} />
      {/if}
    </div>
  </main>
</div>
