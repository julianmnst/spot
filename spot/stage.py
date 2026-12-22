"""The pane where the visuals play."""

import math
import random
import time

import numpy as np
from rich.cells import cell_len
from rich.color import Color
from rich.segment import Segment
from rich.style import Style
from textual.binding import Binding
from textual.strip import Strip
from textual.widget import Widget

from spot import reel, visuals
from spot.sound import Analyzer
from spot.visuals import INKS, KNOBS, SCENES, World

FPS = 30
BUSY = 0.6                 # most of the time that drawing may take: the keys come first


class Stage(Widget, can_focus=True):
    BINDINGS = [
        Binding("right", "move(1)", show=False),
        Binding("left", "move(-1)", show=False),
        Binding("down", "choose(1)", show=False),
        Binding("up", "choose(-1)", show=False),
        Binding("e", "knobs", show=False),
        Binding("d", "mode", show=False),
        Binding("z", "shuffle", show=False),
        Binding("backspace", "reset", show=False),
    ]

    def __init__(self, listener, **kw) -> None:
        super().__init__(**kw)
        self.listener = listener
        self.analyzer = Analyzer()
        self.world = World()
        self.scenes = [cls() for cls in SCENES]
        self.index = 0
        self.knobs = {s.name: visuals.defaults(s.name) for s in self.scenes}
        self.random = False                    # every song, another scene, ink and mirror
        self.luck: dict = {}                   # ink and mirror, in random mode
        self.fixed = 0                         # the scene of the fixed mode
        self.special = False                   # songs with a scene of their own get it, in the fixed mode
        self.song: int | None = None           # what they were picked for
        self.panel = False
        self.chosen = 0
        self.message, self.message_until = "", 0.0
        self.background = np.zeros(3, np.float32)
        self.on_change = lambda: None          # the settings have to be saved
        self.refresh_world = lambda world: None
        self._strips: list[Strip] = []
        self._styles: dict[tuple[int, int, bool], Style] = {}
        self._timer = None
        self._last = 0.0
        self._free_at = 0.0
        self.told = False                      # that the music cannot be heard
        self._colors_of: tuple = ()
        self.cost = 0.0
        self.showing = False                   # the pane is on screen
        self.reel: reel.Reel | None = None     # a video being recorded
        self.on_reel = lambda r: None          # it is over

    @property
    def scene(self) -> visuals.Scene:
        return self.scenes[self.index]

    # ── Settings ───────────────────────────────────────────────
    def load(self, saved: dict) -> None:
        names = [s.name for s in self.scenes]
        if saved.get("visual") in [s.name for s in self.scenes if not s.special]:
            self.fixed = names.index(saved["visual"])
        self.special = saved.get("visual_special") is True
        was, self.random = self.random, saved.get("visual_random") is True
        if not self.random:
            self.index = self.home()
        elif not was:
            self.song = None                   # the next frame picks
        for name in names:
            self.knobs[name] = visuals.parse(saved.get(f"visual_{name}"), name)

    def saved(self) -> dict:
        return {"visual": self.scenes[self.fixed].name, "visual_random": self.random,
                "visual_special": self.special,
                **{f"visual_{n}": visuals.dump(k, n) for n, k in self.knobs.items()}}

    def effective(self) -> dict:
        """The knobs in use."""
        knobs = self.knobs[self.scene.name]
        return {**knobs, **self.luck} if self.random else knobs

    def fitting(self) -> list[int]:
        """The scenes this song can have."""
        return [i for i, s in enumerate(self.scenes) if s.fits(self.world)]

    def home(self) -> int:
        """The scene of the fixed mode, for this song."""
        own = [i for i in self.fitting() if self.scenes[i].special]
        return own[0] if own and self.special else self.fixed

    def keep(self) -> None:
        """The scene showing is the one of the fixed mode from now on."""
        if self.scene.special:
            self.special = True
        else:
            self.fixed = self.index
            if any(self.scenes[i].special for i in self.fitting()):
                self.special = False           # it was there to choose, and it was not

    def roll(self) -> None:
        names = [self.scenes[i].name for i in self.fitting()]
        name, self.luck = visuals.roll(names, self.scene.name)
        self.index = [s.name for s in self.scenes].index(name)

    def settle(self) -> None:
        """Another song may need another scene."""
        w = self.world
        if not self.random:
            self.index = self.home()
        elif self.song is None or w.title and w.seed != self.song:
            self.song = w.seed if w.title else 0
            self.roll()

    # ── Running ────────────────────────────────────────────────
    def play(self) -> None:
        """The pane is showing."""
        if not self.showing:
            self.showing = True
            self._run()
            self.say(f"{self.scene.label(self.world)}   ←/→ scenes   e knobs   d fixed/random   ? help   esc leave", 4)

    def stop(self) -> None:
        """The pane is hidden; a video being recorded goes on."""
        self.showing = False
        if self.reel is None:
            self._halt()

    def _run(self) -> None:
        if self._timer is None:
            self.analyzer = Analyzer()
            self.listener.start()
            self._last = time.monotonic()
            self._free_at, self.told = 0.0, False
            self._timer = self.set_interval(1 / FPS, self.tick)

    def _halt(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
            self.listener.stop()

    # ── Videos and pictures to share ───────────────────────────
    def story(self, seconds: float | None) -> reel.Story:
        """The visuals in the shape of a story, already going. Recorded unless seconds is 0."""
        w = self.world
        self.refresh_world(w)
        self.settle()
        w.knobs = self.effective()
        r = reel.Story(self.scene, w, self.background, seconds)
        if seconds != 0:
            self.record(r)
        return r

    def record(self, r: reel.Reel) -> None:
        self.end_reel()
        self.reel = r
        self._run()

    def end_reel(self) -> None:
        r, self.reel = self.reel, None
        if r is not None:
            if not self.showing:
                self._halt()
            self.on_reel(r)

    def set_look(self, image, pal: dict, vivid: bool) -> None:
        key = (image if vivid else None, pal["bg"], pal["a1"], pal["a2"])
        if key != self._colors_of:
            self._colors_of = key
            self.background = visuals._rgb(pal["bg"]) * 0.55       # darker than the app, so light stands out
            self.world.colors = visuals.gradient(key[0], pal)
        self.world.cover = image

    def tick(self) -> None:
        now = time.monotonic()
        rows, cols = self.size.height, self.size.width
        visible = self.showing and self.display and rows >= 2 and cols >= 4
        if now < self._free_at or not (visible or self.reel):
            return
        dt = min(0.1, now - self._last)
        self._last = now
        w = self.world
        self.refresh_world(w)
        heard = self.listener.take()
        if self.reel is not None:
            self.reel.sound.append(heard)
        w.sound = self.analyzer.feed(heard, dt)
        self.settle()
        if self.listener.problem and not self.told:
            self.told = True
            self.say(self.listener.problem, 10)
        w.knobs = self.effective()
        if visible:
            self.draw(rows, cols, dt)
        if self.reel is not None:
            self.reel.add(w, dt)
            if self.reel.done:
                self.end_reel()
        took = time.monotonic() - now
        self.cost += (took - self.cost) * 0.1
        self._free_at = now + took / BUSY
        if visible:
            self.refresh()

    def draw(self, rows: int, cols: int, dt: float) -> None:
        chars, fg, bg = reel.cells(self.scene, self.world, rows, cols, dt, self.background)
        chars = chars.copy()
        if self.scene.caption:
            self._write(chars, fg, bg, rows // 2, None, self.scene.caption, 0xFFFFFF)
        if self.panel:
            self._draw_panel(chars, fg, bg)
        elif time.monotonic() < self.message_until:
            self._write(chars, fg, bg, rows - 1, 1, self.message, 0xFFFFFF)
        self._strips = self._to_strips(chars, fg, bg)

    def _to_strips(self, chars: np.ndarray, fg: np.ndarray, bg: np.ndarray) -> list[Strip]:
        cols = chars.shape[1]
        fg = np.where(chars == 32, bg, fg)                  # unseen: one color less
        key = fg.astype(np.int64) << 24 | bg
        change = np.ones(chars.shape, bool)
        change[:, 1:] = key[:, 1:] != key[:, :-1]
        strips = []
        for y in range(len(chars)):
            at = np.flatnonzero(change[y]).tolist()
            keys = key[y, at].tolist()
            line = chars[y].tolist()
            at.append(cols)
            segments = []
            for i, k in enumerate(keys):
                text = "".join([chr(c) for c in line[at[i]:at[i + 1]] if c > 0])
                segments.append(Segment(text, self._style(k)))
            strips.append(Strip(segments, cols))
        return strips

    def _style(self, key: int) -> Style:
        style = self._styles.get(key)
        if style is None:
            if len(self._styles) > 40000:
                self._styles.clear()
            f, b = key >> 24, key & 0xFFFFFF
            style = self._styles[key] = Style(color=Color.from_rgb(f >> 16, f >> 8 & 255, f & 255),
                                              bgcolor=Color.from_rgb(b >> 16, b >> 8 & 255, b & 255))
        return style

    def render_line(self, y: int) -> Strip:
        if y < len(self._strips) and self._strips[y].cell_length == self.size.width:
            return self._strips[y]
        return Strip.blank(self.size.width, self.rich_style)

    # ── Words over the picture ─────────────────────────────────
    def say(self, text: str, seconds: float = 2) -> None:
        self.message, self.message_until = f" {text} ", time.monotonic() + seconds

    def _write(self, chars, fg, bg, row: int, left: int | None, text: str, color: int) -> None:
        rows, cols = chars.shape
        left = max(0, (cols - cell_len(text)) // 2) if left is None else left
        if not 0 <= row < rows:
            return
        x = left
        for ch in text:
            wide = cell_len(ch)
            if not wide or x + wide > cols:
                continue
            chars[row, x] = ord(ch)
            chars[row, x + 1:x + wide] = -1
            x += wide
        if x < cols and chars[row, x] == -1:               # half of a wide letter was left
            chars[row, x] = 32
        fg[row, left:x] = color
        bg[row, left:x] = int(visuals.pack(self.background))

    def _draw_panel(self, chars, fg, bg) -> None:
        w = self.world
        accent = int(visuals.pack(w.colors[0] * 0.6 + 0.4))
        lines = [(f" {self.scene.label(w)} · {'random' if self.random else 'fixed'} mode (d)", accent)]
        for i, (name, (least, _, most)) in enumerate(KNOBS.items()):
            value = w.knobs[name]
            if name == "ink":
                shown = INKS[value]
            elif name == "mirror":
                shown = ["no", "sides", "four"][value]
            else:
                full = round((value - least) / (most - least) * 12)
                shown = "━" * full + "─" * (12 - full) + f" {value:.1f}"
            lines.append((f" {'▸' if i == self.chosen else ' '} {name:<8} {shown}", 0xFFFFFF if i == self.chosen else 0xAAAAAA))
        s = w.sound
        meter = lambda v: "▁▂▃▄▅▆▇█"[min(7, int(v * 8))]
        heard = "no sound" if s.quiet else (f"bass {meter(s.bass)} mid {meter(s.mid)} high {meter(s.high)} "
                                            f"kick {meter(s.kick)} drop {meter(s.drop)} {s.bpm:3.0f} bpm")
        lines += [(" " + heard, accent), (" ↑↓ choose  ←→ change  z shuffle  ⌫ reset  e close", 0xAAAAAA)]
        if self.listener.problem:
            lines.append((" " + self.listener.problem, 0xFFCC88))
        top = max(0, chars.shape[0] - len(lines))
        for i, (text, color) in enumerate(lines):
            self._write(chars, fg, bg, top + i, 0, text.ljust(54), color)

    # ── Keys ───────────────────────────────────────────────────
    def changed(self) -> None:
        self.on_change()

    def action_move(self, step: int) -> None:
        if self.panel:
            name = list(KNOBS)[self.chosen]
            lucky = self.random and name in self.luck        # only until the next song
            visuals.nudge(self.luck if lucky else self.knobs[self.scene.name], name, step)
        else:
            there = self.fitting()
            self.index = there[(there.index(self.index) + step) % len(there)] if self.index in there else self.home()
            if not self.random:
                self.keep()
            self.say(self.scene.label(self.world))
        self.changed()

    def action_choose(self, step: int) -> None:
        if not self.panel:
            self.panel = True
        else:
            self.chosen = (self.chosen + step) % len(KNOBS)

    def action_knobs(self) -> None:
        self.panel = not self.panel

    def action_mode(self) -> None:
        self.random = not self.random
        if self.random:
            self.song = self.world.seed
            self.roll()
            self.say("random: every song, another scene, ink and mirror", 4)
        else:
            self.index = self.home()
            self.say(f"fixed: {self.scene.label(self.world)}, as you left it, for every song", 4)
        self.changed()

    def action_shuffle(self) -> None:
        if self.random:
            self.roll()
            self.say(self.scene.label(self.world))
            return
        knobs = self.knobs[self.scene.name]
        for name, (least, usual, most) in KNOBS.items():
            if name in ("ink", "mirror"):
                continue
            knobs[name] = round(min(most, max(least, usual * math.exp(random.gauss(0, 0.5)))), 1)
        knobs["mirror"] = random.choice([0, 0, 0, 1, 2]) if self.scene.name in ("currents", "cover") else 0
        self.say("shuffled")
        self.changed()

    def action_reset(self) -> None:
        self.knobs[self.scene.name] = visuals.defaults(self.scene.name)
        self.say("as it was")
        self.changed()
