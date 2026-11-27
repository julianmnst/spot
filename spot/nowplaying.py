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
    """

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.state = State()
        self.image = None
        self.year = ""
        self.position_text = ""
        self.liked = False
        self.pal = theme.load()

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

        title = line(s.title, f"bold {c('fg')}")
        if self.liked:
            title.append(" ♥", c("red"))
        album = s.album + (f" · {self.year}" if self.year else "")

        status = Text(no_wrap=True)
        status.append("▶ PLAYING" if s.playing else "‖ PAUSED",
                      f"bold {c('green') if s.playing else c('yellow')}")
        status.append("   ")
        status.append("⇄", c("green") if s.shuffle else c("inactive"))
        status.append(" ")
        status.append("↻1" if s.loop == "Track" else "↻", c("green") if s.loop != "None" else c("inactive"))
        status.append(f"   vol {round(s.volume * 100)}", c("muted"))
        status.truncate(max(width, 1), overflow="ellipsis")

        times = f" {fmt_time(s.position)} / {fmt_time(s.length)}"
        bar = progress_bar(width - len(times), s.position / s.length if s.length else 0, c("a1"), c("inactive"))
        bar.append(times, c("muted"))

        return [title, line(", ".join(s.artists), c("a1")), line(album, c("muted")), Text(""),
                status, line(self.position_text, c("a2")), Text(""), bar]

    def render(self) -> Text:
        w, h = self.content_size.width, self.content_size.height
        if w < 4 or h < 2:
            return Text("")
        out = Text(no_wrap=True, overflow="crop")
        info_h = 8
        if w >= 2 * h + 20:           # wide and short: cover on the left
            size = min(h * 2, w // 2)
            art = cover.render(self.image, size, h, self.c("inactive")).split("\n")
            info = self.info_lines(w - size - 3)
            top_pad = max(0, (len(art) - len(info)) // 2)
            for i in range(max(len(art), len(info) + top_pad)):
                out.append_text(art[i] if i < len(art) else Text(" " * size))
                out.append("   ")
                j = i - top_pad
                if 0 <= j < len(info):
                    out.append_text(info[j])
                out.append("\n")
        else:                          # cover on top
            rows = max(0, h - info_h - 1)
            if rows >= 3:
                size = min(w, rows * 2)
                pad = " " * ((w - size) // 2)
                for row in cover.render(self.image, size, rows, self.c("inactive")).split("\n"):
                    out.append(pad)
                    out.append_text(row)
                    out.append("\n")
                out.append("\n")
            for t in self.info_lines(w):
                out.append_text(t)
                out.append("\n")
        out.rstrip()
        return out
