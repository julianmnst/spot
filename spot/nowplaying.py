"""Classic MP3-player panel: cover, track info, status, position, progress."""

from rich.text import Text
from textual.widget import Widget

from spot import cover, theme
from spot.mpris import State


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
    NowPlaying { padding: 1 2; }
    NowPlaying.tight { padding: 0 1; }
    """

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.state = State()
        self.image = None
        self.year = ""
        self.position_text = ""
        self.liked = False
        self.pal = theme.load()
        self.cover_style = "halfblocks"

    def c(self, key: str) -> str:
        return "#" + self.pal[key]

    def info_lines(self, width: int) -> list[Text]:
        s, c = self.state, self.c
        if not s.available:
            return [Text("Starting Spotify…", style=c("muted"))]
        if not s.title:
            return [Text("Nothing playing", style=f"bold {c('fg')}"),
                    Text("Press / to search, 1 for your library", style=c("muted"))]

        def line(text: str, style: str) -> Text:
            t = Text(text, style=style, no_wrap=True, overflow="ellipsis")
            t.truncate(max(width, 1), overflow="ellipsis")
            return t

        if self.liked:                       # keep room for the heart
            title = Text(s.title, style=f"bold {c('fg')}", no_wrap=True, overflow="ellipsis")
            title.truncate(max(width - 2, 1), overflow="ellipsis")
            title.append(" ♥", c("red"))
        else:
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
        status.append(" ")
        status.append("↻1" if s.loop == "Track" else "↻", c("green") if s.loop != "None" else c("inactive"))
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

    def render(self) -> Text:
        w, h = self.content_size.width, self.content_size.height
        if w < 4 or h < 2:
            return Text("")
        out = Text(no_wrap=True, overflow="crop")
        top_rows = h - self.INFO_H - 1
        top_size = min(w, top_rows * 2) if top_rows >= 3 else 0
        side_size = min(h * 2, w - self.SIDE_INFO_MIN - 3)
        side_size = side_size if side_size >= 6 else 0
        ink = self.c("inactive")
        if side_size and side_size >= top_size:      # cover left, info right
            art = cover.render(self.image, side_size, h, ink, self.cover_style, self.c("a1")).split("\n")
            size = len(art[0].plain) if art else side_size
            info = self.info_lines(w - size - 3)
            top_pad = max(0, (len(art) - len(info)) // 2)
            for i in range(max(len(art), len(info) + top_pad)):
                out.append_text(art[i] if i < len(art) else Text(" " * size))
                out.append("   ")
                j = i - top_pad
                if 0 <= j < len(info):
                    out.append_text(info[j])
                out.append("\n")
        else:                                         # cover on top, info below
            pad = ""
            if top_size:
                pad = " " * ((w - top_size) // 2)
                for row in cover.render(self.image, top_size, top_rows, ink, self.cover_style, self.c("a1")).split("\n"):
                    out.append(pad)
                    out.append_text(row)
                    out.append("\n")
                out.append("\n")
            if len(pad) * 2 + top_size < 30:   # too narrow to align with the cover
                pad = ""
            for t in self.info_lines(w - 2 * len(pad)):
                out.append(pad)
                out.append_text(t)
                out.append("\n")
        out.rstrip()
        return out
