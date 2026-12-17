<script lang="ts">
  import { onMount } from 'svelte'
  import { api, errorText, type TypeOption } from '../../lib/api'
  import { dev, when, type DeviceFull } from '../../lib/devices'

  let { full, changed }: { full: DeviceFull; changed: () => Promise<void> } = $props()

  const ROOMS = ['Salón', 'Cocina', 'Dormitorio', 'Despacho', 'Habitación de los niños']
  let types = $state<TypeOption[]>([])
  let message = $state<string | null>(null)
  // borradores de los campos de texto (se guardan al salir del campo)
  let alias = $state('')
  let room = $state('')
  let tags = $state('')
  let owner = $state('')
  let notes = $state('')
  let serial = $state('')

  const d = $derived(full.device)

  $effect(() => {
    alias = full.device.alias ?? ''
    room = full.device.room ?? ''
    tags = full.device.tags.join(', ')
    owner = full.device.owner ?? ''
    notes = full.device.notes ?? ''
    serial = full.router_serial ?? ''
  })

  onMount(async () => (types = await api.deviceTypes()))

  async function save(job: () => Promise<unknown>) {
    try {
      await job()
      message = null
      await changed()
    } catch (e) {
      message = errorText(e)
    }
  }
  const set = (field: string, value: string | boolean) => save(() => dev.update(d.key, field, value))

  const roomOptions = $derived([...new Set([...full.rooms, ...ROOMS])])
  const input = 'w-full rounded-lg border border-border bg-surface px-3 py-1.5 text-[13px] focus:border-accent focus:outline-none'
</script>

<div class="space-y-5 text-[13px]">
  <dl class="grid grid-cols-[10rem_1fr] gap-x-4 gap-y-1.5 rounded-xl border border-border bg-surface px-4 py-3">
    <dt class="text-muted">IP</dt>
    <dd class="font-mono select-text">{d.ip ?? '—'}</dd>
    <dt class="text-muted">MAC</dt>
    <dd class="font-mono select-text">{d.mac ?? '—'}</dd>
    <dt class="text-muted">IPv6</dt>
    <dd class="font-mono text-[12px] select-text">
      {#each full.ipv6 as a (a)}<div>{a}</div>{:else}—{/each}
    </dd>
    <dt class="text-muted">Nombre en la red</dt>
    <dd class="select-text">{d.hostname ?? '—'}</dd>
    <dt class="text-muted">Fabricante</dt>
    <dd>{d.vendor ?? '—'}</dd>
    {#if d.is_gateway}
      <dt class="text-muted">Número de serie</dt>
      <dd>
        <input
          class="{input} max-w-64"
          bind:value={serial}
          placeholder="No lo publica: míralo en la pegatina"
          onchange={() => set('router_serial', serial)}
        />
      </dd>
    {/if}
    <dt class="text-muted">Conexión</dt>
    <dd>
      {d.is_self ? 'Este equipo' : d.is_gateway ? '—' : 'No determinado (desde fuera no se sabe si usa wifi o cable)'}
    </dd>
    <dt class="text-muted">Estado</dt>
    <dd>{d.online ? 'Activo' : 'Inactivo'}</dd>
    <dt class="text-muted">Visto por primera vez</dt>
    <dd>{d.first_seen.replace('T', ' ').slice(0, 16)}</dd>
    <dt class="text-muted">Última actividad</dt>
    <dd>{d.online ? 'ahora mismo' : d.seen_ago}</dd>
    <dt class="text-muted">Sistema (estimado)</dt>
    <dd>
      {full.os.name}{#if full.os.confidence > 0}<span class="ml-1 text-faint">({Math.round(full.os.confidence * 100)} %)</span>{/if}
    </dd>
  </dl>

  <div class="grid grid-cols-[10rem_1fr] items-center gap-x-4 gap-y-2.5">
    <label class="text-muted" for="f-name">Nombre</label>
    <input id="f-name" class={input} bind:value={alias} placeholder="Ponle un nombre (p. ej. Móvil de Ana)" onchange={() => save(() => api.rename(d.key, alias.trim()))} />

    <label class="text-muted" for="f-type">Tipo</label>
    <select id="f-type" class={input} value={d.user_type ?? ''} onchange={(e) => save(() => api.setType(d.key, e.currentTarget.value || null))}>
      <option value="">Automático ({types.find((t) => t.id === (d.auto_type ?? 'desconocido'))?.label ?? 'Desconocido'})</option>
      {#each types as t (t.id)}
        <option value={t.id}>{t.icon} {t.label}</option>
      {/each}
    </select>

    <label class="text-muted" for="f-room">Habitación</label>
    <div>
      <input id="f-room" list="rooms" class={input} bind:value={room} placeholder="¿Dónde está? (opcional)" onchange={() => set('room', room)} />
      <datalist id="rooms">{#each roomOptions as r (r)}<option value={r}></option>{/each}</datalist>
    </div>

    <label class="text-muted" for="f-trust">Confianza</label>
    <select id="f-trust" class={input} disabled={d.is_self || d.is_gateway} value={d.trust ?? ''} onchange={(e) => set('trust', e.currentTarget.value)}>
      <option value="">Sin confianza asignada</option>
      <option value="propio">Propio (es mío)</option>
      <option value="confianza">De confianza (familia, visitas habituales)</option>
    </select>

    <label class="text-muted" for="f-tags">Etiquetas</label>
    <input id="f-tags" class={input} bind:value={tags} placeholder="Separadas por comas (p. ej. niños, trabajo)" onchange={() => set('tags', tags)} />

    <label class="text-muted" for="f-owner">Persona</label>
    <div>
      <input id="f-owner" list="owners" class={input} bind:value={owner} placeholder="¿De quién es? (opcional, para agrupar por persona)" onchange={() => set('owner', owner)} />
      <datalist id="owners">{#each full.owners as o (o)}<option value={o}></option>{/each}</datalist>
    </div>
  </div>

  <div class="space-y-2">
    {#if !d.is_self && !d.is_gateway}
      <label class="flex items-center gap-2.5">
        <input type="checkbox" class="size-4 accent-[var(--color-accent)]" checked={d.known} onchange={(e) => save(() => api.setKnown(d.key, e.currentTarget.checked))} />
        Es mío / lo conozco
      </label>
    {/if}
    <label class="flex items-center gap-2.5">
      <input type="checkbox" class="size-4 accent-[var(--color-accent)]" checked={full.device.watch} onchange={(e) => set('watch', e.currentTarget.checked)} />
      Vigilar presencia (saber cuándo llega o se va)
    </label>
    {#if !d.is_self}
      <label class="flex items-center gap-2.5">
        <input type="checkbox" class="size-4 accent-[var(--color-accent)]" checked={d.critical} onchange={(e) => set('critical', e.currentTarget.checked)} />
        Imprescindible: avisarme si deja de responder (cámara, alarma, NAS…)
      </label>
    {/if}
  </div>

  <div>
    <label class="mb-1 block font-semibold" for="f-notes">Notas</label>
    <textarea id="f-notes" rows="3" class={input} bind:value={notes} placeholder="Apuntes libres: quién lo usa, contraseña cambiada el…, etc." onchange={() => set('notes', notes)}></textarea>
  </div>

  {#if d.private_mac}
    <p class="text-[12px] text-faint">
      Este aparato usa una MAC privada (aleatoria). Es normal en móviles y portátiles modernos; por eso no se sabe el fabricante.
    </p>
  {/if}
  {#if full.os.evidence.length && full.os.confidence > 0}
    <p class="text-[12px] text-faint">Pistas del sistema: {full.os.evidence.join(' · ')}. Última revisión de puertos: {when(d.ports_checked_at)}.</p>
  {/if}
  {#if message}<p class="rounded-lg bg-danger-soft px-3 py-2 text-danger">{message}</p>{/if}
</div>
