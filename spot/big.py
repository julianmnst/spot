"""Text at twice the size: a 4x6 pixel font drawn with sextants (2x3 pixels per cell)."""

import functools
from pathlib import Path

FONT = Path(__file__).with_name("fonts") / "misc-fixed-4x6.bdf"     # public domain
COLS, ROWS = 2, 2        # cells per character (the wide ones take 3)
PX_W, PX_H = 4, 6

# Three pixels are not enough to tell these from H and N: five pixels, from the top row
WIDE = {
    "m": ["", "##.#.", "#.#.#", "#.#.#", "#.#.#"],
    "w": ["", "#...#", "#.#.#", "#.#.#", ".#.#."],
    "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#"],
    "W": ["#...#", "#...#", "#.#.#", "#.#.#", ".#.#."],
}


def sextant(bits: int) -> str:
    """Bits by reading order: 1 2 / 4 8 / 16 32."""
    special = {0: " ", 21: "▌", 42: "▐", 63: "█"}
    return special.get(bits) or chr(0x1FB00 + bits - 1 - (bits > 21) - (bits > 42))


def sextant_bits(ch: str) -> int | None:
    """The other way around (to draw them in images)."""
    if ch in "▌▐":
        return 21 if ch == "▌" else 42
    n = ord(ch) - 0x1FB00
    if not 0 <= n < 60:
        return None
    n += 1
    n += n >= 21
    return n + (n >= 42)


@functools.cache
def _glyphs() -> dict[str, list[int]]:
    """Character -> six rows of four bits (8 is the left pixel)."""
    glyphs: dict[str, list[int]] = {}
    code, box, rows = -1, (0, 0, 0, 0), None
    for line in FONT.read_text(encoding="latin-1").splitlines():
        key, _, rest = line.partition(" ")
        if key == "ENCODING":
            code = int(rest)
        elif key == "BBX":
            box = tuple(map(int, rest.split()))
        elif key == "BITMAP":
            rows = []
        elif key == "ENDCHAR":
            w, h, dx, dy = box
            cell = [0] * PX_H
            for y, bits in enumerate(rows):
                at = y + PX_H - 1 - (h + dy)
                if 0 <= at < PX_H:
                    cell[at] = bits >> 4 >> dx & 0xF
            if code >= 0:
                glyphs[chr(code)] = cell
            rows = None
        elif rows is not None:
            rows.append(int(line[:2].ljust(2, "0"), 16))
    return glyphs


def supported(text: str) -> bool:
    return all(c in _glyphs() for c in text)


def width(text: str) -> int:
    return sum(COLS + (c in WIDE) for c in text)


@functools.lru_cache(maxsize=2048)
def render(text: str) -> tuple[str, str]:
    """Two rows of cells, `width(text)` long. `text` must be supported."""
    out = ["", ""]
    for c in text:
        cols = width(c)
        if c in WIDE:
            g = [int(r.ljust(6, ".").replace("#", "1").replace(".", "0"), 2) for r in WIDE[c]]
            g += [0] * (PX_H - len(g))
        else:
            g = _glyphs()[c]
        for row in range(ROWS):
            for col in range(cols):
                bits = 0
                for y in range(3):
                    px = g[row * 3 + y] >> 2 * (cols - 1 - col) & 3
                    bits |= ((px >> 1) | (px & 1) << 1) << 2 * y
                out[row] += sextant(bits)
    return out[0], out[1]
