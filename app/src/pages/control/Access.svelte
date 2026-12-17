<script lang="ts">
  import { openUrl } from '@tauri-apps/plugin-opener'
  import { onDestroy, onMount } from 'svelte'
  import { errorText, onEvent } from '../../lib/api'
  import { control, OPERATION_NAMES, RULE_TONE, type ControlView, type Guide, type Rule } from '../../lib/control'
  import { when } from '../../lib/devices'
  import Icon from '../../lib/Icon.svelte'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Modal from '../../lib/ui/Modal.svelte'
  import Notice from '../../lib/ui/Notice.svelte'
  import BlockDialog from './BlockDialog.svelte'
  import GuideDialog from './GuideDialog.svelte'

  let view = $state<ControlView | null>(null)
  let error = $state<string | null>(null)
  let message = $state<string | null>(null)
  let blocking = $state<{ key: string | null } | null>(null)
  let guide = $state<{ guide: Guide; mac: string | null } | null>(null)
  let removing = $state<Rule | null>(null)
  let busy = $state(false)
  let off: (() => void) | undefined

  async function load() {
    try {
      view = await control.view()
    } catch (e) {
      error = errorText(e)
    }
  }

  async function run(action: () => Promise<unknown>) {
    busy = true
    error = null
    message = null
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
    if (app.pendingBlock) {
      blocking = { key: app.pendingBlock }
      app.pendingBlock = null
    }
    off = await onEvent('control-changed', load)
    await load()
  })
  onDestroy(() => off?.())

  function blocked(status: string) {
    blocking = null
    message =
      status === 'pendiente'
        ? 'Bloqueo registrado. Aplícalo ahora en el panel del router y vuelve para pulsar «Ya lo he aplicado». Después de dos escaneos te diré si el aparato ha dejado de conectarse.'
        : status === 'fallido'
          ? 'El router no ha aplicado el bloqueo. Mira el detalle en el registro de operaciones.'
          : 'El router confirma que la regla está cargada.'
    load()
  }

  const showGuide = async (mac: string | null, unblock: boolean) => {
    guide = { guide: await control.guide(unblock), mac }
  }

  const unblock = (r: Rule) =>
    run(async () => {
      removing = null
      const done = await app.admin(() => control.unblock(r.mac))
      if (done === undefined) return
      if (done) message = 'Bloqueo retirado.'
      else if (view?.adapter.automatic) error = 'El router no ha confirmado que la regla se haya quitado. Mira el registro y vuelve a intentarlo.'
      else await showGuide(r.mac, true)
    })

  const copy = (which: 'black' | 'white') =>
    run(async () => {
      const text = (await control.lists())[which]
      if (!text) {
        message = 'La lista está vacía.'
        return
      }
      await navigator.clipboard.writeText(text)
      message = 'Lista copiada al portapapeles.'
    })

  const a = $derived(view?.adapter)
</script>

<div class="mx-auto max-w-6xl space-y-5">
  <div class="flex items-start justify-between gap-6">
    <p class="text-[13px] text-muted">
      Bloquea aparatos usando solo los mecanismos de administración de tu router. WifiQuién registra cada bloqueo y comprueba
      si de verdad ha funcionado.
    </p>
    <div class="shrink-0"><Btn kind="primary" onclick={() => (blocking = { key: null })}>Bloquear un aparato…</Btn></div>
  </div>

  {#if error}<Notice level="riesgo">{error}</Notice>{/if}
  {#if message}<Notice level="info">{message}</Notice>{/if}

  {#if view && a}
    <section class="rounded-xl border border-border bg-surface px-5 py-4">
      <div class="flex items-start gap-4">
        <Icon name="router" size={28} class="mt-0.5 shrink-0 text-accent" />
        <div class="min-w-0 flex-1">
          <h2 class="text-[15px] font-semibold">{view.model ?? 'Router sin identificar'}</h2>
          <p class="mt-0.5 text-[12.5px] text-muted">
            Método: {a.name}.
            {#if a.automatic}
              Permite bloquear desde WifiQuién.
            {:else if a.is_gateway}
              Ahora mismo no responde.
            {:else}
              No hay una forma documentada de bloquear desde otro programa: lo aplicas tú en el panel siguiendo la guía y
              WifiQuién lo comprueba.
            {/if}
          </p>
        </div>
        <div class="flex shrink-0 gap-2">
          {#if a.panel_url}<Btn small onclick={() => openUrl(a!.panel_url!)}>Abrir panel del router</Btn>{/if}
          <Btn small onclick={() => app.go('router', 'gateway')}>Cambiar método</Btn>
        </div>
      </div>
      <ul class="mt-4 grid grid-cols-2 gap-x-6 gap-y-1.5 border-t border-line pt-3 text-[12.5px]">
        {#each a.caps as c (c.id)}
          <li class="flex items-center gap-2 {c.ok ? '' : 'text-faint'}">
            <Icon name={c.ok ? 'check' : 'close'} size={14} class={c.ok ? 'text-accent' : 'text-faint'} />{c.label}
          </li>
        {/each}
      </ul>
    </section>

    <Card title="Bloqueos registrados" pad={false}>
      {#if view.rules.length === 0}
        <p class="px-5 py-6 text-[13px] text-muted">
          No hay ningún bloqueo. Para bloquear, pulsa «Bloquear un aparato…» o hazlo desde la ficha del aparato.
        </p>
      {:else}
        <ul class="divide-y divide-line">
          {#each view.rules as r (r.mac)}
            <li class="flex items-center gap-4 px-5 py-3 text-[13px]">
              <div class="min-w-0 flex-1">
                <div class="truncate font-medium">{r.name ?? 'Sin nombre'} <span class="ml-1 font-mono text-[12px] font-normal text-faint">{r.mac}</span></div>
                <div class="text-[12px]"><span class={RULE_TONE[r.status]}>{r.status_label}</span><span class="text-faint"> · {when(r.updated_at)}{r.reason ? ` · ${r.reason}` : ''}</span></div>
              </div>
              <div class="flex shrink-0 gap-2">
                {#if !a.automatic && !a.is_gateway}
                  {#if r.status === 'pendiente' || r.status === 'sigue_conectado'}
                    <Btn small kind="primary" disabled={busy} onclick={() => run(() => control.applied(r.mac))}>Ya lo he aplicado</Btn>
                  {/if}
                  {#if r.status === 'retirando'}
                    <Btn small kind="primary" disabled={busy} onclick={() => run(() => app.admin(() => control.removed(r.mac)))}>Ya lo he quitado</Btn>
                  {/if}
                  <Btn small onclick={() => showGuide(r.mac, r.status === 'retirando')}>Ver guía</Btn>
                {/if}
                {#if r.status !== 'retirando' || a.automatic}
                  <Btn small disabled={busy} onclick={() => (removing = r)}>{r.status === 'retirando' ? 'Reintentar quitarlo' : 'Quitar bloqueo'}</Btn>
                {/if}
              </div>
            </li>
          {/each}
        </ul>
      {/if}
    </Card>

    <Card title="Listas para el router" subtitle="Para pegarlas en el filtrado MAC del router. Sirven también como copia de seguridad.">
      <div class="flex gap-2">
        <Btn onclick={() => copy('black')}>Copiar lista negra (bloqueados)</Btn>
        <Btn onclick={() => copy('white')}>Copiar lista blanca (de confianza)</Btn>
      </div>
      <div class="mt-3">
        <Notice level="ojo">
          Cuidado con la <b>lista blanca</b>: si la activas en el router, cualquier aparato que no esté en ella se quedará sin
          wifi, incluidos los que compres mañana y las visitas.
        </Notice>
      </div>
    </Card>

    <Card title="Registro de operaciones" pad={false}>
      {#if view.log.length === 0}
        <p class="px-5 py-6 text-[13px] text-muted">Aquí quedará cada bloqueo, desbloqueo y comprobación.</p>
      {:else}
        <div class="max-h-80 overflow-y-auto">
          <table class="w-full text-left text-[12.5px]">
            <thead class="sticky top-0 bg-surface text-[11.5px] text-faint uppercase">
              <tr class="border-b border-line">
                {#each ['Fecha', 'Aparato', 'Operación', 'Resultado', 'Detalle'] as h (h)}<th class="px-5 py-2 font-medium">{h}</th>{/each}
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              {#each view.log as l, i (i)}
                <tr class="align-top">
                  <td class="px-5 py-2 whitespace-nowrap text-muted">{when(l.at)}</td>
                  <td class="px-5 py-2">{l.name ?? '—'}<div class="font-mono text-[11.5px] text-faint">{l.mac}</div></td>
                  <td class="px-5 py-2 whitespace-nowrap">{OPERATION_NAMES[l.operation] ?? l.operation}</td>
                  <td class="px-5 py-2 whitespace-nowrap {['error', 'fallido', 'sigue_conectado', 'sin_confirmar'].includes(l.result) ? 'text-danger' : ''}">{l.result.replaceAll('_', ' ')}</td>
                  <td class="px-5 py-2 text-muted">{l.detail ?? ''}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    </Card>

    <Notice level="info">
      <b>Si te quedas sin acceso</b> (por ejemplo, bloqueaste un aparato por error): conéctate por cable o desde otro aparato,
      abre el panel del router y vacía la lista de filtrado MAC. Como último recurso, el reinicio de fábrica borra el filtro (y
      toda la configuración). WifiQuién nunca bloquea este equipo ni el router.
    </Notice>
  {:else if !error}
    <p class="text-[13px] text-muted">Cargando…</p>
  {/if}
</div>

{#if blocking}<BlockDialog deviceKey={blocking.key} onclose={() => (blocking = null)} ondone={blocked} />{/if}
{#if guide}<GuideDialog guide={guide.guide} mac={guide.mac} panelUrl={a?.panel_url} onclose={() => (guide = null)} />{/if}
{#if removing}
  {@const r = removing}
  <Modal title="Quitar bloqueo" width="max-w-md" onclose={() => (removing = null)}>
    <p>¿Quitar el bloqueo de <b>{r.name ?? r.mac}</b> (<span class="font-mono">{r.mac}</span>)? Podrá volver a conectarse.</p>
    {#snippet footer()}
      <Btn onclick={() => (removing = null)}>Cancelar</Btn>
      <Btn kind="primary" onclick={() => unblock(r)}>Quitar bloqueo</Btn>
    {/snippet}
  </Modal>
{/if}
