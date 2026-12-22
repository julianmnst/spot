"""Pictures made live from the music, the cover and the lyrics.

A scene draws light on a canvas (rows x cols x RGB, from 0 to 1; some scenes also say
which letter goes in each cell). `ink()` turns that into characters.
"""

import math
import random
import re
import zlib
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from rich.cells import cell_len

from spot import lounge, palette
from spot.big import FONTS
from spot.cover import ASCII_RAMP
from spot.sound import BANDS, Sound
from spot.textfit import wrap

INKS = ["ascii", "letters", "dots", "blocks"]
PIXELS = {"ascii": (1, 1), "letters": (1, 1), "dots": (4, 2), "blocks": (2, 1)}     # per cell: down, across

# name -> (least, usual, most)
KNOBS = {
    "speed": (0.1, 1.0, 3.0),
    "chaos": (0.0, 1.0, 3.0),
    "density": (0.2, 1.0, 3.0),
    "punch": (0.0, 1.0, 3.0),          # how hard the hits hit
    "trail": (0.0, 1.0, 3.0),
    "glow": (0.3, 1.5, 2.5),
    "color": (0.0, 1.0, 3.0),          # how much the colors wander
    "mirror": (0, 0, 2),               # no | left and right | also up and down
    "ink": (0, INKS.index("blocks"), len(INKS) - 1),
}
WHOLE = {"mirror", "ink"}


def defaults(scene: str = "") -> dict:
    usual = {k: v[1] for k, v in KNOBS.items()}
    if scene == "page":                # made of text: blocks would leave none
        usual["ink"] = INKS.index("ascii")
    return usual


def roll(names: list[str], now: str) -> tuple[str, dict]:
    """Random mode: another scene, with its ink and mirror."""
    scene = random.choice([n for n in names if n != now] or names)
    if scene == "lounge":              # a drawing: only blocks show it well, and a mirror cuts it
        return scene, {"mirror": 0, "ink": INKS.index("blocks")}
    ink_ = defaults(scene)["ink"] if scene == "page" else random.randrange(len(INKS))    # page: see defaults
    return scene, {"mirror": random.choices([0, 2, 1], [55, 30, 15])[0], "ink": ink_}


def nudge(knobs: dict, name: str, steps: int) -> None:
    least, _, most = KNOBS[name]
    size = 1 if name in WHOLE else 0.1
    value = min(most, max(least, knobs[name] + steps * size))
    knobs[name] = int(value) if name in WHOLE else round(value, 2)


def dump(knobs: dict, scene: str = "") -> str:
    usual = defaults(scene)
    return " ".join(f"{k}={v:g}" for k, v in knobs.items() if v != usual[k])


def parse(text, scene: str = "") -> dict:
    knobs = defaults(scene)
    for part in text.split() if isinstance(text, str) else []:
        name, _, value = part.partition("=")
        try:
            number = float(value)
        except ValueError:
            continue
        if name in KNOBS and math.isfinite(number):
            least, _, most = KNOBS[name]
            number = min(most, max(least, number))
            knobs[name] = int(number) if name in WHOLE else round(number, 2)
    return knobs


# ── What the scenes get ────────────────────────────────────────
def _rgb(h: str) -> np.ndarray:
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def gradient(image: Image.Image | None, pal: dict) -> np.ndarray:
    """256 colors that go around through the ones of the cover and back."""
    stops: list[tuple[float, float, float]] = []
    if image is not None:
        small = image.convert("RGB").resize((64, 64), Image.BOX).quantize(12, Image.MEDIANCUT).convert("RGB")
        for _, rgb in sorted(small.getcolors(4096), reverse=True):
            L, C, h = palette.to_oklch(rgb)
            if all(math.dist((L, C * math.cos(math.radians(h)), C * math.sin(math.radians(h))),
                             (a, b * math.cos(math.radians(c)), b * math.sin(math.radians(c)))) > 0.07
                   for a, b, c in stops):
                stops.append((L, C, h))
        stops = sorted(stops[:7], key=lambda s: (s[2], s[0]))
    # light enough to be seen on the dark background, and a bit more vivid than on the cover
    colors = [_rgb(palette.hex_color(min(0.92, max(0.52, L)), min(0.22, C * 1.25), h)) for L, C, h in stops]
    if len(colors) < 3:
        colors = [_rgb(pal[k]) for k in ("a1", "a2", "fg")] if not colors else colors + [_rgb(pal["a1"]), _rgb(pal["a2"])]
    ring = np.array(colors + colors[:1])
    at = np.linspace(0, len(colors), 256, endpoint=False)
    return np.stack([np.interp(at, np.arange(len(ring)), ring[:, i]) for i in range(3)], 1).astype(np.float32)


@dataclass
class World:
    """Everything a scene can react to."""
    sound: Sound = field(default_factory=Sound)
    knobs: dict = field(default_factory=defaults)
    cover: Image.Image | None = None
    colors: np.ndarray = field(default_factory=lambda: np.ones((256, 3), np.float32))
    seed: int = 0                   # of the song
    lines: list[str] = field(default_factory=list)      # lyrics
    active: int = -1                # the line being sung
    sung: float = 0.0               # how much of it
    title: str = ""
    artist: str = ""
    album: str = ""
    playing: bool = True
    position: float = 0.0           # seconds into the song

    @property
    def line(self) -> str:
        return self.lines[self.active] if 0 <= self.active < len(self.lines) else ""


def seed_of(text: str) -> int:
    return zlib.crc32(text.encode())


class Flow:
    """Currents: the curl of some waves, so they turn without piling up."""

    def __init__(self, seed: int) -> None:
        rng = np.random.default_rng(seed)
        angle = rng.uniform(0, 2 * math.pi, 6)
        freq = np.array([1.6, 2.3, 3.1, 4.4, 6.5, 9.0])
        self.kx, self.ky = (freq * np.cos(angle)).astype(np.float32), (freq * np.sin(angle)).astype(np.float32)
        self.phase = rng.uniform(0, 2 * math.pi, 6).astype(np.float32)
        self.drift = rng.uniform(0.15, 0.5, 6).astype(np.float32) * rng.choice([-1, 1], 6)

    def __call__(self, x: np.ndarray, y: np.ndarray, t: float, chaos: float) -> tuple[np.ndarray, np.ndarray]:
        amp = np.array([1, 0.8, 0.55, 0.5 * chaos, 0.4 * chaos, 0.3 * chaos], np.float32) * 0.4
        u, v = np.zeros_like(x), np.zeros_like(x)
        for i in range(6):
            if amp[i] < 0.01:
                continue
            c = np.cos(self.kx[i] * x + self.ky[i] * y + self.phase[i] + float(self.drift[i]) * t) * amp[i]
            u += c * self.ky[i] / 2.5
            v -= c * self.kx[i] / 2.5
        return u, v


class Scene:
    name = ""
    special = False                    # only for some songs: see fits()
    shade = 0.10                       # how much light goes behind the characters

    def __init__(self) -> None:
        self.t = 0.0
        self.shape = (0, 0)
        self.aspect = 1.0              # width / height of the canvas, as seen
        self.rng = np.random.default_rng(1)
        self.letters: np.ndarray | None = None      # code points, 0 where there is none
        self.flow = Flow(1)
        self._flow_of: tuple = ()
        self._kicks = self._snares = 0
        self.hit_kick = self.hit_snare = False
        self.hue = 0.0
        self.caption = ""              # plain text to show over it

    @classmethod
    def fits(cls, w: World) -> bool:
        """Some scenes are only for some songs."""
        return True

    def frame(self, w: World, rows: int, cols: int, down: int, across: int, dt: float) -> np.ndarray:
        shape = (rows * down, cols * across)
        if shape != self.shape:
            self.shape, self.aspect = shape, cols / (rows * 2)
            self.resized(w)
        s, k = w.sound, w.knobs
        self.hit_kick, self._kicks = s.kicks != self._kicks, s.kicks
        self.hit_snare, self._snares = s.snares != self._snares, s.snares
        self.t += dt * k["speed"] * (0.25 + 0.9 * s.energy + 0.5 * s.bass)
        self.hue += dt * k["color"] * (0.008 + 0.03 * s.energy + 0.05 * s.build)
        if (w.seed, s.section) != self._flow_of:         # another song or part: other currents
            self._flow_of = (w.seed, s.section)
            self.flow = Flow(w.seed + s.section * 7919)
            self.hue += 0.23 * k["color"]
        img = self.draw(w, dt)
        if k["mirror"]:
            half = img.shape[1] // 2
            img[:, -half:] = img[:, :half][:, ::-1]
            if k["mirror"] > 1:
                half = img.shape[0] // 2
                img[-half:] = img[:half][::-1]
        return img

    def color(self, w: World, tint: np.ndarray) -> np.ndarray:
        return w.colors[(((tint + self.hue) % 1.0) * 255.99).astype(np.int32)]

    def resized(self, w: World) -> None:
        pass

    def draw(self, w: World, dt: float) -> np.ndarray:
        raise NotImplementedError


def splat(shape: tuple[int, int], x: np.ndarray, y: np.ndarray, light: np.ndarray) -> np.ndarray:
    """Adds points (0..1 across the canvas) to an empty one."""
    h, w = shape
    cx, cy = (x * w).astype(np.int32), (y * h).astype(np.int32)
    ok = (cx >= 0) & (cx < w) & (cy >= 0) & (cy < h)
    at = cy[ok] * w + cx[ok]
    return np.stack([np.bincount(at, light[ok, i], h * w) for i in range(3)], 1).reshape(h, w, 3).astype(np.float32)


# ── Scenes ─────────────────────────────────────────────────────
class Currents(Scene):
    """Threads of smoke. Each one shines with its part of the spectrum, bass bends them,
    kicks send a wave through and hats make sparks."""
    name = "currents"

    def __init__(self) -> None:
        super().__init__()
        self.x = self.y = self.life = self.tint = np.zeros(0, np.float32)
        self.waves: list[list[float]] = []
        self.second = Flow(2)
        self.second_of: Flow | None = None

    def resized(self, w: World) -> None:
        h, c = self.shape
        self.gx, self.gy = np.meshgrid((np.arange(c, dtype=np.float32) + 0.5) / c - 0.5,
                                       (np.arange(h, dtype=np.float32) + 0.5) / h - 0.5)
        self.gx *= self.aspect
        self.trail = np.zeros((h, c, 3), np.float32)

    def draw(self, w: World, dt: float) -> np.ndarray:
        s, k = w.sound, w.knobs
        if self.second_of is not self.flow:
            self.second_of = self.flow
            self.second = Flow(w.seed + s.section * 7919 + 1)
        h, c = self.shape
        x, y = self.gx, self.gy
        if self.hit_kick:
            self.waves.append([self.rng.normal() * 0.25 * self.aspect, self.rng.normal() * 0.18, 0.0, 0.5 + 0.5 * s.bass + s.drop])
        self.waves = [r for r in self.waves if r[2] < 1.2][-5:]
        for r in self.waves:
            r[2] += dt * 1.7
            dx, dy = x - r[0], y - r[1]
            d = np.sqrt(dx * dx + dy * dy) + 0.02
            push = np.exp(-((d - r[2]) / 0.10) ** 2) * 0.09 * k["punch"] * r[3] * max(0.0, 1 - r[2] / 1.2) / d
            x, y = x - dx * push, y - dy * push
        warp = 0.16 + k["chaos"] * (0.16 + 0.14 * s.bass + 0.15 * s.build + 0.25 * s.drop)
        u, v = self.flow(x * 1.7, y * 1.7, self.t * 0.8, 0.4 * k["chaos"])
        qx, qy = x + u * warp, y + v * warp
        u2, v2 = self.second(qx * 1.7, qy * 1.7, self.t, k["chaos"] * (0.3 + 0.7 * s.high))
        phase = (qy + v2 * warp * 0.9) * (7 + 5 * k["density"]) * min(1.0, 0.25 + h / 60) + (qx + u2 * warp) * 2.0 + self.t * 0.7
        thread = np.floor(phase)
        across = np.abs(phase - thread - 0.5) * 2            # 0 in the middle of a thread
        band = (thread.astype(np.int32) * 7) % BANDS
        loud = s.spectrum[band]
        thin = 0.24 + 0.5 * loud * k["glow"]
        light = np.exp(-(across / thin) ** 2) * (0.20 + 1.0 * loud ** 0.9) + 0.06 * np.abs(u2)
        light *= k["glow"] * (0.75 + 0.35 * s.kick * k["punch"] + 0.4 * s.drop)
        light = np.minimum(light, 1.0)
        new = self.color(w, (thread * 0.061 + u * 0.06 * k["color"]).astype(np.float32)) * light[..., None]
        # what was there is carried away
        pace = k["speed"] * (0.06 + 0.35 * s.energy + 0.5 * s.drop) * dt
        at = (np.clip(((self.gy - v * pace + 0.5) * h).astype(np.int32), 0, h - 1),
              np.clip((((self.gx - u * pace) / self.aspect + 0.5) * c).astype(np.int32), 0, c - 1))
        old = self.trail[at] * math.exp(-dt / (0.03 + 0.22 * k["trail"]))
        self.trail = np.maximum(old, new)
        out = self.trail
        if w.playing and not s.quiet:
            out = self.sparks(w, dt, out)
        return np.clip(out, 0, 1)

    def sparks(self, w: World, dt: float, out: np.ndarray) -> np.ndarray:
        s, k = w.sound, w.knobs
        n = int((60 if s.hat > 0.9 else 0) * k["density"] + 300 * (s.drop > 0.95))
        if n:
            r = lambda: self.rng.random(n, np.float32)
            self.x, self.y = np.append(self.x, r())[-900:], np.append(self.y, r())[-900:]
            self.life, self.tint = np.append(self.life, 0.5 + r() / 2)[-900:], np.append(self.tint, r())[-900:]
        if not len(self.x):
            return out
        u, v = self.flow((self.x - 0.5) * self.aspect * 1.7, (self.y - 0.5) * 1.7, self.t, 1)
        self.x, self.y = self.x + u * dt * 0.5 / self.aspect, self.y + v * dt * 0.5
        self.life = self.life - dt * 1.6
        live = self.life > 0
        self.x, self.y, self.life, self.tint = self.x[live], self.y[live], self.life[live], self.tint[live]
        light = self.life * 0.9 * k["glow"]
        return out + splat(self.shape, self.x, self.y, self.color(w, self.tint * 0.2) * light[:, None])


class Cover(Scene):
    """The cover, turned to smoke by the music. It comes back together in the calm."""
    name = "cover"

    def resized(self, w: World) -> None:
        h, c = self.shape
        self.gx, self.gy = np.meshgrid((np.arange(c, dtype=np.float32) + 0.5) / c - 0.5,
                                       (np.arange(h, dtype=np.float32) + 0.5) / h - 0.5)
        self.gx *= self.aspect                           # units: the height of the canvas
        self.dx, self.dy = np.zeros(self.shape, np.float32), np.zeros(self.shape, np.float32)
        self.radius = np.sqrt(self.gx ** 2 + self.gy ** 2)
        self.ring = 9.0
        self.texture_of = None

    def _texture(self, w: World) -> np.ndarray:
        if self.texture_of is not None and self.texture_of[0] is w.cover:
            return self.texture
        self.texture_of = (w.cover,)
        size = int(min(320, max(48, self.shape[0] * 1.2)))
        if w.cover is None:                              # no cover: its colors
            y, x = np.mgrid[0:size, 0:size] / size
            self.texture = w.colors[(((x + y) / 2) * 255).astype(int)]
        else:
            px = np.asarray(w.cover.convert("RGB").resize((size, size), Image.LANCZOS), np.float32) / 255
            lum = px.max(2)                              # dark covers get some light
            low, high = np.percentile(lum, 3), np.percentile(lum, 97)
            gain = np.clip((lum - low) / max(0.15, high - low), 0.0, 1.0) ** 0.8
            self.texture = px / (lum[..., None] + 0.02) * gain[..., None]
        return self.texture

    def draw(self, w: World, dt: float) -> np.ndarray:
        s, k = w.sound, w.knobs
        tex = self._texture(w)
        u, v = self.flow(self.gx * 2.4, self.gy * 2.4, self.t, k["chaos"] * (0.2 + s.high + s.build))
        force = k["speed"] * (0.02 + 0.22 * s.energy * (1 - s.calm) + 0.4 * s.bass ** 2 * k["punch"] + 1.1 * s.drop) * (0.3 + 0.7 * k["chaos"])
        u, v = u * force * dt, v * force * dt
        # where the paint of each pixel was before this step
        h, c = self.shape
        fx = np.clip((self.gx - u) / self.aspect + 0.5, 0, 0.9999) * c
        fy = np.clip(self.gy - v + 0.5, 0, 0.9999) * h
        at = (fy.astype(np.int32), fx.astype(np.int32))
        back = math.exp(-dt * (0.35 + 1.6 * s.calm + (3 if not w.playing else 0)) / (0.25 + 0.75 * k["trail"]))
        self.dx, self.dy = (self.dx[at] - u) * back, (self.dy[at] - v) * back
        # a ring runs out of the center with every kick
        if self.hit_kick:
            self.ring = 0.0
        self.ring += dt * 1.9
        wave = np.exp(-((self.radius - self.ring) / 0.11) ** 2) * max(0.0, 1 - self.ring / 1.2) * 0.10 * k["punch"]
        zoom = 1 - 0.07 * s.bass * k["punch"] - 0.05 * s.kick * k["punch"]
        pull = zoom - wave / (self.radius + 0.1)
        px = (self.gx * pull + self.dx) * 0.98 + 0.5
        py = (self.gy * pull + self.dy) * 0.98 + 0.5
        if s.snare > 0.35:                               # bands of it slip
            rows = np.random.default_rng(int(s.snares)).normal(size=8)[np.arange(h) * 8 // h]
            px = px + (rows * 0.035 * s.snare * k["punch"])[:, None]
        size = len(tex)
        mx, my = np.abs((px + 1) % 2 - 1), np.abs((py + 1) % 2 - 1)      # mirrored beyond its edges
        out = tex[np.minimum((my * size).astype(np.int32), size - 1), np.minimum((mx * size).astype(np.int32), size - 1)]
        beyond = np.maximum(np.abs(px - 0.5), np.abs(py - 0.5)) - 0.5
        fade = np.clip(1 - np.maximum(beyond, 0) * (2.2 - 1.2 * min(1, s.energy + s.drop)), 0.10, 1)
        light = k["glow"] * (0.72 + 0.25 * s.level + 0.3 * s.kick * k["punch"])
        grain = 1 + (self.rng.random(self.shape, np.float32) - 0.5) * (0.1 + 0.7 * s.hat + 0.4 * s.high) * k["density"] * 0.6
        out = out * (fade * light * grain)[..., None]
        moved = np.sqrt(self.dx ** 2 + self.dy ** 2)     # the further from its place, the freer its color
        mix = np.clip(moved * 1.1 * k["color"], 0, 0.65)[..., None]
        return np.clip(out * (1 - mix) + self.color(w, moved + self.gy * 0.3) * out.max(2, keepdims=True) * mix, 0, 1)


class Words(Scene):
    """The line being sung, made of its own letters, over the currents."""
    name = "words"
    shade = 0.30
    FONT = "JetBrainsMonoNL-Bold.ttf"

    def __init__(self) -> None:
        super().__init__()
        self.back = Currents()
        self.x = np.zeros(0, np.float32)
        self.text: str | None = None
        self.since = 0.0

    def resized(self, w: World) -> None:
        self.text = None

    @staticmethod
    def drawable(text: str) -> bool:
        """Latin, Greek and Cyrillic are in the font."""
        return all(ord(ch) < 0x530 or 0x1E00 <= ord(ch) < 0x2070 for ch in text)

    def _aim(self, text: str) -> None:
        """Where the pieces of this text go."""
        h, c = self.shape
        rows_seen, cols_seen = 100.0, 100.0 * self.aspect
        best = None
        words = text.split() or [""]
        for per_row in range(max(map(len, words)), max(len(text), 1) + 1):
            lines = wrap(text, per_row) or [text]
            wide = max(map(len, lines))
            size = min(cols_seen * 0.94 / (wide * 0.6), rows_seen * 0.86 / (len(lines) * 1.15), rows_seen * 0.5)
            if best is None or size > best[0] + 0.01:
                best = (size, lines)
        size, lines = best
        up = max(1.0, 2 * max(h / rows_seen, c / cols_seen))      # drawn finer, then made small
        font = ImageFont.truetype(str(FONTS / self.FONT), max(6, int(size * up)))
        adv, tall = font.getlength("M"), size * up * 1.15
        W, H = int(cols_seen * up), int(rows_seen * up)
        owner = Image.new("I", (W, H), 0)
        mask = Image.new("L", (W, H), 0)
        ink, who = ImageDraw.Draw(mask), ImageDraw.Draw(owner)
        chars = []
        top = (H - tall * len(lines)) / 2
        for r, line in enumerate(lines):
            left = (W - adv * len(line)) / 2
            for i, ch in enumerate(line):
                chars.append(ch)
                if ch.strip():
                    ink.text((left + i * adv, top + r * tall), ch, 255, font)
                    who.rectangle((left + i * adv, top + r * tall, left + (i + 1) * adv, top + (r + 1) * tall), len(chars))
        m = np.asarray(mask.resize((c, h), Image.BOX), np.float32) / 255
        o = np.asarray(owner.resize((c, h), Image.NEAREST), np.int32)
        lit = np.argwhere((m > 0.33) & (o > 0))
        lit = lit[np.argsort(o[lit[:, 0], lit[:, 1]], kind="stable")] if len(lit) else lit
        n = len(lit)
        old = len(self.x)
        hx = ((lit[:, 1] + 0.5) / c).astype(np.float32)
        hy = ((lit[:, 0] + 0.5) / h).astype(np.float32)
        if n and old:                                    # the old letters become the new ones
            take = (np.arange(n) * old // n)
            self.x, self.y, self.vx, self.vy = self.x[take], self.y[take], self.vx[take], self.vy[take]
        elif n:
            self.x, self.y = self.rng.random(n, np.float32), self.rng.random(n, np.float32)
            self.vx = self.vy = np.zeros(n, np.float32)
            self.vx, self.vy = self.vx.copy(), self.vy.copy()
        if n:
            self.hx, self.hy = hx, hy
            self.bright = m[lit[:, 0], lit[:, 1]]
            index = o[lit[:, 0], lit[:, 1]] - 1
            self.place = (index / max(1, len(chars))).astype(np.float32)
            self.code = np.array([ord(ch) for ch in chars], np.int32)[index]
            self.lag = self.rng.random(n, np.float32)
        self.has_text = n > 0

    def draw(self, w: World, dt: float) -> np.ndarray:
        s, k = w.sound, w.knobs
        text = w.line.strip()
        if w.active < 0:
            text = w.title                               # nothing sung yet, or no lyrics
        self.caption = "" if self.drawable(text) else text
        if self.caption:
            text = ""
        if text != self.text:
            self.text, self.since = text, 0.0
            self.has_text = False
            if text:
                self._aim(text)
        self.since += dt
        rows, cols = self.shape
        self.back.flow, self.back.hue, self.back.t = self.flow, self.hue, self.t
        self.back.hit_kick = self.hit_kick
        if self.back.shape != self.shape:
            self.back.shape, self.back.aspect = self.shape, self.aspect
            self.back.resized(w)
        img = self.back.draw(w, dt) * (0.24 if self.has_text else 0.8)
        self.letters = np.zeros(self.shape, np.int32)
        if not len(self.x):
            return img
        dt2 = min(dt, 0.05)
        if self.has_text:
            # quickly to their place, so the line can be read as it is sung
            pull = (26 + 60 * np.minimum(1, self.since * 2.5)) * (0.55 + 0.9 * self.lag)
            ax, ay = (self.hx - self.x) * pull * 4, (self.hy - self.y) * pull * 4
            drag = 13.0
        else:
            u, v = self.flow(self.x * self.aspect * 2.2, self.y * 2.2, self.t, k["chaos"])
            ax, ay = u * (0.5 + 2 * s.energy) / self.aspect, v * (0.5 + 2 * s.energy)
            drag = 2.0
        if self.hit_kick:
            dx, dy = self.x - 0.5, self.y - 0.5
            f = k["punch"] * (0.15 + 0.35 * s.bass + 2.0 * s.drop)
            n = len(self.x)
            self.vx += dx * f * 1.5 + self.rng.normal(size=n).astype(np.float32) * 0.07 * f * k["chaos"] / self.aspect
            self.vy += dy * f * 1.5 + self.rng.normal(size=n).astype(np.float32) * 0.10 * f * k["chaos"]
        if self.hit_snare:                               # rows slip to the sides
            slip = np.random.default_rng(int(s.snares)).normal(size=12)[np.clip((self.y * 12).astype(int), 0, 11)]
            self.vx += (slip * 0.32 * k["punch"]).astype(np.float32) / self.aspect
        self.vx = (self.vx + ax * dt2) * math.exp(-drag * dt2)
        self.vy = (self.vy + ay * dt2) * math.exp(-drag * dt2)
        self.x, self.y = self.x + self.vx * dt2, self.y + self.vy * dt2
        sung = self.place <= w.sung + 0.02
        shown_x, shown_y = self.x, self.y
        if self.has_text:                                # nearly there is there: whole letters
            near = (np.abs(self.x - self.hx) * cols < 1.2) & (np.abs(self.y - self.hy) * rows < 0.9)
            shown_x, shown_y = np.where(near, self.hx, self.x), np.where(near, self.hy, self.y)
        light = np.where(sung, 1.0, 0.62) * (0.6 + 0.4 * self.bright) * (0.85 + 0.3 * s.kick) * k["glow"]
        if not self.has_text:
            light = light * max(0.0, 0.6 - self.since * 0.12)
        tint = self.color(w, np.where(sung, 0.0, 0.45) + self.place * 0.18)
        tint = tint + (1 - tint) * np.where(sung, 0.35, 0.0)[:, None]
        col = (tint * light[:, None]).astype(np.float32)
        cx, cy = (shown_x * cols).astype(np.int32), (shown_y * rows).astype(np.int32)
        ok = (cx >= 0) & (cx < cols) & (cy >= 0) & (cy < rows)
        if self.has_text or self.since < 5:
            img[cy[ok], cx[ok]] = np.maximum(img[cy[ok], cx[ok]] * 0.3, col[ok])
            self.letters[cy[ok], cx[ok]] = self.code[ok]
        return np.clip(img, 0, 1)


class Page(Scene):
    """All the lyrics as a page. The sound lights it up; the line being sung stays lit."""
    name = "page"

    def __init__(self) -> None:
        super().__init__()
        self.page_of: tuple = ()
        self.scroll = 0.0
        self.rings: list[list[float]] = []

    def _layout(self, w: World, cols: int, rows: int) -> None:
        source = [l.strip() for l in w.lines if l.strip()] or [w.title or "spot"]
        self.owner_of = [i for i, l in enumerate(w.lines) if l.strip()] or [-2]
        text, owner = [], []
        for i, l in zip(self.owner_of, source):
            for ch in l + "  ":
                wide = cell_len(ch)
                text += [ord(ch) if ch.isprintable() and wide else 32, -1][:max(1, wide)]
                owner += [i] * max(1, wide)
        if len(text) < cols * rows:                      # fill the page
            times = cols * rows // len(text) + 1
            text, owner = text * times, owner * times
        height = len(text) // cols
        self.chars = np.array(text[:height * cols], np.int32).reshape(height, cols)
        self.chars[:, 0][self.chars[:, 0] == -1] = 32        # cut in two by the edge
        if cols > 1:
            for row in self.chars:
                if row[-1] > 0x10FF and cell_len(chr(row[-1])) == 2:
                    row[-1] = 32
        self.owners = np.array(owner[:height * cols], np.int32).reshape(height, cols)
        self.row_of = {}
        for row in range(height - 1, -1, -1):
            for i in self.owners[row]:
                self.row_of[int(i)] = row

    def draw(self, w: World, dt: float) -> np.ndarray:
        s, k = w.sound, w.knobs
        h, c = self.shape
        key = (tuple(w.lines), w.title, self.shape)
        if key != self.page_of:
            self.page_of, self.scroll = key, 0.0
            self._layout(w, c, h)
        height = len(self.chars)
        row = self.row_of.get(w.active)
        target = float(self.scroll if row is None else row - h // 2)
        self.scroll += (target - self.scroll) * min(1, dt * 3)
        rows = (np.arange(h) + int(round(self.scroll))) % height
        chars, owners = self.chars[rows], self.owners[rows]
        y, x = np.mgrid[0:h, 0:c].astype(np.float32)
        x, y = x / c * self.aspect, y / h
        u, v = self.flow(x * 2.4, y * 2.4, self.t, k["chaos"] * (0.3 + s.high))
        field_ = np.abs(u) + np.abs(v)
        light = 0.07 + 0.20 * np.clip(field_, 0, 2) ** 2 * (0.15 + s.mid + 0.5 * s.energy) * k["density"]
        # a band of the spectrum for each column
        band = np.abs(np.linspace(-1, 1, c)) * (BANDS - 1)
        tall = np.interp(band, np.arange(BANDS), s.spectrum)
        light = light + np.clip(tall[None, :] * 0.55 - np.abs(y - 0.5), 0, 1) * 0.9
        if self.hit_kick:
            self.rings.append([self.rng.uniform(0.15, 0.85) * self.aspect, self.rng.uniform(0.2, 0.8), 0.0, 0.6 + 0.5 * s.bass])
        self.rings = [r for r in self.rings if r[2] < 1.6][-8:]
        for r in self.rings:
            r[2] += dt * 1.1 * k["speed"]
            d = np.sqrt((x - r[0]) ** 2 + (y - r[1]) ** 2)
            thick = 0.05 + 0.05 * k["trail"]
            light = light + np.exp(-((d - r[2]) / thick) ** 2) * r[3] * max(0.0, 1 - r[2] / 1.5) * k["punch"]
        light = light + (self.rng.random(self.shape, np.float32) < 0.03 * s.hat) * 0.8
        out = self.color(w, (field_ * 0.12 + y * 0.35).astype(np.float32)) * np.clip(light * k["glow"], 0, 0.8)[..., None]
        singing = (owners == w.active) & (chars != 32)
        if w.active >= 0 and singing.any():
            near = np.abs(y - 0.5) < 0.5
            out[singing & near] = (w.colors[int(self.hue * 255) % 256] * 0.25 + 0.75) * (0.9 + 0.1 * s.kick)
        self.letters = chars
        return np.clip(out, 0, 1)


class Lounge(Scene):
    """A band plays the song in a hotel lounge on the moon: only for the album it comes from.
    Everybody follows the live sound, and a camera cuts from one to another."""
    name = "lounge"
    special = True
    FPS = 20                           # pixel art moves in steps (and the rest of spot needs the time)
    ARTIST, ALBUM = "arctic monkeys", "tranquility base hotel"
    # also when they come from a single, a live album or a compilation
    TITLES = {"star treatment", "one point perspective", "american sports", "tranquility base hotel & casino",
              "tranquility base hotel + casino", "golden trunks", "four out of five",
              "the world's first ever monster truck front flip", "science fiction", "she looks like fun", "batphone",
              "the ultracheese", "anyways"}
    # name -> the middle of the shot
    SHOTS = {"room": (160, 80), "singer": (72, 112), "drums": (160, 96), "guitars": (232, 116), "window": (200, 62)}

    def __init__(self) -> None:
        super().__init__()
        self.pose = lounge.Pose()
        self.shot, self.since, self.length = "room", 0.0, 7.0
        self.wait = 0.0
        self.picture: Image.Image | None = None
        self.section = 0
        self.dark = 0.0                # the sign is off for this long

    @classmethod
    def fits(cls, w: World) -> bool:
        if cls.ARTIST not in w.artist.casefold():
            return False
        title = re.split(r" - | \(", w.title.casefold().replace("’", "'"))[0].strip()
        return cls.ALBUM in w.album.casefold() or title in cls.TITLES

    def _cut(self, w: World, dt: float) -> None:
        """Another shot, on a hit, when this one has lasted enough or the music changes."""
        s, chaos = w.sound, w.knobs["chaos"]
        self.since += dt * chaos * w.playing
        changed, self.section = s.section != self.section, s.section
        if not (changed and self.since > 2 or self.since > self.length and (self.hit_kick or self.since > self.length + 2)):
            return
        odds = {"room": 2 + 4 * s.drop, "singer": 4 if w.line else 2, "drums": 1 + 2 * s.energy, "guitars": 2,
                "window": 0.4 + 1.5 * s.calm}
        odds.pop(self.shot)
        names = list(odds)
        p = np.array([odds[n] for n in names])
        self.shot = names[int(self.rng.choice(len(names), p=p / p.sum()))]
        self.since, self.length = 0.0, float(self.rng.uniform(5, 10))

    def _act(self, w: World, dt: float) -> None:
        s, k, p = w.sound, w.knobs, self.pose
        punch = k["punch"]
        if self.hit_kick:
            p.beats += 1
        if self.hit_kick and s.kicks % 4 == 0:
            p.chord += 1
        if w.playing:
            p.time += dt * k["speed"]
            p.sway += dt * k["speed"] * (s.bpm or 90) / 60 / 4       # there and back in a bar
        p.kick, p.snare, p.hat = (min(1.0, v * punch) for v in (s.kick, s.snare, s.hat))
        p.keys, p.level, p.bass = s.mid, s.level, s.bass
        p.strum = 0.5 + 0.5 * math.sin(p.time * 9) * min(1.0, s.mid * 1.5)
        p.pluck = s.bass
        words = bool(w.line.strip()) and w.sung < 0.95 and w.playing
        p.sing = words and math.sin(w.position * 17) + math.sin(w.position * 7.3) > -0.4
        if s.drop > 0.95:
            self.dark = 0.5
        self.dark = max(0.0, self.dark - dt)
        p.lit = not self.dark or int(self.dark * 16) % 2 == 0
        p.light = 0.45 + 0.25 * s.energy + 0.3 * p.kick
        p.glow = k["glow"] / KNOBS["glow"][1]

    def _view(self, h: int, c: int) -> tuple[int, int, int, int]:
        """What the camera sees. Close shots are cut so that a pixel of the drawing is whole pixels here."""
        seen = max(h, round(c / self.aspect))            # ascii cells are twice as tall
        most = min(lounge.H, lounge.W / self.aspect)
        tall = most if self.shot == "room" else min(most, max(56, seen / max(1, round(seen / 90))))
        wide = min(lounge.W, max(1, round(tall * self.aspect)))
        tall = max(1, round(tall))
        x, y = self.SHOTS[self.shot]
        x += round(6 * math.sin(self.pose.time * 0.25))              # it drifts
        if self.shot == "room" and wide < 200:           # a narrow pane: look from side to side
            x = 160 + round((160 - wide / 2) * math.sin(self.pose.time * 0.3))
        left = min(lounge.W - wide, max(0, x - wide // 2))
        top = min(lounge.H - tall, max(0, y - tall // 2))
        return left, top, left + wide, top + tall

    def draw(self, w: World, dt: float) -> np.ndarray:
        self._cut(w, dt)
        self._act(w, dt)
        self.wait -= dt
        if self.picture is None or self.wait <= 0:
            self.wait = max(0.0, self.wait + 1 / self.FPS)
            self.picture = lounge.paint(self.pose)
        h, c = self.shape
        seen = self.picture.resize((c, h), Image.BOX, box=self._view(h, c))
        return np.asarray(seen, np.float32) / 255


SCENES = [Words, Cover, Currents, Page, Lounge]


# ── Characters ─────────────────────────────────────────────────
_RAMP = np.array([ord(c) for c in ASCII_RAMP], np.int32)
_BRAILLE = np.array([[0x01, 0x08], [0x02, 0x10], [0x04, 0x20], [0x40, 0x80]], np.int32)
_BAYER = np.array([[0, 4], [6, 2], [1, 5], [7, 3]], np.float32) / 8 + 1 / 16


def pack(rgb: np.ndarray) -> np.ndarray:
    """Colors as 0xRRGGBB, in few steps so that neighbors can share theirs."""
    q = (np.clip(rgb, 0, 1) * 15 + 0.5).astype(np.int32) * 17
    return q[..., 0] << 16 | q[..., 1] << 8 | q[..., 2]


def ink(img: np.ndarray, style: str, bg: np.ndarray, letters: np.ndarray | None = None,
        text: str = "", shade: float = 0.10) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(code points, colors, background colors), a cell each."""
    if style == "blocks":
        shown = bg + (1 - bg) * img
        top, bottom = pack(shown[0::2]), pack(shown[1::2])
        return np.full(top.shape, ord("▀"), np.int32), top, bottom
    if style == "dots":
        h, w = img.shape[0] // 4, img.shape[1] // 2
        cells = img.reshape(h, 4, w, 2, 3)
        lum = cells.max(4)
        on = lum > _BAYER[None, :, None, :] * 0.8 + 0.04
        chars = 0x2800 + (on * _BRAILLE[None, :, None, :]).sum((1, 3))
        mean = cells.max((1, 3))
        light = mean.max(2, keepdims=True)
        color = mean / (light + 1e-3) * (0.45 + 0.55 * light)
        return np.where(chars == 0x2800, 32, chars), pack(color), np.full((h, w), pack(bg), np.int32)
    lum = img.max(2)
    light = lum[..., None]
    color = img / (light + 1e-3) * (0.22 + 0.78 * light ** 0.8)
    color = np.maximum(color, bg)
    if style == "letters" and text.strip():
        stream = np.array([ord(c) for c in "".join(text.split()) if cell_len(c) == 1 and c.isprintable()] or [42], np.int32)
        h, w = lum.shape
        at = (np.arange(w)[None, :] + np.arange(h)[:, None] * 7) % len(stream)
        chars = np.where(lum > 0.08, stream[at], 32)
    else:
        chars = _RAMP[np.clip((lum ** 0.85 * len(_RAMP)).astype(np.int32), 0, len(_RAMP) - 1)]
    if letters is not None:
        chars = np.where(letters != 0, letters, chars)
    return chars, pack(color), pack(bg + img * np.where((letters != 0)[..., None], shade, 0.08)
                                     if letters is not None else bg + img * 0.10)
