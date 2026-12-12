<script lang="ts">
  // Interfaz del minijuego «Carrera de paquetes» (la lógica está en lib/game.ts).
  import { onDestroy, onMount } from 'svelte'
  import { api } from '../../lib/api'
  import { LIVES, RouterGame, type Outcome } from '../../lib/game'
  import Btn from '../../lib/ui/Btn.svelte'
  import Notice from '../../lib/ui/Notice.svelte'

  const RECORD_KEY = 'minijuego_record'

  let game = new RouterGame()
  let frame = $state(0) // cambia en cada fotograma para redibujar
  let running = $state(false)
  let record = $state(0)
  let feedback = $state<Outcome | null>(null)
  let levelNote = $state(false)
  let raf = 0
  let last = 0
  let shownLevel = 1

  const view = $derived.by(() => {
    void frame
    return {
      level: game.level, score: game.score, lives: game.lives, streak: game.streak, toNext: game.toNextLevel,
      over: game.gameOver, paused: game.paused, routes: [...game.routes], packets: game.packets.map((p) => ({ ...p })),
    }
  })

  function loop(t: number) {
    const dt = Math.min((t - last) / 1000, 0.25)
    last = t
    const lost = game.tick(dt)
    if (lost.length) feedback = lost[lost.length - 1]
    after()
    if (running) raf = requestAnimationFrame(loop)
  }

  function after() {
    if (game.level !== shownLevel) {
      shownLevel = game.level
      levelNote = true
    }
    if (game.gameOver && running) {
      running = false
      cancelAnimationFrame(raf)
      if (game.score > record) {
        record = game.score
        void api.setSetting(RECORD_KEY, String(record))
      }
    }
    frame++
  }

  function toggle() {
    if (game.gameOver) newGame()
    running = !running
    if (running) {
      last = performance.now()
      raf = requestAnimationFrame(loop)
    } else cancelAnimationFrame(raf)
  }

  function newGame() {
    cancelAnimationFrame(raf)
    running = false
    game = new RouterGame()
    shownLevel = 1
    feedback = null
    levelNote = false
    frame++
  }

  function send(iface: string) {
    if (!running || game.gameOver) return
    const out = game.route(iface)
    if (out) {
      feedback = out
      levelNote = false
    }
    after()
  }

  function onkey(e: KeyboardEvent) {
    const tag = (e.target as HTMLElement)?.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
    if (e.code === 'Space') {
      e.preventDefault()
      toggle()
      return
    }
    const n = Number(e.key) - 1
    if (n >= 0 && n < game.routes.length) send(game.routes[n].iface)
  }

  onMount(async () => {
    record = Number((await api.getSetting(RECORD_KEY)) || 0) || 0
  })
  onDestroy(() => cancelAnimationFrame(raf)) // no seguir jugando si se cambia de pestaña

  const hearts = $derived('❤'.repeat(Math.max(view.lives, 0)) + '♡'.repeat(LIVES - Math.max(view.lives, 0)))
</script>

<svelte:window onkeydown={onkey} />

<div class="space-y-4">
  <Notice level="info">
    ¿Aún no te apetece el laboratorio? Calienta aquí. <b>Tú eres el router</b>: llegan paquetes y tienes que mandar cada
    uno por la interfaz correcta de la tabla de rutas antes de que se escape. Gana la ruta con el <b>prefijo más largo</b>;
    si no coincide ninguna, la ruta por defecto. Teclas 1–5 o clic en las interfaces; espacio para pausar.
  </Notice>

  <div class="flex items-center gap-3">
    <p class="flex-1 text-[14px] font-semibold">
      Nivel {view.level} · {view.score} puntos · <span class="text-danger">{hearts}</span> · racha {view.streak} · récord {Math.max(record, view.score)}
      {#if !view.over}<span class="font-normal text-muted"> · faltan {view.toNext} para subir</span>{/if}
    </p>
    <Btn kind="primary" onclick={toggle}>{running ? 'Pausa' : view.over ? 'Otra partida' : 'Jugar'}</Btn>
    <Btn onclick={newGame}>Nueva partida</Btn>
  </div>

  <div class="relative h-48 overflow-hidden rounded-xl border border-border bg-surface-2">
    <div class="absolute top-1/2 right-40 left-5 h-[68px] -translate-y-1/2 rounded-xl bg-surface">
      <div class="absolute inset-y-0 right-0 w-[18%] rounded-r-xl bg-danger/15"></div>
      {#each view.packets as p, i (p.id)}
        <div
          class="absolute top-1/2 flex h-11 w-36 -translate-y-1/2 items-center justify-center rounded-lg border font-mono text-[12.5px] {i === 0
            ? 'border-2 bg-[#fff7e6] text-[#1a2430]'
            : 'bg-surface-2 text-text'} {p.progress > 0.82 ? 'border-danger' : 'border-accent'}"
          style="left: calc({Math.min(p.progress, 1)} * (100% - 9rem))"
        >
          {i === 0 ? '▶ ' : ''}{p.dst}
        </div>
      {/each}
    </div>
    <div class="absolute top-1/2 right-5 flex h-24 w-30 -translate-y-1/2 items-center justify-center rounded-xl bg-accent text-center text-[13px] font-bold text-on-accent">
      TÚ<br />(router)
    </div>
    {#if view.over}
      <div class="absolute inset-0 flex items-center justify-center bg-black/55 text-center text-xl font-semibold text-white">Fin de la partida<br />{view.score} puntos</div>
    {:else if view.paused}
      <div class="absolute inset-0 flex items-center justify-center bg-black/50 text-center text-lg font-semibold text-white">¡Nivel {view.level}!<br />Tabla de rutas nueva: léela antes de enviar.</div>
    {:else if !running}
      <div class="absolute inset-0 flex items-center justify-center bg-black/30 text-[15px] text-white">Pulsa «Jugar» (o la barra espaciadora)</div>
    {/if}
  </div>

  <div class="rounded-xl border border-border bg-surface px-5 py-4">
    <h3 class="text-[14px] font-semibold">Tabla de rutas</h3>
    <p class="mb-3 text-[12.5px] text-muted">Elige por dónde sale el paquete marcado con ▶.</p>
    <div class="flex gap-2">
      {#each view.routes as r, i (r.iface)}
        <button
          type="button"
          tabindex="-1"
          onclick={() => send(r.iface)}
          class="min-h-14 flex-1 rounded-lg border border-border bg-surface-2 px-3 py-2 text-[12.5px] hover:border-accent"
        >
          <b>{i + 1} · {r.iface}</b><br /><span class="font-mono text-muted">{r.label}</span>
        </button>
      {/each}
    </div>
  </div>

  {#if feedback}
    <p class="text-[13.5px] leading-relaxed">
      {#if feedback.ok}<span class="font-semibold text-accent">✅ +{feedback.points}</span>{:else}<span class="font-semibold text-danger">❌</span>{/if}
      {feedback.reason}
      {#if levelNote}<br /><b>¡Nivel {view.level}! Tabla de rutas nueva: léela antes de enviar.</b>{/if}
    </p>
  {/if}
</div>
