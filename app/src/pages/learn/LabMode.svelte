<script lang="ts">
  // Modo laboratorio: red de casa inventada para practicar el detector de intrusos, el historial y las alertas.
  import { onMount } from 'svelte'
  import { learn, type LabState } from '../../lib/learn'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let lab = $state<LabState | null>(null)

  async function load() {
    lab = await learn.labState()
  }

  async function enter() {
    await app.enterLab()
    await load()
  }
  async function next() {
    await app.scan()
    await load()
  }
  async function reset() {
    await app.resetLab()
    await load()
  }
  async function exit() {
    await app.exitLab()
    await load()
  }

  onMount(load)
  const n = $derived(lab ? lab.script.length : 7)
</script>

<div class="space-y-4">
  <Notice level="info">
    En el modo laboratorio WifiQuién usa una <b>red de casa inventada</b>: no escanea ni toca ninguna red real, y todo
    se guarda en una base de datos aparte que puedes borrar. Cada «escaneo» avanza un paso del guion para practicar el
    detector de intrusos, el historial y las alertas. Al completar el guion, la práctica cuenta para el certificado.
  </Notice>
  {#if lab}
    <h3 class="text-[15px] font-semibold">{lab.on ? `Modo laboratorio activo · paso ${lab.step % n}` : 'Ahora estás en tu red real.'}</h3>
    <ol class="overflow-hidden rounded-xl border border-border bg-surface">
      {#each lab.script as s, i (i)}
        <li class="border-b border-line px-5 py-2.5 text-[13px] last:border-0 {lab.on && lab.step > 0 && (lab.step - 1) % n === i ? 'bg-accent-soft text-text' : 'text-muted'}">
          <b class="text-text">{i}.</b> {s}
        </li>
      {/each}
    </ol>
    <div class="flex flex-wrap gap-2">
      {#if lab.on}
        <Btn kind="primary" disabled={app.scanning} onclick={next}>{app.scanning ? 'Escaneando…' : 'Siguiente paso (escanear)'}</Btn>
        <Btn onclick={() => app.go('devices')}>Ver los dispositivos</Btn>
        <Btn disabled={app.scanning} onclick={reset}>Reiniciar laboratorio</Btn>
        <Btn kind="primary" disabled={app.scanning} onclick={exit}>Volver a mi red real</Btn>
      {:else}
        <Btn kind="primary" disabled={app.scanning} onclick={enter}>Entrar en modo laboratorio</Btn>
      {/if}
    </div>
  {/if}
</div>
