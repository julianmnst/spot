"""Details of a track, album, artist or playlist: cover art, info and actions."""

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

from spot import cover
from spot.nowplaying import fmt_time
from spot.panes import Item
from spot.textfit import clean

COVER_COLS = 32


def image_url(item: Item) -> str:
    d = item.data or {}
    images = d.get("images") or (d.get("album") or {}).get("images") or []
    return images[0]["url"] if images else ""


def actions_for(kind: str) -> list[tuple[str, str]]:
    return {
        "track": [("enter", "play"), ("o", "go to album"), ("a", "add to queue")],
        "album": [("enter", "open"), ("p", "play album")],
        "artist": [("enter", "open"), ("p", "play artist")],
        "playlist": [("enter", "open"), ("p", "play playlist")],
    }.get(kind, []) + [("esc", "close")]


class Details(ModalScreen):
    DEFAULT_CSS = """
    Details { align: center middle; background: $background 60%; }
    #box { width: auto; max-width: 96; height: auto; border: solid $primary;
           border-title-color: $primary; border-title-style: bold; background: $background; padding: 1 2; }
    #cover { width: auto; height: auto; margin-right: 3; }
    #info { width: 52; height: auto; }
    #text, #actions { height: auto; }
    #actions { margin-top: 1; color: $muted; }
    """

    BINDINGS = [
        Binding("escape,q,i", "dismiss", show=False),
        Binding("enter", "primary", show=False),
        Binding("p", "play", show=False),
        Binding("o", "album", show=False),
        Binding("a", "queue", show=False),
    ]

    def __init__(self, item: Item) -> None:
        super().__init__()
        self.item = item
        self.extra: dict = {}

    def compose(self) -> ComposeResult:
        with Horizontal(id="box"):
            yield Static(id="cover")
            with Vertical(id="info"):
                yield Static(id="text")
                yield Static(id="actions")

    def on_mount(self) -> None:
        self.query_one("#box").border_title = self.item.kind.capitalize()
        self.render_info()
        self.run_worker(self.load(), exclusive=True)

    def pal(self, key: str) -> str:
        return "#" + self.app.np.pal[key]

    def render_info(self) -> None:
        it, d, c = self.item, self.item.data or {}, self.pal
        t = Text()
        t.append(clean(it.name) + "\n", f"bold {c('fg')}")
        if it.kind == "track":
            album = d.get("album") or {}
            t.append(clean(it.sub) + "\n", c("a1"))
            t.append(clean(album.get("name", "")), c("a2"))
            year = (album.get("release_date") or "")[:4]
            t.append(f" · {year}\n" if year else "\n", c("muted"))
            t.append("\n")
            n, total = d.get("track_number"), album.get("total_tracks")
            if n and total:
                t.append(f"Track {n}/{total}   ", c("muted"))
            t.append(fmt_time((d.get("duration_ms") or 0) / 1000), c("muted"))
            if d.get("explicit"):
                t.append("   [E]", c("muted"))
        elif it.kind == "album":
            t.append(clean(it.sub) + "\n", c("a1"))
            kind = (d.get("album_type") or "album").capitalize()
            year = (d.get("release_date") or "")[:4]
            t.append(f"{kind}" + (f" · {year}" if year else "") + "\n", c("a2"))
            t.append("\n")
            if d.get("total_tracks"):
                t.append(f"{d['total_tracks']} tracks", c("muted"))
            if self.extra.get("duration"):
                t.append(f" · {fmt_time(self.extra['duration'])}", c("muted"))
            if self.extra.get("label"):
                t.append(f"\n{clean(self.extra['label'])}", c("muted"))
        elif it.kind == "artist":
            t.append("Artist\n", c("a2"))
            if self.extra.get("albums") is not None:
                t.append(f"\n{self.extra['albums']} albums and singles", c("muted"))
            for name in self.extra.get("top", [])[:5]:
                t.append(f"\n♪ {clean(name)}", c("muted"))
        elif it.kind == "playlist":
            t.append(f"by {clean(it.sub)}\n" if it.sub else "\n", c("a1"))
            total = (d.get("items") or d.get("tracks") or {}).get("total")
            if total is not None:
                t.append(f"{total} tracks\n", c("a2"))
            desc = clean(d.get("description") or "")
            if desc:
                t.append("\n" + desc[:200], c("muted"))
        self.query_one("#text", Static).update(t)

        hint = Text()
        for key, label in actions_for(it.kind):     # one action per line
            hint.append(f"{key:>5}", f"bold {c('a1')}")
            hint.append(f"  {label}\n")
        hint.rstrip()
        self.query_one("#actions", Static).update(hint)

    async def load(self) -> None:
        app = self.app
        img = await cover.fetch(image_url(self.item), app.http)
        art = cover.render(img, COVER_COLS, COVER_COLS // 2, self.pal("inactive"),
                           app.np.cover_style, self.pal("a1"))
        self.query_one("#cover", Static).update(art)
        try:
            if self.item.kind == "album":
                a = await app.api.get(f"/albums/{self.item.id}")
                tracks = (a.get("tracks") or {}).get("items", [])
                self.extra = {"label": a.get("label"),
                              "duration": sum((t.get("duration_ms") or 0) for t in tracks) / 1000}
            elif self.item.kind == "artist":
                top = await app.api.artist_top_tracks(self.item.id, self.item.name, limit=5)
                self.extra = {"top": [t["name"] for t in top]}
        except Exception:
            pass
        self.render_info()

    # ── Actions (handled by the app) ───────────────────────────
    def action_primary(self) -> None:
        self.dismiss("play" if self.item.kind == "track" else "open")

    def action_play(self) -> None:
        if self.item.kind != "track":
            self.dismiss("play")

    def action_album(self) -> None:
        if self.item.kind == "track":
            self.dismiss("album")

    def action_queue(self) -> None:
        if self.item.kind == "track":
            self.dismiss("queue")
