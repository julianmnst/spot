import os
import sys
from pathlib import Path

import pytest

from spot import env
from spot.smtc import Bridge, BridgeError, SmtcPlayer, split_artists

FAKE = str(Path(__file__).with_name("fake_bridge.py"))


@pytest.fixture
async def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    log = tmp_path / "log"
    log.touch()
    p = SmtcPlayer(Bridge([sys.executable, FAKE, str(log)], timeout=3))
    p.asked = lambda: log.read_text().splitlines()
    yield p
    await p.bridge.close()


async def test_state(fake):
    assert await fake.preflight() is None
    await fake.open()
    assert fake.started_app and fake.device_name == "PC"
    s = await fake.poll()
    assert (s.status, s.title, s.artists, s.loop, s.shuffle) == ("Playing", "Canción", ["A", "B"], "Playlist", True)
    assert 10.5 <= s.position < 12 and s.key and not s.track_id


async def test_seek_is_relative_and_stays_in_the_track(fake):
    await fake.poll()
    await fake.seek(-60)
    await fake.seek(900)
    assert fake.asked()[-2:] == ["seek 0.0", "seek 199.0"]


async def test_error_reaches_the_user(fake):
    with pytest.raises(BridgeError, match="refused"):
        await fake.next()
    assert (await fake.poll()).available        # still fine


async def test_crash_restarts_and_remembers_the_app(fake):
    await fake.open()
    with pytest.raises(BridgeError):
        await fake.previous()
    await fake.bridge.proc.wait()
    assert (await fake.poll()).available
    assert fake.asked()[-2:] == ["own", "state"]


async def test_hang_does_not_block_forever(fake):
    fake.bridge.timeout = 0.5
    await fake.poll()
    with pytest.raises(BridgeError, match="in time"):
        await fake.pause()
    fake.bridge.timeout = 3
    assert (await fake.poll()).available


async def test_quit_and_detach(fake):
    await fake.poll()
    await fake.close()
    assert fake.asked()[-2:] == ["release", "bye"]
    await fake.poll()
    await fake.detach()
    assert fake.asked()[-2:] == ["detach", "bye"]


async def test_crash_of_spot_closes_the_pipe(fake):
    await fake.poll()
    fake.emergency_stop()
    if not env.IS_WINDOWS:
        assert await fake.bridge.proc.wait() == 0
        assert fake.asked()[-1] == "bye"


async def test_no_powershell(monkeypatch):
    monkeypatch.setattr(env, "powershell", lambda: None)
    problem = await SmtcPlayer().preflight()
    assert problem and problem.fix


def test_split_artists():
    assert split_artists("A, B") == ["A", "B"] and split_artists("") == []


# ── The real bridge: read only, leaves Spotify alone ───────────
real = pytest.mark.skipif(not env.powershell(), reason="needs Windows or WSL")


@real
async def test_real_bridge():
    b = Bridge()
    try:
        hello = await b.call("hello", timeout=60)
        assert hello["computer"] and isinstance(hello["installed"], bool)
        state = await b.call("state")
        assert isinstance(state["available"], bool)
        with pytest.raises(BridgeError, match="Unknown command"):
            await b.call("nonsense")
        await b.call("detach")
        assert await b.proc.wait() == 0
    finally:
        await b.close()


@real
@pytest.mark.skipif(not env.is_wsl(), reason="WSL only")
def test_windows_path():
    assert env.windows_path(Path(FAKE)).startswith("\\\\") or os.path.ismount("/mnt/c")
