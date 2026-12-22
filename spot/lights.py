"""The lights of a stage and what holds them: smoke, beams, lamps, curtains, trusses. For gigs.py."""

import functools
import math
from typing import Callable

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from spot.band import BAYER, H, W, X, drummer, head, limb


# ── Light ──────────────────────────────────────────────────────
HY, HX = np.mgrid[0:H:2, 0:W:2].astype(np.float32)


@functools.lru_cache(500)
def _ray(x, y, angle, wide, long):
    """A beam from a lamp; angle in degrees, 0 straight down."""
    a = math.radians(angle)
    dx, dy = HX - x, HY - y
    along, off = dx * math.sin(a) + dy * math.cos(a), dx * math.cos(a) - dy * math.sin(a)
    half = 1.4 + np.maximum(along, 0) * wide
    return np.clip(1 - np.abs(off) / half, 0, 1) * (along > 0) * np.clip(1 - along / long, 0, 1) ** 0.7


@functools.lru_cache(100)
def _blob(x, y, rx, ry):
    return np.clip(1 - np.hypot((HX - x) / rx, (HY - y) / ry), 0, 1) ** 1.4


@functools.lru_cache(40)
def _dot(r):
    n = int(r / 2) + 1
    y, x = np.mgrid[-n:n + 1, -n:n + 1] * 2
    return (np.clip(1 - np.hypot(x, y) / r, 0, 1) ** 1.6).astype(np.float32)


class Haze:
    """Light in the smoke, added to what is behind it. Kept at half the size: its dither hides that."""

    def __init__(self) -> None:
        self.a = np.zeros((3, H // 2, W // 2), np.float32)

    def _add(self, shape: np.ndarray, color: tuple, power: float) -> None:
        for layer, c in zip(self.a, color):
            if c:
                layer += shape * (c * power)

    def beam(self, x, y, angle, color, power=0.6, wide=0.13, long=170) -> None:
        self._add(_ray(x, y, round(angle), wide, long), color, power)

    def cloud(self, x, y, rx, ry, color, power=0.6) -> None:
        self._add(_blob(x, y, rx, ry), color, power)

    def lamps(self, at, r, color, power=0.6) -> None:
        k = _dot(r)
        n = len(k) // 2
        k = k * (np.array(color, np.float32) * power)[:, None, None]
        for x, y in at:
            x, y = int(x) // 2, int(y) // 2
            y0, y1, x0, x1 = max(0, y - n), min(H // 2, y + n + 1), max(0, x - n), min(W // 2, x + n + 1)
            if y0 < y1 and x0 < x1:
                self.a[:, y0:y1, x0:x1] += k[:, y0 - y + n:y1 - y + n, x0 - x + n:x1 - x + n]

    def over(self, im: Image.Image, glow: float = 1.0) -> Image.Image:
        light = np.clip(self.a * (glow * 7 / 255), 0, 7).repeat(2, 1).repeat(2, 2)
        light = np.minimum(np.floor(light + BAYER), 7).astype(np.uint8)
        light = Image.fromarray((light * 36).clip(0, 252).transpose(1, 2, 0).astype(np.uint8))
        return ImageChops.screen(im, light)


def lit(im: Image.Image, people: Callable, tint: tuple, rim: tuple | None = None) -> Image.Image:
    """Draws people in the light there is: tint multiplies them, rim edges them from behind and above."""
    new = im.copy()
    people(ImageDraw.Draw(new), new)
    box = ImageChops.difference(im, new).getbbox()
    if not box:
        return new
    b = np.array(new.crop(box))
    m = (np.asarray(im.crop(box)) != b).any(2)
    who = np.minimum(b[m] * np.array(tint, np.float32), 255)
    if rim:
        edge, side = m.copy(), m.copy()
        edge[1:] &= ~m[:-1]
        side[:, 1:] &= ~m[:, :-1]
        for e, k in ((edge, 0.75), (side, 0.35)):
            e = e[m]
            who[e] = who[e] * (1 - k) + np.array(rim, np.float32) * k
    b[m] = who.astype(np.uint8)
    new.paste(Image.fromarray(b), box[:2])
    return new


def par(d, x, y, r, color, on=1.0, ring=(70, 70, 78)):
    d.ellipse((x - r, y - r, x + r, y + r), (20, 20, 24), ring)
    if on > 0.08:
        c = tuple(int(v * on) for v in color)
        d.ellipse((x - r + 1, y - r + 1, x + r - 1, y + r - 1), c)
        if on > 0.55 and r > 1:
            d.rectangle((x - r // 2, y - r // 2, x + r // 2 - (r < 3), y + r // 2 - (r < 3)), tuple(int(v + (255 - v) * 0.75) for v in c))


def truss(d, x0, y, x1, color=(58, 58, 66)):
    d.line((x0, y, x1, y), color)
    d.line((x0, y + 5, x1, y + 5), color)
    for x in range(x0, x1, 6):
        d.line((x, y, x + 3, y + 5), color)
        d.line((x + 3, y + 5, x + 6, y), color)


def floor(d, top=(34, 32, 38), edge=(60, 58, 66), line=(26, 24, 30), y=122):
    d.rectangle((0, y, W, 158), top)
    for i in range(-30, 31):
        d.line((160 + i * 9, y + 1, 160 + i * 17, 158), line)
    d.line((0, y, W, y), edge)
    d.rectangle((0, 159, W, H), (6, 5, 8))


def monitors(d, at=(66, 128, 196, 250), c=(16, 15, 18)):
    for x in at:
        d.polygon([(x - 11, 160), (x - 8, 151), (x + 8, 151), (x + 11, 160)], c)
        d.line((x - 8, 151, x + 8, 151), (64, 62, 70))


def raised(im, p, dress, up, **kw):
    """The drummer, on something higher."""
    layer = Image.new("RGBA", (W, H))
    drummer(ImageDraw.Draw(layer), p, dress, **kw)
    layer = layer.crop((0, 0, W, 113))
    im.paste(layer, (0, -up), layer)


def keyboard(d, p, x, dress, right=True):
    """Somebody behind a keyboard, further back."""
    f = 1 if right else -1
    y = 86 + round(p.kick * 0.8)
    d.rectangle((x - 6, y + 12, x + 6, y + 34), dress.top)
    d.polygon([(x - 2, y + 12), (x + 3, y + 12), (x, y + 18)], dress.shirt or dress.top)
    head(d, x - 5, y, dress, right)
    d.rectangle((x - 5 + 6 * f, y + 23, x + 19 + (6 * f if right else -26), y + 26), (30, 28, 34))
    h = round(1.5 * math.sin(p.time * 9))
    limb(d, [(x, y + 16), (x + 5 * f, y + 21), (x + 10 * f + h, y + 22)], dress.top)
    d.line((x + 2 * f, y + 27, x + 14 * f, y + 44), (90, 90, 96))
    d.line((x + 14 * f, y + 27, x + 2 * f, y + 44), (90, 90, 96))


def bolt(d, x, y, color, s=1.0):
    d.polygon([(x + 5 * s, y), (x, y + 9 * s), (x + 4 * s, y + 9 * s), (x + 1 * s, y + 18 * s), (x + 9 * s, y + 6 * s), (x + 5 * s, y + 6 * s), (x + 8 * s, y)], color)


def drape(color, folds=0.42, top=0, base=122, seed=0.0):
    """A curtain in pleats, as an array."""
    f = 0.62 + 0.38 * np.sin(X * folds + np.sin(X * 0.07 + seed) * 2) + (BAYER - 0.5) * 0.12
    f = np.round(np.clip(f, 0.2, 1) * 5) / 5
    return (np.array(color, np.float32) * f[..., None]).astype(np.uint8)
