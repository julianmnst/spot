"""Library, item list (tracks / search results), lyrics and queue panes."""

from dataclasses import dataclass, field

from rich.text import Text
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import DataTable, OptionList, Static
from textual.widgets.option_list import Option

from spot.nowplaying import fmt_time
from spot.textfit import clean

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

        add(Item("liked", "Liked Songs", uri="liked"), Text("♥ Liked Songs", style="bold"))
        for title, group in (("PLAYLISTS", playlists), ("ALBUMS", albums), ("ARTISTS", artists)):
            if not group:
                continue
            opts.append(None)
            opts.append(Option(Text(title, style="bold dim"), disabled=True))
            for it in group:
                label = it.name if it.kind != "album" else f"{it.name} · {it.sub}"
                add(it, _clip(" ".join(label.split()), width))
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
        super().__init__(cursor_type="row", zebra_stripes=False, show_header=True, **kw)
        self.items: list[Item] = []
        self.current_uri = ""

    def on_mount(self) -> None:
        self.add_column(" ", key="mark", width=2)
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
        self.clear()
        w = max(self.size.width - 2 - 6 - 8 - 1, 20)   # mark, extra, cell padding, scrollbar
        tw, bw = int(w * 0.6), int(w * 0.4)
        self.columns["title"].width, self.columns["by"].width = tw, bw
        self.columns["title"].auto_width = self.columns["by"].auto_width = False
        for i, it in enumerate(items):
            self.add_row(self._mark(it), self._fit(it.name, tw, "bold" if it.kind != "track" else ""),
                         self._fit(it.sub, bw, "dim"), Text(it.extra, style="dim", justify="right"), key=str(i))
        self.move_cursor(row=min(cursor or 0, max(0, len(items) - 1)))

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
    BINDINGS = [Binding("j", "scroll_down", show=False), Binding("k", "scroll_up", show=False)]
    DEFAULT_CSS = """
    Lyrics > Static { width: 100%; padding: 0 1; }
    """

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.synced: list[tuple[float, str]] = []
        self.plain = ""
        self.active = -1
        self.accent = "#7e9cd8"
        self.body = Static("")

    def compose(self):
        yield self.body

    def set_lyrics(self, synced: list[tuple[float, str]], plain: str, message: str = "") -> None:
        synced = [(ts, clean(line)) for ts, line in synced]
        plain = clean(plain)
        self.synced, self.plain, self.active = synced, plain, -1
        if message:
            self.body.update(Text(message, style="dim"))
        elif synced:
            self._render_synced()
        elif plain:
            self.body.update(Text(plain))
        else:
            self.body.update(Text("No lyrics found", style="dim"))
        self.scroll_home(animate=False)

    def _render_synced(self) -> None:
        t = Text()
        for i, (_, line) in enumerate(self.synced):
            if i == self.active:
                t.append((line or "♪") + "\n", style=f"bold {self.accent}")
            else:
                t.append((line or "♪") + "\n", style="" if i > self.active else "dim")
        self.body.update(t)

    def update_position(self, pos: float) -> None:
        if not self.synced:
            return
        idx = -1
        for i, (ts, _) in enumerate(self.synced):
            if ts <= pos + 0.3:
                idx = i
            else:
                break
        if idx != self.active:
            self.active = idx
            self._render_synced()
            target = max(0, idx - self.size.height // 2 + 1)
            self.scroll_to(y=target, animate=True, duration=0.3)


# ── Queue ──────────────────────────────────────────────────────
class Queue(OptionList):
    BINDINGS = VIM_LIST

    def set_queue(self, tracks: list[dict]) -> None:
        self.clear_options()
        if not tracks:
            self.add_option(Option(Text("Queue is empty", style="dim"), disabled=True))
            return
        width = max(self.size.width - 6, 10)
        for i, t in enumerate(tracks[:50]):
            label = Text(no_wrap=True, overflow="ellipsis")
            label.append(clean(t.get("name", "")))
            artists = clean(", ".join(a["name"] for a in t.get("artists", [])))
            if artists:
                label.append(f"  {artists}", style="dim")
            label.truncate(width, overflow="ellipsis")
            self.add_option(Option(label, id=f"q{i}"))
