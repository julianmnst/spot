"""spot — Textual app."""

import asyncio
import os
import signal

import httpx
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import Static

from spot import backend, cover, theme
from spot.api import Api, SpotifyError
from spot.config import PID_FILE
from spot.mpris import Mpris, State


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


class NowPlaying(Widget):
    """Classic MP3-player panel: cover, track info, status, position, progress."""

    DEFAULT_CSS = """
    NowPlaying { height: 1fr; padding: 1 2; }
    """

    def __init__(self) -> None:
        super().__init__()
        self.state = State()
        self.image = None
        self.year = ""
        self.position_text = ""
        self.liked = False
        self.pal = theme.load()

    def c(self, key: str) -> str:
        return "#" + self.pal[key]

    def info_lines(self, width: int) -> list[Text]:
        s = self.state
        c = self.c
        if not s.available:
            return [Text("Starting Spotify…", style=c("muted"))]
        if not s.title:
            return [Text("Nothing playing", style=f"bold {c('fg')}"),
                    Text("Press / to search", style=c("muted"))]

        def line(text: str, style: str) -> Text:
            t = Text(text, style=style, no_wrap=True, overflow="ellipsis")
            t.truncate(width, overflow="ellipsis")
            return t

        title = line(s.title, f"bold {c('fg')}")
        if self.liked:
            title.append(" ♥", c("red"))
        album = s.album + (f" · {self.year}" if self.year else "")

        status = Text(no_wrap=True)
        status.append("▶ PLAYING" if s.playing else "‖ PAUSED", f"bold {c('green') if s.playing else c('yellow')}")
        status.append("   ")
        status.append("⇄", c("green") if s.shuffle else c("inactive"))
        status.append(" ")
        status.append("↻1" if s.loop == "Track" else "↻", c("green") if s.loop != "None" else c("inactive"))
        status.append(f"   vol {round(s.volume * 100)}", c("muted"))

        pos = line(self.position_text, c("a2"))

        times = f" {fmt_time(s.position)} / {fmt_time(s.length)}"
        bar = progress_bar(width - len(times), s.position / s.length if s.length else 0, c("a1"), c("inactive"))
        bar.append(times, c("muted"))

        return [title, line(", ".join(s.artists), c("a1")), line(album, c("muted")), Text(""),
                status, pos, Text(""), bar]

    def render(self) -> Text:
        w, h = self.content_size.width, self.content_size.height
        if w < 4 or h < 2:
            return Text("")
        out = Text(no_wrap=True, overflow="crop")
        info_h = 8
        side = w >= 2 * h + 20          # wide and short: cover on the left
        if side:
            size = min(h * 2, w // 2)
            art = cover.render(self.image, size, h, self.c("inactive")).split("\n")
            info_w = w - size - 3
            info = self.info_lines(info_w)
            top_pad = max(0, (len(art) - len(info)) // 2)
            for i in range(max(len(art), len(info) + top_pad)):
                out.append_text(art[i] if i < len(art) else Text(" " * size))
                out.append("   ")
                j = i - top_pad
                if 0 <= j < len(info):
                    out.append_text(info[j])
                out.append("\n")
        else:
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


class KeyHints(Static):
    DEFAULT_CSS = """
    KeyHints { height: 1; padding: 0 2; color: $text-muted; }
    """


class SpotApp(App):
    CSS = """
    Screen { background: $background; }
    #main { border: solid $inactive; border-title-color: $primary; border-title-style: bold; height: 1fr; }
    """

    BINDINGS = [
        Binding("space", "play_pause", "play/pause"),
        Binding("n", "next", "next"),
        Binding("p", "previous", "prev"),
        Binding("plus,equals_sign", "volume(5)", "vol+"),
        Binding("minus", "volume(-5)", "vol-"),
        Binding("period", "seek(10)", "+10s", show=False),
        Binding("comma", "seek(-10)", "-10s", show=False),
        Binding("s", "shuffle", "shuffle"),
        Binding("r", "repeat", "repeat"),
        Binding("f", "like", "like"),
        Binding("q", "quit_spot", "quit"),
    ]

    def __init__(self, api: Api) -> None:
        super().__init__()
        self.api = api
        self.mpris = Mpris()
        self.http = httpx.AsyncClient()
        self.started_backend = False
        self.current_track = ""
        self.theme_mtime = theme.mtime()
        self.register_theme(theme.to_textual(theme.load()))
        self.theme = "spot"

    def get_theme_variable_defaults(self) -> dict[str, str]:
        c = theme.load()
        return {"muted": "#" + c["muted"], "inactive": "#" + c["inactive"], "selection": "#" + c["sel"]}

    def compose(self) -> ComposeResult:
        np = NowPlaying()
        np.id = "main"
        np.border_title = "spot"
        yield np
        yield KeyHints(self.hints())

    def hints(self) -> Text:
        t = Text()
        for key, label in [("space", "play/pause"), ("n/p", "next/prev"), ("+/-", "volume"),
                           ("s", "shuffle"), ("r", "repeat"), ("f", "like"), ("q", "quit")]:
            t.append(key, "bold")
            t.append(f" {label}   ")
        return t

    @property
    def np(self) -> NowPlaying:
        return self.query_one(NowPlaying)

    # ── Startup ────────────────────────────────────────────────
    async def on_mount(self) -> None:
        self.apply_theme()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(sig, lambda: self.call_later(self.action_quit_spot))
        self.set_interval(2, self.watch_theme_file)
        self.set_interval(0.5, self.np.refresh)
        self.startup()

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
            self.load_track(state.track_id, state.art_url)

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
            total = album.get("total_tracks")
            if total:
                np.position_text = f"Track {t.get('track_number', '?')}/{total}"
            np.liked = await self.api.is_liked(t["uri"])
        except (SpotifyError, KeyError, httpx.HTTPError):
            pass
        np.refresh()

    # ── Theme ──────────────────────────────────────────────────
    def apply_theme(self) -> None:
        colors = theme.load()
        self.np.pal = colors
        self.register_theme(theme.to_textual(colors))
        self.theme = "spot"
        self.np.refresh()

    def watch_theme_file(self) -> None:
        m = theme.mtime()
        if m != self.theme_mtime:
            self.theme_mtime = m
            self.apply_theme()

    # ── Actions ────────────────────────────────────────────────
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
        on = not self.np.state.shuffle
        try:
            await self.mpris.set_shuffle(on)
        except Exception:
            await self._safe(self.api.set_shuffle(on))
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
        uri = f"spotify:track:{self.current_track}"
        try:
            await self.api.set_liked(uri, not np.liked)
            np.liked = not np.liked
            self.notify("Added to Liked Songs" if np.liked else "Removed from Liked Songs")
        except SpotifyError as e:
            self.notify(str(e), severity="error")
        np.refresh()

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
    try:
        SpotApp(api).run()
    finally:
        try:
            if PID_FILE.read_text() == str(os.getpid()):
                PID_FILE.unlink()
        except OSError:
            pass
