import asyncio
import os
import shutil
import subprocess
import sys
import time
import wave

import numpy as np
import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("Linux only", allow_module_level=True)

from dbus_fast import PropertyAccess, Variant
from dbus_fast.aio import MessageBus
from dbus_fast.service import ServiceInterface, dbus_property, method

from spot import app_linux, listen, mpris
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


# ── Sound for the visuals ──────────────────────────────────────
@pytest.mark.skipif("SPOT_TEST_SOUND" not in os.environ, reason="needs a sound server (CI has one)")
def test_hears_what_the_speakers_play(tmp_path, monkeypatch):
    """SPOT_TEST_SOUND: parec | pw-record"""
    tool, which = os.environ["SPOT_TEST_SOUND"], shutil.which
    monkeypatch.setattr(listen.shutil, "which", lambda n: which(n) if n == tool else None)
    tone, rate = tmp_path / "tone.wav", 44100
    with wave.open(str(tone), "wb") as f:
        f.setnchannels(2), f.setsampwidth(2), f.setframerate(rate)
        x = (np.sin(2 * np.pi * 440 * np.arange(rate * 8) / rate) * 12000).astype("<i2")
        f.writeframes(np.repeat(x, 2).tobytes())
    player = subprocess.Popen(["paplay", str(tone)])
    ears = listen.Listener(linux_app=True)
    ears.start()
    try:
        assert listen.command(True)[0][0] == tool
        heard = np.zeros((0, 2), np.float32)
        for _ in range(60):
            time.sleep(0.1)
            part = ears.take()
            heard = np.concatenate([heard, part]) if len(part) else heard
            if abs(heard).max(initial=0) > 0.1 and len(heard) > rate:
                break
        assert abs(heard).max(initial=0) > 0.1, (len(heard), ears.problem)
        loud = heard[np.flatnonzero(abs(heard[:, 0]) > 0.1)[0]:][:8192, 0]
        spec = abs(np.fft.rfft(loud))
        assert abs(spec.argmax() * rate / len(loud) - 440) < 12
    finally:
        ears.stop()
        player.kill()
