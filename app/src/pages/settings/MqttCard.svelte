<script lang="ts">
  import { onMount } from 'svelte'
  import { api, errorText } from '../../lib/api'
  import { system, type MqttForm } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Check from '../../lib/ui/Check.svelte'

  let { hasPassword, changed }: { hasPassword: boolean; changed: () => void } = $props()
  let f = $state<MqttForm>({ enabled: false, host: '', port: 1883, user: '', password: '', tls: false, discovery: true })
  let status = $state('')
  let busy = $state(false)
  const field = 'w-full rounded-lg border border-border bg-surface-2 px-3 py-1.5 text-[13px] text-text'

  onMount(async () => {
    const get = async (k: string) => (await api.getSetting(`mqtt_${k}`)) ?? ''
    f.enabled = (await get('enabled')) === '1'
    f.host = await get('host')
    f.port = Number(await get('port')) || 1883
    f.user = await get('user')
    f.tls = (await get('tls')) === '1'
    f.discovery = (await get('discovery')) !== '0'
  })

  async function save(test: boolean) {
    busy = true
    status = test ? 'Conectando…' : ''
    try {
      await system.mqtt({ ...f, port: Number(f.port) || 0 }, test)
      f.password = ''
      status = test ? '✅ Guardado. El bróker responde y acepta los datos.' : 'Guardado.'
      changed()
    } catch (e) {
      status = '⛔ ' + errorText(e)
    } finally {
      busy = false
    }
  }
</script>

<Card title="Home Assistant (MQTT)" subtitle="Publica en tu bróker cuántos aparatos hay conectados, los nuevos y, si activas «Personas», quién está en casa. Home Assistant crea las entidades solo.">
  <div class="space-y-3 text-[12.5px] text-muted">
    <Check bind:checked={f.enabled}>Publicar después de cada escaneo</Check>
    <div class="grid grid-cols-2 gap-3">
      <label>Bróker<input bind:value={f.host} placeholder="192.168.1.10" class={field} /></label>
      <label>Puerto<input type="number" min="1" max="65535" bind:value={f.port} class={field} /></label>
      <label>Usuario<input bind:value={f.user} autocomplete="off" class={field} /></label>
      <label>Contraseña<input type="password" bind:value={f.password} autocomplete="off" placeholder={hasPassword ? '(guardada cifrada)' : ''} class={field} /></label>
    </div>
    <div class="flex gap-6">
      <Check bind:checked={f.tls}>Usar TLS (cifrado)</Check>
      <Check bind:checked={f.discovery}>Descubrimiento automático</Check>
    </div>
    <div class="flex items-center gap-2">
      <Btn kind="primary" onclick={() => save(false)} disabled={busy}>Guardar</Btn>
      <Btn onclick={() => save(true)} disabled={busy}>Guardar y probar</Btn>
      <span>{status}</span>
    </div>
    <p class="text-[12px] text-faint">Solo se conecta al bróker que escribas. La contraseña se guarda cifrada: solo tu usuario de Windows en este equipo puede leerla.</p>
  </div>
</Card>
