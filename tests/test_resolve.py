from conftest import FakeApi, track

from spot import resolve
from spot.api import SpotifyError
from spot.player import State


def playing(title="Song", artist="Artist", album="Album", length=200.0):
    return State(available=True, title=title, artists=[artist] if artist else [], album=album, length=length)


def test_prefers_same_album_then_length():
    live = track(album="Live", tid="live", seconds=200)
    studio = track(tid="studio", seconds=203)
    longer = track(tid="longer", seconds=260)
    assert resolve.pick(playing(), [live, longer, studio])["id"] == "studio"


def test_ignores_case_and_width_but_not_artist():
    assert resolve.pick(playing("ＳＯＮＧ", "ARTIST"), [track()])
    assert not resolve.pick(playing(artist="Someone Else"), [track()])
    assert not resolve.pick(playing(title="Song - Remastered"), [track()])


def test_artist_with_a_comma():
    s = playing(artist="")
    s.artists = ["Tyler", "The Creator"]
    assert resolve.pick(s, [track(artist="Tyler, The Creator")])


async def test_known_lists_need_no_search():
    api = FakeApi()
    assert (await resolve.resolve(api, playing(), [track()]))["id"] == "t1"
    assert api.calls == []


async def test_search_quotes_are_removed():
    api = FakeApi()
    await resolve.resolve(api, playing('Say "Hi"', 'The "X"'), [])
    assert api.calls[0] == 'search track:"Say Hi" artist:"The X"'


async def test_not_on_spotify_or_offline():
    class Offline(FakeApi):
        async def search(self, *a, **k):
            raise SpotifyError("offline")

    assert await resolve.resolve(FakeApi(), playing("My demo"), []) is None
    assert await resolve.resolve(Offline(), playing(), []) is None
    assert await resolve.resolve(FakeApi(), State(), []) is None
