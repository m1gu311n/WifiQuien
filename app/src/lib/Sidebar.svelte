<script lang="ts">
  import Icon from './Icon.svelte'
  import { NAV } from './nav'
  import { app } from './state.svelte'

  let { version, onsearch }: { version: string; onsearch: () => void } = $props()
</script>

<nav class="flex h-full w-60 shrink-0 flex-col border-r border-line bg-surface-2">
  <div class="flex items-center gap-2.5 px-5 pt-4 pb-2">
    <img src="/favicon.png" alt="" class="size-7" />
    <div>
      <div class="text-[15px] font-semibold tracking-tight">WifiQuién</div>
      <div class="text-[11px] text-faint">versión {version}</div>
    </div>
  </div>

  <button type="button" onclick={onsearch} class="mx-3 mt-1 flex items-center gap-2 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-[12.5px] text-faint hover:border-accent/60 hover:text-muted">
    <Icon name="search" size={14} /><span class="flex-1 text-left">Buscar</span><span class="text-[11px]">Ctrl+K</span>
  </button>

  <div class="flex-1 overflow-y-auto px-3 pb-4">
    {#each NAV as section (section.title)}
      <div class="mt-3 mb-1 px-2 text-[10.5px] font-semibold tracking-[0.12em] text-faint uppercase">
        {section.title}
      </div>
      {#each section.items as item (item.id)}
        {@const active = app.page === item.id}
        <button
          type="button"
          onclick={() => app.go(item.id)}
          class="group flex w-full items-center gap-3 rounded-lg px-2.5 py-1.5 text-left text-[13.5px] transition-colors
            {active ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-surface hover:text-text'}"
        >
          <Icon name={item.icon} class={active ? 'text-accent' : 'text-faint group-hover:text-muted'} />
          <span class="flex-1">{item.label}</span>
          {#if item.id === 'devices' && app.unknown.length > 0}
            <span class="rounded-full bg-warn-soft px-1.5 text-[11px] font-semibold text-warn">{app.unknown.length}</span>
          {/if}
        </button>
      {/each}
    {/each}
  </div>

  {#if app.network}
    <div class="border-t border-line px-5 py-3 text-[11.5px] leading-relaxed text-faint">
      <div class="text-muted">{app.network.interface ?? 'Red local'}</div>
      <div class="font-mono">{app.network.network}</div>
    </div>
  {/if}
</nav>
