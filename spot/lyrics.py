"""Lyrics from LRCLIB (lrclib.net), synced when available."""

import re

import httpx

LRCLIB = "https://lrclib.net/api/get"
_TS = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


async def fetch(client: httpx.AsyncClient, title: str, artist: str, album: str,
                duration: float) -> tuple[list[tuple[float, str]], str]:
    """Returns (synced lines [(seconds, text)], plain lyrics). Both may be empty."""
    try:
        r = await client.get(LRCLIB, timeout=15, params={
            "track_name": title, "artist_name": artist, "album_name": album,
            "duration": int(round(duration)),
        }, headers={"User-Agent": "spot (terminal Spotify client)"})
        if r.status_code != 200:
            return [], ""
        data = r.json()
    except Exception:
        return [], ""
    synced = []
    for line in (data.get("syncedLyrics") or "").splitlines():
        stamps = _TS.findall(line)
        words = _TS.sub("", line).strip()
        for m, s in stamps:
            synced.append((int(m) * 60 + float(s), words))
    synced.sort()
    return synced, data.get("plainLyrics") or ""
