"""Miniature covers for lists: two rows of four cells. Sextants give them 8x6 pixels,
with two colors per cell."""

import asyncio

import httpx
from PIL import Image
from rich.style import Style
from rich.text import Text

from spot import cover
from spot.big import sextant

COLS, ROWS = 4, 2
HEIGHT = ROWS + 1                # with the space below
MODES = ["some", "all", "off"]   # some: albums, artists and playlists, not single tracks
Cell = tuple[str, str, str]      # character, color, background


def mode(setting) -> str:
    if isinstance(setting, bool):         # how it was saved at first
        return "some" if setting else "off"
    return setting if setting in MODES else "some"


def url_of(data: dict) -> str:
    """The smallest cover (Spotify lists them from big to small)."""
    images = data.get("images") or (data.get("album") or {}).get("images") or []
    return images[-1].get("url", "") if images else ""


def worth_it(items: list) -> bool:
    """Not in an album: every row would have the same cover."""
    return len({url_of(i.data) for i in items if i.data} - {""}) > 1


def _mean(colors: list) -> tuple:
    return tuple(sum(c[i] for c in colors) // len(colors) for i in range(3))


def _far(a, b) -> int:
    return sum((x - y) ** 2 for x, y in zip(a, b))


def _cell(px: list[tuple[int, int, int]]) -> Cell:
    """Six pixels with the two colors that tell them apart best."""
    a, b = max(((p, q) for p in px for q in px), key=lambda pair: _far(*pair))
    for _ in range(3):
        near = [_far(p, a) <= _far(p, b) for p in px]
        ones, twos = [p for p, n in zip(px, near) if n], [p for p, n in zip(px, near) if not n]
        a, b = _mean(ones) if ones else a, _mean(twos) if twos else b
    bits = sum(1 << i for i, n in enumerate(near) if n)
    if not twos:
        b = a
    return sextant(bits), "rgb(%d,%d,%d)" % tuple(a), "rgb(%d,%d,%d)" % tuple(b)


def shrink(image: Image.Image) -> list[list[Cell]]:
    w, h = COLS * 2, ROWS * 3
    px = image.resize((w, h), Image.LANCZOS).load()
    return [[_cell([px[x * 2 + dx, y * 3 + dy] for dy in range(3) for dx in range(2)]) for x in range(COLS)]
            for y in range(ROWS)]


def art(cells: list[list[Cell]] | None, row: int, placeholder: str) -> Text:
    t = Text(no_wrap=True)
    for x in range(COLS):
        ch, color, back = cells[row][x] if cells else (" ", placeholder, placeholder)
        t.append(ch, Style(color=color, bgcolor=back))
    return t


def beside(cells: list[list[Cell]] | None, lines: list[Text], placeholder: str) -> Text:
    """The miniature with two lines of text on its right, and space below."""
    out = Text(no_wrap=True)
    for row in range(ROWS):
        out.append_text(art(cells, row, placeholder))
        out.append("  ")
        out.append_text(lines[row])
        out.append("\n")
    return out


class Minis:
    """Gets covers in the background, a few at a time; `on_ready` says when there are new ones."""

    def __init__(self, http: httpx.AsyncClient, on_ready) -> None:
        self.http, self.on_ready = http, on_ready
        self.mode = "some"
        self._have: dict[str, list[list[Cell]] | None] = {}
        self._tasks: set[asyncio.Task] = set()
        self._slots = asyncio.Semaphore(4)

    def wanted(self, kind: str) -> bool:
        if kind in ("album", "artist", "playlist"):
            return self.mode != "off"
        return kind == "track" and self.mode == "all"

    def get(self, url: str) -> list[list[Cell]] | None:
        if not url or self.mode == "off":
            return None
        if url not in self._have:
            self._have[url] = None
            task = asyncio.create_task(self._load(url))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return self._have[url]

    async def _load(self, url: str) -> None:
        async with self._slots:
            image = await cover.fetch(url, self.http)
        if image is not None:
            self._have[url] = await asyncio.to_thread(shrink, image)
            self.on_ready()

    def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
