"""Spotify Web API client.

Never read playback state from /me/player here: for this account it is frozen.
Playback state comes from the system (spot.player). The Web API is used for browsing,
starting playback and the library.
"""

import asyncio
import time

import httpx

from spot import auth

API = "https://api.spotify.com/v1"


class SpotifyError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def pick_device(devices: list[dict], name: str) -> dict | None:
    """The desktop app on this computer. Its name may differ in case (WSL and
    Windows spell it differently); the only computer around is good enough."""
    usable = [d for d in devices if d.get("id") and not d.get("is_restricted")]
    for d in usable:
        if d.get("name", "").casefold() == name.casefold():
            return d
    computers = [d for d in usable if d.get("type") == "Computer"]
    return computers[0] if len(computers) == 1 else None


class Api:
    def __init__(self, token: dict | None = None) -> None:
        self.token = token or {}          # empty until the setup is done
        self.on_login_expired = lambda: None
        self.client = httpx.AsyncClient(base_url=API, timeout=15)
        self._lock = asyncio.Lock()
        self.device_id: str | None = None
        self.volume_percent: int | None = None

    async def close(self) -> None:
        await self.client.aclose()

    async def _auth_header(self) -> dict:
        async with self._lock:
            if not self.token:
                raise SpotifyError("Not logged in to Spotify", 401)
            if self.token["expires_at"] - time.time() < 60:
                try:
                    self.token = await asyncio.to_thread(auth.refresh, self.token)
                except auth.LoginExpired as e:
                    self.token = {}
                    self.on_login_expired()
                    raise SpotifyError(str(e), 401) from e
                except auth.AuthError as e:
                    raise SpotifyError(str(e)) from e
        return {"Authorization": f"Bearer {self.token['access_token']}"}

    async def request(self, method: str, path: str, **kw) -> dict | None:
        for _ in range(4):
            headers = await self._auth_header()
            try:
                r = await self.client.request(method, path, headers=headers, **kw)
            except httpx.HTTPError as e:
                raise SpotifyError("Could not reach Spotify, check your internet connection") from e
            if r.status_code == 429:
                await asyncio.sleep(min(int(r.headers.get("Retry-After", "2")), 30))
                continue
            if r.status_code == 401:
                self.token["expires_at"] = 0
                continue
            if r.status_code >= 400:
                try:
                    msg = r.json()["error"]["message"]
                except Exception:
                    msg = r.text[:200]
                raise SpotifyError(f"{r.status_code} {msg}", r.status_code)
            if r.status_code == 204 or not r.content:
                return None
            try:
                return r.json()
            except ValueError:     # some endpoints (e.g. queue) answer 200 with a non-JSON body
                return None
        raise SpotifyError("Spotify is rate limiting requests, try again later")

    async def get(self, path: str, **params) -> dict:
        return await self.request("GET", path, params=params) or {}

    async def get_all(self, path: str, limit: int = 50, max_items: int = 1000, **params) -> list:
        """Follow pagination of a list endpoint."""
        items, offset = [], 0
        while offset < max_items:
            page = await self.get(path, limit=limit, offset=offset, **params)
            items += page.get("items", [])
            if not page.get("next"):
                break
            offset += limit
        return items

    # ── Devices / playback control ─────────────────────────────
    async def find_device(self, name: str) -> str | None:
        d = pick_device((await self.get("/me/player/devices")).get("devices", []), name)
        if not d:
            return None
        self.device_id = d["id"]
        self.volume_percent = d.get("volume_percent")
        return d["id"]

    async def transfer(self, device_id: str, play: bool = False) -> None:
        await self.request("PUT", "/me/player", json={"device_ids": [device_id], "play": play})

    async def play(self, context_uri: str | None = None, uris: list[str] | None = None,
                   offset_uri: str | None = None) -> None:
        body: dict = {}
        if context_uri:
            body["context_uri"] = context_uri
        if uris:
            body["uris"] = uris
        if offset_uri:
            body["offset"] = {"uri": offset_uri}
        params = {"device_id": self.device_id} if self.device_id else {}
        await self.request("PUT", "/me/player/play", params=params, json=body)

    async def queue_add(self, uri: str) -> None:
        params = {"uri": uri}
        if self.device_id:
            params["device_id"] = self.device_id
        await self.request("POST", "/me/player/queue", params=params)

    async def queue(self) -> list:
        return (await self.get("/me/player/queue")).get("queue", [])

    async def set_volume(self, percent: int) -> None:
        params: dict = {"volume_percent": max(0, min(100, percent))}
        if self.device_id:
            params["device_id"] = self.device_id
        await self.request("PUT", "/me/player/volume", params=params)

    async def set_shuffle(self, state: bool) -> None:
        await self.request("PUT", "/me/player/shuffle", params={"state": str(state).lower()})

    async def set_repeat(self, mode: str) -> None:  # off | context | track
        await self.request("PUT", "/me/player/repeat", params={"state": mode})

    # ── Catalog ────────────────────────────────────────────────
    async def track(self, track_id: str) -> dict:
        return await self.get(f"/tracks/{track_id}")

    async def album_tracks(self, album_id: str) -> list:
        return await self.get_all(f"/albums/{album_id}/tracks")

    async def playlist_items(self, playlist_id: str) -> list:
        """Only works for playlists the user owns (dev-mode restriction)."""
        items = await self.get_all(f"/playlists/{playlist_id}/items")
        return [i.get("item") or i.get("track") for i in items if (i.get("item") or i.get("track"))]

    async def search(self, q: str, types: str = "track,album,artist,playlist", limit: int = 20) -> dict:
        return await self.get("/search", q=q, type=types, limit=limit)

    async def artist_top_tracks(self, artist_id: str, name: str, limit: int = 10) -> list:
        """/artists/{id}/top-tracks is 403 for development-mode apps: use search."""
        r = await self.search(f'artist:"{name}"', types="track", limit=10)
        tracks = [t for t in (r.get("tracks") or {}).get("items", [])
                  if t and any(a.get("id") == artist_id for a in t.get("artists", []))]
        return tracks[:limit]

    async def artist_albums(self, artist_id: str) -> list:
        return await self.get_all(f"/artists/{artist_id}/albums", limit=10, max_items=100,  # max 10 per page now
                                  include_groups="album,single")

    # ── Library ────────────────────────────────────────────────
    async def me(self) -> dict:
        return await self.get("/me")

    async def my_playlists(self) -> list:
        return await self.get_all("/me/playlists")

    async def liked_tracks(self, max_items: int = 500) -> list:
        return [i["track"] for i in await self.get_all("/me/tracks", max_items=max_items)]

    async def my_albums(self) -> list:
        return [i["album"] for i in await self.get_all("/me/albums")]

    async def my_artists(self) -> list:
        page = await self.get("/me/following", type="artist", limit=50)
        return page.get("artists", {}).get("items", [])

    async def is_liked(self, uri: str) -> bool:
        r = await self.request("GET", "/me/library/contains", params={"uris": uri})
        return bool(r and r[0])

    async def set_liked(self, uri: str, liked: bool) -> None:
        await self.request("PUT" if liked else "DELETE", "/me/library", params={"uris": uri})
