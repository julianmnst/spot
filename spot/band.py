"""Pixel-art musicians, and what every stage shares: poses, lights, letters, a crowd.

The stages (gigs.py, lounge.py) are pictures of 320 x 180, drawn again for every frame.
"""

import functools
import math
import random
from dataclasses import dataclass, field, replace  # noqa: F401 (replace: for the stages)

import numpy as np
from PIL import Image, ImageDraw

W, H = 320, 180
TAU = math.tau
BLACK, CREAM, GOLD, AMBER, RUST = (18, 12, 16), (240, 218, 172), (226, 160, 62), (255, 200, 104), (168, 74, 36)
SKIN, SKIN_DARK, METAL = (222, 164, 122), (178, 116, 84), (130, 120, 110)
BROWN, DARK, FAIR = (58, 36, 26), (34, 24, 24), (120, 84, 50)       # hair

BAYER = np.tile(np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16, (H // 4, W // 4))
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)

GLYPHS = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01111 10000 10000 10000 10000 10000 01111", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "111 010 010 010 010 010 111", "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111", "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10101 10011 10001 10001", "O": "01110 10001 10001 10001 10001 10001 01110",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "W": "10001 10001 10001 10101 10101 11011 10001",
    "X": "10001 10001 01010 00100 01010 10001 10001", "Y": "10001 10001 01010 00100 00100 00100 00100",
    " ": "000 000 000 000 000 000 000",
}


@dataclass
class Pose:
    """What everybody is doing. From 0 to 1, but for the ones that say otherwise."""
    time: float = 0.0          # seconds of music
    sway: float = 0.0          # turns
    kick: float = 0.0
    snare: float = 0.0
    hat: float = 0.0
    sing: bool = False
    keys: float = 0.0          # how hard the piano is played
    strum: float = 0.0
    pluck: float = 0.0
    chord: int = 0             # where on the neck the hands are
    level: float = 0.0
    bass: float = 0.0
    energy: float = 0.0
    beats: int = 0             # counts
    lit: bool = True           # signs
    light: float = 0.6
    glow: float = 1.0          # 1: as drawn
    bands: np.ndarray = field(default_factory=lambda: np.zeros(32, np.float32))
    wave: np.ndarray = field(default_factory=lambda: np.zeros(256, np.float32))      # -1 to 1


@dataclass(frozen=True)
class Look:
    """How somebody is dressed."""
    hair: tuple = DARK
    style: str = "short"       # short | long | beard | mop | quiff | curly
    top: tuple = (60, 60, 70)
    dark: tuple = (40, 40, 48)           # its shadows
    shirt: tuple | None = CREAM          # seen under an open jacket; None: a T-shirt
    legs: tuple | None = None            # as the top
    tie: tuple | None = None
    coat: bool = False                   # down to the knees
    shades: bool = False
    hat: tuple | None = None             # a cowboy's


# ── Letters ────────────────────────────────────────────────────
def text_width(text: str, scale: int = 1) -> int:
    return (sum(len(GLYPHS[c].split()[0]) + 2 for c in text) - 2) * scale


def write(d, x: int, y: int, text: str, color: tuple, scale: int = 1) -> None:
    for c in text:
        rows = GLYPHS[c].split()
        for j, row in enumerate(rows):
            for i, bit in enumerate(row):
                if bit == "1":
                    d.rectangle((x + i * scale, y + j * scale, x + (i + 1) * scale - 1, y + (j + 1) * scale - 1), color)
        x += (len(rows[0]) + 2) * scale


# ── People ─────────────────────────────────────────────────────
def head(d, x: float, y: float, look: Look, right: bool = True, sing: bool = False) -> None:
    """9 x 11; x, y: its top left corner."""
    hair, style, f = look.hair, look.style, 1 if right else -1
    at = lambda i: x + i if right else x + 9 - i              # i: from the back of the head
    d.rectangle((x + 1, y + 1, x + 8, y + 9), SKIN)
    d.rectangle((x + 3, y + 10, x + 6, y + 12), SKIN_DARK)
    d.line((at(1) + (not right), y + 3, at(1) + (not right), y + 9), SKIN_DARK)
    eyes = (x + 4, x + 7) if right else (x + 2, x + 5)
    if look.shades:
        d.rectangle((eyes[0] - 1, y + 5, eyes[1] + 1, y + 6), BLACK)
    else:
        for e in eyes:
            d.point((e, y + 5), BLACK)
        d.point((eyes[1] + 1 if right else eyes[0] - 1, y + 6), SKIN_DARK)
    d.rectangle((x + 1, y - 1, x + 8, y + 2), hair)
    d.line((x + 2, y - 2, x + 7, y - 2), hair)
    mouth = [(at(5), y + 8), (at(7), y + 8)]
    if style == "long":
        d.rectangle(sorted((at(-1), at(1))) [:1] + [y] + sorted((at(-1), at(1)))[1:] + [y + 11], hair)
        d.line((x + 2, y, x + 6, y - 1), tuple(min(255, c + 45) for c in hair))
        d.line(mouth, (150, 70, 60))
    elif style == "beard":
        d.rectangle((x + 1, y + 7, x + 8, y + 10), hair)
        d.line((x + 4, y + 8, x + 6, y + 8), (160, 84, 66))
    else:
        d.line(mouth, (150, 70, 60))
        d.line((x, y, x, y + 4), hair)
        d.line((x + 9, y, x + 9, y + 4), hair)
        if style == "mop":                                    # a fringe down to the eyes
            d.rectangle((x, y - 1, x + 9, y + 3), hair)
            d.line((at(0), y + 3, at(0), y + 8), hair)
            d.point((at(8), y + 4), hair)
        elif style == "quiff":
            d.rectangle((x + 2, y - 3, x + 7, y - 1), hair)
            d.rectangle(sorted((at(5), at(9)))[:1] + [y - 4] + sorted((at(5), at(9)))[1:] + [y - 2], hair)
            d.line((at(4), y - 2, at(7), y - 3), tuple(min(255, c + 50) for c in hair))
            d.line((x + 2, y + 2, x + 7, y + 2), SKIN)
        elif style == "curly":
            for i, j in ((-1, 0), (1, -3), (4, -4), (7, -3), (9, 0), (-1, 3), (9, 3)):
                d.ellipse((x + i - 1, y + j - 1, x + i + 2, y + j + 2), hair)
    if look.hat:
        d.line((x - 3, y, x + 12, y), look.hat, 2)
        d.rectangle((x + 1, y - 5, x + 8, y - 1), look.hat)
        d.line((x + 1, y - 2, x + 8, y - 2), BLACK)
    if sing:
        d.rectangle((min(at(6), at(7)), y + 8, max(at(6), at(7)), y + 9), (90, 30, 32))


def limb(d, points: list, color: tuple, width: int = 3) -> None:
    d.line(points, color, width, joint="curve")
    for x, y in points[1:-1]:
        d.ellipse((x - 1, y - 1, x + 1, y + 1), color)


def hand(d, x: float, y: float) -> None:
    d.rectangle((x - 1, y - 1, x + 2, y + 2), SKIN)


def drummer(d, p: Pose, look: Look, cx: int = 160, shell: tuple = RUST, trim: tuple = GOLD,
            skin: tuple = CREAM, riser: tuple = (62, 28, 26)) -> None:
    x, y = cx - 5, 70 + round(p.kick * 1.4)
    d.rectangle((cx - 38, 112, cx + 38, 124), riser)
    d.rectangle((cx - 38, 112, cx + 38, 113), trim)
    d.rectangle((x - 3, y + 12, x + 12, y + 32), look.top)
    if look.shirt:
        d.polygon([(x + 2, y + 12), (x + 7, y + 12), (x + 5, y + 19)], look.shirt)
    head(d, x, y, look)
    left, right = 90 - (1 - p.hat) * 6, 97 - (1 - p.snare) * 9         # up until they hit
    limb(d, [(x - 3, y + 15), (x - 10, y + 22), (x - 14, left)], look.top)
    d.line((x - 14, left, x - 23, 92 - (1 - p.hat) * 9), CREAM)
    limb(d, [(x + 12, y + 15), (x + 19, y + 23), (x + 18, right)], look.top)
    d.line((x + 18, right, x + 10, 99 - (1 - p.snare) * 9), CREAM)
    for hx, hy in ((x - 14, left), (x + 18, right)):
        d.rectangle((hx - 1, hy - 1, hx + 1, hy + 1), SKIN)
    d.line((cx - 29, 95, cx - 29, 112), METAL)
    d.line((cx + 29, 82, cx + 29, 112), METAL)
    shut = round(p.hat)
    d.line((cx - 37, 94 + shut, cx - 21, 94 + shut), GOLD)
    d.line((cx - 37, 96, cx - 21, 96), RUST)
    ring = math.sin(p.time * 30) * 2.2 * p.snare
    d.line((cx + 20, 82 - ring, cx + 38, 80 + ring), GOLD, 2)
    for a in (cx - 17, cx + 6):
        d.rectangle((a, 95, a + 13, 104), shell)
        d.rectangle((a, 95, a + 13, 96), skin)
        d.line((a, 104, a + 13, 104), trim)
    k = round(p.kick * 1.4)
    d.ellipse((cx - 13 - k, 97 - k, cx + 14 + k, 123), trim)
    d.ellipse((cx - 11 - k, 99 - k, cx + 12 + k, 121), skin)
    d.ellipse((cx - 5, 105, cx + 6, 116), trim if k else shell)
    d.ellipse((cx - 2, 108, cx + 3, 113), trim)
    d.rectangle((cx + 20, 101, cx + 34, 115), shell)
    d.rectangle((cx + 20, 101, cx + 34, 102), skin)


def player(d, p: Pose, x: int, look: Look, plays: str = "guitar", wood: tuple = (176, 48, 36), right: bool = False,
           mic: bool = False, shadow: tuple = (56, 26, 22)) -> None:
    """Standing. plays: guitar | bass | nothing (a singer, at the microphone)."""
    bass, top, dark = plays == "bass", look.top, look.dark
    X, y = x + round((1.6 if plays != "nothing" else 2.2) * math.sin(TAU * p.sway + bass + x)), 88 + round(p.kick * 0.9)
    legs = look.legs or top
    back = tuple(c * 3 // 4 for c in legs) if look.legs else dark
    d.ellipse((x - 13, 146, x + 15, 150), shadow)
    for side, color in ((-4, back), (4, legs)):
        d.line([(X + side, y + 31), (x + side * 1.5, 146)], color, 6)
        d.rectangle((x + side * 1.5 - 3, 146, x + side * 1.5 + 4, 148), BLACK)
    d.polygon([(X - 8, y + 13), (X + 8, y + 13), (X + 7, y + 34), (X - 7, y + 34)], top)
    if look.coat:
        d.polygon([(X - 7, y + 32), (X + 7, y + 32), (X + 10, y + 48), (X - 10, y + 48)], top)
        d.line((X, y + 32, X, y + 48), dark)
    d.line((X - 7, y + 15, X - 6, y + 33), dark, 2)
    if look.shirt:
        d.polygon([(X - 3, y + 12), (X + 3, y + 12), (X, y + 21)], look.shirt)
        d.line((X - 4, y + 12, X, y + 22), dark)
        d.line((X + 4, y + 12, X, y + 22), dark)
    if look.tie:
        d.line((X, y + 13, X, y + 21), look.tie, 2)
    nod = round(p.snare if bass else p.kick)
    head(d, X - 5, y + nod, look, right, mic and p.sing)
    f = 1 if right else -1
    if mic:
        mx = X + (7 if right else -7)
        d.line((x + 9 * f, 149, mx + f, y + 9), (150, 140, 130))
        d.line((x + 9 * f - 4, 149, x + 9 * f + 4, 149), BLACK)
        d.rectangle((min(mx, mx - f), y + 7, max(mx, mx - f) + 1, y + 9), (70, 66, 70))
    if plays == "nothing":
        near = [(X + 8 * f, y + 15), (X + 13 * f, y + 23), (X + 8 * f, y + 14)]
        limb(d, near, top, 4)
        hand(d, X + 7 * f, y + 11)
        away = round(3 * p.energy + 2 * p.kick)
        limb(d, [(X - 8 * f, y + 15), (X - 12 * f, y + 25), (X - (9 + away) * f, y + 34 - away)], dark, 4)
        hand(d, X - (9 + away) * f, y + 34 - away)
        return
    gx, gy, neck = X - 4, y + 27, 30 if bass else 26
    d.line((X - 7, y + 13, X + 8, y + 24), BLACK if sum(top) > 150 else (110, 100, 96))
    d.ellipse((gx - 9, gy - 5, gx + 3, gy + 7), wood)
    d.ellipse((gx - 1, gy - 6, gx + 8, gy + 4), wood)
    d.arc((gx - 9, gy - 5, gx + 3, gy + 7), 60, 200, BLACK)
    d.line((gx + 3, gy - 1, gx + neck, gy - 13), (206, 158, 100), 2)
    d.rectangle((gx + neck - 1, gy - 15, gx + neck + 4, gy - 13), wood)
    d.line((gx - 6, gy + 2, gx + neck, gy - 14), CREAM)
    d.rectangle((gx, gy - 2, gx + 2, gy + 2), BLACK)
    pick = round(3 * p.pluck - 1 if bass else 5 * p.strum - 2)
    limb(d, [(X - 8, y + 15), (X - 13, y + 24), (gx, gy + pick)], top, 4)
    hand(d, gx, gy + pick)
    at = (0.55, 0.68, 0.6, 0.78)[(p.chord + bass) % 4]
    hx, hy = gx + neck * at, gy - 13 * at
    limb(d, [(X + 8, y + 15), (X + 13, y + 24), (hx, hy + 2)], top, 4)
    hand(d, hx, hy)


def strings(d, p: Pose, places: tuple, y: int, dress: tuple, hair: tuple = DARK) -> None:
    """Violins, further back."""
    for i, x in enumerate(places):
        bow = 4 * math.sin(p.time * 4) * min(1.0, 0.25 + p.keys)
        d.rectangle((x - 5, y + 11, x + 5, y + 34), dress)
        d.ellipse((x - 4, y, x + 4, y + 10), SKIN)
        d.pieslice((x - 5, y - 2, x + 5, y + 9), 170, 370, hair)
        d.ellipse((x + 1, y + 10, x + 8, y + 15), (150, 76, 34))
        d.line((x + 7, y + 12, x + 14, y + 10), (90, 50, 30), 2)
        d.line((x + 2 + bow, y + 5, x + 7 + bow, y + 19), CREAM)
        limb(d, [(x - 5, y + 14), (x - 6, y + 21), (x + 6 + bow, y + 18)], dress)


def crowd(d, p: Pose, color: tuple, rim: tuple, places=(8, 34, 60, 88, 116, 146, 174, 204, 232, 260, 288, 312),
          arms: bool = True, y: int = 160) -> None:
    """Backs of heads, that jump with the kick when they are into it."""
    for i, x in enumerate(places):
        r = 5 + i * 7 % 3
        up = y + i * 5 % 4 - round(3 * p.kick * p.energy * (i % 3 > 0)) + round(0.8 * math.sin(TAU * p.sway * 2 + i * 1.3))
        if arms and i % 3 == 1 and p.energy > 0.35:
            wave = round(3 * math.sin(TAU * p.sway * 2 + i))
            d.line((x + 9, up + 16, x + 11 + wave, up - 5), color, 3)
            d.point((x + 11 + wave, up - 7), rim)
        d.ellipse((x - r, up, x + r, up + r * 2 + 2), color)
        d.rounded_rectangle((x - r - 7, up + r * 2, x + r + 7, H + 10), 6, color)
        d.arc((x - r, up, x + r, up + r * 2 + 2), 200, 330, rim)


def amp(d, x: int, y: int, wide: int = 24, tall: int = 26, body: tuple = (24, 20, 24), cloth: tuple = (58, 52, 54)) -> None:
    d.rectangle((x, y, x + wide, y + tall), body)
    d.rectangle((x + 2, y + 7, x + wide - 2, y + tall - 2), cloth)
    d.line((x + 2, y + 4, x + wide - 2, y + 4), GOLD)
    d.point((x + 3, y + 2), (255, 70, 50))


# ── Light ──────────────────────────────────────────────────────
def flames(im: Image.Image, p: Pose, x0: int, x1: int, base: int, tall: float, seed: float = 0) -> None:
    """Fire between two columns, up from `base`."""
    top = max(0, int(base - tall * 1.5))
    x = X[top:base, x0:x1]
    up = (base - Y[top:base, x0:x1]) / max(1.0, tall)
    t = p.time * 5 + seed
    edge = 0.62 + 0.2 * np.sin(x * 0.21 + t * 0.6) + 0.17 * np.sin(x * 0.47 - t * 1.1 + up * 2) + 0.14 * np.sin(x * 0.9 + t * 1.9 + up * 4)
    heat = (edge - up) * 2.2 + (BAYER[top:base, x0:x1] - 0.5) * 0.35
    box = np.array(im.crop((x0, top, x1, base)))
    for over, color in ((0.0, (150, 34, 22)), (0.35, (226, 84, 30)), (0.8, (250, 170, 54)), (1.25, (255, 236, 160))):
        box[heat > over] = color
    im.paste(Image.fromarray(box), (x0, top))


class Lights:
    """The light of a stage as (what is left of the picture, what is added to it), dithered."""

    def __init__(self) -> None:
        self.keep, self.add = np.ones((H, W, 1), np.float32), np.zeros((H, W, 3), np.float32)

    def shine(self, amount: np.ndarray, color: tuple, gain: float) -> None:
        m = (np.floor(np.clip(amount, 0, 1) * 4 + BAYER) / 4 * gain)[..., None]
        self.keep, self.add = self.keep * (1 - m), self.add * (1 - m) + np.array(color, np.float32) * m

    def beam(self, x0: float, x1: float, color: tuple, power: float, top: int = 22, gain: float = 0.42) -> None:
        down = np.clip((Y - top) / (147 - top), 0, 1)
        ray = np.clip(1 - np.abs(X - x0 - (x1 - x0) * down) / (3 + 30 * down), 0, 1)
        self.shine(ray * (Y > top) * (Y < 150) * (0.95 - 0.4 * down) * power, color, gain)
        self.shine((1 - ((X - x1) / 42) ** 2 - ((Y - 147) / 8) ** 2) * power * 1.2, color, gain * 0.86)

    def edges(self, color: tuple, gain: float = 0.55) -> None:
        self.shine((np.abs(X - 160) - 105) / 75, color, gain)


@functools.lru_cache(64)
def stage_lights(beams: tuple, edge: tuple | None, glows: tuple, level: int, swing: int) -> tuple[np.ndarray, np.ndarray]:
    lights = Lights()
    for i, (x0, x1, color) in enumerate(beams):
        lights.beam(x0, x1 + swing * (1, -1)[i % 2], color, level / 8, top=0)
    for x, y, r, color in glows:               # a fire, the sun
        lights.shine((1 - np.hypot(X - x, Y - y) / r) * (0.4 + level / 14), color, 0.34)
    if edge:
        lights.edges(edge)
    return lights.keep, lights.add


def expose(im: Image.Image, lights: tuple[np.ndarray, np.ndarray], glow: float) -> Image.Image:
    lit = (np.asarray(im, np.float32) * lights[0] + lights[1]) * glow
    return Image.fromarray(np.minimum(lit, 255).astype(np.uint8))


def canvas(color: tuple) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGB", (W, H), color)
    return im, ImageDraw.Draw(im)


def sky(stops: list[tuple[int, tuple]], base: int = H) -> Image.Image:
    """Colors from one height to the next, in dithered bands."""
    ys = [s[0] for s in stops]
    at = np.clip(np.round((Y + (BAYER - 0.5) * 9) / 5) * 5, 0, base)
    return Image.fromarray(np.stack([np.interp(at, ys, [s[1][i] for s in stops]) for i in range(3)], 2).astype(np.uint8))


def stars(seed: int, n: int, low: int) -> list[tuple[int, int, float]]:
    r = random.Random(seed)
    return [(r.randint(0, W - 1), r.randint(0, low), r.uniform(0, TAU)) for _ in range(n)]


def twinkle(d, p: Pose, those: list, color: tuple = (235, 235, 250)) -> None:
    for x, y, phase in those:
        v = 0.65 + 0.35 * math.sin(p.time * 1.3 + phase)
        d.point((x, y), tuple(int(c * v) for c in color))
