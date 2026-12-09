"""Minijuego «Carrera de paquetes»: tú eres el router.

Llegan paquetes con una IP de destino y hay que mandar cada uno por la interfaz correcta de la tabla de rutas
antes de que se escape. Gana la ruta con el prefijo más largo que coincide (la regla real de los routers); si no
coincide ninguna concreta, sale por la ruta por defecto. Cada nivel cambia la tabla y acelera los paquetes.

Toda la lógica está aquí, sin interfaz, para poder probarla. No usa la red: las direcciones son inventadas.
"""

from __future__ import annotations

import ipaddress
import random
from dataclasses import dataclass, field

LIVES = 3
PER_LEVEL = 8            # aciertos para subir de nivel
MAX_ON_LANE = 4
MIN_GAP = 0.26           # distancia mínima (en fracción de la cinta) entre paquetes: así no se solapan
LEVEL_PAUSE = 1.8        # segundos de parón al subir de nivel para que se vea la tabla nueva


@dataclass
class Route:
    network: ipaddress.IPv4Network
    iface: str

    @property
    def label(self) -> str:
        return "0.0.0.0/0 (por defecto)" if self.network.prefixlen == 0 else str(self.network)


@dataclass
class Packet:
    id: int
    dst: str
    progress: float = 0.0     # 0 = acaba de llegar, 1 = se escapa


@dataclass
class Outcome:
    ok: bool
    dst: str
    chosen: str | None        # interfaz elegida (None si se escapó)
    correct: str
    reason: str
    points: int = 0


@dataclass
class RouterGame:
    seed: int | None = None
    level: int = 1
    score: int = 0
    lives: int = LIVES
    streak: int = 0
    routed: int = 0
    routes: list[Route] = field(default_factory=list)
    packets: list[Packet] = field(default_factory=list)
    last: Outcome | None = None
    history: list[Outcome] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)
        self._next_id = 1
        self._spawn_timer = 0.0
        self._level_hits = 0
        self.pause_left = 0.0          # parón tras subir de nivel
        self.routes = self.make_routes(self.level)
        self.spawn()

    # ------------------------------------------------------------------------------------- niveles
    @property
    def travel_time(self) -> float:
        """Segundos que tarda un paquete en cruzar la pantalla."""
        return max(3.5, 11.0 - 1.0 * (self.level - 1))

    @property
    def spawn_every(self) -> float:
        return max(1.3, 3.6 - 0.35 * (self.level - 1))

    @property
    def game_over(self) -> bool:
        return self.lives <= 0

    def make_routes(self, level: int) -> list[Route]:
        r = self.rng
        net = ipaddress.IPv4Network
        if level == 1:          # tres redes /24 distintas
            a = r.randint(1, 60)
            nets = [net(f"192.168.{a + 10 * i}.0/24") for i in range(3)]
            return [Route(n, f"eth{i}") for i, n in enumerate(nets)]
        if level == 2:          # + ruta por defecto
            a = r.randint(0, 200)
            nets = [net(f"10.{a}.{b}.0/24") for b in r.sample(range(0, 250), 3)]
            return [Route(n, f"eth{i}") for i, n in enumerate(nets)] + [Route(net("0.0.0.0/0"), "wan")]
        if level == 3:          # rutas que se solapan: gana el prefijo más largo
            a, b = r.randint(1, 250), r.randint(1, 250)
            return [Route(net("10.0.0.0/8"), "eth0"), Route(net(f"10.{a}.0.0/16"), "eth1"),
                    Route(net(f"10.{a}.{b}.0/24"), "eth2"), Route(net("0.0.0.0/0"), "wan")]
        if level == 4:          # subredes de un mismo /24
            c = r.randint(0, 255)
            base = f"172.{r.randint(16, 31)}.{c}"
            return [Route(net(f"{base}.0/26"), "eth0"), Route(net(f"{base}.64/26"), "eth1"),
                    Route(net(f"{base}.128/25"), "eth2"), Route(net("0.0.0.0/0"), "wan")]
        # nivel 5 en adelante: un /24 repartido al azar con VLSM y solapes + ruta por defecto
        base = ipaddress.IPv4Network(f"192.168.{r.randint(0, 255)}.0/24")
        big = r.choice(list(base.subnets(new_prefix=25)))
        others = [s for s in base.subnets(new_prefix=25) if s != big][0]
        mid = r.choice(list(big.subnets(new_prefix=27)))
        small = r.choice([s for s in others.subnets(new_prefix=28)])
        routes = [Route(big, "eth0"), Route(mid, "eth1"), Route(small, "eth2"), Route(net("0.0.0.0/0"), "wan")]
        if level >= 7:
            routes.insert(3, Route(base, "eth3"))
        return routes

    # ------------------------------------------------------------------------------------- reglas
    def correct_route(self, dst: str) -> Route:
        ip = ipaddress.IPv4Address(dst)
        matches = [rt for rt in self.routes if ip in rt.network]
        if not matches:
            raise ValueError(f"{dst} no tiene ruta")
        return max(matches, key=lambda rt: rt.network.prefixlen)

    def explain(self, dst: str) -> str:
        ip = ipaddress.IPv4Address(dst)
        matches = sorted((rt for rt in self.routes if ip in rt.network), key=lambda rt: -rt.network.prefixlen)
        best = matches[0]
        if best.network.prefixlen == 0:
            return f"{dst} no está en ninguna red de la tabla: sale por la ruta por defecto ({best.iface})."
        if len([m for m in matches if m.network.prefixlen]) > 1:
            names = ", ".join(m.label for m in matches if m.network.prefixlen)
            return (f"{dst} coincide con {names}; gana {best.label}, el prefijo más largo (/{best.network.prefixlen}) "
                    f"→ {best.iface}.")
        return f"{dst} está en {best.label} → {best.iface}."

    def _destination(self) -> str:
        """Elige una interfaz al azar y un destino que de verdad salga por ella."""
        r = self.rng
        for _ in range(200):
            target = r.choice(self.routes)
            n = target.network
            if n.prefixlen == 0:
                cand = ipaddress.IPv4Address(r.choice([
                    r.randint(0x01000000, 0x09FFFFFF), r.randint(0x0B000000, 0x63FFFFFF),
                    r.randint(0x68000000, 0x7EFFFFFF), r.randint(0xC0A90000, 0xDFFFFFFF)]))
            else:
                first = int(n.network_address) + (1 if n.num_addresses > 2 else 0)
                last = int(n.broadcast_address) - (1 if n.num_addresses > 2 else 0)
                cand = ipaddress.IPv4Address(r.randint(first, last))
            if self.correct_route(str(cand)) is target:
                return str(cand)
        return str(next(self.routes[0].network.hosts()))

    @property
    def paused(self) -> bool:
        return self.pause_left > 0

    def lane_free(self) -> bool:
        """Hay sitio a la entrada de la cinta: el último paquete ya se ha alejado lo suficiente."""
        return not self.packets or self.packets[-1].progress >= MIN_GAP

    def spawn(self) -> Packet | None:
        if len(self.packets) >= MAX_ON_LANE or self.game_over or not self.lane_free():
            return None
        p = Packet(self._next_id, self._destination())
        self._next_id += 1
        self.packets.append(p)
        return p

    # ------------------------------------------------------------------------------------- partida
    def tick(self, dt: float) -> list[Outcome]:
        """Avanza el tiempo `dt` segundos. Devuelve los paquetes que se han escapado."""
        if self.game_over:
            return []
        if self.pause_left > 0:                 # parón de cambio de nivel: nada se mueve
            self.pause_left = max(0.0, self.pause_left - dt)
            return []
        lost: list[Outcome] = []
        for p in self.packets:
            p.progress += dt / self.travel_time
        while self.packets and self.packets[0].progress >= 1.0:
            p = self.packets.pop(0)
            rt = self.correct_route(p.dst)
            out = Outcome(False, p.dst, None, rt.iface, "Se ha escapado: " + self.explain(p.dst))
            self._fail(out)
            lost.append(out)
            if self.game_over:
                return lost
        self._spawn_timer += dt
        if (self._spawn_timer >= self.spawn_every or not self.packets) and self.spawn():
            self._spawn_timer = 0.0
        return lost

    def route(self, iface: str) -> Outcome | None:
        """Manda el paquete más antiguo por `iface`."""
        if self.game_over or not self.packets or self.paused:
            return None
        p = self.packets.pop(0)
        rt = self.correct_route(p.dst)
        if iface == rt.iface:
            points = 10 * self.level + int((1.0 - min(p.progress, 1.0)) * 5 * self.level) + min(self.streak, 10)
            out = Outcome(True, p.dst, iface, rt.iface, self.explain(p.dst), points)
            self.score += points
            self.streak += 1
            self.routed += 1
            self._level_hits += 1
            self.last = out
            self.history.append(out)
            if self._level_hits >= PER_LEVEL:
                self.level_up()
        else:
            out = Outcome(False, p.dst, iface, rt.iface, f"Por {iface} no: " + self.explain(p.dst))
            self._fail(out)
        if not self.packets:
            self.spawn()
        return out

    def _fail(self, out: Outcome) -> None:
        self.lives -= 1
        self.streak = 0
        self.last = out
        self.history.append(out)

    def level_up(self) -> None:
        self.level += 1
        self._level_hits = 0
        self.routes = self.make_routes(self.level)
        self.packets.clear()          # la tabla cambia: los paquetes viejos ya no valen
        self._spawn_timer = 0.0
        self.pause_left = LEVEL_PAUSE
        self.spawn()

    @property
    def to_next_level(self) -> int:
        return PER_LEVEL - self._level_hits
