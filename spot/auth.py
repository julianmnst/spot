"""Spotify OAuth (Authorization Code + PKCE, no client secret)."""

import base64
import hashlib
import json
import os
import secrets
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

from spot import settings
from spot.config import REDIRECT_URI, SCOPES, SPOTIFY_PLAYER_CACHE, TOKEN_FILE

SETUP_HELP = f"""spot needs your own Spotify app (free, takes a minute):

  1. Open https://developer.spotify.com/dashboard and click "Create app".
  2. Redirect URI: {REDIRECT_URI}   (exactly this)
     APIs used: Web API
  3. Copy the app's Client ID and add it to {settings.CONFIG_FILE}:

       client_id = "your-client-id"

     (or set the SPOT_CLIENT_ID environment variable)
"""


def client_id() -> str:
    cid = os.environ.get("SPOT_CLIENT_ID") or settings.load().get("client_id", "")
    if not cid:
        raise SystemExit(SETUP_HELP)
    return cid

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"


def _save(token: dict) -> None:
    TOKEN_FILE.write_text(json.dumps(token))
    os.chmod(TOKEN_FILE, 0o600)


def _import_spotify_player_token() -> dict | None:
    """spotify_player logged in with the same client ID: reuse its refresh token."""
    try:
        t = json.loads((SPOTIFY_PLAYER_CACHE / f"{client_id()}_token.json").read_text())
        return {
            "access_token": t["access_token"],
            "refresh_token": t["refresh_token"],
            "expires_at": datetime.fromisoformat(t["expires_at"].replace("Z", "+00:00")).timestamp(),
            "scope": t.get("scope", ""),
        }
    except (OSError, KeyError, ValueError):
        return None


def load_token() -> dict | None:
    try:
        return json.loads(TOKEN_FILE.read_text())
    except (OSError, ValueError):
        token = _import_spotify_player_token()
        if token:
            _save(token)
        return token


def refresh(token: dict) -> dict:
    r = httpx.post(TOKEN_URL, data={
        "grant_type": "refresh_token",
        "refresh_token": token["refresh_token"],
        "client_id": client_id(),
    }, timeout=15)
    r.raise_for_status()
    data = r.json()
    new = {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", token["refresh_token"]),
        "expires_at": time.time() + data["expires_in"],
        "scope": data.get("scope", token.get("scope", "")),
    }
    _save(new)
    return new


def login() -> dict:
    """Interactive browser login. Runs before the TUI starts."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id(),
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
        "scope": SCOPES,
        "state": state,
    })

    result: dict = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [None])[0] == state:
                result.update({k: v[0] for k, v in q.items()})
                done.set()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            msg = "spot: logged in, you can close this tab." if "code" in result else "spot: login failed."
            self.wfile.write(msg.encode())

        def log_message(self, *args):
            pass

    parsed = urllib.parse.urlparse(REDIRECT_URI)
    server = HTTPServer((parsed.hostname, parsed.port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    print("Log in to Spotify in your browser. If it does not open, visit:\n\n  " + url + "\n")
    subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    done.wait()
    server.shutdown()

    if "code" not in result:
        raise SystemExit(f"Login failed: {result.get('error', 'unknown error')}")

    r = httpx.post(TOKEN_URL, data={
        "grant_type": "authorization_code",
        "code": result["code"],
        "redirect_uri": REDIRECT_URI,
        "client_id": client_id(),
        "code_verifier": verifier,
    }, timeout=15)
    r.raise_for_status()
    data = r.json()
    token = {
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "expires_at": time.time() + data["expires_in"],
        "scope": data.get("scope", ""),
    }
    _save(token)
    return token


def get_token() -> dict:
    """Valid token, logging in or refreshing as needed (blocking)."""
    token = load_token()
    if not token:
        return login()
    if token["expires_at"] - time.time() < 60:
        try:
            token = refresh(token)
        except httpx.HTTPError:
            token = login()
    return token
