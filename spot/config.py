"""Paths and constants."""

import os
import sys
from pathlib import Path

DASHBOARD_URL = "https://developer.spotify.com/dashboard/create"
REDIRECT_URI = "http://127.0.0.1:8989/login"
SCOPES = " ".join([
    "user-read-private",
    "user-read-playback-state",
    "user-modify-playback-state",
    "user-read-currently-playing",
    "user-library-read",
    "user-library-modify",
    "playlist-read-private",
    "playlist-read-collaborative",
    "user-follow-read",
])

_home = Path.home()
if sys.platform == "win32":
    _roaming = Path(os.environ.get("APPDATA") or _home / "AppData/Roaming")
    _local = Path(os.environ.get("LOCALAPPDATA") or _home / "AppData/Local")
    CONFIG_DIR = _roaming / "spot"
    STATE_DIR = _local / "spot" / "state"
    CACHE_DIR = _local / "spot" / "cache"
else:
    CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or _home / ".config") / "spot"
    STATE_DIR = Path(os.environ.get("XDG_STATE_HOME") or _home / ".local/state") / "spot"
    CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME") or _home / ".cache") / "spot"

TOKEN_FILE = STATE_DIR / "token.json"
PID_FILE = STATE_DIR / "spot.pid"
LAST_CONTEXT = STATE_DIR / "last_context.json"   # what spot last started playing
COLORS_FILE = STATE_DIR / "colors.json"   # the colors on screen now, for other programs to match
THEME_FILE = CONFIG_DIR / "theme.json"   # written by theme-set
COVER_CACHE = CACHE_DIR / "covers"

# spotify_player caches its token as <client id>_token.json; reused on first run if the IDs match
SPOTIFY_PLAYER_CACHE = _home / ".cache/spotify-player"

for d in (CONFIG_DIR, STATE_DIR, CACHE_DIR, COVER_CACHE):
    d.mkdir(parents=True, exist_ok=True)
