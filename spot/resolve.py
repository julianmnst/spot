"""Find the Spotify track for what the system says is playing.

Windows only reports title, artist and album. Lists spot already has come first:
they are free and give the exact version; then a search.
"""

import re
import unicodedata

from spot.api import Api, SpotifyError
from spot.player import State


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s or "").casefold().split())


def matches(state: State, track: dict) -> bool:
    if norm(track.get("name", "")) != norm(state.title) or not track.get("id"):
        return False
    theirs = {norm(a.get("name", "")) for a in track.get("artists", [])}
    ours = norm(", ".join(state.artists))
    return not theirs or not ours or any(a and a in ours for a in theirs)


def pick(state: State, tracks: list[dict]) -> dict | None:
    """The best match: same album first, then the closest length."""
    found = [t for t in tracks if t and matches(state, t)]
    if not found:
        return None

    def score(t: dict) -> tuple:
        album = norm((t.get("album") or {}).get("name", ""))
        length = (t.get("duration_ms") or 0) / 1000
        off = abs(length - state.length) if length and state.length else 0
        return (album != norm(state.album), round(off))

    return min(found, key=score)


def query(state: State) -> str:
    quote = lambda s: re.sub(r'["\s]+', " ", s).strip()
    q = f'track:"{quote(state.title)}"'
    if state.artists:
        q += f' artist:"{quote(state.artists[0])}"'
    return q


async def resolve(api: Api, state: State, known: list[dict]) -> dict | None:
    """A track (Web API object), or None for things Spotify does not list (local files...)."""
    if not state.title:
        return None
    if track := pick(state, known):
        return track
    plain = " ".join([state.title, *state.artists[:1]])
    for q in (query(state), plain):
        try:
            found = (await api.search(q, types="track", limit=10)).get("tracks") or {}
        except SpotifyError:
            return None
        if track := pick(state, found.get("items", [])):
            return track
    return None
