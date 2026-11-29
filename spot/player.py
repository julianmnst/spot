"""What spot needs from the system to show and control playback.

Two implementations, same interface:
  mpris.MprisPlayer   Linux Spotify app, over D-Bus
  smtc.SmtcPlayer     Windows Spotify app, over Windows media controls.
                      Also used from WSL, so nothing has to be installed there.
"""

import time
from dataclasses import dataclass, field

from spot import env


@dataclass
class State:
    available: bool = False
    status: str = "Stopped"          # Playing | Paused | Stopped
    track_id: str = ""               # Spotify track id ("" if the system does not report it)
    title: str = ""
    artists: list[str] = field(default_factory=list)
    album: str = ""
    art_url: str = ""
    length: float = 0.0              # seconds
    track_number: int = 0
    shuffle: bool = False
    loop: str = "None"               # None | Track | Playlist
    volume: float = 1.0
    _position: float = 0.0
    _position_at: float = 0.0

    @property
    def playing(self) -> bool:
        return self.status == "Playing"

    @property
    def key(self) -> str:
        """Changes when the track changes, with or without a track id."""
        if self.track_id:
            return self.track_id
        return "\n".join([self.title, *self.artists, self.album]) if self.title else ""

    @property
    def position(self) -> float:
        """Interpolated between polls."""
        pos = self._position
        if self.playing:
            pos += time.monotonic() - self._position_at
        return max(0.0, min(pos, self.length or pos))

    def set_position(self, seconds: float) -> None:
        self._position, self._position_at = seconds, time.monotonic()


@dataclass
class Problem:
    """Something the user has to fix, in words they can act on."""
    summary: str
    fix: str
    install: list[str] | None = None      # command spot can run to fix it
    url: str = ""                         # or a page that helps


class PlayerError(Exception):
    def __init__(self, problem: Problem) -> None:
        super().__init__(f"{problem.summary} {problem.fix}")
        self.problem = problem


class Player:
    label = ""                  # for the user: where Spotify plays
    device_name = ""            # how the app shows up in Spotify Connect
    reports_volume = True       # False: volume comes from the Web API
    waiting_hint = ""           # shown when the app runs but never reports playback

    def __init__(self) -> None:
        self.state = State()
        self.started_app = False

    async def preflight(self) -> Problem | None:
        """Can Spotify be found and controlled here? Must not start it."""
        raise NotImplementedError

    async def open(self) -> None:
        """Connect, and start Spotify out of sight if it is not running."""
        raise NotImplementedError

    def hide_window(self) -> None:
        """Keep the Spotify window out of the way."""

    async def poll(self) -> State:
        raise NotImplementedError

    async def play_pause(self) -> None: ...
    async def pause(self) -> None: ...
    async def next(self) -> None: ...
    async def previous(self) -> None: ...
    async def seek(self, offset_s: float) -> None: ...
    async def set_volume(self, v: float) -> None: ...
    async def set_shuffle(self, on: bool) -> None: ...
    async def set_loop(self, mode: str) -> None: ...

    async def thumbnail(self) -> bytes | None:
        """Cover of the current track, when the system has it."""
        return None

    async def shared_client_id(self) -> str:
        """Client ID set up on the other side (Windows <-> WSL), if any."""
        return ""

    async def share_client_id(self, client_id: str) -> None: ...

    async def detach(self) -> None:
        """Disconnect and leave Spotify as it is."""

    async def close(self) -> None:
        """Pause, and close Spotify if spot started it."""

    def emergency_stop(self) -> None:
        """Same as close(), after a crash: no event loop, must not raise."""


def wanted(setting: str) -> str:
    """windows | linux, from the `player` setting (auto | windows | linux)."""
    if env.IS_WINDOWS:
        return "windows"
    if env.is_wsl():
        if setting in ("windows", "linux"):
            return setting
        return "windows" if env.powershell() else "linux"
    return "linux"


def create(setting: str = "auto") -> Player:
    if wanted(setting) == "windows":
        from spot.smtc import SmtcPlayer
        return SmtcPlayer()
    from spot.mpris import MprisPlayer
    return MprisPlayer()
