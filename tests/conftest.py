"""Tests never touch the user's settings, account or music."""

import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="spot-test-")
for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "APPDATA", "LOCALAPPDATA"):
    os.environ[var] = os.path.join(_tmp, var)
os.environ.pop("SPOT_CLIENT_ID", None)

import pytest  # noqa: E402

from spot import auth, config, env, settings, update  # noqa: E402
from spot.player import Player, State  # noqa: E402

CID = "0123456789abcdef0123456789abcdef"
TOKEN = {"access_token": "a", "refresh_token": "r", "expires_at": 4e9, "scope": ""}


def track(name="Song", artist="Artist", album="Album", tid="t1", seconds=200, number=1):
    return {"id": tid, "uri": f"spotify:track:{tid}", "name": name, "artists": [{"name": artist}],
            "album": {"id": "al1", "name": album, "uri": "spotify:album:al1", "release_date": "1995-01-01",
                      "total_tracks": 3, "images": [], "artists": [{"name": artist}]},
            "duration_ms": seconds * 1000, "track_number": number, "type": "track"}


TRACKS = [track("One", tid="t1", number=1), track("Two", tid="t2", number=2), track("Three", tid="t3", number=3)]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for f in (settings.CONFIG_FILE, config.TOKEN_FILE, config.LAST_CONTEXT):
        f.unlink(missing_ok=True)
    opened = []
    monkeypatch.setattr(env, "open_url", lambda url: opened.append(url) or True)


    async def no_update(http):
        return ""

    monkeypatch.setattr(update, "check", no_update)
    return opened


@pytest.fixture
def opened(clean):
    return clean


class FakePlayer(Player):
    """Like Windows: no track ids, no volume."""
    label = "a fake Spotify app"
    device_name = "PC"
    reports_volume = False
    waiting_hint = "Open Spotify."

    def __init__(self, problem=None, open_error=None, shared=""):
        super().__init__()
        self.problem, self.open_error, self.shared = problem, open_error, shared
        self.calls, self.available, self.song = [], True, TRACKS[0]

    async def preflight(self):
        return self.problem

    async def open(self):
        self.calls.append("open")
        if self.open_error:
            raise self.open_error

    async def poll(self):
        s = self.state
        s.available = self.available
        if s.available and self.song:
            s.title, s.album = self.song["name"], self.song["album"]["name"]
            s.artists, s.length = [self.song["artists"][0]["name"]], self.song["duration_ms"] / 1000
        return s

    async def play_pause(self):
        self.calls.append("play_pause")
        self.state.status = "Paused" if self.state.playing else "Playing"

    async def seek(self, offset_s):
        self.calls.append(f"seek {offset_s}")
        s = self.state
        s.set_position(max(0.0, min(s.position + offset_s, (s.length or 1e9) - 1)))

    async def set_volume(self, v):
        raise NotImplementedError

    async def set_shuffle(self, on):
        self.calls.append(f"shuffle {on}")

    async def shared_client_id(self):
        return self.shared

    async def close(self):
        self.calls.append("close")


class FakeApi:
    def __init__(self, token=None):
        self.token = token or {}
        self.calls, self.device_id, self.volume_percent = [], None, None
        self.on_login_expired = lambda: None
        self.play_error = None

    async def find_device(self, name):
        self.device_id, self.volume_percent = "dev", 80
        return "dev"

    async def transfer(self, device_id, play=False):
        self.calls.append("transfer")

    async def set_volume(self, percent):
        self.calls.append(f"volume {percent}")
        self.volume_percent = percent

    async def play(self, **kw):
        self.calls.append(("play", kw))
        if self.play_error:
            error, self.play_error = self.play_error, None
            raise error

    async def get(self, path, **params):
        return {**TRACKS[0]["album"], "label": "Label", "tracks": {"items": TRACKS}}

    async def me(self):
        return {"id": "me"}

    async def my_playlists(self):
        return []

    async def my_albums(self):
        return [TRACKS[0]["album"]]

    async def my_artists(self):
        return []

    async def liked_tracks(self):
        return TRACKS

    async def album_tracks(self, album_id):
        return [dict(t) for t in TRACKS]

    async def track(self, track_id):
        return next(t for t in TRACKS if t["id"] == track_id)

    async def is_liked(self, uri):
        return False

    async def queue(self):
        return []

    async def search(self, q, types="", limit=10):
        self.calls.append(f"search {q}")
        return {"tracks": {"items": TRACKS}}

    async def close(self):
        pass


__all__ = ["State"]
