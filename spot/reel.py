"""The story as a video: the visuals playing behind spot's card, as long as a story.

The scene is drawn again on a grid the shape of a story while it records, so it
fills the whole picture instead of a cut of the pane. Cells become pixels later,
in a thread: recording only keeps characters and colors, where the song was (the
card's time and lyrics move on with it) and the sound the visuals hear.
"""

import functools
import time
from pathlib import Path

import numpy as np
from PIL import Image
from rich.cells import cell_len
from rich.segment import Segment

from spot import listen, shot, visuals

SECONDS = 15             # what Spotify's stories on Instagram last
FPS = 30
COLS, ROWS = shot.STORY[0] // shot.CELL[0], shot.STORY[1] // shot.CELL[1]      # 54 x 48 cells
WARM = 30                # frames drawn at once before it starts: the scene is already going


def cells(scene: visuals.Scene, w: visuals.World, rows: int, cols: int, dt: float,
          background: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A frame of a scene: (code points, colors, background colors), a cell each."""
    style = visuals.INKS[w.knobs["ink"]]
    down, across = visuals.PIXELS[style]
    img = scene.frame(w, rows, cols, down, across, dt)
    plain = style in ("ascii", "letters")
    return visuals.ink(img, style, background, scene.letters if plain else None,
                       " ".join(w.lines[max(0, w.active):w.active + 4]) or w.title, scene.shade)


@functools.cache
def _glyph(code: int, half: int) -> np.ndarray:
    """How much of a cell a character covers, 0 to 1."""
    cw, ch = shot.CELL
    if code <= 32:
        return np.zeros((ch, cw), np.float32)
    n = max(1, cell_len(chr(code)))
    img = Image.new("RGB", (cw * n, ch))
    shot.draw_rows(img, [[Segment(chr(code))]], (255, 255, 255), shot.CELL)
    mask = np.asarray(img, np.float32)[:, :, 0] / 255
    return np.ascontiguousarray(mask[:, half * cw:(half + 1) * cw]) if half < n else np.zeros((ch, cw), np.float32)


def _channels(packed: np.ndarray) -> np.ndarray:
    return np.stack([packed >> 16 & 255, packed >> 8 & 255, packed & 255], -1).astype(np.float32)


def picture(chars: np.ndarray, fg: np.ndarray, bg: np.ndarray) -> np.ndarray:
    """Cells as pixels (height, width, 3), floats 0-255."""
    rows, cols = chars.shape
    right = chars == -1                                # the second half of a wide character
    codes = np.where(right, np.roll(chars, 1, axis=1), chars)
    keys = codes.astype(np.int64) * 2 + right
    found, at = np.unique(keys, return_inverse=True)
    atlas = np.stack([_glyph(int(k) // 2, int(k) % 2) for k in found])
    masks = atlas[at.reshape(rows, cols)][..., None]   # rows, cols, ch, cw, 1
    f, b = _channels(fg)[:, :, None, None], _channels(bg)[:, :, None, None]
    pix = b + masks * (f - b)
    ch, cw = atlas.shape[1:]
    return pix.transpose(0, 2, 1, 3, 4).reshape(rows * ch, cols * cw, 3)


class Reel:
    """Frames of a scene, kept while a story is recorded."""

    def __init__(self, scene: visuals.Scene, w: visuals.World, background: np.ndarray) -> None:
        self.scene = type(scene)()
        self.background = background
        self.frames: list[tuple[float, np.ndarray, np.ndarray, np.ndarray]] = []
        self.positions: list[float] = []      # in the song, at every frame
        self.sound: list[np.ndarray] = []     # what the listener heard, (n, 2) floats
        for _ in range(WARM):
            cells(self.scene, w, ROWS, COLS, 1 / FPS, background)
        self.start = time.monotonic()
        self.add(w, 1 / FPS)

    @property
    def done(self) -> bool:
        return time.monotonic() - self.start >= SECONDS

    def add(self, w: visuals.World, dt: float) -> None:
        self.frames.append((time.monotonic() - self.start, *cells(self.scene, w, ROWS, COLS, dt, self.background)))
        self.positions.append(w.position)

    def still(self, at: int = 0) -> Image.Image:
        return Image.fromarray(picture(*self.frames[at][1:]).astype(np.uint8))

    def save(self, path: Path, cards: list[Image.Image], which: list[int]) -> None:
        """An MP4 Instagram takes: H.264 1080x1920 at 30 fps, AAC sound. Every frame gets its card
        on top (`which`: the card of each recorded frame). Blocking."""
        import av

        @functools.lru_cache(maxsize=2)
        def layer(i: int) -> tuple[np.ndarray, np.ndarray]:
            top = np.asarray(cards[i].convert("RGBA"), np.float32)
            alpha = top[:, :, 3:] / 255
            return top[:, :, :3] * alpha, 1 - alpha

        length = max(1 / FPS, min(SECONDS, self.frames[-1][0] + 1 / FPS))
        times = [f[0] for f in self.frames]
        sound = np.concatenate(self.sound) if self.sound else np.zeros((0, 2), np.float32)
        sound = sound[:int(length * listen.RATE)]
        with av.open(str(path), "w") as out:
            video = out.add_stream("libx264", rate=FPS)
            video.width, video.height = shot.STORY
            video.pix_fmt = "yuv420p"
            video.options = {"crf": "20", "preset": "veryfast"}
            audio = out.add_stream("aac", rate=listen.RATE, layout="stereo") if len(sound) else None
            last, frame = -1, None
            for n in range(round(length * FPS)):
                i = max(0, int(np.searchsorted(times, n / FPS, side="right")) - 1)
                if i != last:
                    last = i
                    ink, keep = layer(which[i])
                    pix = picture(*self.frames[i][1:]) * keep + ink
                    frame = av.VideoFrame.from_ndarray(pix.astype(np.uint8), format="rgb24")
                frame.pts = n
                for packet in video.encode(frame):
                    out.mux(packet)
            for packet in video.encode():
                out.mux(packet)
            if audio is not None:
                size = audio.codec_context.frame_size or 1024
                planar = np.ascontiguousarray(np.clip(sound, -1, 1).T.astype(np.float32))
                for at in range(0, planar.shape[1], size):
                    part = np.ascontiguousarray(planar[:, at:at + size])
                    piece = av.AudioFrame.from_ndarray(part, format="fltp", layout="stereo")
                    piece.sample_rate, piece.pts = listen.RATE, at
                    for packet in audio.encode(piece):
                        out.mux(packet)
                for packet in audio.encode():
                    out.mux(packet)
