"""Windows Spotify app, through Windows media controls (SMTC). Windows and WSL.

Windows does not report the Spotify track id or the volume: the id is looked up
(spot.resolve) and the volume goes through the Web API.
"""

import asyncio
import base64
import itertools
import json
import subprocess
from pathlib import Path

from spot import env
from spot.player import Player, PlayerError, Problem, State

BRIDGE = Path(__file__).with_name("bridge.ps1")
DOWNLOAD_URL = "https://www.spotify.com/download/windows/"

NO_BRIDGE = Problem(
    "spot could not talk to Windows.",
    "It needs Windows PowerShell 5.1, which comes with Windows 10 and 11. If your organization "
    "blocks PowerShell scripts, spot cannot control Spotify on this computer.")
NO_INTEROP = Problem(
    "WSL is not allowed to run Windows programs.",
    "Remove 'enabled=false' under [interop] in /etc/wsl.conf, run 'wsl --shutdown' in Windows and open WSL "
    "again. Or set player = \"linux\" in spot's config.toml to use a Linux Spotify app.")


class BridgeError(Exception):
    pass


class Bridge:
    """Runs bridge.ps1 and pairs requests with replies."""

    def __init__(self, command: list[str] | None = None, timeout: float = 12) -> None:
        self._command = command
        self.timeout = timeout
        self.proc: asyncio.subprocess.Process | None = None
        self._ids = itertools.count(1)
        self._pending: dict[int, asyncio.Future] = {}
        self._reader: asyncio.Task | None = None
        self._starting = asyncio.Lock()

    def command(self) -> list[str]:
        if self._command:
            return self._command
        exe = env.powershell()
        if not exe:
            raise BridgeError("powershell.exe not found")
        return [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                "-File", env.windows_path(BRIDGE)]

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    async def start(self) -> None:
        async with self._starting:
            if self.alive:
                return
            kw: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if env.IS_WINDOWS else {"start_new_session": True}
            try:
                self.proc = await asyncio.create_subprocess_exec(
                    *self.command(), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL, limit=16 * 1024 * 1024, **kw)
            except OSError as e:
                raise BridgeError(str(e)) from e
            self._pending = {}
            self._reader = asyncio.create_task(self._read(self.proc, self._pending))

    async def _read(self, proc: asyncio.subprocess.Process, pending: dict[int, asyncio.Future]) -> None:
        try:
            while line := await proc.stdout.readline():
                try:
                    reply = json.loads(line)
                    future = pending.pop(reply["id"], None)
                except (ValueError, KeyError, TypeError):
                    continue                     # not ours (e.g. a PowerShell banner)
                if future and not future.done():
                    future.set_result(reply)
        finally:
            for future in pending.values():
                if not future.done():
                    future.set_exception(BridgeError("The connection to Windows closed"))
            pending.clear()

    async def call(self, cmd: str, value=None, timeout: float | None = None) -> dict:
        await self.start()
        n, pending = next(self._ids), self._pending
        future = pending[n] = asyncio.get_running_loop().create_future()
        msg = {"id": n, "cmd": cmd}
        if value is not None:
            msg["value"] = value
        try:
            self.proc.stdin.write(json.dumps(msg).encode() + b"\n")
            await self.proc.stdin.drain()
            reply = await asyncio.wait_for(future, timeout or self.timeout)
        except (ConnectionError, OSError, asyncio.TimeoutError) as e:
            if isinstance(e, asyncio.TimeoutError):
                self.abandon()                   # stuck: the next call starts a new one
                raise BridgeError("Windows did not answer in time") from e
            raise BridgeError("The connection to Windows closed") from e
        finally:
            pending.pop(n, None)
        if not reply.get("ok"):
            raise BridgeError(reply.get("error") or "Windows reported an error")
        return reply

    def abandon(self) -> None:
        """Drop a stuck bridge, without it stopping the music when it wakes up."""
        proc, self.proc = self.proc, None
        try:
            proc.stdin.write(b'{"id":0,"cmd":"detach"}\n')
            proc.stdin.close()
            if env.IS_WINDOWS:
                proc.kill()
        except (OSError, RuntimeError):
            pass

    def close_input(self) -> None:
        """Without an event loop. The bridge sees that spot is gone and cleans up."""
        try:
            transport = self.proc and self.proc.stdin and self.proc.stdin.transport
            pipe = transport and transport.get_extra_info("pipe")
            if pipe:
                pipe.close()
        except Exception:
            pass

    async def close(self) -> None:
        """Closing stdin makes the bridge clean up and exit."""
        if not self.proc:
            return
        if self.alive:
            self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(), 3)
            except asyncio.TimeoutError:
                self.abandon()
        if self._reader:
            await asyncio.gather(self._reader, return_exceptions=True)


def split_artists(artist: str) -> list[str]:
    return [a.strip() for a in artist.split(",") if a.strip()]


class SmtcPlayer(Player):
    label = "the Spotify app on Windows"
    reports_volume = False
    waiting_hint = ("Open the Spotify window and check that you are logged in. In its Settings, under Display, "
                    "'Show desktop overlay when using media keys' has to be on.")

    def __init__(self, bridge: Bridge | None = None) -> None:
        super().__init__()
        self.bridge = bridge or Bridge()
        self.hello: dict = {}

    async def _hello(self) -> dict:
        try:
            # the first start of PowerShell after boot can be slow
            self.hello = await self.bridge.call("hello", timeout=45)
        except BridgeError as e:
            if env.is_wsl() and not any(Path("/proc/sys/fs/binfmt_misc").glob("WSLInterop*")):
                raise PlayerError(NO_INTEROP) from e
            raise PlayerError(Problem(f"{NO_BRIDGE.summary} ({e})", NO_BRIDGE.fix)) from e
        self.device_name = self.hello.get("computer", "")
        return self.hello

    async def preflight(self) -> Problem | None:
        try:
            hello = await self._hello()
        except PlayerError as e:
            return e.problem
        if hello["installed"] or hello["running"]:
            return None
        winget = env._windows_exe("winget.exe", "System32")
        return Problem(
            "The Spotify app is not installed on Windows.", "spot plays music through it.",
            install=[winget, "install", "--id", "Spotify.Spotify", "--exact", "--silent",
                     "--accept-package-agreements", "--accept-source-agreements"] if winget else None,
            url=DOWNLOAD_URL)

    async def open(self) -> None:
        hello = await self._hello()
        if not hello["installed"] and not hello["running"]:
            raise PlayerError(Problem("The Spotify app is not installed on Windows.",
                                      "Run 'spot setup' and spot will install it."))
        try:
            if self.started_app:               # by the spot that updated itself into this one
                await self.bridge.call("own")
            if (await self.bridge.call("start"))["started"]:
                self.started_app = True
        except BridgeError as e:
            raise PlayerError(Problem(f"Spotify did not start: {e}.", "Open it from the Start menu.")) from e

    async def poll(self) -> State:
        s = self.state
        restarted = not self.bridge.alive
        try:
            if restarted and self.started_app:
                await self.bridge.call("own")
            r = await self.bridge.call("state")
        except BridgeError:
            s.available = False
            return s
        s.available = r["available"]
        if not s.available:
            return s
        status = r["status"]
        if status in ("Playing", "Paused"):
            s.status = status
        elif status != "Changing":               # between tracks: keep the last one
            s.status = "Stopped"
        s.title, s.album = r["title"], r["album"]
        s.artists = split_artists(r["artist"])
        s.track_number, s.length = r["trackNumber"], r["length"]
        s.shuffle = r["shuffle"]
        s.loop = {"Track": "Track", "List": "Playlist"}.get(r["loop"], "None")
        s.set_position(r["position"])
        return s

    async def play_pause(self) -> None:
        await self.bridge.call("playpause")

    async def pause(self) -> None:
        await self.bridge.call("pause")

    async def next(self) -> None:
        await self.bridge.call("next")

    async def previous(self) -> None:
        await self.bridge.call("previous")

    async def seek(self, offset_s: float) -> None:
        target = max(0.0, self.state.position + offset_s)
        if self.state.length:
            target = min(target, max(0.0, self.state.length - 1))
        await self.bridge.call("seek", round(target, 2))
        self.state.set_position(target)

    async def set_volume(self, v: float) -> None:
        raise NotImplementedError("volume goes through the Web API")

    async def set_shuffle(self, on: bool) -> None:
        await self.bridge.call("shuffle", on)

    async def set_loop(self, mode: str) -> None:
        await self.bridge.call("loop", mode)

    async def thumbnail(self) -> bytes | None:
        try:
            return base64.b64decode((await self.bridge.call("thumbnail"))["data"]) or None
        except (BridgeError, ValueError):
            return None

    async def shared_client_id(self) -> str:
        return self.hello.get("clientId", "") if env.is_wsl() else ""

    async def share_client_id(self, client_id: str) -> None:
        if env.is_wsl() and not self.hello.get("clientId"):
            try:
                await self.bridge.call("share", client_id)
            except BridgeError:
                pass

    async def _leave(self, cmd: str) -> None:
        if self.bridge.alive:
            try:
                await self.bridge.call(cmd, timeout=6)
            except BridgeError:
                pass
        await self.bridge.close()

    async def detach(self) -> None:
        await self._leave("detach")

    async def close(self) -> None:
        await self._leave("release")

    def emergency_stop(self) -> None:
        self.bridge.close_input()
