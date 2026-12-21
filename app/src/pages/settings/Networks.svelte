<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText } from '../../lib/api'
  import { when } from '../../lib/devices'
  import { app } from '../../lib/state.svelte'
  import { system, type KnownNetwork } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Modal from '../../lib/ui/Modal.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let list = $state<KnownNetwork[]>([])
  let current = $state('')
  let edit = $state<{ n: KnownNetwork; name: string } | null>(null)
  let del = $state<KnownNetwork | null>(null)
  let note = $state<[string, string] | null>(null)

  const load = async () => {
    const r = await system.networks()
    list = r.list
    current = r.current
  }
  const fail = (e: unknown) => (note = ['riesgo', errorText(e)])
  onMount(() => load().catch(fail))

  async function rename() {
    const e = edit!
    edit = null
    await system.renameNetwork(e.n.network, e.name.trim()).then(load).catch(fail)
  }
  async function remove() {
    const n = del!
    del = null
    try {
      if ((await app.admin(async () => (await system.deleteNetwork(n.network), true))) !== true) return
      note = ['ok', `Borrado lo guardado de ${n.name || n.network}.`]
      await load()
      await app.refresh()
    } catch (e) {
      fail(e)
    }
  }
</script>

<div class="mx-auto max-w-4xl space-y-5">
  {#if note}<Notice level={note[0]}>{note[1]}</Notice>{/if}
  <Card title="Redes guardadas" subtitle="WifiQuién guarda por separado los datos de cada red que has escaneado." pad={false}>
    <table class="w-full text-[13px]">
      <thead class="text-left text-[12px] text-faint"><tr><th class="px-5 py-2 font-normal">Nombre</th><th class="font-normal">Red</th><th class="font-normal">Aparatos</th><th class="font-normal">Escaneos</th><th class="font-normal">Último</th><th class="font-normal">Alertas</th><th></th></tr></thead>
      <tbody>
        {#each list as n (n.network)}
          <tr class="border-t border-line">
            <td class="px-5 py-2">{n.name || 'Sin nombre'}{#if n.network === current}<span class="ml-2 rounded bg-accent-soft px-1.5 text-[11px] text-accent">actual</span>{/if}</td>
            <td class="font-mono text-[12px]">{n.network}</td><td>{n.devices}</td><td>{n.scans}</td><td class="text-muted">{when(n.last_scan)}</td><td class={n.open_alerts ? 'text-warn' : ''}>{n.open_alerts}</td>
            <td class="space-x-1.5 px-5 text-right whitespace-nowrap"><Btn small onclick={() => (edit = { n, name: n.name ?? '' })}>Renombrar</Btn> <Btn small kind="danger" onclick={() => (del = n)}>Borrar datos</Btn></td>
          </tr>
        {:else}<tr><td colspan="7" class="py-8 text-center text-muted">Todavía no hay ninguna.</td></tr>{/each}
      </tbody>
    </table>
  </Card>
</div>

{#if edit}
  <Modal title="Nombre de la red" subtitle={edit.n.network} width="max-w-sm" onclose={() => (edit = null)}>
    <form onsubmit={(e) => (e.preventDefault(), rename())}><input bind:value={edit.name} maxlength="60" aria-label="Nombre" placeholder="p. ej. Casa" class="w-full rounded-lg border border-border bg-surface-2 px-3 py-2" /></form>
    {#snippet footer()}<Btn onclick={() => (edit = null)}>Cancelar</Btn><Btn kind="primary" onclick={rename}>Guardar</Btn>{/snippet}
  </Modal>
{/if}
{#if del}
  <Modal title="¿Borrar los datos de {del.name || del.network}?" width="max-w-md" onclose={() => (del = null)}>
    <p>Se borra todo lo guardado de esta red: {del.devices} aparatos con sus nombres y notas, historial, alertas, medidas y reglas. <b>No se puede deshacer.</b></p>
    <p class="text-muted">Los bloqueos que ya estén puestos en el router no se quitan: retíralos antes en Control de acceso.</p>
    {#snippet footer()}<Btn onclick={() => (del = null)}>Cancelar</Btn><Btn kind="danger" onclick={remove}>Borrar para siempre</Btn>{/snippet}
  </Modal>
{/if}
