<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, guard, SEVERITY_TONE, shortDate, type Alert, type GuardSettings } from '../../lib/api'
  import { app } from '../../lib/state.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let settings = $state<GuardSettings | null>(null)
  let recent = $state<Alert[]>([])
  let saved = $state(false)
  let error = $state<string | null>(null)

  const CATS = ['nuevo_aparato', 'desconocido', 'desaparecido', 'cambio_aparato']
  const SENS = [
    { id: 'baja', label: 'Baja', text: 'Solo aparatos nuevos. Avisa de un habitual que falta tras 3 días.' },
    { id: 'normal', label: 'Normal', text: 'Nuevos y desconocidos sin identificar. Habituales que faltan tras 24 h.' },
    { id: 'alta', label: 'Alta', text: 'Todo, también cambios de IP. Habituales que faltan tras 6 h.' },
  ]

  async function load() {
    const all = await guard.alerts(false, null, null)
    recent = all.filter((a) => CATS.includes(a.category)).slice(0, 30)
  }

  async function save() {
    if (!settings) return
    try {
      await guard.setSettings(settings)
      saved = true
      setTimeout(() => (saved = false), 2000)
    } catch (e) {
      error = errorText(e)
    }
  }

  onMount(async () => {
    settings = await guard.settings()
    await load()
  })
</script>

<div class="mx-auto max-w-5xl space-y-5">
  <Notice level="info">
    Un aparato desconocido <b>no es malicioso por serlo</b>: suele ser una visita, un enchufe nuevo o un móvil que ha
    cambiado de MAC privada. La MAC se puede falsificar, así que es una pista, no una prueba. WifiQuién solo avisa: nunca
    bloquea nada por su cuenta.
  </Notice>
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  {#if settings}
    <Card title="Vigilancia automática" subtitle="Escanea la red cada cierto tiempo mientras WifiQuién está abierto y avisa de lo que cambie.">
      <div class="space-y-4">
        <label class="flex items-center gap-3 text-[13.5px]">
          <input type="checkbox" bind:checked={settings.watching} onchange={save} />
          Vigilar la red cada
          <select bind:value={settings.interval} onchange={save} class="rounded-md border border-border bg-surface-2 px-2 py-1 text-[12.5px]">
            {#each [5, 10, 15, 30, 60] as m (m)}<option value={m}>{m} minutos</option>{/each}
          </select>
          {#if saved}<span class="text-[12px] text-accent">Guardado</span>{/if}
        </label>
        <div>
          <div class="mb-2 text-[12.5px] text-muted">Sensibilidad</div>
          <div class="grid grid-cols-3 gap-3">
            {#each SENS as s (s.id)}
              <button
                type="button"
                onclick={() => {
                  settings!.sensitivity = s.id as GuardSettings['sensitivity']
                  save()
                }}
                class="rounded-lg border px-4 py-3 text-left {settings.sensitivity === s.id ? 'border-accent bg-accent-soft' : 'border-border bg-surface-2 hover:border-accent/50'}"
              >
                <div class="text-[13.5px] font-medium">{s.label}</div>
                <div class="mt-1 text-[12px] text-muted">{s.text}</div>
              </button>
            {/each}
          </div>
        </div>
      </div>
    </Card>
  {/if}

  <Card title="Últimos avisos de aparatos">
    {#snippet actions()}<Btn small kind="ghost" onclick={() => app.go('alerts')}>Ver todas las alertas</Btn>{/snippet}
    {#if recent.length === 0}
      <p class="py-6 text-center text-[13px] text-muted">Sin avisos. Escanea la red para empezar a vigilarla.</p>
    {:else}
      <ul class="divide-y divide-line">
        {#each recent as a (a.id)}
          <li class="flex items-center gap-3 py-2 text-[13px] {a.reviewed ? 'opacity-60' : ''}">
            <span class="w-20 shrink-0 text-[12px] {SEVERITY_TONE[a.severity]}">{a.severity_label}</span>
            <span class="min-w-0 flex-1">
              <span class="block truncate">{a.title}</span>
              {#if a.detail}<span class="block truncate text-[12px] text-faint">{a.detail}</span>{/if}
            </span>
            <span class="text-[12px] text-faint">{shortDate(a.at)}</span>
          </li>
        {/each}
      </ul>
    {/if}
  </Card>
</div>
