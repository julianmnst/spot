import asyncio
import shutil
import subprocess
import sys

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("Linux only", allow_module_level=True)

from dbus_fast import PropertyAccess, Variant
from dbus_fast.aio import MessageBus
from dbus_fast.service import ServiceInterface, dbus_property, method

from spot import app_linux, mpris
from spot.player import PlayerError


def test_zombies_are_not_running(tmp_path):
    for pid, name, state in (("10", "spotify", "Z"), ("11", "spotify", "S"), ("12", "spot", "S"),
                             ("13", "odd) (spotify", "S")):
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "stat").write_text(f"{pid} ({name}) {state} 1 1")
    assert app_linux.pids(tmp_path) == [11]


async def test_no_session_bus(monkeypatch):
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nonexistent")
    assert await mpris.MprisPlayer().preflight() is mpris.NO_BUS


@pytest.fixture
def bus(monkeypatch):
    if not shutil.which("dbus-daemon"):
        pytest.skip("needs dbus-daemon")
    proc = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address"],
                            stdout=subprocess.PIPE, text=True)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", proc.stdout.readline().strip())
    yield
    proc.kill()
    proc.wait()


class FakeSpotify(ServiceInterface):
    def __init__(self):
        super().__init__(mpris.PLAYER)
        self.status, self.volume = "Playing", 0.5

    @method()
    def PlayPause(self):
        self.status = "Paused" if self.status == "Playing" else "Playing"

    @method()
    def Pause(self):
        self.status = "Paused"

    @dbus_property(access=PropertyAccess.READ)
    def PlaybackStatus(self) -> "s":
        return self.status

    @dbus_property()
    def Volume(self) -> "d":
        return self.volume

    @Volume.setter
    def Volume(self, v: "d"):
        self.volume = v

    @dbus_property(access=PropertyAccess.READ)
    def Metadata(self) -> "a{sv}":
        return {"mpris:trackid": Variant("s", "/com/spotify/track/abc"), "xesam:title": Variant("s", "Song"),
                "xesam:artist": Variant("as", ["A"]), "mpris:length": Variant("x", 200_000_000)}


async def test_control(bus):
    service = await MessageBus().connect()
    fake = FakeSpotify()
    service.export(mpris.PATH, fake)
    await service.request_name(mpris.BUS_NAME)
    p = mpris.MprisPlayer()
    await p.open()                       # already there: must not start anything
    assert not p.started_app
    s = await p.poll()
    assert (s.track_id, s.key, s.title, s.length, s.volume) == ("abc", "abc", "Song", 200, 0.5)
    await p.set_volume(0.3)
    assert fake.volume == 0.3
    await p.play_pause()
    assert not (await p.poll()).playing
    await p.play_pause()
    await p.poll()
    await p.close()
    assert fake.status == "Paused"
    service.disconnect()


async def test_app_that_dies(bus, monkeypatch):
    monkeypatch.setattr(app_linux, "is_running", lambda: False)
    monkeypatch.setattr(app_linux, "command", lambda: ["false"])
    p = mpris.MprisPlayer()
    with pytest.raises(PlayerError, match="closed right after starting"):
        await asyncio.wait_for(p.open(), 10)
    await p.close()


async def test_app_missing(bus, monkeypatch):
    monkeypatch.setattr(app_linux, "is_running", lambda: False)
    monkeypatch.setattr(app_linux, "command", lambda: None)
    p = mpris.MprisPlayer()
    assert await p.preflight() is mpris.NO_APP
    with pytest.raises(PlayerError):
        await p.open()
    await p.close()
