"""Videos to share: the story card over the visuals, or the whole window. With the sound.

A story draws the scene again on a grid the shape of a story while it records, so
it fills the whole picture instead of a cut of the pane. The window keeps what the
screen showed. Recording only keeps characters and colors, where the song was (the
card's time and lyrics move on with it) and the sound the visuals hear; pixels and
the MP4 are made afterwards, in a thread.
"""

import functools
import time
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image
from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style

from spot import listen, shot, visuals

LENGTHS = (20, 15)       # seconds to choose from; else until y is pressed again
LONGEST = 60             # what a story video can last on Instagram
FPS = 30
COLS, ROWS = shot.STORY[0] // shot.CELL[0], shot.STORY[1] // shot.CELL[1]      # 54 x 48 cells
WINDOW_CELL = (10, 20)   # the window: 183 x 48 cells make about 1830 x 960
WARM = 30                # frames drawn at once before it starts: the scene is already going

Cells = tuple[np.ndarray, np.ndarray, np.ndarray]


def cells(scene: visuals.Scene, w: visuals.World, rows: int, cols: int, dt: float, background: np.ndarray) -> Cells:
    """A frame of a scene: (code points, colors, background colors), a cell each."""
    style = visuals.INKS[w.knobs["ink"]]
    down, across = visuals.PIXELS[style]
    img = scene.frame(w, rows, cols, down, across, dt)
    plain = style in ("ascii", "letters")
    return visuals.ink(img, style, background, scene.letters if plain else None,
                       " ".join(w.lines[max(0, w.active):w.active + 4]) or w.title, scene.shade)


def grid(rows: list[list[Segment]], cols: int, pal: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """What the screen showed as (code points, colors, backgrounds, bold), a cell each."""
    fg0, bg0 = shot.rgb(pal["fg"]), shot.rgb(pal["bg"])
    pack = lambda c: c[0] << 16 | c[1] << 8 | c[2]
    chars = np.full((len(rows), cols), 32, np.int32)
    fg = np.full((len(rows), cols), pack(fg0), np.int32)
    bg = np.full((len(rows), cols), pack(bg0), np.int32)
    bold = np.zeros((len(rows), cols), bool)
    for y, row in enumerate(rows):
        x = 0
        for seg in row:
            if seg.control:
                continue
            ink, paper, heavy = shot._colors(seg.style, fg0, None)
            f, b = pack(ink), pack(paper or bg0)
            for ch in seg.text:
                n = cell_len(ch)
                if n == 0 or x + n > cols:
                    continue
                chars[y, x], fg[y, x:x + n], bg[y, x:x + n], bold[y, x:x + n] = ord(ch), f, b, heavy
                if n == 2:
                    chars[y, x + 1] = -1
                x += n
    return chars, fg, bg, bold


@functools.cache
def _glyph(code: int, half: int, cell: tuple[int, int], bold: bool) -> np.ndarray:
    """How much of a cell a character covers, 0 to 1."""
    cw, ch = cell
    if code <= 32:
        return np.zeros((ch, cw), np.float32)
    n = max(1, cell_len(chr(code)))
    img = Image.new("RGB", (cw * n, ch))
    shot.draw_rows(img, [[Segment(chr(code), Style(bold=bold))]], (255, 255, 255), cell)
    mask = np.asarray(img, np.float32)[:, :, 0] / 255
    return np.ascontiguousarray(mask[:, half * cw:(half + 1) * cw]) if half < n else np.zeros((ch, cw), np.float32)


def _channels(packed: np.ndarray) -> np.ndarray:
    return np.stack([packed >> 16 & 255, packed >> 8 & 255, packed & 255], -1).astype(np.float32)


def picture(chars: np.ndarray, fg: np.ndarray, bg: np.ndarray, bold: np.ndarray | None = None,
            cell: tuple[int, int] = shot.CELL) -> np.ndarray:
    """Cells as pixels (height, width, 3), floats 0-255."""
    rows, cols = chars.shape
    right = chars == -1                                # the second half of a wide character
    codes = np.where(right, np.roll(chars, 1, axis=1), chars)
    keys = (codes.astype(np.int64) * 2 + right) * 2 + (bold if bold is not None else 0)
    found, at = np.unique(keys, return_inverse=True)
    atlas = np.stack([_glyph(int(k) // 4, int(k) // 2 % 2, cell, bool(k % 2)) for k in found])
    masks = atlas[at.reshape(rows, cols)][..., None]   # rows, cols, ch, cw, 1
    f, b = _channels(fg)[:, :, None, None], _channels(bg)[:, :, None, None]
    pix = b + masks * (f - b)
    ch, cw = atlas.shape[1:]
    return pix.transpose(0, 2, 1, 3, 4).reshape(rows * ch, cols * cw, 3)


class Reel:
    """A video being recorded: the frames, where the song was, and the sound."""

    def __init__(self, seconds: float | None) -> None:
        self.seconds = seconds                # None: until it is stopped
        self.frames: list[tuple[float, object]] = []
        self.positions: list[float] = []      # in the song, at every frame
        self.sound: list[np.ndarray] = []     # what the listener heard, (n, 2) floats
        self.start = time.monotonic()

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.start

    @property
    def done(self) -> bool:
        return self.elapsed >= (self.seconds or LONGEST)

    def add(self, w: visuals.World, dt: float) -> None:
        self.frames.append((self.elapsed, self.frame(w, dt)))
        self.positions.append(w.position)

    def frame(self, w: visuals.World, dt: float):
        raise NotImplementedError

    def pixels(self, frame) -> np.ndarray:
        raise NotImplementedError

    def save(self, path: Path, top: Callable[[int], tuple[np.ndarray, np.ndarray] | None] = lambda i: None) -> None:
        """An MP4 Instagram takes: H.264 at 30 fps, AAC sound. `top(i)`: what goes over recorded
        frame i, as (color times alpha, 1 - alpha). Blocking."""
        import av

        length = max(1 / FPS, min(self.seconds or LONGEST, self.frames[-1][0] + 1 / FPS))
        times = [f[0] for f in self.frames]
        sound = np.concatenate(self.sound) if self.sound else np.zeros((0, 2), np.float32)
        sound = sound[:int(length * listen.RATE)]
        with av.open(str(path), "w") as out:
            video = out.add_stream("libx264", rate=FPS)
            video.pix_fmt = "yuv420p"
            video.options = {"crf": "20", "preset": "veryfast"}
            audio = out.add_stream("aac", rate=listen.RATE, layout="stereo") if len(sound) else None
            last, frame = -1, None
            for n in range(round(length * FPS)):
                i = max(0, int(np.searchsorted(times, n / FPS, side="right")) - 1)
                if i != last:
                    last = i
                    pix = self.pixels(self.frames[i][1])
                    over = top(i)
                    if over is not None:
                        pix = pix * over[1] + over[0]
                    h, w = pix.shape[0] // 2 * 2, pix.shape[1] // 2 * 2         # H.264 wants even sizes
                    if n == 0:
                        video.width, video.height = w, h
                    frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(pix[:h, :w].astype(np.uint8)), format="rgb24")
                frame.pts = n
                for packet in video.encode(frame):
                    out.mux(packet)
            for packet in video.encode():
                out.mux(packet)
            if audio is not None:
                size = audio.codec_context.frame_size or 1024
                planar = np.ascontiguousarray(np.clip(sound, -1, 1).T.astype(np.float32))
                for at in range(0, planar.shape[1], size):
                    piece = av.AudioFrame.from_ndarray(np.ascontiguousarray(planar[:, at:at + size]),
                                                       format="fltp", layout="stereo")
                    piece.sample_rate, piece.pts = listen.RATE, at
                    for packet in audio.encode(piece):
                        out.mux(packet)
                for packet in audio.encode():
                    out.mux(packet)


class Story(Reel):
    """The visuals in the shape of a story; the card goes on top when it is saved."""

    def __init__(self, scene: visuals.Scene, w: visuals.World, background: np.ndarray, seconds: float | None) -> None:
        super().__init__(seconds)
        self.scene = type(scene)()
        self.background = background
        for _ in range(WARM):
            cells(self.scene, w, ROWS, COLS, 1 / FPS, background)
        self.start = time.monotonic()
        self.add(w, 1 / FPS)

    def frame(self, w: visuals.World, dt: float) -> Cells:
        return cells(self.scene, w, ROWS, COLS, dt, self.background)

    def pixels(self, frame: Cells) -> np.ndarray:
        return picture(*frame)

    def still(self, at: int = 0) -> Image.Image:
        return Image.fromarray(self.pixels(self.frames[at][1]).astype(np.uint8))

    def save_with(self, path: Path, cards: list[Image.Image], which: list[int]) -> None:
        """Every frame with its card on top (`which`: the card of each recorded frame)."""
        @functools.lru_cache(maxsize=2)
        def layer(i: int) -> tuple[np.ndarray, np.ndarray]:
            top = np.asarray(cards[i].convert("RGBA"), np.float32)
            alpha = top[:, :, 3:] / 255
            return top[:, :, :3] * alpha, 1 - alpha

        self.save(path, lambda i: layer(which[i]))


class Window(Reel):
    """The whole window, as the screen showed it."""

    def __init__(self, grab: Callable[[], list[list[Segment]]], cols: int, pal: dict, seconds: float | None) -> None:
        super().__init__(seconds)
        self.grab, self.cols, self.pal = grab, cols, dict(pal)

    def frame(self, w: visuals.World, dt: float) -> list[list[Segment]]:
        return self.grab()

    def pixels(self, frame: list[list[Segment]]) -> np.ndarray:
        return picture(*grid(frame, self.cols, self.pal), cell=WINDOW_CELL)
