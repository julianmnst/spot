"""Text at twice the size, drawn with pixels smaller than a cell. Two rows high:

  octants   2x4 pixels per cell, a 5x8 font: easy to read, needs a recent terminal
  sextants  2x3 pixels per cell, a 4x6 font: for the rest
"""

import functools
import os
from pathlib import Path

FONTS = Path(__file__).with_name("fonts")          # both fonts are public domain
ROWS = 2

# ── Block characters ───────────────────────────────────────────
_SEXTANTS = {0: " ", 21: "▌", 42: "▐", 63: "█"}
# Octants that already had a character of their own (bits by reading order)
_OCTANTS = {0x00: " ", 0x01: "\U0001CEA8", 0x02: "\U0001CEAB", 0x03: "\U0001FB82", 0x05: "▘", 0x0A: "▝", 0x0F: "▀",
            0x14: "\U0001FBE6", 0x28: "\U0001FBE7", 0x3F: "\U0001FB85", 0x40: "\U0001CEA3", 0x50: "▖", 0x55: "▌",
            0x5A: "▞", 0x5F: "▛", 0x80: "\U0001CEA0", 0xA0: "▗", 0xA5: "▚", 0xAA: "▐", 0xAF: "▜", 0xC0: "▂",
            0xF0: "▄", 0xF5: "▙", 0xFA: "▟", 0xFC: "▆", 0xFF: "█"}
OCTANTS: list[str] = []
for _bits in range(256):
    OCTANTS.append(_OCTANTS.get(_bits) or chr(0x1CD00 + _bits - sum(b < _bits for b in _OCTANTS)))
_OCTANT_BITS = {c: i for i, c in enumerate(OCTANTS)}


def sextant(bits: int) -> str:
    """Bits by reading order: 1 2 / 4 8 / 16 32."""
    return _SEXTANTS.get(bits) or chr(0x1FB00 + bits - 1 - (bits > 21) - (bits > 42))


_SEXTANT_BITS = {sextant(i): i for i in range(64)}


def pixels(ch: str) -> tuple[int, int] | None:
    """(bits, rows) of a block character, to draw it in images."""
    if ch in _OCTANT_BITS:
        return _OCTANT_BITS[ch], 4
    return (_SEXTANT_BITS[ch], 3) if ch in _SEXTANT_BITS else None


def octants_work() -> bool:
    """Terminals known to draw them (Windows Terminal does with its own font)."""
    e = os.environ
    return bool(e.get("WT_SESSION") or e.get("TERM") in ("xterm-kitty", "xterm-ghostty", "foot", "foot-extra")
                or e.get("TERM_PROGRAM") == "ghostty")


# ── Fonts ──────────────────────────────────────────────────────
class Font:
    def __init__(self, file: str, height: int, proportional: bool, fixes: dict[str, list[str]]) -> None:
        self.file, self.height, self.proportional = file, height, proportional
        self.fixes = fixes                         # letters drawn better than in the file

    @functools.cached_property
    def glyphs(self) -> dict[str, list[str]]:
        """Character -> rows of '#' and '.'."""
        glyphs: dict[str, list[str]] = {}
        code, advance, box, rows = -1, 0, (0, 0, 0, 0), None
        for line in (FONTS / self.file).read_text(encoding="latin-1").splitlines():
            key, _, rest = line.partition(" ")
            if key == "ENCODING":
                code = int(rest)
            elif key == "DWIDTH":
                advance = int(rest.split()[0])
            elif key == "BBX":
                box = tuple(map(int, rest.split()))
            elif key == "BITMAP":
                rows = []
            elif key == "ENDCHAR":
                w, h, dx, dy = box
                cell = ["." * advance] * self.height
                for y, bits in enumerate(rows):
                    at = y + self.height - 1 - (h + dy)
                    if 0 <= at < self.height:
                        cell[at] = ("." * dx + bits[:w]).ljust(advance, ".")[:advance]
                if code >= 0:
                    glyphs[chr(code)] = self._trim(cell) if self.proportional else cell
                rows = None
            elif rows is not None:
                rows.append("".join(f"{int(d, 16):04b}" for d in line.strip()).replace("0", ".").replace("1", "#"))
        for ch, rows in self.fixes.items():
            w = max(map(len, rows)) + 1
            w += 0 if self.proportional else w % 2       # whole cells
            glyphs[ch] = [r.ljust(w, ".") for r in rows + [""] * (self.height - len(rows))]
        if self.proportional:
            glyphs[" "] = ["...."] * self.height
        return glyphs

    @staticmethod
    def _trim(cell: list[str]) -> list[str]:
        inked = [x for x in range(len(cell[0])) if any(r[x] == "#" for r in cell)]
        if not inked:
            return cell
        return [r[inked[0]:inked[-1] + 1] + "." for r in cell]

    def supported(self, text: str) -> bool:
        return all(c in self.glyphs for c in text)

    def width(self, text: str) -> int:
        px = sum(len(self.glyphs[c][0]) if c in self.glyphs else 5 for c in text)
        return (px + 1) // 2

    @functools.lru_cache(maxsize=1024)
    def render(self, text: str) -> tuple[str, str]:
        lines = ["".join(self.glyphs[c][y] for c in text) for y in range(self.height)]
        per_cell = self.height // ROWS
        draw = OCTANTS.__getitem__ if per_cell == 4 else sextant
        out = []
        for top in range(0, self.height, per_cell):
            row = ""
            for x in range(0, len(lines[0]), 2):
                bits = 0
                for y in range(per_cell):
                    pair = lines[top + y][x:x + 2].ljust(2, ".")
                    bits |= ((pair[0] == "#") | (pair[1] == "#") << 1) << 2 * y
                row += draw(bits)
            out.append(row)
        return out[0], out[1]


FINE = Font("misc-fixed-5x8.bdf", 8, True, {
    "M": ["", "#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#"],
    "W": ["", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    ".": ["", "", "", "", "", "##", "##"],
    ",": ["", "", "", "", "", "##", "##", "#."],
    "’": ["", "##", "##", "#."],
    "'": ["", "#", "#"],
})
COARSE = Font("misc-fixed-4x6.bdf", 6, False, {
    "m": ["", "##.#.", "#.#.#", "#.#.#", "#.#.#"],
    "w": ["", "#...#", "#.#.#", "#.#.#", ".#.#."],
    "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#"],
    "W": ["#...#", "#...#", "#.#.#", "#.#.#", ".#.#."],
})


def font() -> Font:
    return FINE if octants_work() else COARSE
