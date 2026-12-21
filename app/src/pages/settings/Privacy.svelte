<script lang="ts">
  import { onMount } from 'svelte'
  import { api, errorText } from '../../lib/api'
  import { askSave } from '../../lib/learn'
  import { system } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  const CONTACTS = [
    ['Base de fabricantes', 'se descarga del IEEE cuando la actualizas.'],
    ['Vigilancia de la conexión', 'un ping a 1.1.1.1 (Cloudflare) cada minuto.'],
    ['Test de velocidad y bufferbloat', 'datos de relleno con speed.cloudflare.com.'],
    ['Comprobar y comparar DNS', 'preguntas por webs conocidas a tu DNS, Cloudflare, Google y Quad9.'],
    ['Prueba activa y diagnóstico', 'pings y consultas a los destinos que elijas.'],
    ['IP pública', 'una consulta a 1.1.1.1/cdn-cgi/trace, como mucho cada 30 minutos.'],
    ['MQTT', 'solo a tu bróker, si lo configuras.'],
    ['Gateway o router con API', 'solo a la dirección de tu red que configures.'],
    ['Aviso de nuevas versiones (apagado)', 'api.github.com, como mucho una vez al día.'],
    ['Asistente IA (apagado)', 'el resumen anónimo que tú revisas, a api.anthropic.com, solo al pulsar «Enviar».'],
  ]
  let raw = $state(14)
  let hist = $state(400)
  let counts = $state<[string, number][]>([])
  let note = $state<[string, string] | null>(null)
  const field = 'w-24 rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px]'

  const load = async () => (counts = Object.entries(await system.counts()))
  const fail = (e: unknown) => (note = ['riesgo', errorText(e)])
  onMount(async () => {
    raw = Number(await api.getSetting('retention_raw_days')) || 14
    hist = Number(await api.getSetting('retention_days')) || 400
    await load().catch(fail)
  })

  async function apply() {
    try {
      const n = await system.retention(Number(raw) || 0, Number(hist) || 0)
      note = ['ok', n ? `Guardado. Limpieza hecha: ${n} filas.` : 'Guardado. No había nada que limpiar.']
      await load()
    } catch (e) {
      fail(e)
    }
  }
  async function exportAll() {
    const path = await askSave('wifiquien_datos.json', 'JSON', ['json'])
    if (!path) return
    try {
      await system.exportData(path)
      note = ['ok', 'Exportado, sin contraseñas ni tokens.']
    } catch (e) {
      fail(e)
    }
  }
</script>

<div class="mx-auto max-w-4xl space-y-5">
  {#if note}<Notice level={note[0]}>{note[1]}</Notice>{/if}
  <Card title="Qué sale de este equipo" subtitle="Todo se guarda solo aquí: sin servidor, sin cuentas y sin telemetría. Estas funciones contactan con Internet, y solo cuando las activas o las pulsas.">
    <ul class="space-y-1.5 text-[13px]">{#each CONTACTS as [a, b] (a)}<li><b>{a}:</b> <span class="text-muted">{b}</span></li>{/each}</ul>
    <p class="mt-3 text-[12.5px] text-muted">Las contraseñas que escribes (router, gateway, bróker y clave del asistente) se guardan cifradas con DPAPI: solo tu usuario de Windows puede leerlas.</p>
  </Card>
  <Card title="Cuánto tiempo se guarda" subtitle="Pasado el detalle, las métricas se resumen por horas; pasado el historial, se borran. Se aplica cada día.">
    <div class="space-y-3 text-[13px]">
      <label class="flex items-center gap-3"><span class="w-48">Detalle minuto a minuto</span><input type="number" min="1" max="90" bind:value={raw} class={field} /> días</label>
      <label class="flex items-center gap-3"><span class="w-48">Historial completo</span><input type="number" min="30" max="3650" bind:value={hist} class={field} /> días</label>
      <div class="flex gap-2"><Btn kind="primary" onclick={apply}>Guardar y aplicar ahora</Btn><Btn onclick={exportAll}>Exportar todos mis datos (JSON)</Btn></div>
    </div>
  </Card>
  <Card title="Lo que hay guardado">
    <div class="grid grid-cols-3 gap-x-8 text-[13px]">
      {#each counts as [k, n] (k)}<div class="flex justify-between border-b border-line py-1"><span class="font-mono text-[12px] text-muted">{k}</span><span class="tabular-nums">{n.toLocaleString('es-ES')}</span></div>{/each}
    </div>
  </Card>
</div>
