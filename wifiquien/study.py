"""Itinerario de estudio de SMR a ASIR: une los temarios, los bancos de preguntas, los casos y los ejercicios de
los dos niveles para filtrarlos por nivel y por módulo (tema).

SMR (grado medio):  RL Redes Locales · SR Servicios en Red · SI Seguridad Informática
ASIR (grado superior): PAR Planificación y Administración de Redes · SRI Servicios de Red e Internet ·
                       SAD Seguridad y Alta Disponibilidad
"""

from __future__ import annotations

import random

from wifiquien import learn_asir, learn_smr, subnetting
from wifiquien.learn import LearnContext

LEVELS: dict[str, tuple[str, dict[str, str]]] = {
    "SMR": ("Nivel básico", learn_smr.MODULES),
    "ASIR": ("Nivel avanzado", learn_asir.MODULES),
}

MODULE_LEVEL = {m: lvl for lvl, (_n, mods) in LEVELS.items() for m in mods}
MODULE_NAMES = {m: name for _lvl, (_n, mods) in LEVELS.items() for m, name in mods.items()}

# Etiquetas neutras para la interfaz (ya no se habla de SMR/ASIR, sino de nivel).
LEVEL_LABELS = {"SMR": "Básico", "ASIR": "Avanzado"}


def level_label(module: str) -> str:
    return LEVEL_LABELS.get(MODULE_LEVEL.get(module, ""), "")


def modules(level: str | None = None) -> list[str]:
    """Códigos de módulo en orden: primero SMR y luego ASIR (o solo los del nivel pedido)."""
    return [m for lvl, (_n, mods) in LEVELS.items() if level in (None, lvl) for m in mods]


def _filter(items, level, module):
    return [x for x in items if (module is None or x.module == module)
            and (level is None or MODULE_LEVEL[x.module] == level)]


def cards(ctx: LearnContext, level: str | None = None, module: str | None = None):
    return _filter(learn_smr.cards(ctx) + learn_asir.cards(ctx), level, module)


def bank(level: str | None = None, module: str | None = None):
    return _filter(list(learn_smr.BANK) + list(learn_asir.BANK), level, module)


def quiz(level: str | None = None, module: str | None = None, count: int = 15, seed: int | None = None):
    """Test al azar del nivel y módulo pedidos, con las opciones barajadas."""
    mods = [module] if module else None
    smr = learn_smr.quiz(mods, 10_000, seed) if level in (None, "SMR") else []
    asir = learn_asir.quiz(mods, 10_000, seed) if level in (None, "ASIR") else []
    pool = _filter(smr + asir, level, module)
    rng = random.Random(seed)
    return rng.sample(pool, min(count, len(pool)))


def cases(level: str | None = None, module: str | None = None):
    return _filter(list(learn_smr.CASES) + list(learn_asir.CASES), level, module)


def check_case(case, choice: int) -> bool:
    return choice == case.correct


# ----------------------------------------------------------------------------------------- ejercicios

EXERCISE_SETS: dict[str, list[tuple[str, list[str]]]] = {
    "SMR": [
        ("Todo SMR", learn_smr.EXAM_KINDS),
        ("RL · Sistemas de numeración (binario y hexadecimal)", ["dec_bin", "bin_dec", "hex_dec", "dec_hex"]),
        ("RL · Direccionamiento IPv4 básico", ["clase", "privada", "mascara_def", "misma_red24", "hosts_simple"]),
        ("RL · Cableado: normas T568A y T568B", ["t568b", "t568a"]),
        ("SR · Servicios y puertos", ["puerto"]),
        ("RL · Velocidad y unidades", ["velocidad", "unidades"]),
    ],
    "ASIR": [
        ("Todo ASIR (IPv4, VLSM e IPv6)", subnetting.EXAM_KINDS),
        ("PAR · IPv4: red, broadcast, rango, equipos", ["red", "broadcast", "primero", "ultimo", "hosts", "mascara"]),
        ("PAR · Subnetting y VLSM", ["prefijo", "subred_n", "misma_red", "wildcard", "vlsm"]),
        ("PAR · Tipos de dirección", ["tipo"]),
        ("PAR · IPv6", ["v6_comprimir", "v6_expandir", "v6_eui64"]),
    ],
}

KINDS = {**learn_smr.KINDS, **subnetting.KINDS}
COMPARE = {**learn_smr.COMPARE, **subnetting.COMPARE}


def exercise_sets(level: str | None = None) -> list[tuple[str, list[str]]]:
    if level:
        return list(EXERCISE_SETS[level])
    return [s for lvl in LEVELS for s in EXERCISE_SETS[lvl]]


def make_exercise(kind: str, rng: random.Random, n: int = 1) -> subnetting.Exercise:
    if kind in learn_smr.KINDS:
        return learn_smr.make_exercise(kind, rng, n)
    return subnetting.make_exercise(kind, rng, n)


def exam(seed: int, kinds: list[str], count: int = 10) -> list[subnetting.Exercise]:
    """Examen reproducible de cualquier nivel: misma semilla y tipos → mismos ejercicios."""
    kinds = [k for k in kinds if k in KINDS]
    if not kinds:
        raise ValueError("Elige al menos un tipo de ejercicio")
    rng = random.Random(seed)
    order = [kinds[i % len(kinds)] for i in range(count)] if count >= len(kinds) else rng.sample(kinds, count)
    out = [make_exercise(kind, rng, i + 1) for i, kind in enumerate(order)]
    rng.shuffle(out)
    return out


def grade(ex: subnetting.Exercise, answer: str) -> subnetting.Graded:
    if not answer.strip():
        return subnetting.Graded(ex, answer, ex.expected, False)
    try:
        ok = COMPARE[ex.kind](answer, ex.expected)
    except (ValueError, TypeError):
        ok = False
    return subnetting.Graded(ex, answer, ex.expected, ok)
