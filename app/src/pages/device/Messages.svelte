<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, type Device } from '../../lib/api'
  import { when as fmtWhen } from '../../lib/devices'
  import { app } from '../../lib/state.svelte'
  import { KIND_AUTH, KIND_DISCONNECT, messages, type AgentInfo, type MessagesView } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let { device }: { device: Device } = $props()
  let v = $state<MessagesView | null>(null)
  let info = $state<AgentInfo | null>(null)
  let code = $state('')
  let kind = $state('texto')
  let title = $state('')
  let text = $state('')
  let at = $state('')
  let note = $state<[string, string] | null>(null)
  let busy = $state('')
  const field = 'w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px] text-text'

  const load = async () => (v = await messages.view(device.key))
  async function run(name: string, action: () => Promise<void>) {
    busy = name
    note = null
    try {
      await action()
    } catch (e) {
      note = ['riesgo', errorText(e)]
      await load().catch(() => {})
    } finally {
      busy = ''
    }
  }
  onMount(() => {
    const d = new Date(Date.now() + 3600e3 - new Date().getTimezoneOffset() * 60e3)
    at = d.toISOString().slice(0, 16)
    run('', async () => void (await load()))
  })

  const find = () => run('find', async () => void ((info = null), (info = await messages.hello(device.key))))
  const pair = () =>
    run('pair', async () => {
      v = await messages.pair(device.key, code)
      code = ''
      note = ['ok', 'Emparejado. Ya puedes enviarle avisos.']
    })
  const send = () =>
    run('send', async () => {
      const r = await app.admin(() => messages.send(device.key, kind, title, text, kind === KIND_DISCONNECT ? at : null))
      if (!r) return
      v = r
      title = text = ''
      note = ['ok', 'Aviso entregado.']
    })
  const reply = (id: string) => run('reply', async () => void (v = await messages.reply(device.key, id)))
</script>

<div class="space-y-4 text-[13px]">
  <p class="text-muted">El otro aparato tiene que tener WifiQuién con el agente encendido (Configuración → Recibir avisos) y haberte aceptado con su código.</p>
  {#if app.lab}<Notice level="ojo">En el laboratorio no se envía nada: los aparatos son inventados.</Notice>{/if}
  {#if note}<Notice level={note[0]}>{note[1]}</Notice>{/if}

  <div class="flex items-center justify-between gap-3">
    <span>{#if info}✅ Agente «{info.name}» v{info.version} · {info.accepting ? 'acepta avisos' : '«No molestar» activado'}{:else}Agente: sin comprobar{/if} · {v?.paired ? 'emparejado' : 'sin emparejar'}</span>
    <Btn onclick={find} disabled={!!busy || app.lab}>{busy === 'find' ? 'Buscando…' : 'Buscar agente'}</Btn>
  </div>
  <form class="flex gap-2" onsubmit={(e) => (e.preventDefault(), pair())}>
    <input bind:value={code} maxlength="6" inputmode="numeric" aria-label="Código" placeholder="Código de 6 cifras que muestra el receptor" class={field} />
    <Btn onclick={pair} disabled={!!busy || code.length !== 6 || app.lab}>Emparejar</Btn>
  </form>

  <div class="space-y-3 rounded-lg border border-line p-4 text-[12.5px] text-muted">
    <label class="block">Tipo<select bind:value={kind} class={field}>{#each v?.kinds ?? [] as [k, l] (k)}<option value={k}>{l}</option>{/each}</select></label>
    {#if kind === KIND_DISCONNECT}<label class="block">Cuándo<input type="datetime-local" bind:value={at} class={field} /></label>{/if}
    <label class="block">Título<input bind:value={title} maxlength="120" class={field} /></label>
    <label class="block">Texto<textarea bind:value={text} rows="3" maxlength="1000" class={field}></textarea></label>
    <Btn kind="primary" onclick={send} disabled={!!busy || !v?.paired || (!title.trim() && !text.trim()) || app.lab}>{busy === 'send' ? 'Enviando…' : 'Enviar aviso'}</Btn>
  </div>

  <div>
    <h3 class="mb-1 font-semibold">Historial con este aparato</h3>
    {#each v?.history ?? [] as m (m.msg_id)}
      <div class="flex items-start justify-between gap-3 border-t border-line py-2">
        <div class="min-w-0"><span class="text-muted">{fmtWhen(m.at)} · {m.kind_label}</span><div class="break-words">{#if m.title}<b>{m.title}</b> {/if}{m.text}</div></div>
        <div class="shrink-0 text-right"><span class={m.status.startsWith('error') ? 'text-danger' : 'text-accent'}>{m.status.startsWith('error') ? 'no entregado' : m.status}</span>
          {#if m.kind === KIND_AUTH && ['entregado', 'pendiente'].includes(m.status)}<div class="mt-1"><Btn small onclick={() => reply(m.msg_id)} disabled={!!busy}>Comprobar respuesta</Btn></div>{/if}</div>
      </div>
    {:else}<p class="text-muted">Todavía no le has enviado nada.</p>{/each}
  </div>
</div>
