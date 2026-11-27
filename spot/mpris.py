"""Playback state and control through MPRIS (D-Bus) from the official app."""

from dataclasses import dataclass, field
import time

from dbus_fast import BusType, Message, MessageType, Variant
from dbus_fast.aio import MessageBus

BUS_NAME = "org.mpris.MediaPlayer2.spotify"
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"


@dataclass
class State:
    available: bool = False
    status: str = "Stopped"          # Playing | Paused | Stopped
    track_id: str = ""               # Spotify track id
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
    def position(self) -> float:
        """Interpolated between polls."""
        pos = self._position
        if self.playing:
            pos += time.monotonic() - self._position_at
        return max(0.0, min(pos, self.length or pos))


def _unwrap(v):
    return v.value if isinstance(v, Variant) else v


class Mpris:
    def __init__(self) -> None:
        self.bus: MessageBus | None = None
        self.state = State()

    async def connect(self) -> None:
        self.bus = await MessageBus(bus_type=BusType.SESSION).connect()

    async def _call(self, interface: str, member: str, signature: str = "", body: list | None = None):
        reply = await self.bus.call(Message(
            destination=BUS_NAME, path=PATH, interface=interface, member=member,
            signature=signature, body=body or []))
        if reply.message_type == MessageType.ERROR:
            raise RuntimeError(reply.error_name)
        return reply.body

    async def is_available(self) -> bool:
        reply = await self.bus.call(Message(
            destination="org.freedesktop.DBus", path="/org/freedesktop/DBus",
            interface="org.freedesktop.DBus", member="NameHasOwner", signature="s", body=[BUS_NAME]))
        return bool(reply.body and reply.body[0])

    async def poll(self) -> State:
        s = self.state
        try:
            props = (await self._call(PROPS, "GetAll", "s", [PLAYER]))[0]
        except Exception:
            s.available = False
            return s
        s.available = True
        p = {k: _unwrap(v) for k, v in props.items()}
        md = {k: _unwrap(v) for k, v in (p.get("Metadata") or {}).items()}
        s.status = p.get("PlaybackStatus", "Stopped")
        trackid = str(md.get("mpris:trackid", ""))
        s.track_id = trackid.rsplit("/", 1)[-1] if "/track/" in trackid or trackid.startswith("spotify:track") else ""
        if not s.track_id and "open.spotify.com/track/" in str(md.get("xesam:url", "")):
            s.track_id = str(md["xesam:url"]).rsplit("/", 1)[-1].split("?")[0]
        s.title = md.get("xesam:title", "")
        s.artists = list(md.get("xesam:artist") or [])
        s.album = md.get("xesam:album", "")
        s.art_url = md.get("mpris:artUrl", "")
        s.length = (md.get("mpris:length") or 0) / 1e6
        s.track_number = int(md.get("xesam:trackNumber") or 0)
        s.shuffle = bool(p.get("Shuffle", False))
        s.loop = p.get("LoopStatus", "None")
        s.volume = float(p.get("Volume", 1.0))
        s._position = (p.get("Position") or 0) / 1e6
        s._position_at = time.monotonic()
        return s

    # ── Control ────────────────────────────────────────────────
    async def play_pause(self):
        await self._call(PLAYER, "PlayPause")

    async def pause(self):
        await self._call(PLAYER, "Pause")

    async def next(self):
        await self._call(PLAYER, "Next")

    async def previous(self):
        await self._call(PLAYER, "Previous")

    async def seek(self, offset_s: float):
        await self._call(PLAYER, "Seek", "x", [int(offset_s * 1e6)])

    async def set_prop(self, name: str, variant: Variant):
        await self._call(PROPS, "Set", "ssv", [PLAYER, name, variant])

    async def set_volume(self, v: float):
        await self.set_prop("Volume", Variant("d", max(0.0, min(1.0, v))))

    async def set_shuffle(self, on: bool):
        await self.set_prop("Shuffle", Variant("b", on))

    async def set_loop(self, mode: str):
        await self.set_prop("LoopStatus", Variant("s", mode))
