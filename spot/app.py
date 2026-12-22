"""spot — Textual app."""

import argparse
import asyncio
import dataclasses
import json
import os
import signal
import sys
import threading

import httpx
from PIL import Image
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Input, OptionList, Static

from spot import __version__, auth, changelog, cover, env, lyrics, minis, palette, player, reel, resolve, settings, share, sharing, shot, taskbar, theme, update, visuals, zine
from spot.api import Api, SpotifyError
from spot.details import Details, image_url
from spot.pagehead import PageHeader
from spot.textfit import clean
from spot.config import LAST_CONTEXT, PID_FILE
from spot.nowplaying import NowPlaying, fmt_time
from spot.panes import (Item, Items, Library, Lyrics, Queue, album_item, artist_item,
                        playlist_item, track_item)
from spot.player import PlayerError
from spot.help import Help, News
from spot.sharing import Choose
from spot.listen import Listener
from spot.setup import SetupScreen
from spot.smtc import SmtcPlayer
from spot.stage import Stage

WIDE = 140             # columns: above this, all panes side by side
LYRICS_SIDE_BY_SIDE = 100   # columns: lyrics mode puts the player beside the lyrics, else above
STACK_MIN_HEIGHT = 36  # rows: below this (and not wide), only the player is shown

HIDEABLE = ["library", "items", "lyrics", "queue"]

UPDATE = "update"      # what the app returns to be updated and started again

# pane id -> (number key, border title)
PANES = {
    "library": ("1", "Library"),
    "items": ("2", "Tracks"),
    "lyrics": ("3", "Lyrics"),
    "queue": ("4", "Queue"),
    "nowplaying": ("0", "spot"),
    "stage": ("x", "Visuals"),
}


class KeyHints(Static):
    DEFAULT_CSS = "KeyHints { height: 1; padding: 0 1; color: $muted; }"


class SpotApp(App):
    CSS = """
    Screen { background: $background; }
    #panes { height: 1fr; layout: grid; grid-gutter: 0; }
    #panes > * {
        border: solid $inactive; border-title-color: $muted; border-title-style: bold;
        background: $background; width: 1fr; height: 1fr;
    }
    #panes > *:focus-within, #panes > *:focus { border: solid $primary; border-title-color: $primary; }
    #panes > #stage.full { border: none; }
    #tracks { height: 1fr; }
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
        Binding("full_stop,period", "seek(10)", "+10s"),
        Binding("comma", "seek(-10)", "-10s"),
        Binding("s", "shuffle", "shuffle"),
        Binding("r", "repeat", "repeat"),
        Binding("f", "like", "like"),
        Binding("slash", "search", "search"),
        Binding("c", "cycle_cover", "cover style"),
        Binding("o", "open_album", "go to album"),
        Binding("v", "lyrics_mode", "lyrics mode"),
        Binding("x", "visuals", "visuals"),
        Binding("X", "full_visuals", show=False),
        Binding("m", "miniatures", "miniatures"),
        Binding("u", "update", "update"),
        Binding("w", "news", "what's new", show=False),
        Binding("b", "big_lyrics", "big lyrics"),
        Binding("t", "cover_colors", "colors from the cover"),
        Binding("y", "share", "share"),
        Binding("Z", "zine", show=False),
        Binding("Y", "share('image window')", "copy window", show=False),
        Binding("0", "pane('nowplaying')", show=False),
        Binding("1", "pane('library')", show=False),
        Binding("2", "pane('items')", show=False),
        Binding("3", "pane('lyrics')", show=False),
        Binding("4", "pane('queue')", show=False),
        # Shift+1..4 hide / show a pane (US, Latin American, Spanish, German and UK layouts)
        Binding("exclamation_mark", "toggle_pane('library')", show=False),
        Binding("at,quotation_mark", "toggle_pane('items')", show=False),
        Binding("number_sign,middle_dot,section_sign,pound_sign", "toggle_pane('lyrics')", show=False),
        Binding("dollar_sign", "toggle_pane('queue')", show=False),
        Binding("escape", "back", show=False),
        Binding("tab,l", "cycle(1)", show=False),
        Binding("shift+tab,h", "cycle(-1)", show=False),
        Binding("question_mark,f1", "help", "help"),
        Binding("q", "quit_spot", "quit"),
    ]

    def __init__(self, api: Api, system_player: player.Player | None = None, force_setup: bool = False) -> None:
        super().__init__()
        self.settings = settings.load()
        self.api = api
        self.player = system_player or player.create(self.settings["player"])
        self.force_setup = force_setup
        self.http = httpx.AsyncClient()
        self.cover_colors = True
        self.palette_of = None                # the cover the colors come from
        self.palette: dict = {}
        self.minis = minis.Minis(self.http, self.minis_ready)
        self.minis_timer = None
        self.current_key = ""                 # what is playing, as the system reports it
        self.current_track = ""               # its Spotify id, once known
        self.play_items: list[Item] = []      # tracks of the list spot started
        self.queue_tracks: list[dict] = []
        self.polling = False
        self.new_version = ""
        self.me_id = ""
        self.solo: str | None = None          # pane shown alone (when it does not fit)
        self.player_only = False              # 0 toggles: hide every pane but the player
        self.lyrics_mode = False              # v toggles: only the player and big lyrics
        self.visual_mode = False              # x toggles: only the visuals
        self.last_share, self.last_length = "image", str(reel.LENGTHS[0])     # what y offered first
        self.recording = False                # the key hints say so
        self._visual_pos = 0.0
        self._lines_from: list | None = None
        self.listener = Listener(linux_app=not isinstance(self.player, SmtcPlayer))
        self.view: dict = {}                  # what Items shows
        self.history: list[dict] = []         # previous views, for back
        self.play_context: dict = {}          # {"name", "uris"} of what spot started
        self.theme_mtime = theme.mtime()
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
            yield Lyrics(id="lyrics")
            yield Queue(id="queue")
            yield Stage(self.listener, id="stage")
        yield KeyHints(self.hints())

    def hints(self) -> Text:
        t = Text()
        for key, label in [("?", "help"), ("space", "play"), ("n/p", "next/prev"), ("/", "search"), ("1-4", "panes"), ("⇧1-4", "hide"), ("0", "player"),
                           ("v", "lyrics"), ("x", "visuals"), ("t", "colors"), ("m", "covers"), ("y", "share"), ("i", "info"), ("o", "album"), ("a", "queue"), ("f", "like"), ("s/r", "shuffle/repeat"), ("q", "quit")]:
            t.append(key, "bold")
            t.append(f" {label}  ")
        return t

    def on_mount(self) -> None:
        for pid, (key, title) in PANES.items():
            self.query_one(f"#{pid}").border_title = title if pid == "nowplaying" else f"\\[{key}] {title}"
        stage = self.query_one(Stage)
        stage.refresh_world, stage.on_change = self.fill_world, self.save_visuals
        self.apply_theme()
        self.apply_settings()
        self.apply_layout()
        self.handle_signals()
        self.set_interval(2, self.watch_theme_file)
        self.set_interval(0.5, self.tick)
        self.set_interval(0.1, self.tick_lyrics)     # cheap: only redraws when the line changes
        self.api.on_login_expired = self.login_expired
        if self.force_setup or not auth.client_id() or not self.api.token:
            self.np.notice = ["Waiting for the setup…"]
            self.push_screen(SetupScreen(self.player), self.setup_done)
        else:
            self.begin()

    def handle_signals(self) -> None:
        """Closing the terminal window has to stop the music too."""
        loop = asyncio.get_running_loop()

        def leave() -> None:
            def give_up() -> None:             # a dead terminal can block the normal way out
                self.player.emergency_stop()
                os._exit(1)

            timer = threading.Timer(4, give_up)
            timer.daemon = True
            timer.start()
            self.call_later(self.action_quit_spot)

        for name in ("SIGTERM", "SIGHUP"):
            try:
                loop.add_signal_handler(getattr(signal, name), leave)
            except (AttributeError, NotImplementedError):
                pass      # Windows: the bridge notices when spot is gone and stops the music

    def setup_done(self, token: dict | None) -> None:
        if token:
            self.api.token = token
            self.begin()

    def begin(self) -> None:
        self.startup()
        self.load_library()
        self.look_for_update()
        self.tell_news()

    @work(group="update")
    async def look_for_update(self) -> None:
        self.new_version = await update.check(self.http)
        if self.new_version:
            self.notify("Press u to update. The music keeps playing.", title=f"spot {self.new_version} is out", timeout=12)

    async def action_update(self) -> None:
        self.new_version = self.new_version or await update.check(self.http)
        if not self.new_version:
            self.notify(f"spot {__version__} is the latest version" if update.source()
                        else "This spot runs from a checkout: update it with git pull", timeout=4)
            return
        self.minis.close()
        self.listener.stop()
        await self.player.detach()             # the music goes on
        await self.http.aclose()
        await self.api.close()
        self.exit(UPDATE)

    def login_expired(self) -> None:
        if not isinstance(self.screen, SetupScreen):
            self.push_screen(SetupScreen(self.player, only_login=True, reason="Spotify asks you to log in again."),
                             self.logged_in_again)

    def logged_in_again(self, token: dict | None) -> None:
        if token:
            self.api.token = token
            self.load_library()

    def check_action(self, action: str, parameters: tuple) -> bool | None:
        # the keys of the player do nothing while a setup screen is in front
        if isinstance(self.screen, SetupScreen) and action not in ("quit", "quit_spot"):
            return action != "back" and hasattr(App, f"action_{action}")
        return True

    async def action_quit(self) -> None:
        await self.action_quit_spot()

    def on_resize(self, event) -> None:
        self.apply_layout(event.size.width, event.size.height)

    def visible_panes(self) -> list[str]:
        if self.solo:
            return [self.solo]
        w, h = getattr(self, "_dims", (self.size.width, self.size.height))
        if self.visual_mode:
            if w > WIDE:
                return [p for p in ("items", "queue", "nowplaying", "stage", "lyrics") if p not in self.hidden_panes()]
            return ["nowplaying", "stage"] if w >= LYRICS_SIDE_BY_SIDE else ["stage"]
        if self.lyrics_mode:
            return ["nowplaying", "lyrics"]
        if self.player_only:
            return ["nowplaying"]
        if w > WIDE:
            panes = ["library", "nowplaying", "items", "lyrics", "queue"]
        elif h >= STACK_MIN_HEIGHT:        # tall enough: tracks go below the player
            panes = ["nowplaying", "items"]
        else:
            panes = ["nowplaying"]         # short: the player gets the whole window
        return [p for p in panes if p not in self.hidden_panes()]

    def hidden_panes(self) -> set[str]:
        saved = self.settings.get("hidden_panes")
        return {p for p in HIDEABLE if p in saved} if isinstance(saved, list) else set()

    def action_toggle_pane(self, pid: str) -> None:
        hidden = self.hidden_panes() ^ {pid}
        key, name = PANES[pid]
        self.solo = None
        self.change_setting("hidden_panes", [p for p in HIDEABLE if p in hidden],
                            f"{name} hidden ({key} shows it for a moment, Shift+{key} for good)" if pid in hidden
                            else f"{name} shown")
        self.apply_layout()
        if pid == "queue" and pid not in hidden:
            self.refresh_queue()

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
        stage = self.query_one(Stage)
        stage.set_class(self.solo == "stage", "full")
        self.full_screen(self.solo == "stage")
        self.query_one(KeyHints).display = self.recording or not (self.visual_mode and vis == ["stage"])
        if stage.display and not isinstance(self.screen, SetupScreen):
            stage.play()
        else:
            stage.stop()
        self.query_one(Lyrics).set_centered((self.lyrics_mode or self.visual_mode) and not self.solo)
        np = self.np
        np.set_class(h < 30, "tight")
        header = self.query_one(PageHeader)
        if header.show_cover != ("nowplaying" not in vis):
            header.show_cover = "nowplaying" not in vis
            header.refresh(layout=True)
        self.arrange(*self.arrangement(vis, w, h))
        if self.focused is None or not self._is_visible(self.focused, vis):
            self.focus_pane("items" if "items" in vis and not self.solo else vis[0])

    def arrangement(self, vis: list[str], w: int, h: int) -> tuple[bool, list[list[str]], list[str]]:
        """(side by side, columns or rows of panes, their sizes). A column holds one pane or two, one above the other."""
        side = str(max(34, min(52, int(w * 0.20))))       # lyrics + queue: ~20% of the window
        library = str(max(30, min(48, int(w * 0.22))))    # ~22% of the window
        if len(vis) == 1:
            return True, [vis], ["1fr"]
        if self.lyrics_mode and not self.solo and w < LYRICS_SIDE_BY_SIDE:     # player as a header
            return False, [["nowplaying"], ["lyrics"]], [str(max(6, min(h * 2 // 5, 18))), "1fr"]
        if self.stacked():
            # height where the cover stops growing (it is limited by the width beside the info)
            cover_rows = max(6, (w - 2 - 2 - NowPlaying.SIDE_INFO_MIN - 3) // 2)
            return False, [["nowplaying"], ["items"]], [str(min(h // 2, cover_rows + 2 + (0 if h < 30 else 2))), "1fr"]
        if self.visual_mode or self.lyrics_mode:
            left = [p for p in ("items", "queue") if p in vis]
            columns = ([left] if left else []) + [[p] for p in ("nowplaying", "stage", "lyrics") if p in vis]
            sizes = {"nowplaying": "1fr", "stage": "1.4fr" if left else "2fr", "lyrics": library if self.visual_mode else "1fr"}
            return True, columns, ([side] if left else []) + [sizes[c[0]] for c in columns[bool(left):]]
        right = [p for p in ("lyrics", "queue") if p in vis]
        columns = [[p] for p in ("library", "nowplaying", "items") if p in vis] + ([right] if right else [])
        sizes = {"library": library, "nowplaying": "1fr", "items": "1.3fr", "lyrics": side, "queue": side}
        return True, columns, [sizes[c[0]] for c in columns]

    def arrange(self, across: bool, groups: list[list[str]], sizes: list[str]) -> None:
        """Lay the panes out on a grid, in this order."""
        panes = self.query_one("#panes")
        two = any(len(g) == 2 for g in groups)
        if across:
            panes.styles.grid_size_columns, panes.styles.grid_size_rows = len(groups), 2 if two else 1
            panes.styles.grid_columns, panes.styles.grid_rows = " ".join(sizes), "1fr"
        else:
            panes.styles.grid_size_columns, panes.styles.grid_size_rows = 1, len(groups)
            panes.styles.grid_columns, panes.styles.grid_rows = "1fr", " ".join(sizes)
        for g in groups:
            self.query_one(f"#{g[0]}").styles.row_span = 2 if across and two and len(g) == 1 else 1
            if len(g) == 2:
                self.query_one(f"#{g[1]}").styles.row_span = 1
        order = [g[0] for g in groups] + [g[1] for g in groups if len(g) == 2]
        widgets = [self.query_one(f"#{p}") for p in order]
        for before, widget in zip(widgets, widgets[1:]):
            if panes.children.index(widget) != panes.children.index(before) + 1:
                panes.move_child(widget, after=before)

    def _is_visible(self, widget, vis: list[str] | None = None) -> bool:
        for pid in vis or self.visible_panes():
            pane = self.query_one(f"#{pid}")
            if widget is pane or pane in widget.ancestors:
                return True
        return False

    def focus_pane(self, pid: str) -> None:
        (self.query_one(Items) if pid == "items" else self.query_one(f"#{pid}")).focus()

    def action_lyrics_mode(self) -> None:
        self.lyrics_mode = not self.lyrics_mode or bool(self.solo) or self.visual_mode
        self.visual_mode = False
        self.solo = None
        self.apply_layout()
        if self.lyrics_mode:
            self.focus_pane("lyrics")

    def action_help(self) -> None:
        self.push_screen(Help())

    def action_news(self) -> None:
        self.push_screen(News())

    def tell_news(self) -> None:
        """Once after an update: what it brought."""
        seen = self.settings.get("seen_version")
        if seen == __version__:
            return
        self.settings["seen_version"] = __version__
        settings.save(self.settings)
        self.settings_mtime = self._settings_mtime()
        if seen or auth.client_id():           # not on the first start
            news = changelog.CHANGES[0][2]
            self.notify("\n".join(f"· {c}" for c in news[:3]) + "\n\nw shows all that changed",
                        title=f"spot {__version__}: what's new", timeout=12)

    # ── Visuals ────────────────────────────────────────────────
    def action_visuals(self) -> None:
        self.visual_mode = not self.visual_mode or (bool(self.solo) and self.solo != "stage")
        self.solo = None
        self.apply_layout()
        if self.visual_mode:
            self.focus_pane("stage")

    def full_screen(self, on: bool) -> None:
        """The terminal covers the whole monitor while the visuals fill it (F11 in Windows Terminal)."""
        if on == getattr(self, "_full", False) or self.is_headless:
            return
        self._full = on
        if not taskbar.full(on) and self._driver is not None:
            self._driver.write("\x1b[10;1t" if on else "\x1b[10;0t")    # xterm and the like

    def action_full_visuals(self) -> None:
        """X: the visuals fill the screen, without a border; X again goes back to the panel."""
        full = self.solo != "stage"
        self.visual_mode, self.solo = True, "stage" if full else None
        self.apply_layout()
        self.focus_pane("stage")

    def fill_world(self, w: visuals.World) -> None:
        """Before every frame: what the song is at."""
        if self.closing():
            return
        state, words = self.np.state, self.query_one(Lyrics)
        stage = self.query_one(Stage)
        stage.set_look(self.np.image, self.np.pal, self.cover_colors)
        w.playing, w.title = state.playing, clean(state.title)
        w.artist, w.album = ", ".join(state.artists), state.album
        w.seed = visuals.seed_of(state.key)
        if self._lines_from is not words.synced:
            self._lines_from = words.synced
            w.lines = [line for _, line in words.synced]
        pos = state.position
        if 0 < self._visual_pos - pos < Lyrics.JITTER:
            pos = self._visual_pos             # the reported position steps back a little at times
        self._visual_pos = w.position = pos
        w.active, w.sung = words.line_at(pos) if words.synced else (-1, 0.0)

    def save_visuals(self) -> None:
        self.settings.update(self.query_one(Stage).saved())
        settings.save(self.settings)
        self.settings_mtime = self._settings_mtime()

    @work(exclusive=True, group="share")
    async def action_share(self, what: str = "") -> None:
        stage = self.query_one(Stage)
        if stage.reel is not None:             # y again: the video ends here
            stage.end_reel()
            return
        if not what:
            what = await self.push_screen_wait(Choose("Share", sharing.WHAT, self.last_share))
            if not what:
                return
            self.last_share = what
        seconds: float | None = None
        if "video" in what:
            length = await self.push_screen_wait(Choose("How long", sharing.LONG, self.last_length))
            if length is None:
                return
            self.last_length, seconds = length, int(length) or None
        np, pane = self.np, self.query_one(Lyrics)
        window = "window" in what
        if not window and not np.state.title:
            self.notify("Play something first", severity="warning")
            return
        lyrics = "lyrics" in what and bool(pane.synced)
        if "lyrics" in what and not lyrics:
            self.notify("This song has no synced lyrics: the player alone", severity="warning", timeout=4)
        pal, image, style = dict(np.pal), np.image, np.cover_style
        if "video" in what:
            if window:
                stage.on_reel = lambda r: self.save_reel(r, None)
                stage.record(reel.Window(self.grab_screen, self.size.width, pal, seconds))
            else:
                r = stage.story(seconds)
                stage.on_reel = lambda r: self.save_reel(r, self.story_cards(r, lyrics, image, pal, style))
            self.show_recording()
            return
        if window:
            rows, cols = self.grab_screen(), self.size.width
            draw = lambda: shot.window(rows, cols, pal)
        else:
            words = shot.lyric_rows(pane.synced, pane.active, shot.LYRIC_COLS, shot.LYRIC_ROWS, pal) if lyrics else []
            info = np.info_lines(40)
            under = stage.story(0).still() if stage.showing else None      # the visuals behind it
            draw = lambda: shot.card(image, info, words, pal, style, under).convert("RGB")
        try:
            copied, where = await asyncio.to_thread(lambda: share.share(draw(), "window" if window else "story"))
        except Exception as e:
            self.notify(f"Could not make the image: {e}", severity="error")
            return
        self.notify(f"Saved in {where}", title="Copied, paste it anywhere" if copied
                    else "Saved, but not copied" + ("" if env.IS_WINDOWS or env.is_wsl() else " (needs wl-copy or xclip)"),
                    severity="information" if copied else "warning", timeout=6)

    def grab_screen(self) -> list[list]:
        """What the screen shows, but the last row while it says that a video is being recorded."""
        rows = [list(strip) for strip in self.screen._compositor.render_strips()]
        return rows[:-1] if self.query_one(Stage).reel is not None else rows

    def show_recording(self) -> None:
        """The key hints say it while a video is recorded."""
        hints, r = self.query_one(KeyHints), self.query_one(Stage).reel
        if r is not None:
            limit = f"/{r.seconds:.0f}" if r.seconds else f" (at most {reel.LONGEST})"
            hints.update(Text.assemble(("● ", "bold red"), (f"recording {r.elapsed:.0f}{limit} s", "bold"), "   y stops it"))
            hints.display, self.recording = True, True
        elif self.recording:
            self.recording = False
            hints.update(self.hints())
            self.apply_layout()

    def story_cards(self, r: "reel.Reel", big: bool, image, pal: dict, style: str):
        """What the card shows at every frame: the time and the lyrics move on with the song.
        (cards to draw, which one each frame takes); cards are drawn later, in a thread."""
        np, pane = self.np, self.query_one(Lyrics)
        state, keys, inputs, which = np.state, {}, [], []
        try:
            for pos in r.positions:
                active = pane.line_at(pos)[0] if big else -1
                key = (int(pos), active)
                if key not in keys:
                    keys[key] = len(inputs)
                    np.state = dataclasses.replace(state)
                    np.state.set_position(float(int(pos)))
                    words = shot.lyric_rows(pane.synced, active, shot.LYRIC_COLS, shot.LYRIC_ROWS, pal) if big else []
                    inputs.append((np.info_lines(40), words))
                which.append(keys[key])
        finally:
            np.state = state
        clear = Image.new("RGBA", shot.STORY, (0, 0, 0, 0))
        return lambda: ([shot.card(image, info, words, pal, style, clear) for info, words in inputs], which)

    @work(group="reel")
    async def save_reel(self, r: "reel.Reel", cards) -> None:
        if self.closing():
            return
        self.show_recording()
        if len(r.frames) < reel.FPS // 2:
            self.notify("The video stopped too soon", severity="warning")
            return
        self.notify("Making the video…", timeout=4)
        save = (lambda path: r.save(path)) if cards is None else (lambda path: r.save_with(path, *cards()))
        try:
            copied, where = await asyncio.to_thread(lambda: share.share_video(save))
        except Exception as e:
            self.notify(f"Could not make the video: {e}", severity="error")
            return
        self.notify(f"Saved in {where}", title="Video ready" + (", copied" if copied else ""), timeout=8)

    def action_pane(self, pid: str) -> None:
        if pid == "nowplaying":
            if self.solo:
                self.solo = None              # back from a pane shown alone
            elif self.visual_mode:
                self.visual_mode = False
            elif self.lyrics_mode:
                self.lyrics_mode = False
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
        colors = self.colors()
        self.np.pal = colors
        theme.publish(colors)
        self.query_one(Lyrics).accent = "#" + colors["a1"]
        self.register_theme(theme.to_textual(colors))
        self.theme = "spot"
        self.refresh_css()
        self.np.refresh()
        self.query_one(PageHeader).refresh()
        if self.query_one(Lyrics).synced:
            self.query_one(Lyrics)._draw()

    def watch_theme_file(self) -> None:
        if self.closing():
            return
        m = theme.mtime()
        if m != self.theme_mtime:
            self.theme_mtime = m
            self.apply_theme()
        m = self._settings_mtime()
        if m != self.settings_mtime:           # config.toml edited by hand
            self.settings_mtime = m
            self.settings = settings.load()
            self.apply_settings()
            self.apply_layout()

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
        mode = minis.mode(self.settings.get("miniatures"))
        if mode != self.minis.mode:
            self.minis.mode = mode
            items = self.query_one(Items)
            items.set_items(items.items, keep_cursor=True)
            self.refresh_minis()
        self.query_one(Stage).load(self.settings)
        words = self.query_one(Lyrics)
        want = self.settings.get("big_lyrics", True) is not False
        if want != words.want_big:
            words.want_big = want
            words.on_resize()
        want = self.settings.get("cover_colors", True) is not False
        if want != self.cover_colors:
            self.cover_colors = want
            self.apply_theme()

    def minis_ready(self) -> None:
        if self.minis_timer is None:           # they come in bursts: redraw once for all
            self.minis_timer = self.set_timer(0.3, self.refresh_minis)

    def refresh_minis(self) -> None:
        if self.closing():
            return
        self.minis_timer = None
        for pane in (Library, Items, Queue):
            self.query_one(pane).refresh_minis()

    def change_setting(self, key: str, value, message: str) -> None:
        self.settings[key] = value
        settings.save(self.settings)
        self.settings_mtime = self._settings_mtime()
        self.apply_settings()
        self.notify(message, timeout=2)

    def action_miniatures(self) -> None:
        new = minis.MODES[(minis.MODES.index(self.minis.mode) + 1) % len(minis.MODES)]
        self.change_setting("miniatures", new, {"some": "Miniatures: albums, artists and playlists",
                                                "all": "Miniatures: tracks too", "off": "Miniatures: off"}[new])

    def action_big_lyrics(self) -> None:
        on = not self.query_one(Lyrics).want_big
        self.change_setting("big_lyrics", on, f"Big lyrics {'on' if on else 'off'}"
                            + ("" if self.lyrics_mode else " (v shows them)"))

    def action_cover_colors(self) -> None:
        on = not self.cover_colors
        self.change_setting("cover_colors", on, f"Colors from the cover {'on' if on else 'off'}")

    def colors(self) -> dict:
        base = theme.load()
        if not self.cover_colors or self.np.image is None:
            return base
        if self.palette_of is not self.np.image:
            self.palette_of, self.palette = self.np.image, palette.from_image(self.np.image, base)
        return {**base, **self.palette}

    def follow_cover(self) -> None:
        """The cover changed: so do the colors."""
        if self.cover_colors and not self.closing() and self.palette_of is not self.np.image \
                and self.np.image is not None:
            self.apply_theme()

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
        self.np.notice = ["Starting Spotify…"]
        while True:
            try:
                await self.player.open()
                break
            except PlayerError as e:
                self.np.notice = [e.problem.summary, e.problem.fix, "spot keeps trying."]
                self.np.refresh()
                await asyncio.sleep(5)
        self.np.notice = ["Starting Spotify…"]
        if not self.polling:
            self.polling = True
            self.set_interval(1, self.poll)
        self.player.hide_window()
        connected = False
        for i in range(90):
            await self.poll()
            if self.np.state.available and connected:
                break
            if not connected and i % 2 == 0:
                connected = await self.connect_device()
            if i == 40:
                self.np.notice = ["Spotify is taking long to get ready.", self.player.waiting_hint]
            await asyncio.sleep(0.5 if i < 20 else 1)
        self.player.hide_window()
        if not connected:
            self.notify("Spotify does not list this computer as a place to play. Check that the Spotify app is "
                        "logged in to the same account as spot.", title="Cannot start music yet",
                        severity="warning", timeout=15)

    async def connect_device(self) -> bool:
        """Make the app on this computer the one that plays."""
        try:
            if not await self.api.find_device(self.player.device_name):
                return False
            if not self.np.state.playing:          # do not interrupt what is already on
                await self.api.transfer(self.api.device_id, play=False)
        except SpotifyError as e:
            if e.status == 401:
                return True                        # the login screen is up
            return False
        self.use_api_volume()
        return True

    async def refresh_volume(self) -> None:
        """It may have been changed in the Spotify window."""
        if self.player.reports_volume:
            return
        try:
            await self.api.find_device(self.player.device_name)
        except SpotifyError:
            return
        self.use_api_volume()

    def use_api_volume(self) -> None:
        if not self.player.reports_volume and self.api.volume_percent is not None:
            self.np.state.volume = self.api.volume_percent / 100

    async def poll(self) -> None:
        state = await self.player.poll()
        if self.closing():                   # quit while waiting for the player
            return
        self.np.state = state
        if state.available and state.key != self.current_key:
            self.current_key = state.key
            if state.key:
                self.track_changed()

    def known_tracks(self) -> list[dict]:
        listed = self.play_items + [i for i in self.view.get("items", []) if i.kind == "track"]
        return [i.data for i in listed if i.data] + self.queue_tracks

    @work(exclusive=True, group="track")
    async def track_changed(self) -> None:
        state, np = self.np.state, self.np
        self.load_lyrics(state.title, ", ".join(state.artists), state.album, state.length)
        np.liked, np.year, np.position_text = False, "", ""
        track_id, art_url = state.track_id, state.art_url
        if not track_id:
            self.current_track = ""
            found = await resolve.resolve(self.api, state, self.known_tracks())
            track_id = found["id"] if found else ""
            if found:
                images = (found.get("album") or {}).get("images") or []
                art_url = images[0]["url"] if images else ""
        self.current_track = track_id
        self.query_one(Items).mark_playing(f"spotify:track:{track_id}" if track_id else "")
        self.refresh_queue()
        await self.load_track(track_id, art_url)
        await self.refresh_volume()

    def closing(self) -> bool:
        """Timers can fire once more while the panes are already being removed."""
        return not self.is_running or not self.query(Lyrics) or not self.query(NowPlaying)

    def tick(self) -> None:
        if self.closing():
            return
        self.follow_cover()
        self.np.refresh()
        if self.recording or self.query_one(Stage).reel is not None:
            self.show_recording()

    def tick_lyrics(self) -> None:
        if self.closing():
            return
        self.query_one(Lyrics).update_position(self.np.state.position)

    async def load_track(self, track_id: str, art_url: str) -> None:
        np = self.np
        if art_url:
            np.image = await cover.fetch(art_url, self.http)
        elif not track_id:
            np.image = cover.decode(await self.player.thumbnail())
        np.refresh()
        if not track_id:
            return
        try:
            t = await self.api.track(track_id)
            album = t.get("album", {})
            if not art_url and album.get("images"):
                np.image = await cover.fetch(album["images"][0]["url"], self.http)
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
            self.queue_tracks = await self.api.queue()
            self.query_one(Queue).set_queue(self.queue_tracks)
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
            saved = json.loads(LAST_CONTEXT.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if uri in saved.get("uris", []) and saved.get("origin"):
            self.play_context = {"name": saved.get("name", ""), "uris": saved["uris"]}
            self.current_key = ""              # reload: it has a position in that list
            await self.poll()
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

    # ── Zine ───────────────────────────────────────────────────
    async def zine_album(self) -> dict | None:
        """The album page shown, the album selected, or the album of the song playing."""
        origin: Item | None = self.view.get("origin")
        if origin is not None and origin.kind == "album" and origin.uri:
            return origin.data or {"uri": origin.uri, "name": origin.name}
        selected = self.query_one(Items).selected_item()
        if selected is not None and selected.kind == "album" and selected.uri:
            return selected.data or {"uri": selected.uri, "name": selected.name}
        if self.current_track:
            try:
                return (await self.api.track(self.current_track)).get("album")
            except SpotifyError:
                return None
        return None

    @work(exclusive=True, group="zine")
    async def action_zine(self) -> None:
        """Z: the album's cover in spot's style and its Spotify Code, two images for a zine page."""
        album = await self.zine_album()
        if not album or not album.get("uri"):
            self.notify("Open an album first (o on a song, or search for it)", severity="warning")
            return
        name = album.get("name", "")
        artist = ", ".join(a.get("name", "") for a in album.get("artists", []))
        self.notify(f"Making the zine images of {clean(name)}…", timeout=3)
        try:
            img = await cover.fetch(image_url(Item("album", name, data=album)), self.http)
            code = await zine.code_image(album["uri"], self.http)
        except httpx.HTTPError:
            self.notify("Could not get the cover or the Spotify Code. Is the internet on?", severity="error")
            return
        art = zine.cover_image(img, self.np.cover_style, dict(self.np.pal))
        saved = []
        for what, picture in ((f"cover {self.np.cover_style}", art), ("code", code)):   # a cover per style
            _, where = await asyncio.to_thread(share._keep, zine.file_name(artist, name, what), zine.save_png(picture))
            saved.append(where)
        self.notify(f"Saved in {saved[0]}\nand {saved[1]}\n(c changes the cover's style)",
                    title=f"Zine: {clean(name)}", timeout=10)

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
        self.play_items = [i for i in self.view.get("items", []) if i.kind == "track"]
        try:
            try:
                await self.api.play(context_uri=context_uri, uris=uris, offset_uri=offset_uri)
            except SpotifyError as e:
                # 404: Spotify was restarted and has another device id now
                if e.status != 404 or not await self.api.find_device(self.player.device_name):
                    raise
                await self.api.play(context_uri=context_uri, uris=uris, offset_uri=offset_uri)
        except SpotifyError as e:
            if e.status == 404:
                self.notify("Spotify is not ready to play yet. Check that its app is open and logged in.",
                            severity="error")
                return
            self.notify(f"Could not play: {e}", severity="error")
            return
        self.save_context()
        self.current_key = ""        # force reload of track info with the new context
        await asyncio.sleep(0.6)
        await self.poll()

    def action_back(self) -> None:
        if self.query_one("#search").has_class("visible"):
            self.close_search()
        elif self.solo and self.solo != "items":     # a pane shown alone: back to the rest
            self.solo = None
            self.apply_layout()
        elif self.visual_mode and not self.solo and (self.focused is self.query_one(Stage) or not self.history):
            self.action_visuals()
        elif self.lyrics_mode and not self.solo:
            self.action_lyrics_mode()
        elif self.history:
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
        await self._safe(self.player.play_pause())

    async def action_next(self) -> None:
        await self._safe(self.player.next())

    async def action_previous(self) -> None:
        await self._safe(self.player.previous())

    async def action_seek(self, seconds: int) -> None:
        """Held down, the keys stop at the start and the end of the song instead of going on."""
        s, step = self.np.state, seconds
        pos = s.position
        if seconds < 0:
            seconds = max(seconds, -pos)
        elif s.length:
            seconds = min(seconds, s.length - 1 - pos)
        if not s.title or abs(seconds) < 0.5 or seconds * step < 0:
            return
        await self._safe(self.player.seek(seconds))

    async def action_volume(self, delta: int) -> None:
        target = max(0, min(100, round(self.np.state.volume * 100) + delta))
        try:
            await self.player.set_volume(target / 100)
        except Exception:
            try:
                await self.api.set_volume(target)
            except SpotifyError as e:
                self.notify(str(e), severity="error")
                return
            self.np.state.volume = target / 100
            self.np.refresh()
            return
        await self._safe(asyncio.sleep(0))

    async def action_shuffle(self) -> None:
        on_ = not self.np.state.shuffle
        try:
            await self.player.set_shuffle(on_)
        except Exception:
            await self._safe(self.api.set_shuffle(on_))
            return
        await self._safe(asyncio.sleep(0))

    async def action_repeat(self) -> None:
        nxt = {"None": "Playlist", "Playlist": "Track", "Track": "None"}[self.np.state.loop]
        try:
            await self.player.set_loop(nxt)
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
        self.minis.close()
        self.listener.stop()
        await self.player.close()
        await self.http.aclose()
        await self.api.close()
        self.exit()


def main() -> None:
    parser = argparse.ArgumentParser(prog="spot", description="Spotify in the terminal.")
    parser.add_argument("command", nargs="?", choices=["setup", "doctor", "update"],
                        help="setup: guided setup again. doctor: check what spot needs. "
                             "update: get the latest version (or press u in spot).")
    parser.add_argument("--version", action="version", version=f"spot {__version__} ({env.platform_name()})")
    args = parser.parse_args()
    if args.command == "doctor":
        from spot import doctor
        raise SystemExit(doctor.main())
    if args.command == "update":
        raise SystemExit(0 if update.install() else 1)
    if not all(s and s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
        raise SystemExit("spot needs a terminal. Open one and run: spot")

    PID_FILE.write_text(str(os.getpid()))
    owns_app = os.environ.pop("SPOT_OWNS_APP", "") == "1"      # restarted by an update
    app = SpotApp(Api(auth.load_token() if auth.client_id() else None), force_setup=args.command == "setup")
    app.player.started_app = owns_app
    result = None
    button = None if os.environ.get("SPOT_BUTTON") else taskbar.own_button()
    os.environ["SPOT_BUTTON"] = "1"     # spot started again by an update keeps this one
    try:
        result = app.run()
    finally:
        if app.return_code:            # crashed: stop the music like a normal quit would
            app.player.emergency_stop()
        try:
            if PID_FILE.read_text() == str(os.getpid()):
                PID_FILE.unlink()
        except OSError:
            pass
    try:
        if result == UPDATE:
            update.install()             # if it fails, the same version comes back
            raise SystemExit(update.restart(app.player.started_app))
        raise SystemExit(app.return_code or 0)
    finally:
        if button is not None and button.stdin:
            button.stdin.close()         # the window goes back to the other terminals
