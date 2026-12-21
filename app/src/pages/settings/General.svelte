<script lang="ts">
  import { onMount } from 'svelte'
  import { api, errorText, guard, type GuardSettings } from '../../lib/api'
  import { dev } from '../../lib/devices'
  import { askSave } from '../../lib/learn'
  import { app } from '../../lib/state.svelte'
  import { system, type SettingsView } from '../../lib/system'
  import { currentLang, LANGUAGES, saveLang } from '../../lib/i18n'
  import { currentTheme, saveTheme, type Theme } from '../../lib/theme'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Check from '../../lib/ui/Check.svelte'
  import Notice from '../../lib/ui/Notice.svelte'
  import Setting from '../../lib/ui/Setting.svelte'
  import AgentCard from './AgentCard.svelte'
  import MqttCard from './MqttCard.svelte'
  import PinCard from './PinCard.svelte'

  let view = $state<SettingsView | null>(null)
  let watch = $state<GuardSettings | null>(null)
  let theme = $state<Theme>(currentTheme())
  let lang = $state(currentLang())
  let version = $state('')
  let note = $state<[string, string] | null>(null)
  let busy = $state(false)
  const field = 'rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px]'

  const load = async () => {
    ;[view, watch, version] = await Promise.all([system.view(), guard.settings(), api.version()])
  }
  const fail = (e: unknown) => (note = ['riesgo', errorText(e)])
  onMount(() => load().catch(fail))

  const saveWatch = () => watch && guard.setSettings(watch).catch(fail)
  async function startup(on: boolean) {
    try {
      await system.startup(on)
      // arrancar en la bandeja solo tiene sentido si también vigila
      if (on && watch && !watch.watching) {
        watch.watching = true
        await guard.setSettings(watch)
      }
    } catch (e) {
      fail(e)
    }
    await load()
  }
  async function vendors() {
    busy = true
    note = null
    try {
      const n = await system.updateVendors()
      note = ['ok', `Base de fabricantes actualizada: ${n.toLocaleString('es-ES')} entradas.`]
      await app.scan()
    } catch (e) {
      fail(e)
    } finally {
      busy = false
    }
  }
  async function exportCsv() {
    const path = await askSave('dispositivos.csv', 'CSV', ['csv'])
    if (!path) return
    try {
      note = ['ok', `Exportados ${await dev.exportCsv(path)} aparatos.`]
    } catch (e) {
      fail(e)
    }
  }
</script>

<div class="mx-auto max-w-4xl space-y-5">
  <h1 class="text-xl font-semibold">Configuración</h1>
  {#if app.lab}<Notice level="ojo">Estás en el laboratorio: salvo el tema, el idioma y el agente, lo que cambies aquí solo vale para la red inventada.</Notice>{/if}
  {#if note}<Notice level={note[0]}>{note[1]}</Notice>{/if}

  <Card title="Apariencia">
    <label class="flex items-center gap-3 text-[13px]">Tema
      <select bind:value={theme} onchange={() => saveTheme(theme)} class={field}><option value="claro">Claro</option><option value="oscuro">Oscuro</option></select>
    </label>
    <label class="mt-3 flex items-center gap-3 text-[13px]">Idioma
      <select bind:value={lang} onchange={() => saveLang(lang)} class={field} translate="no">
        {#each LANGUAGES as [code, name, done] (code)}<option value={code}>{name}{done === 'parcial' ? ' (parcial)' : ''}</option>{/each}
      </select>
    </label>
  </Card>

  {#if watch && view}
    <Card title="Avisos en segundo plano" subtitle="Con los avisos activados, al cerrar la ventana WifiQuién se queda junto al reloj y vigila solo.">
      <div class="space-y-3">
        <Check bind:checked={watch.watching} onchange={saveWatch}>Avisarme cuando entre un aparato nuevo en mi wifi</Check>
        <label class="flex items-center gap-3 text-[13px]">Escanear cada
          <select bind:value={watch.interval} onchange={saveWatch} class={field}><option value={5}>5 minutos</option><option value={15}>15 minutos</option><option value={30}>30 minutos</option><option value={60}>1 hora</option></select>
        </label>
        <Setting name="presence_alerts">Avisarme cuando un aparato vigilado llegue o se vaya (Presencia)</Setting>
        {#if view.startup_supported}<Check checked={view.startup} onchange={startup}>Abrir WifiQuién al iniciar Windows, junto al reloj</Check>{/if}
      </div>
    </Card>

    <Card title="Detector de intrusos">
      {#snippet actions()}<Btn kind="ghost" onclick={() => app.go('alerts')}>Categorías de alertas</Btn>{/snippet}
      <label class="flex items-center gap-3 text-[13px]">Sensibilidad
        <select bind:value={watch.sensitivity} onchange={saveWatch} class={field}><option value="baja">Baja</option><option value="normal">Normal (recomendada)</option><option value="alta">Alta</option></select>
      </label>
      <p class="mt-3 text-[12px] leading-relaxed text-faint">Baja: solo aparatos nuevos y anomalías. Normal: también aparatos sin identificar. Alta: además, cambios de IP y aviso antes de que falte un aparato habitual (6 h).</p>
    </Card>
  {/if}

  <Card title="Vigilancia de la conexión">
    <Setting name="monitor">Comprobar la conexión cada minuto y apuntar los cortes y la latencia (ping a 1.1.1.1, de Cloudflare)</Setting>
  </Card>

  <Card title="Informes">
    <Setting name="report_private">Modo privacidad: ocultar en el informe de la red los nombres, las MAC completas y el nombre del wifi</Setting>
  </Card>

  {#if view}
    <PinCard has={view.has_pin} changed={load} />
    <AgentCard />
    <MqttCard hasPassword={view.mqtt_password} changed={load} />

    <Card title="Datos" subtitle={view.data_dir}>
      <div class="flex flex-wrap gap-2">
        <Btn onclick={vendors} disabled={busy || app.scanning}>{busy ? 'Actualizando…' : 'Actualizar base de fabricantes'}</Btn>
        <Btn onclick={exportCsv}>Exportar CSV</Btn>
        <Btn onclick={() => system.openData().catch(fail)}>Abrir carpeta de datos</Btn>
      </div>
    </Card>
  {/if}

  <p class="text-[12px] text-faint">WifiQuién {version} (beta) · Código abierto, licencia MIT. Úsalo solo en redes tuyas o con permiso de su dueño.</p>
</div>
