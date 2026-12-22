"""A lounge on the moon: the stage of Tranquility Base Hotel & Casino."""

import functools
import math
import random

import numpy as np
from PIL import Image, ImageDraw

from spot.band import (AMBER, BAYER, BLACK, CREAM, GOLD, RUST, SKIN, TAU, H, Lights, Look, Pose, W, X, Y, drummer,
                       expose, head, limb, player, text_width, write)

EARTH_STEPS = 240

WOOD = [(58, 30, 22), (72, 38, 26), (88, 48, 30), (104, 60, 36)]
TAN, TAN_DARK, WINE = (190, 146, 96), (146, 104, 68), (120, 38, 36)
SHADOW, NIGHT = (56, 26, 22), (10, 10, 24)
WINDOW = (62, 30, 258, 100)
LAMPS = (45, 157, 274)

SIGN = "TRANQUILITY BASE"
SINGER = Look((44, 26, 22), "long")
DRUMS = Look((58, 36, 26), top=WINE)
GUITAR = Look((70, 44, 30), "beard", (70, 84, 92), (48, 58, 68))
BASS = Look(top=(132, 84, 44), dark=(96, 58, 34), shirt=(60, 40, 40))


# ── What does not move ─────────────────────────────────────────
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
    night = (dx * 0.7 + dy * 0.5) / R + BAYER[:31, :31] * 0.5 > 0.62
    c = np.where(night[..., None], c * 0.32, c)
    return Image.fromarray(np.dstack([c, inside * 255]).astype(np.uint8), "RGBA")


@functools.lru_cache(40)
def _lights(level: int, swing: int) -> tuple[np.ndarray, np.ndarray]:
    lights = Lights()
    for i, (x0, x1, color) in enumerate(((95, 58, AMBER), (160, 160, (255, 150, 90)), (225, 232, AMBER))):
        lights.beam(x0, x1 + swing * (1, -1, 1)[i], color, level / 8)
    lights.edges((14, 8, 14))
    for x in LAMPS:
        lights.shine((1 - np.hypot(X - x, (Y - 166) * 1.3) / 24) * 0.7, AMBER, 0.3)
    return lights.keep, lights.add


# ── The band ───────────────────────────────────────────────────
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
    head(d, x + 1, top, SINGER, sing=p.sing)
    d.rectangle((x + 6, top + 9, x + 8, top + 10), SINGER.hair)        # a goatee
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
    limb(d, [(x + 5, y + 17), (x + 9, y + 29), (hx - 1, hy)], TAN, 4)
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
        if BAYER[i % 4, sx % 4] > q * 0.8:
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
    wide = text_width(SIGN)
    left = (W - wide) // 2
    d.rounded_rectangle((left - 10, 3, left + wide + 9, 20), 4, (74, 22, 26), GOLD)
    write(d, left + 1, 9, SIGN, (110, 40, 30))
    write(d, left, 8, SIGN, AMBER if p.lit else RUST)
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
    drummer(d, p, DRUMS)
    _tape(d, p)
    _model(d, p)
    player(d, p, 207, GUITAR)
    player(d, p, 248, BASS, "bass", (224, 190, 120))
    _singer(d, p)
    _front(d, p)
    return expose(im, _lights(round(min(1.0, max(0.0, p.light)) * 8), round(4 * math.sin(p.time * 0.7))), p.glow)
