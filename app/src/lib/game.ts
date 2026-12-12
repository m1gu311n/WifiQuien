// Minijuego «Carrera de paquetes»: tú eres el router.
//
// Llegan paquetes con una IP de destino y hay que mandar cada uno por la interfaz correcta de la tabla de rutas
// antes de que se escape. Gana la ruta con el prefijo más largo que coincide (la regla real de los routers); si no
// coincide ninguna concreta, sale por la ruta por defecto. Cada nivel cambia la tabla y acelera los paquetes.
// No usa la red: las direcciones son inventadas.

export const LIVES = 3
export const PER_LEVEL = 8 // aciertos para subir de nivel
export const MAX_ON_LANE = 4
export const MIN_GAP = 0.26 // distancia mínima (en fracción de la cinta) entre paquetes
export const LEVEL_PAUSE = 1.8 // segundos de parón al subir de nivel

export interface Net { addr: number; prefix: number }
export interface Route { net: Net; iface: string; label: string }
export interface Packet { id: number; dst: string; progress: number }
export interface Outcome { ok: boolean; dst: string; chosen: string | null; correct: string; reason: string; points: number }

const mask = (p: number) => (p === 0 ? 0 : (0xffffffff << (32 - p)) >>> 0)
const ipNum = (s: string) => s.split('.').reduce((a, o) => ((a << 8) >>> 0) + Number(o), 0) >>> 0
const ipStr = (n: number) => [24, 16, 8, 0].map((s) => (n >>> s) & 255).join('.')
const net = (cidr: string): Net => {
  const [ip, p] = cidr.split('/')
  const prefix = Number(p)
  return { addr: (ipNum(ip) & mask(prefix)) >>> 0, prefix }
}
const size = (n: Net) => 2 ** (32 - n.prefix)
const contains = (n: Net, ip: number) => ((ip & mask(n.prefix)) >>> 0) === n.addr
const netStr = (n: Net) => `${ipStr(n.addr)}/${n.prefix}`
const subnets = (n: Net, p: number): Net[] =>
  Array.from({ length: 2 ** (p - n.prefix) }, (_, i) => ({ addr: n.addr + i * 2 ** (32 - p), prefix: p }))

const randint = (a: number, b: number) => a + Math.floor(Math.random() * (b - a + 1))
const choice = <T>(xs: T[]): T => xs[Math.floor(Math.random() * xs.length)]
const sample = <T>(xs: T[], k: number): T[] => [...xs].sort(() => Math.random() - 0.5).slice(0, k)

function route(cidr: string | Net, iface: string): Route {
  const n = typeof cidr === 'string' ? net(cidr) : cidr
  return { net: n, iface, label: n.prefix === 0 ? '0.0.0.0/0 (por defecto)' : netStr(n) }
}

export function makeRoutes(level: number): Route[] {
  if (level === 1) {
    // tres redes /24 distintas
    const a = randint(1, 60)
    return [0, 1, 2].map((i) => route(`192.168.${a + 10 * i}.0/24`, `eth${i}`))
  }
  if (level === 2) {
    // + ruta por defecto
    const a = randint(0, 200)
    const bs = sample(Array.from({ length: 250 }, (_, i) => i), 3)
    return [...bs.map((b, i) => route(`10.${a}.${b}.0/24`, `eth${i}`)), route('0.0.0.0/0', 'wan')]
  }
  if (level === 3) {
    // rutas que se solapan: gana el prefijo más largo
    const a = randint(1, 250)
    const b = randint(1, 250)
    return [route('10.0.0.0/8', 'eth0'), route(`10.${a}.0.0/16`, 'eth1'), route(`10.${a}.${b}.0/24`, 'eth2'), route('0.0.0.0/0', 'wan')]
  }
  if (level === 4) {
    // subredes de un mismo /24
    const base = `172.${randint(16, 31)}.${randint(0, 255)}`
    return [route(`${base}.0/26`, 'eth0'), route(`${base}.64/26`, 'eth1'), route(`${base}.128/25`, 'eth2'), route('0.0.0.0/0', 'wan')]
  }
  // nivel 5 en adelante: un /24 repartido al azar con VLSM y solapes + ruta por defecto
  const base = net(`192.168.${randint(0, 255)}.0/24`)
  const halves = subnets(base, 25)
  const big = choice(halves)
  const other = halves.find((s) => s.addr !== big.addr)!
  const mid = choice(subnets(big, 27))
  const small = choice(subnets(other, 28))
  const routes = [route(big, 'eth0'), route(mid, 'eth1'), route(small, 'eth2'), route('0.0.0.0/0', 'wan')]
  if (level >= 7) routes.splice(3, 0, route(base, 'eth3'))
  return routes
}

export class RouterGame {
  level = 1
  score = 0
  lives = LIVES
  streak = 0
  routed = 0
  routes: Route[] = []
  packets: Packet[] = []
  last: Outcome | null = null
  pauseLeft = 0
  private nextId = 1
  private spawnTimer = 0
  private levelHits = 0

  constructor() {
    this.routes = makeRoutes(this.level)
    this.spawn()
  }

  /** Segundos que tarda un paquete en cruzar la pantalla. */
  get travelTime() {
    return Math.max(3.5, 11 - (this.level - 1))
  }
  get spawnEvery() {
    return Math.max(1.3, 3.6 - 0.35 * (this.level - 1))
  }
  get gameOver() {
    return this.lives <= 0
  }
  get paused() {
    return this.pauseLeft > 0
  }
  get toNextLevel() {
    return PER_LEVEL - this.levelHits
  }

  correctRoute(dst: string): Route {
    const ip = ipNum(dst)
    const matches = this.routes.filter((r) => contains(r.net, ip))
    return matches.reduce((best, r) => (r.net.prefix > best.net.prefix ? r : best))
  }

  explain(dst: string): string {
    const ip = ipNum(dst)
    const matches = this.routes.filter((r) => contains(r.net, ip)).sort((a, b) => b.net.prefix - a.net.prefix)
    const best = matches[0]
    if (best.net.prefix === 0) return `${dst} no está en ninguna red de la tabla: sale por la ruta por defecto (${best.iface}).`
    const specific = matches.filter((m) => m.net.prefix > 0)
    if (specific.length > 1)
      return `${dst} coincide con ${specific.map((m) => m.label).join(', ')}; gana ${best.label}, el prefijo más largo (/${best.net.prefix}) → ${best.iface}.`
    return `${dst} está en ${best.label} → ${best.iface}.`
  }

  /** Elige una interfaz al azar y un destino que de verdad salga por ella. */
  private destination(): string {
    for (let i = 0; i < 200; i++) {
      const target = choice(this.routes)
      const n = target.net
      let cand: number
      if (n.prefix === 0) {
        cand = choice([randint(0x01000000, 0x09ffffff), randint(0x0b000000, 0x63ffffff), randint(0x68000000, 0x7effffff), randint(0xc0a90000, 0xdfffffff)])
      } else {
        const edge = size(n) > 2 ? 1 : 0
        cand = randint(n.addr + edge, n.addr + size(n) - 1 - edge)
      }
      const dst = ipStr(cand)
      if (this.correctRoute(dst) === target) return dst
    }
    return ipStr(this.routes[0].net.addr + 1)
  }

  laneFree() {
    return this.packets.length === 0 || this.packets[this.packets.length - 1].progress >= MIN_GAP
  }

  spawn(): Packet | null {
    if (this.packets.length >= MAX_ON_LANE || this.gameOver || !this.laneFree()) return null
    const p = { id: this.nextId++, dst: this.destination(), progress: 0 }
    this.packets.push(p)
    return p
  }

  /** Avanza `dt` segundos. Devuelve los paquetes que se han escapado. */
  tick(dt: number): Outcome[] {
    if (this.gameOver) return []
    if (this.pauseLeft > 0) {
      this.pauseLeft = Math.max(0, this.pauseLeft - dt)
      return []
    }
    const lost: Outcome[] = []
    for (const p of this.packets) p.progress += dt / this.travelTime
    while (this.packets.length && this.packets[0].progress >= 1) {
      const p = this.packets.shift()!
      const out: Outcome = { ok: false, dst: p.dst, chosen: null, correct: this.correctRoute(p.dst).iface, reason: 'Se ha escapado: ' + this.explain(p.dst), points: 0 }
      this.fail(out)
      lost.push(out)
      if (this.gameOver) return lost
    }
    this.spawnTimer += dt
    if ((this.spawnTimer >= this.spawnEvery || this.packets.length === 0) && this.spawn()) this.spawnTimer = 0
    return lost
  }

  /** Manda el paquete más antiguo por `iface`. */
  route(iface: string): Outcome | null {
    if (this.gameOver || !this.packets.length || this.paused) return null
    const p = this.packets.shift()!
    const rt = this.correctRoute(p.dst)
    let out: Outcome
    if (iface === rt.iface) {
      const points = 10 * this.level + Math.floor((1 - Math.min(p.progress, 1)) * 5 * this.level) + Math.min(this.streak, 10)
      out = { ok: true, dst: p.dst, chosen: iface, correct: rt.iface, reason: this.explain(p.dst), points }
      this.score += points
      this.streak++
      this.routed++
      this.levelHits++
      this.last = out
      if (this.levelHits >= PER_LEVEL) this.levelUp()
    } else {
      out = { ok: false, dst: p.dst, chosen: iface, correct: rt.iface, reason: `Por ${iface} no: ` + this.explain(p.dst), points: 0 }
      this.fail(out)
    }
    if (!this.packets.length) this.spawn()
    return out
  }

  private fail(out: Outcome) {
    this.lives--
    this.streak = 0
    this.last = out
  }

  levelUp() {
    this.level++
    this.levelHits = 0
    this.routes = makeRoutes(this.level)
    this.packets = [] // la tabla cambia: los paquetes viejos ya no valen
    this.spawnTimer = 0
    this.pauseLeft = LEVEL_PAUSE
    this.spawn()
  }
}
