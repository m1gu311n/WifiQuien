<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { api, errorText, onEvent } from '../../lib/api'
  import { when } from '../../lib/devices'
  import { agent, KIND_AUTH, type AgentView } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Check from '../../lib/ui/Check.svelte'

  let v = $state<AgentView | null>(null)
  let name = $state('')
  let error = $state('')
  let busy = $state(false)
  let off: (() => void) | undefined
  let timer: ReturnType<typeof setInterval>

  const load = async () => (v = await agent.view())
  async function run(action: () => Promise<unknown>) {
    error = ''
    busy = true
    try {
      await action()
    } catch (e) {
      error = errorText(e)
    } finally {
      busy = false
      await load()
    }
  }
  onMount(async () => {
    name = (await api.getSetting('agent_name')) ?? ''
    await load()
    off = await onEvent('agent-message', load)
    // cuenta atrás del código, y remitentes nuevos mientras se empareja
    timer = setInterval(() => v?.code && load(), 1000)
  })
  onDestroy(() => {
    off?.()
    clearInterval(timer)
  })
</script>

<Card title="Recibir avisos de esta red" subtitle="Enciende el agente para que otros equipos con WifiQuién te manden avisos. Solo los que emparejes con el código de aquí. Escucha en el puerto 8791 para la red local; Windows puede preguntar por el cortafuegos.">
  <div class="space-y-3 text-[13px]">
    <Check checked={v !== null} disabled={busy} onchange={(on) => run(() => agent.set(on))}>Recibir avisos (agente encendido)</Check>
    <label class="block text-[12.5px] text-muted">Nombre con el que te ven
      <input bind:value={name} maxlength="60" placeholder="p. ej. Portátil de Ana" onchange={() => run(() => agent.name(name))} class="w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px] text-text" /></label>
    {#if error}<p class="text-danger">{error}</p>{/if}
    {#if v}
      <Check checked={v.muted} onchange={(on) => run(() => agent.mute(on))}>No molestar (rechazar avisos sin apagar el agente)</Check>
      <div class="flex items-center gap-4">
        <Btn onclick={() => run(agent.code)} disabled={busy}>Mostrar código de emparejamiento</Btn>
        {#if v.code}<span><b class="font-mono text-[18px] tracking-widest">{v.code[0].slice(0, 3)} {v.code[0].slice(3)}</b> <span class="text-muted">caduca en {v.code[1]} s</span></span>{/if}
      </div>
      <div>
        <h3 class="mb-1 text-[12.5px] font-semibold text-muted">Remitentes emparejados</h3>
        {#each v.senders as s (s.id)}
          <div class="flex items-center justify-between border-t border-line py-1.5">{s.name || s.id.slice(0, 8)}<Btn small kind="danger" onclick={() => run(() => agent.revoke(s.id))}>Revocar</Btn></div>
        {:else}<p class="text-muted">Ninguno.</p>{/each}
      </div>
      <div>
        <h3 class="mb-1 text-[12.5px] font-semibold text-muted">Avisos recibidos</h3>
        <ul class="max-h-52 overflow-y-auto">
          {#each v.inbox as m (m.id)}
            <li class="flex items-start justify-between gap-3 border-t border-line py-1.5">
              <div class="min-w-0 select-text"><span class="text-muted">{when(m.at)} · {m.sender_name}</span><div class="break-words">{#if m.title}<b>{m.title}</b> {/if}{m.text}{#if m.when} <span class="text-warn">({when(m.when)})</span>{/if}</div></div>
              {#if m.kind === KIND_AUTH}
                {#if m.reply === 'pendiente'}
                  <span class="flex shrink-0 gap-1.5"><Btn small kind="primary" onclick={() => run(() => agent.answer(m.id, true))}>Autorizar</Btn><Btn small onclick={() => run(() => agent.answer(m.id, false))}>Rechazar</Btn></span>
                {:else}<span class="text-muted">{m.reply}</span>{/if}
              {/if}
            </li>
          {:else}<p class="text-muted">Ninguno.</p>{/each}
        </ul>
      </div>
    {/if}
  </div>
</Card>
