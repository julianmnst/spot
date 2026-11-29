"""Linux Spotify app: playback state and control through MPRIS (D-Bus)."""

import asyncio
import socket

from dbus_fast import BusType, Message, MessageType, Variant
from dbus_fast.aio import MessageBus

from spot import app_linux, env
from spot.player import Player, PlayerError, Problem, State

BUS_NAME = "org.mpris.MediaPlayer2.spotify"
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"

NO_BUS = Problem(
    "There is no D-Bus session, so spot cannot control Spotify.",
    "Log in to a desktop session, or start spot with 'dbus-run-session spot'."
    + (" In WSL, add systemd=true under [boot] in /etc/wsl.conf and run 'wsl --shutdown' in Windows."
       if env.is_wsl() else ""))
NO_APP = Problem(
    "The Spotify app is not installed.",
    "Install it with 'sudo snap install spotify' or 'flatpak install flathub com.spotify.Client'.",
    url="https://www.spotify.com/download/linux/")
DIED = Problem(
    "The Spotify app closed right after starting.",
    "Run 'spotify' in a terminal to see why, and log in there once."
    + (" Or remove player = \"linux\" from spot's config.toml to use the Spotify app on Windows."
       if env.is_wsl() else ""))


def _unwrap(v):
    return v.value if isinstance(v, Variant) else v


class MprisPlayer(Player):
    label = "the Spotify app on Linux"
    waiting_hint = "Open the Spotify window and check that you are logged in."

    def __init__(self) -> None:
        super().__init__()
        self.device_name = socket.gethostname()
        self.bus: MessageBus | None = None

    async def connect(self) -> None:
        if self.bus and self.bus.connected:
            return
        try:
            self.bus = await MessageBus(bus_type=BusType.SESSION).connect()
        except Exception as e:             # no address, no socket, refused: all the same to the user
            raise PlayerError(NO_BUS) from e

    async def preflight(self) -> Problem | None:
        try:
            await self.connect()
        except PlayerError as e:
            return e.problem
        return None if app_linux.is_running() or app_linux.command() else NO_APP

    async def open(self) -> None:
        await self.connect()
        if not app_linux.is_running() and not await self.is_available():
            proc = app_linux.start()
            if not proc:
                raise PlayerError(NO_APP)
            self.started_app = True
            await app_linux.wait_for_window()
            for _ in range(12):            # a broken install exits at once
                if await self.is_available():
                    break
                if proc.poll() is not None and not app_linux.is_running():
                    self.started_app = False
                    raise PlayerError(DIED)
                await asyncio.sleep(0.5)
        self.hide_window()

    def hide_window(self) -> None:
        app_linux.hide()

    async def _call(self, interface: str, member: str, signature: str = "", body: list | None = None):
        if not self.bus:
            raise RuntimeError("Spotify is not ready yet")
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
        s.set_position((p.get("Position") or 0) / 1e6)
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

    # ── Quit ───────────────────────────────────────────────────
    async def detach(self) -> None:
        if self.bus:
            self.bus.disconnect()
            self.bus = None

    async def close(self) -> None:
        try:
            if self.state.playing:
                await asyncio.wait_for(self.pause(), 3)
        except Exception:
            pass
        await self.detach()
        if self.started_app:
            app_linux.stop()

    def emergency_stop(self) -> None:
        async def stop() -> None:
            fresh = MprisPlayer()          # the old connection died with its event loop
            await fresh.connect()
            await asyncio.wait_for(fresh.pause(), 3)

        try:
            asyncio.run(stop())
        except Exception:
            pass
        if self.started_app:
            app_linux.stop()
