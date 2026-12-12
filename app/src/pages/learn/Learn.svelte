<script lang="ts">
  // Aprender, ordenado por propósito: ruta guiada → estudiar → ejercitarse → laboratorio → profesor.
  import { onMount } from 'svelte'
  import { learn, type Overview } from '../../lib/learn'
  import { app } from '../../lib/state.svelte'
  import Tabs from '../../lib/ui/Tabs.svelte'
  import Game from './Game.svelte'
  import LabMode from './LabMode.svelte'
  import Path from './Path.svelte'
  import Pcap from './Pcap.svelte'
  import Practice from './Practice.svelte'
  import Study from './Study.svelte'
  import Teacher from './Teacher.svelte'
  import Train from './Train.svelte'

  let { tab }: { tab: string } = $props()
  let overview = $state<Overview | null>(null)
  let labTab = $state('game')

  onMount(async () => {
    overview = await learn.overview()
    if (app.lab) labTab = 'lab'
  })

  function openLab() {
    labTab = 'lab'
    app.go('learn', 'lab')
  }
</script>

<!-- Las páginas con dos columnas ocupan el alto de la ventana; las demás se desplazan. -->
{#if overview}
  {#if tab === 'path'}
    <div class="h-[calc(100vh-7.5rem)]"><Path topics={overview.topics} onlab={openLab} /></div>
  {:else if tab === 'study'}
    <div class="h-[calc(100vh-7.5rem)]"><Study modules={overview.modules} /></div>
  {:else if tab === 'train'}
    <div class="mx-auto max-w-6xl"><Train {overview} /></div>
  {:else if tab === 'lab'}
    <div class="mx-auto max-w-6xl space-y-4">
      <Tabs
        tabs={[
          { id: 'game', label: '🎮 Minijuego' },
          { id: 'lab', label: '🧪 Laboratorio (red simulada)' },
          { id: 'practice', label: '📋 Prácticas guiadas' },
          { id: 'pcap', label: '📦 Analizar captura' },
        ]}
        bind:value={labTab}
      />
      {#if labTab === 'game'}<Game />
      {:else if labTab === 'lab'}<LabMode />
      {:else if labTab === 'practice'}<Practice />
      {:else}<div class="h-[calc(100vh-11rem)]"><Pcap /></div>{/if}
    </div>
  {:else}
    <div class="mx-auto max-w-5xl"><Teacher /></div>
  {/if}
{/if}
