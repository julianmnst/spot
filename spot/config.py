"""Paths and constants."""

import os
from pathlib import Path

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
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", _home / ".config")) / "spot"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", _home / ".local/state")) / "spot"
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", _home / ".cache")) / "spot"

TOKEN_FILE = STATE_DIR / "token.json"
PID_FILE = STATE_DIR / "spot.pid"
LAST_CONTEXT = STATE_DIR / "last_context.json"   # what spot last started playing
THEME_FILE = CONFIG_DIR / "theme.json"   # written by theme-set
COVER_CACHE = CACHE_DIR / "covers"

# spotify_player caches its token as <client id>_token.json; reused on first run if the IDs match
SPOTIFY_PLAYER_CACHE = _home / ".cache/spotify-player"

for d in (CONFIG_DIR, STATE_DIR, CACHE_DIR, COVER_CACHE):
    d.mkdir(parents=True, exist_ok=True)
