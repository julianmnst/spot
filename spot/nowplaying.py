"""Classic MP3-player panel: cover, track info, status, position, progress."""

import textwrap

from rich.text import Text
from textual.widget import Widget

from spot import cover, theme
from spot.player import State
from spot.textfit import clean


def fmt_time(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def progress_bar(width: int, frac: float, fill: str, empty: str) -> Text:
    width = max(width, 1)
    done = int(round(width * max(0.0, min(frac, 1.0))))
    t = Text(no_wrap=True)
    t.append("━" * done, fill)
    t.append("─" * (width - done), empty)
    return t


class NowPlaying(Widget, can_focus=True):
    DEFAULT_CSS = """
    NowPlaying { padding: 1 4; }
    NowPlaying.tight { padding: 0 3; }
    """

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.state = State()
        self.notice = ["Starting Spotify…"]   # shown until there is something to show
        self.image = None
        self.year = ""
        self.position_text = ""
        self.liked = False
        self.pal = theme.load()
        self.cover_style = "halfblocks"

    def c(self, key: str) -> str:
        return "#" + self.pal[key]

    def notice_lines(self, width: int) -> list[Text]:
        lines: list[Text] = []
        for i, part in enumerate(self.notice):
            for row in textwrap.wrap(clean(part), max(width, 10)):
                lines.append(Text(row, style=self.c("fg") if i == 0 and len(self.notice) > 1 else self.c("muted")))
        return lines

    def info_lines(self, width: int) -> list[Text]:
        s, c = self.state, self.c
        if not s.available:
            return self.notice_lines(width)
        if not s.title:
            return [Text("Nothing playing", style=f"bold {c('fg')}"),
                    Text("Press / to search, 1 for your library", style=c("muted"))]

        def line(text: str, style: str) -> Text:
            t = Text(clean(text), style=style, no_wrap=True, overflow="ellipsis")
            t.truncate(max(width, 1), overflow="ellipsis")
            return t

        title = line(s.title, f"bold {c('fg')}")
        album = s.album + (f" · {self.year}" if self.year else "")

        times = f" {fmt_time(s.position)} / {fmt_time(s.length)}"
        bar = progress_bar(width - len(times), s.position / s.length if s.length else 0, c("a1"), c("inactive"))
        bar.append(times, c("muted"))

        # small status line under the progress bar
        status = Text(no_wrap=True)
        status.append("‖" if s.playing else "▶", f"bold {c('green') if s.playing else c('yellow')}")
        status.append("  ")
        status.append("⇄", c("green") if s.shuffle else c("inactive"))
        status.append("  ")       # fallback fonts may draw symbols wider than a cell
        status.append("↻1" if s.loop == "Track" else "↻", c("green") if s.loop != "None" else c("inactive"))
        status.append("  ")
        status.append("♥", c("red") if self.liked else c("inactive"))
        status.append(f"  vol {round(s.volume * 100)}", c("muted"))
        if self.position_text:
            status.append(f"  ·  {self.position_text}", c("a2"))
        status.truncate(max(width, 1), overflow="ellipsis")

        lines = [title, line(", ".join(s.artists), c("a1")), line(album, c("muted")), Text(""), bar, status]
        for t in lines:                      # never let a line spill into the cover
            t.truncate(max(width, 1), overflow="crop")
        return lines

    INFO_H = 6
    SIDE_INFO_MIN = 28
    INFO_MAX = 60       # info column stops growing here; the block is centered instead
    GAP = 4             # space between cover and info

    def render(self) -> Text:
        w, h = self.content_size.width, self.content_size.height
        if w < 4 or h < 2:
            return Text("")
        top_rows = h - self.INFO_H - 1
        top_size = min(w, top_rows * 2) if top_rows >= 3 else 0
        side_size = min(h * 2, w - self.SIDE_INFO_MIN - self.GAP)
        side_size = side_size if side_size >= 6 else 0
        ink, accent = self.c("inactive"), self.c("a1")
        rows: list[Text] = []

        if side_size and side_size >= top_size:      # cover left, info right
            art = cover.render(self.image, side_size, h, ink, self.cover_style, accent).split("\n")
            size = len(art[0].plain) if art else side_size
            info_w = min(w - size - self.GAP, self.INFO_MAX)
            info = self.info_lines(info_w)
            left = " " * max(0, (w - size - self.GAP - info_w) // 2)
            info_top = max(0, (len(art) - len(info)) // 2)
            for i in range(max(len(art), len(info) + info_top)):
                row = Text(left)
                row.append_text(art[i] if i < len(art) else Text(" " * size))
                row.append(" " * self.GAP)
                j = i - info_top
                if 0 <= j < len(info):
                    row.append_text(info[j])
                rows.append(row)
        else:                                         # cover on top, info below
            pad = 0
            if top_size:
                pad = (w - top_size) // 2
                for line in cover.render(self.image, top_size, top_rows, ink, self.cover_style, accent).split("\n"):
                    row = Text(" " * pad)
                    row.append_text(line)
                    rows.append(row)
                rows.append(Text(""))
            if top_size < 30:                         # too narrow to align with the cover
                pad = 0
            for t in self.info_lines(w - 2 * pad):
                row = Text(" " * pad)
                row.append_text(t)
                rows.append(row)

        out = Text(no_wrap=True, overflow="crop")
        out.append("\n" * max(0, (h - len(rows)) // 2))   # center vertically
        for i, row in enumerate(rows):
            out.append_text(row)
            if i < len(rows) - 1:
                out.append("\n")
        return out
