<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { errorText, guard, onProgress, SEVERITY_TONE, shortDate, type AuditBundle, type AuditRecord, type Finding } from '../../lib/api'
  import Bar from '../../lib/ui/Bar.svelte'
  import Btn from '../../lib/ui/Btn.svelte'
  import Card from '../../lib/ui/Card.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  let { bundle = $bindable() }: { bundle: AuditBundle | null } = $props()
  let history = $state<AuditRecord[]>([])
  let progress = $state<number | null>(null)
  let error = $state<string | null>(null)
  let open = $state<string | null>(null)
  let off: (() => void) | undefined

  async function run() {
    progress = 0
    error = null
    try {
      bundle = await guard.auditRun()
      history = await guard.auditHistory()
    } catch (e) {
      error = errorText(e)
    } finally {
      progress = null
    }
  }

  async function setStatus(f: Finding, status: string | null) {
    await guard.setRiskStatus(f.id, status, !f.verified)
    await run()
  }

  onMount(async () => {
    bundle = bundle ?? (await guard.lastAudit())
    history = await guard.auditHistory()
    off = await onProgress('audit-progress', (p) => (progress = p.total ? p.done / p.total : 0))
  })
  onDestroy(() => off?.())

  const r = $derived(bundle?.result)
  const risks = $derived(r?.findings.filter((f) => f.verified && !f.passed) ?? [])
  const manual = $derived(r?.findings.filter((f) => !f.verified && !f.passed) ?? [])
  const passed = $derived(r?.findings.filter((f) => f.passed) ?? [])
  const scoreTone = $derived(!r ? '' : r.score >= 90 ? 'text-accent' : r.score >= 75 ? 'text-accent' : r.score >= 50 ? 'text-warn' : 'text-danger')
  const statusLabel: Record<string, string> = { pendiente: 'Pendiente', resuelto: 'Resuelto', aceptado: 'Riesgo aceptado' }
</script>

{#snippet row(f: Finding)}
  <li class="rounded-lg border border-border bg-surface-2">
    <button type="button" class="flex w-full items-center gap-3 px-4 py-2.5 text-left" onclick={() => (open = open === f.id ? null : f.id)}>
      <span class="w-20 shrink-0 text-[12px] {f.passed ? 'text-accent' : f.verified ? SEVERITY_TONE[f.severity] : 'text-muted'}">
        {f.passed ? 'Correcto' : f.verified ? f.severity_label : 'Por revisar'}
      </span>
      <span class="min-w-0 flex-1 truncate text-[13.5px]">{f.title}</span>
      <span class="text-[12px] text-faint">{f.area}</span>
      {#if !f.passed && f.status !== 'pendiente'}<span class="text-[11.5px] text-faint">{statusLabel[f.status]}</span>{/if}
    </button>
    {#if open === f.id}
      <div class="space-y-2 border-t border-line px-4 py-3 text-[13px] leading-relaxed">
        <p>{f.detail}</p>
        {#if f.advice}<p><span class="text-muted">Cómo arreglarlo:</span> {f.advice}</p>{/if}
        {#if !f.passed || !f.verified}
          <div class="flex gap-2">
            {#if f.verified}
              <Btn small onclick={() => setStatus(f, f.status === 'aceptado' ? null : 'aceptado')}>
                {f.status === 'aceptado' ? 'Volver a pendiente' : 'Acepto el riesgo'}
              </Btn>
              <Btn small onclick={() => setStatus(f, 'resuelto')}>Ya lo he arreglado</Btn>
            {:else}
              <Btn small onclick={() => setStatus(f, f.passed ? null : 'resuelto')}>{f.passed ? 'Volver a pendiente' : 'Ya lo he revisado'}</Btn>
            {/if}
          </div>
        {/if}
      </div>
    {/if}
  </li>
{/snippet}

<div class="space-y-5">
  {#if error}<Notice level="riesgo">{error}</Notice>{/if}

  <Card>
    <div class="flex items-center gap-8">
      <div class="text-center">
        <div class="text-5xl font-semibold tabular-nums {scoreTone}">{r ? r.score : '—'}</div>
        <div class="mt-1 text-[12.5px] text-muted">{r ? `${r.grade} · sobre 100` : 'Sin auditar'}</div>
      </div>
      <div class="flex-1 space-y-2">
        <p class="text-[13.5px]">
          Revisa el router, el wifi, el DNS, el DHCP, los puertos abiertos hacia Internet y este equipo. Solo mira: no
          prueba contraseñas ni cambia nada. Lo que no se puede comprobar desde fuera queda como tarea para ti y no resta
          puntos.
        </p>
        {#if progress !== null}
          <Bar value={progress} label="Comprobando… (unos 10 segundos)" />
        {:else}
          <Btn kind="primary" onclick={run}>{r ? 'Volver a auditar' : 'Hacer auditoría'}</Btn>
          {#if bundle}<span class="ml-2 text-[12px] text-faint">Última: {shortDate(bundle.at)}</span>{/if}
        {/if}
      </div>
    </div>
  </Card>

  {#if r}
    <Card title="Riesgos comprobados ({risks.length})">
      {#if risks.length === 0}
        <p class="py-3 text-center text-[13px] text-muted">No se ha encontrado ningún riesgo. 👍</p>
      {:else}
        <ul class="space-y-2">{#each risks as f (f.id)}{@render row(f)}{/each}</ul>
      {/if}
    </Card>

    {#if manual.length}
      <Card title="Para revisar a mano ({manual.length})" subtitle="WifiQuién no puede verlo desde fuera. Cuando lo hayas revisado, márcalo.">
        <ul class="space-y-2">{#each manual as f (f.id)}{@render row(f)}{/each}</ul>
      </Card>
    {/if}

    <Card title="Lo que está bien ({passed.length})">
      <ul class="space-y-2">{#each passed as f (f.id)}{@render row(f)}{/each}</ul>
    </Card>
  {/if}

  {#if history.length > 1}
    <Card title="Evolución de la nota">
      <div class="flex items-end gap-1.5">
        {#each [...history].reverse() as h (h.at)}
          <div class="flex flex-1 flex-col items-center gap-1" title="{shortDate(h.at)}: {h.score}">
            <div class="w-full rounded-t bg-accent/70" style="height:{Math.max(4, h.score)}px"></div>
            <span class="text-[10px] text-faint">{h.score}</span>
          </div>
        {/each}
      </div>
    </Card>
  {/if}
</div>
