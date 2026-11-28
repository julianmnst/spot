"""spot — Textual app."""

import asyncio
import json
import os
import signal
import subprocess

import httpx
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Input, OptionList, Static

from spot import backend, cover, lyrics, settings, theme
from spot.api import Api, SpotifyError
from spot.details import Details, image_url
from spot.pagehead import PageHeader
from spot.textfit import clean
from spot.config import LAST_CONTEXT, PID_FILE
from spot.mpris import Mpris
from spot.nowplaying import NowPlaying, fmt_time
from spot.panes import (Item, Items, Library, Lyrics, Queue, album_item, artist_item,
                        playlist_item, track_item)

WIDE = 140             # columns: above this, all panes side by side
STACK_MIN_HEIGHT = 36  # rows: below this (and not wide), only the player is shown

# pane id -> (number key, border title)
PANES = {
    "library": ("1", "Library"),
    "items": ("2", "Tracks"),
    "lyrics": ("3", "Lyrics"),
    "queue": ("4", "Queue"),
    "nowplaying": ("0", "spot"),
}


class KeyHints(Static):
    DEFAULT_CSS = "KeyHints { height: 1; padding: 0 1; color: $muted; }"


class SpotApp(App):
    CSS = """
    Screen { background: $background; }
    #panes { height: 1fr; }
    #panes > *, #side > * {
        border: solid $inactive; border-title-color: $muted; border-title-style: bold;
        background: $background; height: 1fr;
    }
    #panes > *:focus-within, #side > *:focus-within, #panes > *:focus { border: solid $primary; border-title-color: $primary; }
    #side { border: none; padding: 0; }
    #tracks { height: 1fr; }
    #library { width: 28; }
    #side { width: 38; }
    #search { dock: top; display: none; border: solid $primary; background: $background; height: 3; }
    #search.visible { display: block; }
    DataTable { scrollbar-size-vertical: 1; scrollbar-size-horizontal: 0; overflow-x: hidden; }
    DataTable > .datatable--header { background: $background; color: $muted; text-style: bold; }
    DataTable > .datatable--cursor { background: $selection; color: $foreground; text-style: bold; }
    DataTable:blur > .datatable--cursor { background: $panel; }
    OptionList { scrollbar-size-vertical: 1; }
    OptionList > .option-list--option-highlighted { background: $selection; color: $foreground; text-style: bold; }
    OptionList:blur > .option-list--option-highlighted { background: $panel; }
    """

    BINDINGS = [
        Binding("space", "play_pause", "play/pause"),
        Binding("n", "next", "next"),
        Binding("p", "previous", "prev"),
        Binding("plus,equals_sign", "volume(5)", "vol+"),
        Binding("minus", "volume(-5)", "vol-"),
        Binding("period", "seek(10)", "+10s"),
        Binding("comma", "seek(-10)", "-10s"),
        Binding("s", "shuffle", "shuffle"),
        Binding("r", "repeat", "repeat"),
        Binding("f", "like", "like"),
        Binding("slash", "search", "search"),
        Binding("c", "cycle_cover", "cover style"),
        Binding("o", "open_album", "go to album"),
        Binding("0", "pane('nowplaying')", show=False),
        Binding("1", "pane('library')", show=False),
        Binding("2", "pane('items')", show=False),
        Binding("3", "pane('lyrics')", show=False),
        Binding("4", "pane('queue')", show=False),
        Binding("tab,l", "cycle(1)", show=False),
        Binding("shift+tab,h", "cycle(-1)", show=False),
        Binding("q", "quit_spot", "quit"),
    ]

    def __init__(self, api: Api) -> None:
        super().__init__()
        self.api = api
        self.mpris = Mpris()
        self.http = httpx.AsyncClient()
        self.started_backend = False
        self.current_track = ""
        self.me_id = ""
        self.solo: str | None = None          # pane shown alone (when it does not fit)
        self.player_only = False              # 0 toggles: hide every pane but the player
        self.view: dict = {}                  # what Items shows
        self.history: list[dict] = []         # previous views, for back
        self.play_context: dict = {}          # {"name", "uris"} of what spot started
        self.theme_mtime = theme.mtime()
        self.settings = settings.load()
        self.settings_mtime = self._settings_mtime()
        self.register_theme(theme.to_textual(theme.load()))
        self.theme = "spot"

    def get_theme_variable_defaults(self) -> dict[str, str]:
        c = theme.load()
        return {"muted": "#" + c["muted"], "inactive": "#" + c["inactive"], "selection": "#" + c["sel"]}

    # ── Layout ─────────────────────────────────────────────────
    def compose(self) -> ComposeResult:
        yield Input(placeholder="Search Spotify…", id="search")
        with Horizontal(id="panes"):
            yield Library(id="library")
            yield NowPlaying(id="nowplaying")
            with Vertical(id="items"):
                yield PageHeader(id="page")
                yield Items(id="tracks")
            with Vertical(id="side"):
                yield Lyrics(id="lyrics")
                yield Queue(id="queue")
        yield KeyHints(self.hints())

    def hints(self) -> Text:
        t = Text()
        for key, label in [("space", "play"), ("n/p", "next/prev"), ("/", "search"), ("1-4", "panes"), ("0", "player"),
                           ("i", "info"), ("o", "album"), ("a", "queue"), ("f", "like"), ("s/r", "shuffle/repeat"), ("q", "quit")]:
            t.append(key, "bold")
            t.append(f" {label}  ")
        return t

    def on_mount(self) -> None:
        for pid, (key, title) in PANES.items():
            self.query_one(f"#{pid}").border_title = title if pid == "nowplaying" else f"[{key}] {title}"
        self.apply_theme()
        self.apply_settings()
        self.apply_layout()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(sig, lambda: self.call_later(self.action_quit_spot))
        self.set_interval(2, self.watch_theme_file)
        self.set_interval(0.5, self.tick)
        self.startup()
        self.load_library()

    def on_resize(self, event) -> None:
        self.apply_layout(event.size.width, event.size.height)

    def visible_panes(self) -> list[str]:
        if self.solo:
            return [self.solo]
        if self.player_only:
            return ["nowplaying"]
        w, h = getattr(self, "_dims", (self.size.width, self.size.height))
        if w > WIDE:
            return ["library", "nowplaying", "items", "lyrics", "queue"]
        if h >= STACK_MIN_HEIGHT:          # tall enough: tracks go below the player
            return ["nowplaying", "items"]
        return ["nowplaying"]              # short: the player gets the whole window

    def stacked(self) -> bool:
        w, _ = getattr(self, "_dims", (self.size.width, self.size.height))
        return self.visible_panes() == ["nowplaying", "items"] and w <= WIDE

    def apply_layout(self, width: int | None = None, height: int | None = None) -> None:
        if width is not None and height is not None:
            self._dims = (width, height)
        w, h = getattr(self, "_dims", (self.size.width, self.size.height))
        vis = self.visible_panes()
        for pid in PANES:
            self.query_one(f"#{pid}").display = pid in vis
        side = self.query_one("#side")
        side.display = "lyrics" in vis or "queue" in vis
        side.styles.width = "1fr" if self.solo in ("lyrics", "queue") else 38
        # library: ~22% of the window, between 30 and 48 columns
        self.query_one("#library").styles.width = "1fr" if self.solo == "library" else max(30, min(48, int(w * 0.22)))
        np, items = self.query_one("#nowplaying"), self.query_one("#items")
        np.set_class(h < 30, "tight")
        header = self.query_one(PageHeader)
        if header.show_cover != ("nowplaying" not in vis):
            header.show_cover = "nowplaying" not in vis
            header.refresh(layout=True)
        panes = self.query_one("#panes")
        if self.stacked():
            panes.styles.layout = "vertical"
            np.styles.width = items.styles.width = "1fr"
            # height where the cover stops growing (it is limited by the width beside the info)
            cover_rows = max(6, (w - 2 - 2 - NowPlaying.SIDE_INFO_MIN - 3) // 2)
            np.styles.height = min(h // 2, cover_rows + 2 + (0 if h < 30 else 2))
            items.styles.height = "1fr"
        else:
            panes.styles.layout = "horizontal"
            np.styles.height = items.styles.height = "1fr"
            np.styles.width = "1fr"
            items.styles.width = "1.3fr" if len(vis) > 1 else "1fr"
        if self.focused is None or not self._is_visible(self.focused, vis):
            self.focus_pane("items" if "items" in vis and not self.solo else vis[0])

    def _is_visible(self, widget, vis: list[str] | None = None) -> bool:
        for pid in vis or self.visible_panes():
            pane = self.query_one(f"#{pid}")
            if widget is pane or pane in widget.ancestors:
                return True
        return False

    def focus_pane(self, pid: str) -> None:
        (self.query_one(Items) if pid == "items" else self.query_one(f"#{pid}")).focus()

    def action_pane(self, pid: str) -> None:
        if pid == "nowplaying":
            if self.solo:
                self.solo = None              # back from a pane shown alone
            else:
                self.player_only = not self.player_only
            self.apply_layout()
            return
        if self.solo == pid:
            self.solo = None
        elif pid in self.visible_panes():
            self.focus_pane(pid)
            return
        else:
            self.solo = pid
        self.apply_layout()
        self.focus_pane(pid if pid in self.visible_panes() else self.visible_panes()[0])
        if pid == "queue":
            self.refresh_queue()

    def action_cycle(self, step: int) -> None:
        vis = self.visible_panes()
        cur = next((p for p in vis if self.focused and (self.focused.id == p or self.query_one(f"#{p}") in self.focused.ancestors)), vis[0])
        self.focus_pane(vis[(vis.index(cur) + step) % len(vis)])

    # ── Theme ──────────────────────────────────────────────────
    def apply_theme(self) -> None:
        colors = theme.load()
        self.np.pal = colors
        self.query_one(Lyrics).accent = "#" + colors["a1"]
        self.register_theme(theme.to_textual(colors))
        self.theme = "spot"
        self.refresh_css()
        self.np.refresh()

    def watch_theme_file(self) -> None:
        m = theme.mtime()
        if m != self.theme_mtime:
            self.theme_mtime = m
            self.apply_theme()
        m = self._settings_mtime()
        if m != self.settings_mtime:           # config.toml edited by hand
            self.settings_mtime = m
            self.settings = settings.load()
            self.apply_settings()

    @staticmethod
    def _settings_mtime() -> float:
        try:
            return settings.CONFIG_FILE.stat().st_mtime
        except OSError:
            return 0.0

    def apply_settings(self) -> None:
        style = self.settings.get("cover_style", "halfblocks")
        self.np.cover_style = style if style in cover.STYLES else "halfblocks"
        self.np.refresh()
        # every other cover follows the same style
        self.query_one(PageHeader).refresh(layout=True)
        for screen in self.screen_stack:
            if isinstance(screen, Details):
                screen.run_worker(screen.load(), exclusive=True)

    def action_cycle_cover(self) -> None:
        cur = self.np.cover_style
        nxt = cover.STYLES[(cover.STYLES.index(cur) + 1) % len(cover.STYLES)] if cur in cover.STYLES else cover.STYLES[0]
        self.settings["cover_style"] = nxt
        settings.save(self.settings)
        self.settings_mtime = self._settings_mtime()
        self.apply_settings()
        self.notify(f"Cover style: {nxt}", timeout=2)

    # ── Startup / polling ──────────────────────────────────────
    @property
    def np(self) -> NowPlaying:
        return self.query_one(NowPlaying)

    @work(exclusive=True, group="startup")
    async def startup(self) -> None:
        await self.mpris.connect()
        if not backend.is_running():
            backend.start()
            self.started_backend = True
            await backend.wait_for_window()
        backend.hide()
        for _ in range(60):
            if await self.mpris.is_available():
                break
            await asyncio.sleep(0.5)
        await asyncio.sleep(0.5)
        backend.hide()
        self.set_interval(1, self.poll)
        await self.poll()
        try:
            for _ in range(20):
                if await self.api.find_device(backend.DEVICE_NAME):
                    await self.api.transfer(self.api.device_id, play=False)
                    break
                await asyncio.sleep(1)
        except SpotifyError as e:
            self.notify(f"Could not select the playback device: {e}", severity="warning")

    async def poll(self) -> None:
        state = await self.mpris.poll()
        self.np.state = state
        if state.track_id and state.track_id != self.current_track:
            self.current_track = state.track_id
            uri = f"spotify:track:{state.track_id}"
            self.query_one(Items).mark_playing(uri)
            self.load_track(state.track_id, state.art_url)
            self.load_lyrics(state.title, ", ".join(state.artists), state.album, state.length)
            self.refresh_queue()

    def tick(self) -> None:
        self.np.refresh()
        self.query_one(Lyrics).update_position(self.np.state.position)

    @work(exclusive=True, group="track")
    async def load_track(self, track_id: str, art_url: str) -> None:
        np = self.np
        np.liked, np.year, np.position_text = False, "", ""
        np.image = await cover.fetch(art_url, self.http)
        np.refresh()
        try:
            t = await self.api.track(track_id)
            album = t.get("album", {})
            np.year = (album.get("release_date") or "")[:4]
            uris = self.play_context.get("uris", [])
            if t.get("uri") in uris:
                np.position_text = f"Track {uris.index(t['uri']) + 1}/{len(uris)} · {self.play_context['name']}"
            elif album.get("total_tracks"):
                np.position_text = f"Track {t.get('track_number', '?')}/{album['total_tracks']}"
            np.liked = await self.api.is_liked(t["uri"])
        except (SpotifyError, KeyError, ValueError, httpx.HTTPError):
            pass
        np.refresh()

    @work(exclusive=True, group="lyrics")
    async def load_lyrics(self, title: str, artist: str, album: str, length: float) -> None:
        pane = self.query_one(Lyrics)
        pane.set_lyrics([], "", "Loading lyrics…")
        synced, plain = await lyrics.fetch(self.http, title, artist, album, length)
        pane.set_lyrics(synced, plain)

    @work(exclusive=True, group="queue")
    async def refresh_queue(self) -> None:
        try:
            self.query_one(Queue).set_queue(await self.api.queue())
        except SpotifyError:
            pass

    # ── Library and views ──────────────────────────────────────
    @work(exclusive=True, group="library")
    async def load_library(self) -> None:
        try:
            me = await self.api.me()
            self.me_id = me.get("id", "")
            playlists = [playlist_item(p) for p in await self.api.my_playlists() if p]
            albums = [album_item(a) for a in await self.api.my_albums()]
            artists = [artist_item(a) for a in await self.api.my_artists()]
        except SpotifyError as e:
            self.notify(f"Could not load your library: {e}", severity="error")
            return
        self.query_one(Library).set_library(playlists, albums, artists)
        if not self.view:
            self.initial_view()

    @work(exclusive=True, group="initial")
    async def initial_view(self) -> None:
        """At startup show where the current track comes from: the list spot last
        played it from if it is still in it, else its album, else Liked Songs."""
        for _ in range(16):
            if self.current_track:
                break
            await asyncio.sleep(0.5)
        if not self.current_track:
            self.open_item(Item("liked", "Liked Songs", uri="liked"), push=False, focus=False)
            return
        uri = f"spotify:track:{self.current_track}"
        try:
            saved = json.loads(LAST_CONTEXT.read_text())
        except (OSError, ValueError):
            saved = {}
        if uri in saved.get("uris", []) and saved.get("origin"):
            self.play_context = {"name": saved.get("name", ""), "uris": saved["uris"]}
            self.load_track(self.current_track, self.np.state.art_url)   # position in that list
            self.open_item(Item(**saved["origin"]), push=False, focus=False)
            return
        try:
            album = (await self.api.track(self.current_track)).get("album")
        except SpotifyError:
            album = None
        if album:
            self.open_item(album_item(album), push=False, focus=False)
        else:
            self.open_item(Item("liked", "Liked Songs", uri="liked"), push=False, focus=False)

    def save_context(self) -> None:
        origin: Item | None = self.view.get("origin")
        if not origin or not self.play_context.get("uris"):
            LAST_CONTEXT.unlink(missing_ok=True)
            return
        data = {k: origin.data.get(k) for k in ("id", "uri", "name", "artists", "release_date")} \
            if origin.kind == "album" else {}
        LAST_CONTEXT.write_text(json.dumps({
            "name": self.play_context["name"], "uris": self.play_context["uris"],
            "origin": {"kind": origin.kind, "name": origin.name, "sub": origin.sub, "extra": origin.extra,
                       "uri": origin.uri, "id": origin.id, "data": data},
        }))

    def show_view(self, view: dict, focus: bool = True, select_uri: str = "") -> None:
        self.view = view
        items = self.query_one(Items)
        self.query_one("#items").border_title = f"[2] {clean(view['title'])}"
        page = view.get("page")
        header = self.query_one(PageHeader)
        if page:
            header.set_page(page["image"], page["title"], page["lines"])
        else:
            header.clear()
        items.set_items(view["items"])
        items.mark_playing(f"spotify:track:{self.current_track}")
        if select_uri:
            for i, it in enumerate(view["items"]):
                if it.uri == select_uri:
                    items.move_cursor(row=i)
                    break
        if focus:
            if "items" not in self.visible_panes():
                self.action_pane("items")
            else:
                items.focus()

    @work(exclusive=True, group="view")
    async def open_item(self, item: Item, push: bool = True, focus: bool = True, select_uri: str = "") -> None:
        try:
            if item.kind == "liked":
                tracks = await self.api.liked_tracks()
                view = {"title": "Liked Songs", "items": [track_item(t) for t in tracks if t],
                        "context": f"spotify:user:{self.me_id}:collection"}
            elif item.kind == "album":
                album = await self.api.get(f"/albums/{item.id}")
                tracks = await self.api.album_tracks(item.id)
                for t in tracks:
                    t.setdefault("album", album)
                year = (album.get("release_date") or "")[:4]
                total = sum((t.get("duration_ms") or 0) for t in tracks) / 1000
                info = [(item.sub, "a1"),
                        ((album.get("album_type") or "album").capitalize() + (f" · {year}" if year else ""), "a2"),
                        (f"{len(tracks)} tracks · {fmt_time(total)}", "muted")]
                if album.get("label"):
                    info.append((album["label"], "muted"))
                view = {"title": f"{item.name} · {item.sub}", "items": [track_item(t) for t in tracks],
                        "context": item.uri, "page": await self.page(album, item.name, info)}
            elif item.kind == "playlist":
                try:
                    tracks = await self.api.playlist_items(item.id)
                    items = [track_item(t) for t in tracks if t.get("type", "track") == "track"]
                except SpotifyError:
                    items = [Item("info", "Track list not available (Spotify only shares it for your own playlists)",
                                  "Enter plays the playlist", uri=item.uri)]
                d = item.data or {}
                total = (d.get("items") or d.get("tracks") or {}).get("total")
                info = [(f"Playlist by {item.sub}" if item.sub else "Playlist", "a1")]
                if total is not None:
                    info.append((f"{total} tracks", "a2"))
                if d.get("description"):
                    info.append((d["description"][:120], "muted"))
                view = {"title": item.name, "items": items, "context": item.uri,
                        "page": await self.page(d, item.name, info)}
            elif item.kind == "artist":
                top = await self.api.artist_top_tracks(item.id, item.name)
                albums = await self.api.artist_albums(item.id)
                info = [("Artist", "a1"), (f"{len(albums)} albums and singles", "a2"),
                        ("Popular tracks, then albums", "muted")]
                view = {"title": item.name, "items": [track_item(t) for t in top] + [album_item(a) for a in albums],
                        "context": None, "page": await self.page(item.data or {}, item.name, info)}
            else:
                return
        except SpotifyError as e:
            self.notify(str(e), severity="error")
            return
        view["origin"] = item
        if push and self.view:
            self.history.append(self.view)
        self.show_view(view, focus, select_uri)

    @on(OptionList.OptionSelected, "#library")
    def library_selected(self, event: OptionList.OptionSelected) -> None:
        item = self.query_one(Library).items.get(event.option.id or "")
        if item:
            self.history.clear()
            self.open_item(item, push=False)

    @on(DataTable.RowSelected, "#tracks")
    async def item_selected(self, event: DataTable.RowSelected) -> None:
        item = self.query_one(Items).selected_item()
        if not item:
            return
        if self.view.get("search") and item.kind == "track":
            self.action_details()
        elif item.kind == "track":
            await self.play_track(item)
        elif item.kind == "info" and item.uri:
            await self.play(context_uri=item.uri, name=self.view.get("title", ""))
        else:
            self.open_item(item)

    async def page(self, data: dict, title: str, lines: list) -> dict:
        """Header of an album / artist / playlist page."""
        img = await cover.fetch(image_url(Item("album", title, data=data)), self.http)
        return {"image": img, "title": title, "lines": lines}

    # ── Details and album ──────────────────────────────────────
    def action_details(self) -> None:
        item = self.query_one(Items).selected_item()
        if not item or item.kind not in ("track", "album", "artist", "playlist"):
            return
        self.push_screen(Details(item), lambda result: self.run_worker(self.details_action(item, result)))

    async def details_action(self, item: Item, result: str | None) -> None:
        if result == "play":
            if item.kind == "track":
                await self.play_track(item)
            else:
                await self.play(context_uri=item.uri, name=item.name)
        elif result == "open":
            self.open_item(item)
        elif result == "album":
            self.open_album_of(item)
        elif result == "queue":
            try:
                await self.api.queue_add(item.uri)
                self.notify(f"Queued: {item.name}")
                self.refresh_queue()
            except SpotifyError as e:
                self.notify(str(e), severity="error")

    def open_album_of(self, track: Item) -> None:
        album = (track.data or {}).get("album")
        if album and album.get("id"):
            self.open_item(album_item(album), select_uri=track.uri)

    async def action_open_album(self) -> None:
        """o: album of the selected track, or of the current track from the player."""
        focused = self.focused
        if isinstance(focused, Items):
            item = focused.selected_item()
            if item and item.kind == "track":
                self.open_album_of(item)
            return
        if self.current_track:
            try:
                self.open_album_of(track_item(await self.api.track(self.current_track)))
            except SpotifyError as e:
                self.notify(str(e), severity="error")

    async def play_track(self, item: Item) -> None:
        tracks = [i for i in self.view.get("items", []) if i.kind == "track"]
        ctx = self.view.get("context")
        name = self.view.get("title", "")
        if ctx:
            await self.play(context_uri=ctx, offset_uri=item.uri, name=name, listed=[t.uri for t in tracks])
        elif self.view.get("search"):
            album = item.data.get("album") or {}
            await self.play(context_uri=album.get("uri"), offset_uri=item.uri, name=album.get("name", ""))
        else:
            await self.play(uris=[t.uri for t in tracks], offset_uri=item.uri, name=name)

    async def play(self, context_uri: str | None = None, uris: list[str] | None = None,
                   offset_uri: str | None = None, name: str = "", listed: list[str] | None = None) -> None:
        self.play_context = {"name": name, "uris": listed if listed is not None else (uris or [])}
        try:
            await self.api.play(context_uri=context_uri, uris=uris, offset_uri=offset_uri)
        except SpotifyError as e:
            self.notify(f"Could not play: {e}", severity="error")
            return
        self.save_context()
        self.current_track = ""      # force reload of track info with the new context
        await asyncio.sleep(0.6)
        await self.poll()

    def action_back(self) -> None:
        if self.history:
            self.show_view(self.history.pop())
        elif self.solo:
            self.solo = None
            self.apply_layout()

    # ── Search ─────────────────────────────────────────────────
    def action_search(self) -> None:
        box = self.query_one("#search", Input)
        box.add_class("visible")
        box.value = ""
        box.focus()

    @on(Input.Submitted, "#search")
    def search_submitted(self, event: Input.Submitted) -> None:
        self.close_search()
        if event.value.strip():
            self.run_search(event.value.strip())

    def close_search(self) -> None:
        self.query_one("#search").remove_class("visible")
        self.apply_layout()

    def on_key(self, event) -> None:
        if event.key == "escape" and self.query_one("#search").has_class("visible"):
            self.close_search()
            event.stop()

    @work(exclusive=True, group="view")
    async def run_search(self, q: str) -> None:
        try:
            r = await self.api.search(q, limit=10)
        except SpotifyError as e:
            self.notify(str(e), severity="error")
            return
        items = [track_item(t) for t in (r.get("tracks") or {}).get("items", []) if t]
        items += [album_item(a) for a in (r.get("albums") or {}).get("items", []) if a]
        items += [artist_item(a) for a in (r.get("artists") or {}).get("items", []) if a]
        items += [playlist_item(p) for p in (r.get("playlists") or {}).get("items", []) if p]
        if self.view:
            self.history.append(self.view)
        self.show_view({"title": f"Search: {q}", "items": items, "context": None, "search": True})

    # ── Playback actions ───────────────────────────────────────
    async def _safe(self, coro) -> None:
        try:
            await coro
        except Exception as e:
            self.notify(str(e) or type(e).__name__, severity="error")
        await asyncio.sleep(0.15)
        await self.poll()

    async def action_play_pause(self) -> None:
        await self._safe(self.mpris.play_pause())

    async def action_next(self) -> None:
        await self._safe(self.mpris.next())

    async def action_previous(self) -> None:
        await self._safe(self.mpris.previous())

    async def action_seek(self, seconds: int) -> None:
        await self._safe(self.mpris.seek(seconds))

    async def action_volume(self, delta: int) -> None:
        target = round(self.np.state.volume * 100) + delta
        try:
            await self.mpris.set_volume(target / 100)
        except Exception:
            await self._safe(self.api.set_volume(target))
            return
        await self._safe(asyncio.sleep(0))

    async def action_shuffle(self) -> None:
        on_ = not self.np.state.shuffle
        try:
            await self.mpris.set_shuffle(on_)
        except Exception:
            await self._safe(self.api.set_shuffle(on_))
            return
        await self._safe(asyncio.sleep(0))

    async def action_repeat(self) -> None:
        nxt = {"None": "Playlist", "Playlist": "Track", "Track": "None"}[self.np.state.loop]
        try:
            await self.mpris.set_loop(nxt)
        except Exception:
            await self._safe(self.api.set_repeat({"None": "off", "Playlist": "context", "Track": "track"}[nxt]))
            return
        await self._safe(asyncio.sleep(0))

    async def action_like(self) -> None:
        if not self.current_track:
            return
        np = self.np
        try:
            await self.api.set_liked(f"spotify:track:{self.current_track}", not np.liked)
            np.liked = not np.liked
            self.notify("Added to Liked Songs" if np.liked else "Removed from Liked Songs")
        except SpotifyError as e:
            self.notify(str(e), severity="error")
        np.refresh()

    async def action_queue_add(self) -> None:
        item = self.query_one(Items).selected_item()
        if not item or item.kind != "track":
            return
        try:
            await self.api.queue_add(item.uri)
            self.notify(f"Queued: {item.name}")
            self.refresh_queue()
        except SpotifyError as e:
            self.notify(str(e), severity="error")

    async def action_quit_spot(self) -> None:
        try:
            if self.np.state.playing:
                await self.mpris.pause()
        except Exception:
            pass
        if self.started_backend:
            backend.stop()
        await self.http.aclose()
        await self.api.close()
        self.exit()


def main() -> None:
    api = Api()   # logs in on first run, before the TUI takes the terminal
    PID_FILE.write_text(str(os.getpid()))
    app = SpotApp(api)
    try:
        app.run()
    finally:
        if app.return_code:            # crashed: stop the music like a normal quit would
            subprocess.run(["playerctl", "-p", "spotify", "pause"], capture_output=True)
            if app.started_backend:
                backend.stop()
        try:
            if PID_FILE.read_text() == str(os.getpid()):
                PID_FILE.unlink()
        except OSError:
            pass
