<script lang="ts">
  import { onMount } from 'svelte'
  import { api, errorText } from '../lib/api'
  import { app } from '../lib/state.svelte'
  import { system, type Reply } from '../lib/system'
  import Btn from '../lib/ui/Btn.svelte'
  import Card from '../lib/ui/Card.svelte'
  import Markdown from '../lib/ui/Markdown.svelte'
  import Modal from '../lib/ui/Modal.svelte'
  import Notice from '../lib/ui/Notice.svelte'
  import Setting from '../lib/ui/Setting.svelte'

  let enabled = $state(false)
  let hasKey = $state(false)
  let key = $state('')
  let summary = $state('')
  let reply = $state<Reply | null>(null)
  let busy = $state('')
  let confirm = $state(false)
  let error = $state('')

  const load = async () => {
    hasKey = (await system.view()).assistant_key
    enabled = (await api.getSetting('assistant_enabled')) === '1'
  }
  async function run(name: string, action: () => Promise<void>) {
    busy = name
    error = ''
    try {
      await action()
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = ''
    }
  }
  onMount(() => run('', load))

  const saveKey = (value: string) =>
    run('key', async () => {
      await system.assistantKey(value)
      key = ''
      await load()
    })
  const prepare = () => run('prepare', async () => void ((summary = await system.assistantPrepare()), (reply = null)))
  const send = () => {
    confirm = false
    return run('send', async () => void (reply = await system.assistantSend()))
  }
</script>

<div class="mx-auto max-w-4xl space-y-5">
  <div>
    <h1 class="text-xl font-semibold">Asistente IA</h1>
    <p class="text-[13px] text-muted">Opcional. Explica el diagnóstico de tu red en lenguaje sencillo con la API de Claude y tu propia clave.</p>
  </div>
  <Notice level="info">Nada sale de este equipo hasta que veas el texto exacto y pulses «Enviar». Ese texto es anónimo: sin MAC, IP, nombre de la red ni nombres de aparatos o personas. Se envía a Anthropic (api.anthropic.com).</Notice>
  {#if app.lab}<Notice level="ojo">El asistente no funciona en el laboratorio: vuelve a tu red real.</Notice>{/if}
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  <Card title="Activación y clave">
    <div class="space-y-3">
      <Setting name="assistant_enabled" onsaved={(on) => (enabled = on)}>Activar el asistente (acepto que, al pulsar «Enviar», el resumen anónimo se mande a Anthropic)</Setting>
      <div class="flex gap-2">
        <input type="password" bind:value={key} autocomplete="off" aria-label="Clave de la API" placeholder={hasKey ? '(guardada cifrada)' : 'Clave de la API de Anthropic'} class="flex-1 rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px]" />
        <Btn onclick={() => saveKey(key)} disabled={!key.trim() || !!busy}>Guardar clave</Btn>
        {#if hasKey}<Btn kind="danger" onclick={() => saveKey('')} disabled={!!busy}>Borrar clave</Btn>{/if}
      </div>
      <p class="text-[12px] text-faint">Se guarda cifrada: solo tu usuario de Windows puede leerla. Se crea en console.anthropic.com, y el uso se factura en tu cuenta de Anthropic.</p>
    </div>
  </Card>

  <Card title="1. Revisa lo que se enviaría">
    {#snippet actions()}<Btn kind="primary" onclick={prepare} disabled={!!busy || app.lab}>{busy === 'prepare' ? 'Preparando…' : 'Preparar resumen anónimo'}</Btn>{/snippet}
    <pre class="max-h-80 min-h-24 overflow-y-auto font-mono text-[12px] leading-relaxed whitespace-pre-wrap select-text">{summary || 'Aquí verás el texto exacto.'}</pre>
  </Card>

  <Card title="2. Envía y lee la explicación">
    {#snippet actions()}<Btn kind="primary" onclick={() => (confirm = true)} disabled={!summary || !enabled || !hasKey || !!busy}>{busy === 'send' ? 'Enviando…' : 'Enviar este texto'}</Btn>{/snippet}
    {#if reply}
      <Markdown text={reply.text} />
      {#if reply.note}<p class="mt-3 text-[12.5px] text-warn">{reply.note}</p>{/if}
      <p class="mt-3 text-[12px] text-faint">Modelo: {reply.model}</p>
    {:else}<p class="text-[13px] text-muted">{!enabled ? 'Activa antes el asistente.' : !hasKey ? 'Guarda antes tu clave.' : !summary ? 'Prepara antes el resumen.' : 'Listo para enviar.'}</p>{/if}
    <p class="mt-3 text-[12px] text-faint">Es una explicación generada por IA a partir de tus medidas, no una medida nueva. Puede equivocarse: compárala con los datos de la app.</p>
  </Card>
</div>

{#if confirm}
  <Modal title="¿Enviar el resumen a Anthropic?" width="max-w-md" onclose={() => (confirm = false)}>
    <p>Se enviará exactamente el texto del recuadro 1.</p>
    {#snippet footer()}<Btn onclick={() => (confirm = false)}>Cancelar</Btn><Btn kind="primary" onclick={send}>Enviar</Btn>{/snippet}
  </Modal>
{/if}
