"""Library, item list (tracks / search results), lyrics and queue panes."""

import bisect
import time
from dataclasses import dataclass, field

from rich.text import Text
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import DataTable, OptionList, Static
from textual.widgets.option_list import Option

from spot import big, minis
from spot.nowplaying import fmt_time
from spot.textfit import clean, wrap

VIM_LIST = [
    Binding("j", "cursor_down", show=False),
    Binding("k", "cursor_up", show=False),
    Binding("g", "first", show=False),
    Binding("G", "last", show=False),
    Binding("ctrl+d", "page_down", show=False),
    Binding("ctrl+u", "page_up", show=False),
]


@dataclass
class Item:
    kind: str                 # track | album | artist | playlist | liked | info
    name: str
    sub: str = ""
    extra: str = ""
    uri: str = ""
    id: str = ""
    data: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.name, self.sub = clean(self.name), clean(self.sub)


def track_item(t: dict) -> Item:
    return Item("track", t.get("name", ""), ", ".join(a["name"] for a in t.get("artists", [])),
                fmt_time((t.get("duration_ms") or 0) / 1000), t.get("uri", ""), t.get("id", ""), t)


def album_item(a: dict) -> Item:
    return Item("album", a.get("name", ""), ", ".join(x["name"] for x in a.get("artists", [])),
                (a.get("release_date") or "")[:4], a.get("uri", ""), a.get("id", ""), a)


def artist_item(a: dict) -> Item:
    return Item("artist", a.get("name", ""), "artist", "", a.get("uri", ""), a.get("id", ""), a)


def playlist_item(p: dict) -> Item:
    total = (p.get("items") or p.get("tracks") or {}).get("total")
    return Item("playlist", p.get("name", ""), (p.get("owner") or {}).get("display_name", ""),
                f"{total} tr" if total is not None else "", p.get("uri", ""), p.get("id", ""), p)


def _clip(s: str, width: int, style: str = "") -> Text:
    t = Text(s, style=style, no_wrap=True, overflow="ellipsis")
    t.truncate(max(width, 1), overflow="ellipsis")
    return t


def _minis_on(widget, kind: str) -> bool:
    return bool(getattr(widget.app, "minis", None)) and widget.app.minis.wanted(kind)


def _placeholder(widget) -> str:
    return "#" + widget.app.np.pal["inactive"]


def _mini_label(widget, data: dict, name: str, sub: str, width: int) -> Text:
    width -= minis.COLS + 2
    return minis.beside(widget.app.minis.get(minis.url_of(data)),
                        [_clip(name, width), _clip(sub, width, "dim")], _placeholder(widget))


KIND_MARK = {"album": "◉", "artist": "☻", "playlist": "≡", "liked": "♥", "info": " "}


# ── Library ────────────────────────────────────────────────────
class Library(OptionList):
    BINDINGS = VIM_LIST

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.items: dict[str, Item] = {}
        self.groups: tuple[list[Item], list[Item], list[Item]] | None = None
        self._label_width = 0

    def label_width(self) -> int:
        return max(self.content_size.width - 2, 10)   # room for the scrollbar

    def on_resize(self) -> None:
        if self.groups and self.label_width() != self._label_width:
            keep = self.highlighted
            self.set_library(*self.groups)
            if keep is not None and keep < self.option_count:
                self.highlighted = keep

    def _label(self, it: Item, width: int) -> Text:
        if _minis_on(self, it.kind):
            sub = it.sub if it.kind != "playlist" else " · ".join(x for x in (it.sub, it.extra) if x)
            return _mini_label(self, it.data, " ".join(it.name.split()), sub, width)
        label = it.name if it.kind != "album" else f"{it.name} · {it.sub}"
        return _clip(" ".join(label.split()), width)

    def refresh_minis(self) -> None:
        """New covers arrived, or miniatures were turned on or off."""
        for key, it in self.items.items():
            if it.kind != "liked":
                self.replace_option_prompt(key, self._label(it, self._label_width))

    def set_library(self, playlists: list[Item], albums: list[Item], artists: list[Item]) -> None:
        self.groups = (playlists, albums, artists)
        self._label_width = width = self.label_width()
        self.clear_options()
        self.items.clear()
        opts: list = []

        def add(item: Item, label: Text | str) -> None:
            key = f"{item.kind}:{item.id or item.name}"
            self.items[key] = item
            opts.append(Option(label, id=key))

        add(Item("liked", "Liked Songs", uri="liked"), Text("♥  Liked Songs", style="bold"))
        for title, group in (("PLAYLISTS", playlists), ("ALBUMS", albums), ("ARTISTS", artists)):
            if not group:
                continue
            opts.append(None)
            opts.append(Option(Text(title, style="bold dim"), disabled=True))
            for it in group:
                add(it, self._label(it, width))
        self.add_options(opts)
        self.highlighted = 0

    def selected_item(self) -> Item | None:
        if self.highlighted is None:
            return None
        opt = self.get_option_at_index(self.highlighted)
        return self.items.get(opt.id or "")


# ── Items (tracks, search results, album/playlist content) ─────
class Items(DataTable):
    BINDINGS = VIM_LIST + [
        Binding("a", "app.queue_add", "add to queue", show=False),
        Binding("i", "app.details", "details", show=False),
        Binding("backspace,escape", "app.back", "back", show=False),
    ]

    def __init__(self, **kw) -> None:
        # the cursor must not paint over the miniatures
        super().__init__(cursor_type="row", zebra_stripes=False, show_header=True,
                         cursor_foreground_priority="renderable", cursor_background_priority="renderable", **kw)
        self.items: list[Item] = []
        self.current_uri = ""

    def on_mount(self) -> None:
        self.minis = False                # does this list show miniatures?
        self._drawn: dict[int, object] = {}
        self._build_columns()

    def _build_columns(self) -> None:
        self.clear(columns=True)
        self.add_column(" ", key="mark", width=2)
        if self.minis:
            self.add_column("", key="art", width=minis.COLS)
        self.add_column("Title", key="title")
        self.add_column("By", key="by")
        self.add_column("", key="extra", width=6)

    def action_first(self) -> None:
        self.move_cursor(row=0)

    def action_last(self) -> None:
        self.move_cursor(row=max(0, self.row_count - 1))

    def on_resize(self) -> None:
        if self.items:
            self.set_items(self.items, keep_cursor=True)

    def set_items(self, items: list[Item], keep_cursor: bool = False) -> None:
        self.items = items
        cursor = self.cursor_row if keep_cursor else 0
        on = any(_minis_on(self, it.kind) for it in items) and minis.worth_it(items)
        if on != self.minis:
            self.minis = on
            self._build_columns()
        else:
            self.clear()
        self._drawn.clear()
        w = self.size.width - 2 - 6 - 8 - 1   # mark, extra, cell padding, scrollbar
        w = max(w - (minis.COLS + 2 if on else 0), 20)
        tw, bw = int(w * 0.6), int(w * 0.4)
        self.columns["title"].width, self.columns["by"].width = tw, bw
        self.columns["title"].auto_width = self.columns["by"].auto_width = False
        for i, it in enumerate(items):
            title = self._fit(it.name, tw, "bold" if it.kind != "track" else "")
            cells = [self._mark(it), title, self._fit(it.sub, bw, "dim"), Text(it.extra, style="dim", justify="right")]
            tall = on and _minis_on(self, it.kind)
            if tall:
                album = (it.data.get("album") or {}).get("name", "") if it.kind == "track" else it.kind.capitalize()
                cells[1] = Text("\n", no_wrap=True).join([title, self._fit(clean(album), tw, "dim")])
            if on:
                cells.insert(1, self._art(None) if tall else Text(""))
            self.add_row(*cells, key=str(i), height=minis.HEIGHT if tall else 1)
        self.move_cursor(row=min(cursor or 0, max(0, len(items) - 1)))
        self.call_after_refresh(self.refresh_minis)

    def _art(self, pixels) -> Text:
        return Text("\n", no_wrap=True).join(minis.art(pixels, r, _placeholder(self)) for r in range(minis.ROWS))

    def refresh_minis(self) -> None:
        """Only the rows in sight (and some more): a list can have hundreds of covers."""
        if not self.minis or not self.items:
            return
        seen, y = max(self.size.height, 1), 0
        for i, it in enumerate(self.items):
            at, tall = y, _minis_on(self, it.kind)
            y += minis.HEIGHT if tall else 1
            if not tall or not self.scroll_y - seen <= at <= self.scroll_y + 2 * seen:
                continue
            if i >= self.row_count:                # emptied for a redraw: rows come back after
                return
            pixels = self.app.minis.get(minis.url_of(self.items[i].data))
            if pixels is not None and self._drawn.get(i) is not pixels:
                self._drawn[i] = pixels
                self.update_cell(str(i), "art", self._art(pixels))

    def watch_scroll_y(self, old: float, new: float) -> None:
        super().watch_scroll_y(old, new)
        if getattr(self, "minis", False):
            self.refresh_minis()

    def _fit(self, s: str, width: int, style: str) -> Text:
        t = Text(s, style=style, no_wrap=True, overflow="ellipsis")
        t.truncate(width, overflow="ellipsis")
        return t

    def _mark(self, it: Item) -> Text:
        if it.kind == "track":
            return Text("▶" if it.uri and it.uri == self.current_uri else "", style="bold green")
        return Text(KIND_MARK.get(it.kind, " "), style="dim")

    def mark_playing(self, uri: str) -> None:
        self.current_uri = uri
        for i, it in enumerate(self.items):
            if it.kind == "track":
                self.update_cell(str(i), "mark", self._mark(it))

    def selected_item(self) -> Item | None:
        if not self.items or self.cursor_row is None or self.cursor_row >= len(self.items):
            return None
        return self.items[self.cursor_row]


# ── Lyrics ─────────────────────────────────────────────────────
class Lyrics(VerticalScroll, can_focus=True):
    """Follows the song with the current line in the middle. Scrolling by hand wins
    for a few seconds."""
    BINDINGS = [Binding("j", "scroll_down", show=False), Binding("k", "scroll_up", show=False)]
    DEFAULT_CSS = """
    Lyrics { scrollbar-size-vertical: 0; }
    Lyrics > Static { width: 100%; padding: 0 1; }
    Lyrics.centered > Static { text-align: center; }
    """
    HOLD = 4.0          # seconds that a manual scroll is respected
    JITTER = 1.5        # the position reported by the system can step back a little

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.synced: list[tuple[float, str]] = []
        self.plain = ""
        self.active = -1
        self.accent = "#7e9cd8"
        self.centered = False
        self.want_big = True
        self.font: big.Font | None = None
        self.body = Static("")
        self._rows: list[list[Text]] = []      # wrapped rows of each line
        self._offsets: list[int] = []          # first row of each line
        self._width = 0
        self._height = 0
        self._last_pos = 0.0
        self._hold_until = 0.0

    def compose(self):
        yield self.body

    def set_lyrics(self, synced: list[tuple[float, str]], plain: str, message: str = "") -> None:
        self.synced = [(ts, clean(line)) for ts, line in synced]
        self.plain, self.active = clean(plain), -1
        self._last_pos = self._hold_until = 0.0
        if message:
            self.body.update(Text(message, style="dim"))
        elif self.synced:
            self._layout_lines()
            self._draw()
        elif self.plain:
            self.body.update(Text(self.plain))
        else:
            self.body.update(Text("No lyrics found", style="dim"))
        self.scroll_home(animate=False)

    def set_centered(self, on: bool) -> None:
        if on != self.centered:
            self.centered = on
            self.set_class(on, "centered")
            self.on_resize()

    def _layout_lines(self) -> None:
        """Wrap here instead of leaving it to the widget: the row of each line has to be known."""
        self._width = max(self.size.width - 2, 8)
        self._height = max(self.size.height, 1)
        self.font = big.font(self._width, self._height) if self.want_big and self.centered else None
        self._rows, self._offsets, n = [], [], 0
        for _, line in self.synced:
            rows: list[Text] = []
            for part in self._wrap(line or "♪"):
                if self.font and self.font.supported(part):
                    rows += [Text(r) for r in self.font.render(part)]
                else:
                    rows.append(Text(part))
            self._rows.append(rows)
            self._offsets.append(n)
            n += len(rows) + (1 if self.centered else 0)

    def _wrap(self, line: str) -> list[str]:
        fits_big = self.font and self.font.supported(line)
        return (wrap(line, self._width, self.font.width) if fits_big else wrap(line, self._width)) or ["♪"]

    def _draw(self) -> None:
        pad = self._height // 2                # room to have the first and last line in the middle
        t = Text(no_wrap=True)
        t.append("\n" * pad)
        for i, rows in enumerate(self._rows):
            style = f"bold {self.accent}" if i == self.active else "dim" if i < self.active else ""
            for row in rows:
                t.append(row.plain + "\n", style=style)
            if self.centered:
                t.append("\n")
        t.append("\n" * pad)
        self.body.update(t)

    def target(self) -> int:
        """Scroll position with the current line in the middle."""
        if not self._offsets:
            return 0
        i = max(self.active, 0)
        return max(0, self._height // 2 + self._offsets[i] + len(self._rows[i]) // 2 - self._height // 2)

    def _follow(self, animate: bool = True) -> None:
        if time.monotonic() >= self._hold_until:
            self.scroll_to(y=self.target(), animate=animate, duration=0.25, easing="out_cubic", force=True)

    def on_resize(self) -> None:
        if self.synced and self.size.width:
            self._layout_lines()
            self._draw()
            self.call_after_refresh(self._follow, False)

    def line_at(self, pos: float) -> tuple[int, float]:
        """The line being sung, and how much of it (a guess: only its start is known)."""
        i = bisect.bisect_right(self.synced, pos + 0.15, key=lambda line: line[0]) - 1
        if i < 0:
            return -1, 0.0
        start, line = self.synced[i]
        end = self.synced[i + 1][0] if i + 1 < len(self.synced) else start + 6
        length = max(0.5, min((end - start) * 0.92, 1 + 0.11 * len(line)))
        return i, min(1.0, max(0.0, (pos + 0.15 - start) / length))

    def update_position(self, pos: float) -> None:
        if not self.synced or not self.display or not self.size.width:
            return
        if 0 < self._last_pos - pos < self.JITTER:
            return                             # not a seek: do not bounce to the previous line
        self._last_pos = pos
        idx = bisect.bisect_right(self.synced, pos + 0.15, key=lambda line: line[0]) - 1
        if idx != self.active:
            jumped = abs(idx - self.active) > 3
            self.active = idx
            self._draw()
            # after the new text is in: the animation must not fight its layout
            self.call_after_refresh(self._follow, not jumped)
        elif self._hold_until and time.monotonic() >= self._hold_until:
            self._hold_until = 0.0
            self._follow()

    # ── Scrolling by hand ──────────────────────────────────────
    def _hold(self) -> None:
        self._hold_until = time.monotonic() + self.HOLD

    def _on_mouse_scroll_down(self, event) -> None:
        self._hold()                           # Textual calls the base handler too

    def _on_mouse_scroll_up(self, event) -> None:
        self._hold()

    def action_scroll_down(self) -> None:
        self._hold()
        super().action_scroll_down()

    def action_scroll_up(self) -> None:
        self._hold()
        super().action_scroll_up()

    def action_page_down(self) -> None:
        self._hold()
        super().action_page_down()

    def action_page_up(self) -> None:
        self._hold()
        super().action_page_up()


# ── Queue ──────────────────────────────────────────────────────
class Queue(OptionList):
    BINDINGS = VIM_LIST

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.tracks: list[dict] = []
        self._label_width = 0

    def label_width(self) -> int:
        return max(self.content_size.width - 2, 10)   # room for the scrollbar

    def on_resize(self) -> None:
        # the queue usually loads before the pane has its final size
        if self.label_width() != self._label_width:
            self.set_queue(self.tracks)

    def set_queue(self, tracks: list[dict]) -> None:
        self.tracks = tracks[:50]
        self._label_width = self.label_width()
        keep = self.highlighted
        self.clear_options()
        if not tracks:
            self.add_option(Option(Text("Queue is empty", style="dim"), disabled=True))
            return
        self.add_options([Option(self._label(t), id=f"q{i}") for i, t in enumerate(self.tracks)])
        if keep is not None and keep < self.option_count:
            self.highlighted = keep

    def _label(self, t: dict) -> Text:
        width = self._label_width
        name, artists = clean(t.get("name", "")), clean(", ".join(a["name"] for a in t.get("artists", [])))
        if _minis_on(self, "track"):
            return _mini_label(self, t, name, artists, width)
        label = Text(no_wrap=True, overflow="ellipsis")
        label.append(name)
        if artists:
            label.append(f"  {artists}", style="dim")
        label.truncate(width, overflow="ellipsis")
        return label

    def refresh_minis(self) -> None:
        for i, t in enumerate(self.tracks):
            self.replace_option_prompt(f"q{i}", self._label(t))
