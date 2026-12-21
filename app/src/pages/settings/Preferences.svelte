<script lang="ts">
  import { openUrl } from '@tauri-apps/plugin-opener'
  import { onDestroy, onMount } from 'svelte'
  import { api, errorText, onProgress } from '../../lib/api'
  import { system, type Release } from '../../lib/system'
  import Bar from '../../lib/ui/Bar.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Check from '../../lib/ui/Check.svelte'
  import Modal from '../../lib/ui/Modal.svelte'
  import Setting from '../../lib/ui/Setting.svelte'

  const WIDGETS = [
    ['aparatos', 'Aparatos'],
    ['disponibilidad', 'Disponibilidad'],
    ['latencia', 'Latencia'],
    ['anomalias', 'Anomalías abiertas'],
    ['bloqueos', 'Bloqueos activos'],
    ['grafica_latencia', 'Gráfica de latencia'],
    ['grafica_aparatos', 'Gráfica de aparatos conectados'],
  ]
  const EDITIONS: [string, string[]][] = [
    ['Free', ['Escaneo de aparatos', 'Alertas', 'Auditoría de seguridad', 'Mapa de red', 'Historial', 'Rendimiento de la red', 'Diagnóstico inteligente']],
    ['Pro', ['Monitor de tráfico', 'Identificación de aparatos', 'Anomalías', 'Informes', 'Informes programados', 'Bloqueos programados', 'Varias redes']],
    ['Advanced', ['WifiQuién Gateway', 'Filtro DNS', 'Límite de velocidad', 'Varias ubicaciones (futuro)']],
  ]
  let on = $state<string[]>(WIDGETS.map(([k]) => k))
  let version = $state('')
  let status = $state('')
  let rel = $state<Release | null>(null)
  let progress = $state<number | null>(null)
  let confirm = $state(false)
  let busy = $state(false)
  let off: (() => void) | undefined

  onMount(async () => {
    version = await api.version()
    const raw = await api.getSetting('dashboard_widgets')
    if (raw) on = raw.split(',')
    off = await onProgress('update-progress', (p) => (progress = p.total ? p.done / p.total : 0))
  })
  onDestroy(() => off?.())

  async function widget(k: string, value: boolean) {
    const next = WIDGETS.map(([id]) => id).filter((id) => (id === k ? value : on.includes(id)))
    if (!next.length) {
      on = [...on]
      return (status = '')
    }
    on = next
    await api.setSetting('dashboard_widgets', on.join(','))
  }
  async function run(text: string, action: () => Promise<void>) {
    busy = true
    status = text
    rel = null
    try {
      await action()
    } catch (e) {
      status = errorText(e)
    } finally {
      busy = false
      progress = null
    }
  }
  const latest = () => (status = `Tienes la última versión (${version}).`)
  const check = () =>
    run('Comprobando…', async () => {
      const r = await system.checkUpdate()
      if (!r.newer) return void latest()
      rel = r
      status = `Hay una versión nueva: ${r.version}.`
    })
  const update = () =>
    run('Buscando la última versión…', async () => {
      const r = await system.downloadUpdate()
      if (!r.newer) return void latest()
      rel = r
      status = `Versión ${r.version} descargada y verificada (SHA-256).`
      confirm = true
    })
</script>

<div class="mx-auto max-w-4xl space-y-5">
  <Card title="Nuevas versiones" subtitle="El aviso es opcional: consulta en GitHub, como mucho una vez al día. «Actualizar ahora» descarga el instalador oficial, comprueba su SHA-256 y te pregunta antes de instalarlo.">
    <div class="space-y-3 text-[13px]">
      <Setting name="update_check">Avisarme de nuevas versiones</Setting>
      <div class="flex items-center gap-3">
        <Btn onclick={check} disabled={busy}>Comprobar ahora</Btn>
        <Btn kind="primary" onclick={update} disabled={busy}>Actualizar ahora</Btn>
        <span class="text-muted">{status}</span>
        {#if rel}<button type="button" class="text-accent hover:underline" onclick={() => openUrl(rel!.url)}>Ver en GitHub</button>{/if}
      </div>
      {#if progress !== null}<Bar value={progress} label="Descargando…" />{/if}
    </div>
  </Card>

  <Card title="Qué ver en el resumen del periodo">
    <div class="grid grid-cols-2 gap-2">
      {#each WIDGETS as [k, l] (k)}<Check checked={on.includes(k)} disabled={on.length === 1 && on[0] === k} onchange={(v) => widget(k, v)}>{l}</Check>{/each}
    </div>
  </Card>

  <Card title="Edición" subtitle="Edición de desarrollo: todo está desbloqueado. No hay pagos ni licencias.">
    <div class="grid grid-cols-3 gap-6 text-[13px]">
      {#each EDITIONS as [name, items] (name)}
        <div><h3 class="mb-1.5 font-semibold">{name}</h3><ul class="space-y-1 text-muted">{#each items as x (x)}<li>{x}</li>{/each}</ul></div>
      {/each}
    </div>
  </Card>

  <Card title="En preparación (aún no disponible)">
    <ul class="list-disc space-y-1 pl-5 text-[13px] text-muted"><li>Mapa 3D de la red.</li><li>Búsqueda avanzada de cuellos de botella (cable, repetidores, gateway).</li><li>Varias ubicaciones a la vez.</li></ul>
  </Card>
</div>

{#if confirm && rel}
  <Modal title="¿Instalar WifiQuién {rel.version}?" width="max-w-md" onclose={() => (confirm = false)}>
    <p>WifiQuién se cerrará, se instalará la versión nueva y se volverá a abrir. Tus datos y ajustes se conservan.</p>
    {#snippet footer()}
      <Btn onclick={() => (confirm = false)}>Ahora no</Btn>
      <Btn kind="primary" onclick={() => { confirm = false; system.installUpdate().catch((e) => (status = errorText(e))) }}>Instalar</Btn>
    {/snippet}
  </Modal>
{/if}
