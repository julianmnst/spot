"""Miniature covers for lists: two rows of four cells, 4x4 pixels."""

import asyncio

import httpx
from rich.style import Style
from rich.text import Text

from spot import cover

COLS, ROWS = 4, 2
Pixels = list[list[tuple[int, int, int]]]


def url_of(data: dict) -> str:
    """The smallest cover (Spotify lists them from big to small)."""
    images = data.get("images") or (data.get("album") or {}).get("images") or []
    return images[-1].get("url", "") if images else ""


def worth_it(items: list) -> bool:
    """Not in an album: every row would have the same cover."""
    return len({url_of(i.data) for i in items if i.data} - {""}) > 1


def art(pixels: Pixels | None, row: int, placeholder: str) -> Text:
    t = Text(no_wrap=True)
    for x in range(COLS):
        if pixels is None:
            t.append("▀", Style(color=placeholder, bgcolor=placeholder))
        else:
            top, bottom = pixels[row * 2][x], pixels[row * 2 + 1][x]
            t.append("▀", Style(color="rgb(%d,%d,%d)" % top, bgcolor="rgb(%d,%d,%d)" % bottom))
    return t


def beside(pixels: Pixels | None, lines: list[Text], placeholder: str) -> Text:
    """The miniature with two lines of text on its right."""
    out = Text(no_wrap=True)
    for row in range(ROWS):
        out.append_text(art(pixels, row, placeholder))
        out.append(" ")
        out.append_text(lines[row])
        if row < ROWS - 1:
            out.append("\n")
    return out


class Minis:
    """Gets covers in the background, a few at a time; `on_ready` says when there are new ones."""

    def __init__(self, http: httpx.AsyncClient, on_ready) -> None:
        self.http, self.on_ready = http, on_ready
        self.enabled = True
        self._have: dict[str, Pixels | None] = {}
        self._tasks: set[asyncio.Task] = set()
        self._slots = asyncio.Semaphore(4)

    def get(self, url: str) -> Pixels | None:
        if not url or not self.enabled:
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
            px = image.resize((COLS, ROWS * 2), cover.Image.BOX).load()
            self._have[url] = [[px[x, y] for x in range(COLS)] for y in range(ROWS * 2)]
            self.on_ready()

    def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
