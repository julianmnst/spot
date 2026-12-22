"""A band in a lounge on the moon, in pixel art: 320 x 180, drawn again for every frame.

`paint()` only draws; what everybody is doing comes in a `Pose` (the scene in visuals.py
fills it from the sound).
"""

import functools
import math
import random
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

W, H = 320, 180
TAU = math.tau
EARTH_STEPS = 240

BLACK = (18, 12, 16)
WOOD = [(58, 30, 22), (72, 38, 26), (88, 48, 30), (104, 60, 36)]
CREAM, GOLD, AMBER, RUST = (240, 218, 172), (226, 160, 62), (255, 200, 104), (168, 74, 36)
SKIN, SKIN_DARK, HAIR = (222, 164, 122), (178, 116, 84), (44, 26, 22)
TAN, TAN_DARK, WINE = (190, 146, 96), (146, 104, 68), (120, 38, 36)
METAL, SHADOW, NIGHT = (130, 120, 110), (56, 26, 22), (10, 10, 24)
WINDOW = (62, 30, 258, 100)
LAMPS = (45, 157, 274)

GLYPHS = {
    "T": "11111 00100 00100 00100 00100 00100 00100", "R": "11110 10001 10001 11110 10100 10010 10001",
    "A": "01110 10001 10001 11111 10001 10001 10001", "N": "10001 11001 10101 10101 10011 10001 10001",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "U": "10001 10001 10001 10001 10001 10001 01110",
    "I": "111 010 010 010 010 010 111", "L": "10000 10000 10000 10000 10000 10000 11111",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "B": "11110 10001 10001 11110 10001 10001 11110",
    "S": "01111 10000 10000 01110 00001 00001 11110", "E": "11111 10000 10000 11110 10000 10000 11111",
    " ": "000 000 000 000 000 000 000",
}
SIGN = "TRANQUILITY BASE"


@dataclass
class Pose:
    """What everybody is doing. From 0 to 1, but for the ones that say otherwise."""
    time: float = 0.0          # seconds of music: reels, Earth, smoke
    sway: float = 0.0          # turns
    kick: float = 0.0
    snare: float = 0.0
    hat: float = 0.0
    sing: bool = False
    keys: float = 0.0          # how hard the piano is played
    strum: float = 0.0
    pluck: float = 0.0
    chord: int = 0             # where on the neck the hands are
    level: float = 0.0         # the needles of the tape machine
    bass: float = 0.0
    beats: int = 0             # the bulbs of the sign run with them
    lit: bool = True           # the sign
    light: float = 0.6
    glow: float = 1.0          # 1: as drawn


# ── What does not move ─────────────────────────────────────────
_BAYER = np.tile(np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16, (H // 4, W // 4))
_Y, _X = np.mgrid[0:H, 0:W].astype(np.float32)
_rng = random.Random(9)
_STARS = [(_rng.randint(63, 257), _rng.randint(31, 80), _rng.uniform(0, TAU), _rng.uniform(0.6, 2)) for _ in range(75)]
_CRATERS = [(_rng.randint(66, 250), _rng.randint(86, 98), _rng.randint(2, 7)) for _ in range(16)]


@functools.cache
def _room() -> tuple[Image.Image, Image.Image]:
    """The room, and the shape of its window."""
    im = Image.new("RGB", (W, H), WOOD[1])
    d, r = ImageDraw.Draw(im), random.Random(4)
    for x in range(0, W, 16):
        d.rectangle((x, 0, x + 15, 122), WOOD[r.choice((0, 1, 1))])
        d.line((x, 0, x, 122), BLACK)
        for _ in range(6):
            gx, gy = x + r.randint(2, 13), r.randint(0, 105)
            d.line((gx, gy, gx, gy + r.randint(5, 18)), WOOD[r.choice((0, 1, 2))])
    x0, y0, x1, y1 = WINDOW
    d.rounded_rectangle((x0 - 5, y0 - 5, x1 + 5, y1 + 5), 12, WOOD[3])
    d.rounded_rectangle((x0 - 3, y0 - 3, x1 + 3, y1 + 3), 11, GOLD)
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).rounded_rectangle(WINDOW, 9, 255)
    d.rectangle((0, 122, W, H), (92, 44, 28))                 # the stage
    d.rectangle((0, 122, W, 123), GOLD)
    for i in range(-30, 31):
        d.line((160 + i * 9, 124, 160 + i * 17, 158), (70, 32, 24))
    for y in (129, 137, 147):
        d.line((0, y, W, y), (78, 36, 25))
    d.rectangle((0, 158, W, 160), GOLD)
    d.rectangle((0, 161, W, H), (40, 18, 20))
    for x in range(-2, W, 12):
        d.polygon([(x, 164), (x + 6, 161), (x + 12, 164), (x + 12, 170), (x + 6, 173), (x, 170)], outline=(84, 36, 28))
    return im, mask


@functools.cache
def _moon() -> tuple[Image.Image, Image.Image]:
    """The ground outside, and where it is."""
    im, mask = Image.new("RGB", (W, H), NIGHT), Image.new("L", (W, H))
    d = ImageDraw.Draw(im)
    top = [(x, int(84 + 3 * math.sin(x * 0.045) + 2 * math.sin(x * 0.13 + 1))) for x in range(60, 261)]
    ground = top + [(260, 102), (60, 102)]
    d.polygon(ground, (150, 142, 136))
    d.line(top, (204, 194, 180))
    for x, y, r in _CRATERS:
        d.ellipse((x - r, y - r // 3, x + r, y + r // 3), (112, 104, 104))
        d.arc((x - r, y - r // 3, x + r, y + r // 3 + 1), 0, 180, (196, 186, 174))
    dome = ((88, 80, 104, 86), (88, 72, 104, 88))
    d.rectangle(dome[0], (196, 188, 176))
    d.pieslice(dome[1], 180, 360, (214, 204, 188))
    for i in range(3):
        d.point((91 + i * 5, 82), AMBER)
    m = ImageDraw.Draw(mask)
    m.polygon(ground, 255)
    m.rectangle(dome[0], 255)
    m.pieslice(dome[1], 180, 360, 255)
    return im, mask


@functools.lru_cache(EARTH_STEPS)
def _earth(step: int) -> Image.Image:
    """31 x 31, with transparency."""
    R, turn = 15, TAU * step / EARTH_STEPS
    dy, dx = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    inside = dx * dx + dy * dy <= R * R
    u = np.arcsin(np.clip(dx / np.sqrt(np.maximum(R * R - dy * dy, 1)), -1, 1))
    land = np.sin(2 * u + dy * 0.32 - turn) + 0.7 * np.sin(3 * u - dy * 0.5 - turn) + 0.3 * np.sin(dy * 0.9)
    cloud = np.sin(4 * u + dy * 1.1 - turn) + np.cos(dy * 0.7)
    c = np.where((land > 0.65)[..., None], (92, 140, 82), (48, 104, 168))
    c = np.where((cloud > 1.25)[..., None], (226, 232, 232), c)
    night = (dx * 0.7 + dy * 0.5) / R + _BAYER[:31, :31] * 0.5 > 0.62
    c = np.where(night[..., None], c * 0.32, c)
    return Image.fromarray(np.dstack([c, inside * 255]).astype(np.uint8), "RGBA")


@functools.lru_cache(40)
def _lights(level: int, swing: int) -> tuple[np.ndarray, np.ndarray]:
    """The light of the room as (what is left of the picture, what is added to it)."""
    keep, add = np.ones((H, W, 1), np.float32), np.zeros((H, W, 3), np.float32)

    def shine(amount: np.ndarray, color: tuple, gain: float) -> None:
        nonlocal keep, add
        m = (np.floor(np.clip(amount, 0, 1) * 4 + _BAYER) / 4 * gain)[..., None]       # dithered, in few steps
        keep, add = keep * (1 - m), add * (1 - m) + np.array(color, np.float32) * m

    power = level / 8
    down = np.clip((_Y - 22) / 125, 0, 1)
    for i, (x0, x1, color) in enumerate(((95, 58, AMBER), (160, 160, (255, 150, 90)), (225, 232, AMBER))):
        x1 += swing * (1, -1, 1)[i]
        beam = np.clip(1 - np.abs(_X - x0 - (x1 - x0) * down) / (3 + 30 * down), 0, 1)
        shine(beam * (_Y > 22) * (_Y < 150) * (0.95 - 0.4 * down) * power, color, 0.42)
        shine((1 - ((_X - x1) / 42) ** 2 - ((_Y - 147) / 8) ** 2) * power * 1.2, color, 0.36)
    shine((np.abs(_X - 160) - 105) / 75, (14, 8, 14), 0.55)
    for x in LAMPS:
        shine((1 - np.hypot(_X - x, (_Y - 166) * 1.3) / 24) * 0.7, AMBER, 0.3)
    return keep, add


# ── The band ───────────────────────────────────────────────────
def _head(d, x: float, y: float, hair: tuple, style: str, right: bool = True) -> None:
    """9 x 11; x, y: its top left corner."""
    d.rectangle((x + 1, y + 1, x + 8, y + 9), SKIN)
    d.rectangle((x + 3, y + 10, x + 6, y + 12), SKIN_DARK)
    side = x + 1 if right else x + 7
    d.line((side, y + 3, side, y + 9), SKIN_DARK)
    eyes = (x + 4, x + 7) if right else (x + 2, x + 5)
    for e in eyes:
        d.point((e, y + 5), BLACK)
    d.point((eyes[1] + 1 if right else eyes[0] - 1, y + 6), SKIN_DARK)
    d.rectangle((x + 1, y - 1, x + 8, y + 2), hair)
    d.line((x + 2, y - 2, x + 7, y - 2), hair)
    if style == "long":
        d.rectangle((x - 1, y, x + 1, y + 11), hair)
        d.line((x + 2, y, x + 6, y - 1), (92, 56, 40))
        d.line((x + 5, y + 7, x + 7, y + 7), (120, 78, 58))
        d.line((x + 5, y + 8, x + 7, y + 8), (150, 70, 60))
        d.rectangle((x + 5, y + 9, x + 7, y + 10), hair)
    elif style == "beard":
        d.rectangle((x + 1, y + 7, x + 8, y + 10), hair)
        d.line((x + 4, y + 8, x + 6, y + 8), (160, 84, 66))
    else:
        d.line((x + 4, y + 8, x + 6, y + 8), (150, 70, 60))
        d.line((x, y, x, y + 4), hair)
        d.line((x + 9, y, x + 9, y + 4), hair)


def _limb(d, points: list, color: tuple, width: int = 3) -> None:
    d.line(points, color, width, joint="curve")
    for x, y in points[1:-1]:
        d.ellipse((x - 1, y - 1, x + 1, y + 1), color)


def _hand(d, x: float, y: float) -> None:
    d.rectangle((x - 1, y - 1, x + 2, y + 2), SKIN)


def _drummer(d, p: Pose) -> None:
    d.rectangle((122, 112, 198, 124), (62, 28, 26))
    d.rectangle((122, 112, 198, 113), GOLD)
    x, y = 155, 70 + round(p.kick * 1.4)
    d.rectangle((x - 3, y + 12, x + 12, y + 32), WINE)
    d.polygon([(x + 2, y + 12), (x + 7, y + 12), (x + 5, y + 19)], CREAM)
    _head(d, x, y, (58, 36, 26), "short")
    left, right = 90 - (1 - p.hat) * 6, 97 - (1 - p.snare) * 9         # up until they hit
    _limb(d, [(x - 3, y + 15), (x - 10, y + 22), (x - 14, left)], WINE)
    d.line((x - 14, left, x - 23, 92 - (1 - p.hat) * 9), CREAM)
    _limb(d, [(x + 12, y + 15), (x + 19, y + 23), (x + 18, right)], WINE)
    d.line((x + 18, right, x + 10, 99 - (1 - p.snare) * 9), CREAM)
    for hx, hy in ((x - 14, left), (x + 18, right)):
        d.rectangle((hx - 1, hy - 1, hx + 1, hy + 1), SKIN)
    d.line((131, 95, 131, 112), METAL)
    d.line((189, 82, 189, 112), METAL)
    shut = round(p.hat)
    d.line((123, 94 + shut, 139, 94 + shut), GOLD)
    d.line((123, 96, 139, 96), RUST)
    ring = math.sin(p.time * 30) * 2.2 * p.snare
    d.line((180, 82 - ring, 198, 80 + ring), GOLD, 2)
    for a in (143, 166):
        d.rectangle((a, 95, a + 13, 104), RUST)
        d.rectangle((a, 95, a + 13, 96), CREAM)
        d.line((a, 104, a + 13, 104), GOLD)
    k = round(p.kick * 1.4)
    d.ellipse((147 - k, 97 - k, 174 + k, 123), GOLD)
    d.ellipse((149 - k, 99 - k, 172 + k, 121), CREAM)
    d.ellipse((155, 105, 166, 116), AMBER if k else RUST)
    d.ellipse((158, 108, 163, 113), AMBER)
    d.rectangle((180, 101, 194, 115), RUST)
    d.rectangle((180, 101, 194, 102), CREAM)


def _player(d, p: Pose, x: int, look: tuple, suit: tuple, dark: tuple, shirt: tuple, wood: tuple, bass: bool) -> None:
    """Standing, with a guitar or a bass."""
    X, y = x + round(1.6 * math.sin(TAU * p.sway + bass)), 88 + round(p.kick * 0.9)
    d.ellipse((x - 13, 146, x + 15, 150), SHADOW)
    for side, color in ((-4, dark), (4, suit)):
        d.line([(X + side, y + 31), (x + side * 1.5, 146)], color, 6)
        d.rectangle((x + side * 1.5 - 3, 146, x + side * 1.5 + 4, 148), BLACK)
    d.polygon([(X - 8, y + 13), (X + 8, y + 13), (X + 7, y + 34), (X - 7, y + 34)], suit)
    d.line((X - 7, y + 15, X - 6, y + 33), dark, 2)
    d.polygon([(X - 3, y + 12), (X + 3, y + 12), (X, y + 21)], shirt)
    d.line((X - 4, y + 12, X, y + 22), dark)
    d.line((X + 4, y + 12, X, y + 22), dark)
    _head(d, X - 5, y + round(p.snare if bass else p.kick), *look, right=False)
    gx, gy, neck = X - 4, y + 27, 30 if bass else 26
    d.line((X - 7, y + 13, X + 8, y + 24), BLACK)
    d.ellipse((gx - 9, gy - 5, gx + 3, gy + 7), wood)
    d.ellipse((gx - 1, gy - 6, gx + 8, gy + 4), wood)
    d.arc((gx - 9, gy - 5, gx + 3, gy + 7), 60, 200, BLACK)
    d.line((gx + 3, gy - 1, gx + neck, gy - 13), (206, 158, 100), 2)
    d.rectangle((gx + neck - 1, gy - 15, gx + neck + 4, gy - 13), wood)
    d.line((gx - 6, gy + 2, gx + neck, gy - 14), CREAM)
    d.rectangle((gx, gy - 2, gx + 2, gy + 2), BLACK)
    pick = round(3 * p.pluck - 1 if bass else 5 * p.strum - 2)
    _limb(d, [(X - 8, y + 15), (X - 13, y + 24), (gx, gy + pick)], suit, 4)
    _hand(d, gx, gy + pick)
    at = (0.55, 0.68, 0.6, 0.78)[(p.chord + bass) % 4]
    hx, hy = gx + neck * at, gy - 13 * at
    _limb(d, [(X + 8, y + 15), (X + 13, y + 24), (hx, hy + 2)], suit, 4)
    _hand(d, hx, hy)


def _singer(d, p: Pose) -> None:
    """At the grand piano, with the microphone, a drink and a cigarette."""
    d.ellipse((36, 146, 136, 152), SHADOW)
    d.rectangle((40, 129, 57, 132), WINE)
    d.line((43, 133, 41, 148), BLACK, 2)
    d.line((54, 133, 56, 148), BLACK, 2)
    x, y = 44 + round(1.6 * math.sin(TAU * p.sway)), 90
    d.line([(50, 128), (66, 129), (67, 147)], TAN_DARK, 6)
    d.rectangle((64, 146, 73, 148), BLACK)
    d.polygon([(x - 2, y + 14), (x + 10, y + 13), (x + 13, y + 25), (57, 131), (43, 131), (x - 4, y + 24)], TAN)
    d.line([(x - 2, y + 15), (x - 3, y + 25), (44, 130)], TAN_DARK, 2)
    d.polygon([(x + 5, y + 12), (x + 10, y + 13), (x + 10, y + 24)], CREAM)
    d.line((x + 5, y + 13, x + 10, y + 25), TAN_DARK)
    top = y + round(p.kick * 0.9)
    _head(d, x + 1, top, HAIR, "long")
    if p.sing:
        d.rectangle((x + 7, top + 8, x + 8, top + 9), (90, 30, 32))
    body, edge = (30, 20, 26), (92, 62, 58)
    d.polygon([(84, 117), (124, 117), (132, 90), (126, 88)], body)
    d.line((84, 117, 126, 88), edge)
    d.line((112, 117, 119, 97), GOLD)
    d.polygon([(72, 117), (130, 117), (136, 121), (136, 129), (72, 129)], body)
    d.line((72, 117, 130, 117), edge)
    d.line((74, 127, 135, 127), (60, 38, 40))
    d.rectangle((67, 120, 78, 122), CREAM)
    d.rectangle((66, 123, 79, 126), body)
    for i in range(68, 79, 3):
        d.point((i, 120), BLACK)
    for leg in (79, 127):
        d.rectangle((leg, 130, leg + 2, 146), body)
        d.rectangle((leg, 147, leg + 2, 148), GOLD)
    d.line((102, 130, 102, 143), body)
    d.line((99, 143, 105, 143), GOLD)
    hx = 71 + round(2 * math.sin(p.time * 5) * min(1, p.keys * 2))
    hy = 118 - round(2 * p.keys * abs(math.sin(p.time * 9)))
    _limb(d, [(x + 5, y + 17), (x + 9, y + 29), (hx - 1, hy)], TAN, 4)
    d.rectangle((hx - 1, hy - 1, hx + 3, hy + 1), SKIN)
    d.line([(88, 148), (88, 92), (62, 100)], (150, 140, 130))
    d.rectangle((59, 99, 62, 101), CREAM)
    d.line((84, 149, 93, 149), BLACK)
    d.rectangle((108, 112, 113, 116), (200, 120, 50))
    d.line((108, 111, 108, 116), CREAM)
    d.line((113, 111, 113, 116), CREAM)
    d.line((100, 116, 106, 116), CREAM)
    d.point((106, 115), (255, 110, 50) if p.time % 1.6 < 1 else RUST)
    for i in range(26):
        q = i / 26
        sx = round(106 + q * 5 * math.sin(q * 9 - p.time * 2))
        if _BAYER[i % 4, sx % 4] > q * 0.8:
            d.point((sx, 114 - i), (150, 126, 116))


def _tape(d, p: Pose) -> None:
    d.rectangle((10, 128, 40, 150), WOOD[0])
    d.rectangle((10, 128, 40, 129), WOOD[3])
    d.rectangle((9, 98, 41, 127), (176, 164, 148))
    d.rectangle((9, 98, 41, 99), CREAM)
    d.rectangle((12, 118, 38, 125), (70, 62, 62))
    for x in (17, 33):
        d.ellipse((x - 7, 101, x + 7, 115), (70, 48, 44))
        d.ellipse((x - 6, 102, x + 6, 114), (206, 194, 174))
        for k in range(3):
            a = p.time * 3 + TAU * k / 3
            d.line((x, 108, x + 5 * math.cos(a), 108 + 5 * math.sin(a)), (70, 48, 44), 2)
        d.point((x, 108), GOLD)
    d.line((12, 115, 38, 115), (90, 50, 40))
    for x, value in ((14, p.level), (27, p.bass)):
        d.rectangle((x, 119, x + 9, 124), AMBER)
        a = math.pi * (0.8 - 0.6 * value)
        d.line((x + 4, 124, x + 4 + 4 * math.cos(a), 124 - 4 * math.sin(a)), BLACK)


def _model(d, p: Pose) -> None:
    """The hotel, small, turning on its stand."""
    cx = 301
    d.rectangle((cx - 14, 130, cx + 14, 150), WOOD[0])
    d.rectangle((cx - 16, 128, cx + 16, 130), GOLD)
    for r, base, tall in ((17, 125, 3), (12, 118, 3), (15, 110, 3), (9, 102, 4), (4, 94, 6)):
        at = [(cx + r * math.cos(p.time * 0.25 + k * TAU / 6), r * 0.3 * math.sin(p.time * 0.25 + k * TAU / 6)) for k in range(6)]
        for (ax, ay), (bx, by) in zip(at, at[1:] + at[:1]):
            if ay + by > 0:
                lit = 0.62 - 0.38 * (ax + bx - 2 * cx) / (2 * r)
                d.polygon([(ax, base + ay), (bx, base + by), (bx, base + by - tall), (ax, base + ay - tall)],
                          tuple(int(c * lit) for c in (214, 176, 124)))
        d.polygon([(x, base - tall + y) for x, y in at], CREAM, TAN)
        if r > 4:
            d.line((cx, base - tall - 1, cx, base - tall - 4), TAN_DARK, 3)


# ── All of it ──────────────────────────────────────────────────
def _outside(p: Pose) -> Image.Image:
    im = Image.new("RGB", (W, H), NIGHT)
    d = ImageDraw.Draw(im)
    for x, y, phase, pace in _STARS:
        v = int(165 + 70 * math.sin(p.time * pace + phase))
        d.point((x, y), (v, v, min(255, v + 15)))
    earth = _earth(int(p.time * 4) % EARTH_STEPS)
    im.paste(earth, (196, 38), earth)
    q = p.time / 30 % 1                                       # a satellite goes by
    x, y = int(50 + q * 220), int(62 - 22 * math.sin(math.pi * q))
    d.line((x - 4, y, x + 4, y), (110, 130, 170))
    d.rectangle((x - 1, y - 1, x + 1, y + 1), CREAM)
    if p.time % 1.5 < 0.25:
        d.point((x, y - 2), (255, 70, 50))
    ground, where = _moon()
    im.paste(ground, (0, 0), where)
    return im


def _sign(d, p: Pose) -> None:
    glyphs = [GLYPHS[c].split() for c in SIGN]
    wide = sum(len(g[0]) + 2 for g in glyphs) - 2
    left = (W - wide) // 2
    d.rounded_rectangle((left - 10, 3, left + wide + 9, 20), 4, (74, 22, 26), GOLD)
    for off, color in ((1, (110, 40, 30)), (0, AMBER if p.lit else RUST)):
        x = left + off
        for g in glyphs:
            d.point([(x + i, 8 + off + j) for j, row in enumerate(g) for i, bit in enumerate(row) if bit == "1"], color)
            x += len(g[0]) + 2
    bulbs = [(x, 3) for x in range(left - 6, left + wide + 8, 5)] + [(x, 20) for x in range(left + wide + 4, left - 10, -5)]
    for i, at in enumerate(bulbs):
        d.point(at, (255, 246, 206) if (i + p.beats) % 3 == 0 else RUST)


def _front(d, p: Pose) -> None:
    """The audience, and the lamps on the tables."""
    dark = (16, 9, 14)
    for i, x in enumerate((22, 70, 118, 196, 248, 300)):
        y = 161 + round(0.8 * math.sin(TAU * p.sway * 2 + i * 1.3))
        d.ellipse((x - 6, y, x + 6, y + 14), dark)
        d.rounded_rectangle((x - 13, y + 12, x + 13, 190), 6, dark)
        d.arc((x - 6, y, x + 6, y + 14), 200, 330, (150, 80, 46))
    for x in LAMPS:
        d.ellipse((x - 19, 174, x + 19, 184), dark)
        d.line((x, 168, x, 176), GOLD)
        d.polygon([(x - 4, 160), (x + 4, 160), (x + 8, 169), (x - 8, 169)], (236, 130, 56))
        d.polygon([(x - 2, 161), (x + 2, 161), (x + 4, 168), (x - 4, 168)], AMBER)
        d.line([(x + 10, 169), (x + 13, 173), (x + 16, 169), (x + 10, 169)], CREAM)
        d.line((x + 13, 173, x + 13, 177), CREAM)


def paint(p: Pose) -> Image.Image:
    room, window = _room()
    im = room.copy()
    im.paste(_outside(p), (0, 0), window)
    d = ImageDraw.Draw(im)
    for x in (127, 193):
        d.line((x, 30, x, 100), GOLD)
    _sign(d, p)
    for edge, inwards in ((0, 1), (W - 1, -1)):               # curtains
        for i in range(24):
            fold = math.sin(i * 0.95 + 0.5 * math.sin(p.time * 0.8))
            x = edge + inwards * i
            d.line((x, 0, x, int(96 - i * 2.6)), ((82, 20, 26), (112, 30, 32), (142, 44, 38))[int((fold + 1) * 1.49)])
        d.line((edge, 97, edge + inwards * 24, 35), GOLD)
    _drummer(d, p)
    _tape(d, p)
    _model(d, p)
    _player(d, p, 207, ((70, 44, 30), "beard"), (70, 84, 92), (48, 58, 68), CREAM, (176, 48, 36), bass=False)
    _player(d, p, 248, ((34, 24, 24), "short"), (132, 84, 44), (96, 58, 34), (60, 40, 40), (224, 190, 120), bass=True)
    _singer(d, p)
    _front(d, p)
    keep, add = _lights(round(min(1.0, max(0.0, p.light)) * 8), round(4 * math.sin(p.time * 0.7)))
    lit = (np.asarray(im, np.float32) * keep + add) * p.glow
    return Image.fromarray(np.minimum(lit, 255).astype(np.uint8))
