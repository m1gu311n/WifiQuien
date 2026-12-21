<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText } from '../../lib/api'
  import { system } from '../../lib/system'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'

  let text = $state('Comprobando…')
  let copied = $state(false)
  const load = () => system.diag().then((t) => (text = t), (e) => (text = errorText(e)))
  onMount(load)
  async function copy() {
    await navigator.clipboard.writeText(text)
    copied = true
    setTimeout(() => (copied = false), 2000)
  }
</script>

<div class="mx-auto max-w-4xl">
  <Card title="Diagnóstico de la instalación" subtitle="Comprueba que WifiQuién tiene todo lo que necesita. Si informas de un fallo, copia este texto: no lleva datos de tu red, pero la carpeta puede incluir tu nombre de usuario.">
    {#snippet actions()}<Btn onclick={load}>Repetir</Btn><Btn kind="primary" onclick={copy}>{copied ? 'Copiado' : 'Copiar'}</Btn>{/snippet}
    <pre class="font-mono text-[12.5px] leading-relaxed whitespace-pre-wrap select-text">{text}</pre>
  </Card>
</div>
