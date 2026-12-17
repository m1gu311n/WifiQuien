<script lang="ts">
  // Personas: los aparatos agrupados por su dueño. La persona se asigna en la ficha de cada aparato.
  import { api } from '../lib/api'
  import { dev, when, type PersonRow } from '../lib/devices'
  import { app } from '../lib/state.svelte'
  import Card from '../lib/ui/Card.svelte'
  import Notice from '../lib/ui/Notice.svelte'

  let show = $state(false)
  let people = $state<PersonRow[]>([])

  $effect(() => {
    api.getSetting('people_presence').then((v) => (show = v === '1'))
  })
  $effect(() => {
    void app.devices
    dev.people().then((p) => (people = p))
  })

  async function toggle(on: boolean) {
    show = on
    await api.setSetting('people_presence', on ? '1' : '0')
  }
</script>

<div class="mx-auto max-w-6xl space-y-4">
  <p class="text-[13px] text-muted">
    Los aparatos agrupados por su dueño. Asigna la persona en la ficha de cada aparato (Dispositivos → clic → «Persona»).
  </p>
  <Card title="Presencia por persona">
    <label class="flex items-center gap-2.5 text-[13px]">
      <input type="checkbox" class="size-4 accent-[var(--color-accent)]" checked={show} onchange={(e) => toggle(e.currentTarget.checked)} />
      Mostrar quién está en casa según sus aparatos (desactivado por defecto)
    </label>
    <div class="mt-3">
      <Notice level="ojo">
        Saber cuándo alguien está en casa es información personal. Úsalo solo con el conocimiento de las personas de tu
        casa. Además no es exacto: los móviles en reposo o con MAC privada pueden salir como «fuera» aunque estén.
      </Notice>
    </div>
  </Card>

  {#if people.length}
    <section class="overflow-hidden rounded-xl border border-border bg-surface">
      <table class="w-full text-left text-[13px]">
        <thead class="text-[11.5px] tracking-wide text-faint uppercase">
          <tr class="border-b border-line">
            <th class="py-2.5 pr-2 pl-5 font-medium">Persona</th>
            <th class="px-2 font-medium">Estado</th>
            <th class="px-2 font-medium">Aparatos</th>
            <th class="pr-5 pl-2 font-medium">Último visto</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-line">
          {#each people as p (p.name)}
            <tr>
              <td class="py-2.5 pr-2 pl-5 font-medium">{p.name}</td>
              <td class="px-2">
                {#if show}
                  <span class={p.at_home ? 'text-accent' : 'text-info'}>{p.at_home ? 'En casa' : 'Fuera'}</span>
                {:else}
                  <span class="text-faint">(presencia desactivada)</span>
                {/if}
              </td>
              <td class="px-2">
                {#each p.devices as d, i (d.key)}
                  {#if i}, {/if}<button type="button" class="hover:text-accent" onclick={() => app.openDevice(d.key)}>{d.name}</button>
                {/each}
              </td>
              <td class="pr-5 pl-2 text-muted">{show ? when(p.last_seen) : '—'}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </section>
  {:else}
    <p class="text-[13px] text-muted">Aún no hay personas. Abre un aparato y escribe de quién es en «Persona».</p>
  {/if}
</div>
