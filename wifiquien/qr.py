"""Generador de códigos QR (modo byte, versiones 1 a 10) sin dependencias.

Sigue la norma ISO/IEC 18004 con el mismo método que la biblioteca de referencia de Nayuki
(dominio público): codificación en modo byte, Reed-Solomon sobre GF(256), entrelazado de bloques,
patrones fijos, elección de la máscara con menor penalización e información de formato y versión.
Con la versión 10 caben 213 bytes en nivel M: de sobra para un wifi de invitados.
"""

from __future__ import annotations

# nivel de corrección -> (índice en las tablas, bits de formato)
ECL = {"L": (0, 1), "M": (1, 0), "Q": (2, 3), "H": (3, 2)}

# códigos de corrección por bloque y número de bloques, versiones 1..10 (posición 0 sin usar)
ECC_PER_BLOCK = [
    [-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18],
    [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26],
    [-1, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24],
    [-1, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28],
]
NUM_BLOCKS = [
    [-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4],
    [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5],
    [-1, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8],
    [-1, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8],
]
MAX_VERSION = 10


# ------------------------------------------------------------------ aritmética y Reed-Solomon
def _gf_mul(x: int, y: int) -> int:
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z & 0xFF


def rs_divisor(degree: int) -> list[int]:
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 0x02)
    return result


def rs_remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for i, coef in enumerate(divisor):
            result[i] ^= _gf_mul(coef, factor)
    return result


# ------------------------------------------------------------------ tamaños
def raw_data_modules(ver: int) -> int:
    result = (16 * ver + 128) * ver + 64
    if ver >= 2:
        num_align = ver // 7 + 2
        result -= (25 * num_align - 10) * num_align - 55
        if ver >= 7:
            result -= 36
    return result


def data_codewords(ver: int, ecl: str) -> int:
    e = ECL[ecl][0]
    return raw_data_modules(ver) // 8 - ECC_PER_BLOCK[e][ver] * NUM_BLOCKS[e][ver]


def alignment_positions(ver: int) -> list[int]:
    if ver == 1:
        return []
    num_align = ver // 7 + 2
    step = (ver * 4 + num_align * 2 + 1) // (num_align * 2 - 2) * 2
    size = ver * 4 + 17
    return [6] + [size - 7 - i * step for i in reversed(range(num_align - 1))]


def format_bits(ecl: str, mask: int) -> int:
    data = ECL[ecl][1] << 3 | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return (data << 10 | rem) ^ 0x5412


def version_bits(ver: int) -> int:
    rem = ver
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    return ver << 12 | rem


# ------------------------------------------------------------------ código
class QrCode:
    def __init__(self, ver: int, ecl: str, codewords: list[int], mask: int | None = None):
        self.version = ver
        self.ecl = ecl
        self.size = ver * 4 + 17
        n = self.size
        self.modules = [[False] * n for _ in range(n)]
        self.is_function = [[False] * n for _ in range(n)]
        self._draw_function_patterns()
        all_cw = self._add_ecc_and_interleave(codewords)
        self._draw_codewords(all_cw)
        if mask is None:
            best, best_pen = 0, None
            for m in range(8):
                self._apply_mask(m)
                self._draw_format(m)
                pen = self.penalty()
                if best_pen is None or pen < best_pen:
                    best, best_pen = m, pen
                self._apply_mask(m)          # deshacer (XOR)
            mask = best
        self._apply_mask(mask)
        self._draw_format(mask)
        self.mask = mask
        self.is_function = None

    # patrones fijos
    def _set_function(self, x: int, y: int, dark: bool) -> None:
        self.modules[y][x] = dark
        self.is_function[y][x] = True

    def _draw_function_patterns(self) -> None:
        n = self.size
        for i in range(n):
            self._set_function(6, i, i % 2 == 0)
            self._set_function(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        self._set_function(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        pos = alignment_positions(self.version)
        last = len(pos) - 1
        for i, ax in enumerate(pos):
            for j, ay in enumerate(pos):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self._set_function(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)
        self._draw_format(0)
        if self.version >= 7:
            bits = version_bits(self.version)
            for i in range(18):
                bit = (bits >> i) & 1 == 1
                a, b = n - 11 + i % 3, i // 3
                self._set_function(a, b, bit)
                self._set_function(b, a, bit)

    def _draw_format(self, mask: int) -> None:
        bits = format_bits(self.ecl, mask)
        n = self.size

        def bit(i):
            return (bits >> i) & 1 == 1

        for i in range(6):
            self._set_function(8, i, bit(i))
        self._set_function(8, 7, bit(6))
        self._set_function(8, 8, bit(7))
        self._set_function(7, 8, bit(8))
        for i in range(9, 15):
            self._set_function(14 - i, 8, bit(i))
        for i in range(8):
            self._set_function(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self._set_function(8, n - 15 + i, bit(i))
        self._set_function(8, n - 8, True)

    def _add_ecc_and_interleave(self, data: list[int]) -> list[int]:
        e = ECL[self.ecl][0]
        num_blocks = NUM_BLOCKS[e][self.version]
        ecc_len = ECC_PER_BLOCK[e][self.version]
        raw = raw_data_modules(self.version) // 8
        num_short = num_blocks - raw % num_blocks
        short_len = raw // num_blocks
        div = rs_divisor(ecc_len)
        blocks = []
        k = 0
        for i in range(num_blocks):
            dat = data[k:k + short_len - ecc_len + (0 if i < num_short else 1)]
            k += len(dat)
            ecc = rs_remainder(dat, div)
            if i < num_short:
                dat = dat + [0]
            blocks.append(dat + ecc)
        out = []
        for i in range(len(blocks[0])):
            for j, blk in enumerate(blocks):
                if i != short_len - ecc_len or j >= num_short:
                    out.append(blk[i])
        return out

    def _draw_codewords(self, data: list[int]) -> None:
        n = self.size
        i = 0
        right = n - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vert in range(n):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = n - 1 - vert if upward else vert
                    if not self.is_function[y][x] and i < len(data) * 8:
                        self.modules[y][x] = (data[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            right -= 2

    def _apply_mask(self, mask: int) -> None:
        fns = [
            lambda x, y: (x + y) % 2 == 0,
            lambda x, y: y % 2 == 0,
            lambda x, y: x % 3 == 0,
            lambda x, y: (x + y) % 3 == 0,
            lambda x, y: (x // 3 + y // 2) % 2 == 0,
            lambda x, y: x * y % 2 + x * y % 3 == 0,
            lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
            lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
        ]
        f = fns[mask]
        for y in range(self.size):
            for x in range(self.size):
                if not self.is_function[y][x] and f(x, y):
                    self.modules[y][x] = not self.modules[y][x]

    def penalty(self) -> int:
        n = self.size
        m = self.modules
        pen = 0
        lines = [m[y] for y in range(n)] + [[m[y][x] for y in range(n)] for x in range(n)]
        pat1 = [True, False, True, True, True, False, True, False, False, False, False]
        pat2 = pat1[::-1]
        for line in lines:
            run, prev = 0, None
            for v in line:
                if v == prev:
                    run += 1
                else:
                    if run >= 5:
                        pen += 3 + run - 5
                    run, prev = 1, v
            if run >= 5:
                pen += 3 + run - 5
            for i in range(n - 10):
                seg = line[i:i + 11]
                if seg == pat1 or seg == pat2:
                    pen += 40
        for y in range(n - 1):
            for x in range(n - 1):
                c = m[y][x]
                if c == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    pen += 3
        dark = sum(sum(row) for row in m)
        total = n * n
        k = abs(dark * 20 - total * 10) // total
        pen += k * 10
        return pen


def _bits_to_codewords(data: bytes, ver: int, ecl: str) -> list[int]:
    bits: list[int] = []

    def put(val: int, length: int) -> None:
        bits.extend((val >> i) & 1 for i in reversed(range(length)))

    put(0b0100, 4)
    put(len(data), 8 if ver <= 9 else 16)
    for b in data:
        put(b, 8)
    capacity = data_codewords(ver, ecl) * 8
    put(0, min(4, capacity - len(bits)))
    put(0, (-len(bits)) % 8)
    pad = 0xEC
    while len(bits) < capacity:
        put(pad, 8)
        pad ^= 0xEC ^ 0x11
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


def encode(text: str | bytes, ecl: str = "M", mask: int | None = None) -> QrCode:
    data = text.encode("utf-8") if isinstance(text, str) else bytes(text)
    for ver in range(1, MAX_VERSION + 1):
        needed = 4 + (8 if ver <= 9 else 16) + 8 * len(data)
        if needed <= data_codewords(ver, ecl) * 8:
            return QrCode(ver, ecl, _bits_to_codewords(data, ver, ecl), mask)
    raise ValueError("texto demasiado largo para el código QR")


def to_svg(code: QrCode, border: int = 4, scale: int = 1) -> str:
    n = code.size + border * 2
    parts = []
    for y in range(code.size):
        for x in range(code.size):
            if code.modules[y][x]:
                parts.append(f"M{x + border},{y + border}h1v1h-1z")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n * scale}" '
            f'height="{n * scale}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="#fff"/>'
            f'<path d="{"".join(parts)}" fill="#000"/></svg>')
