"""Spotify OAuth (Authorization Code + PKCE, no client secret)."""

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

from spot import env, settings
from spot.config import REDIRECT_URI, SCOPES, SPOTIFY_PLAYER_CACHE, TOKEN_FILE

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
OFFLINE = "Could not reach Spotify, check your internet connection."


class AuthError(Exception):
    """With a message for the user."""


class LoginExpired(AuthError):
    """Only a new login helps."""


# ── Client ID ──────────────────────────────────────────────────
def client_id() -> str:
    """"" if it is not set up yet."""
    return os.environ.get("SPOT_CLIENT_ID") or settings.load().get("client_id", "")


def find_client_id(text: str) -> str:
    """The Client ID in whatever was pasted (with quotes, spaces, a label...)."""
    m = re.search(r"(?<![0-9a-zA-Z])[0-9a-f]{32}(?![0-9a-zA-Z])", text.strip())
    return m.group() if m else ""


def check_client_id(cid: str) -> bool:
    """Does Spotify know it? A made-up code is refused for another reason when it does."""
    try:
        r = httpx.post(TOKEN_URL, timeout=15, data={
            "grant_type": "authorization_code", "code": "check", "redirect_uri": REDIRECT_URI,
            "client_id": cid, "code_verifier": "x" * 64})
        return r.json().get("error") != "invalid_client"
    except httpx.HTTPError as e:
        raise AuthError(OFFLINE) from e
    except ValueError:
        return True                  # not the answer we know: let the login tell


# ── Token ──────────────────────────────────────────────────────
def _save(token: dict) -> None:
    tmp = TOKEN_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(token, f)
    os.replace(tmp, TOKEN_FILE)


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
        token = json.loads(TOKEN_FILE.read_text())
        token["access_token"], token["refresh_token"], token["expires_at"]
        return token
    except (OSError, ValueError, KeyError, TypeError):
        token = _import_spotify_player_token()
        if token:
            _save(token)
        return token


def _request_token(data: dict, old: dict | None = None) -> dict:
    try:
        r = httpx.post(TOKEN_URL, data=data, timeout=15)
    except httpx.HTTPError as e:
        raise AuthError(OFFLINE) from e
    if r.status_code in (400, 401):
        try:
            why = r.json().get("error_description", "")
        except ValueError:
            why = ""
        raise LoginExpired(f"Spotify asks you to log in again{f' ({why})' if why else ''}.")
    if r.status_code != 200:
        raise AuthError(f"Spotify is having problems ({r.status_code}), try again later.")
    new = r.json()
    old = old or {}
    token = {
        "access_token": new["access_token"],
        "refresh_token": new.get("refresh_token") or old.get("refresh_token", ""),
        "expires_at": time.time() + new["expires_in"],
        "scope": new.get("scope", old.get("scope", "")),
    }
    _save(token)
    return token


def refresh(token: dict) -> dict:
    return _request_token({
        "grant_type": "refresh_token",
        "refresh_token": token["refresh_token"],
        "client_id": client_id(),
    }, token)


def fetch_me(token: dict) -> dict:
    """The logged in account, or AuthError saying what is wrong with it."""
    try:
        r = httpx.get("https://api.spotify.com/v1/me", timeout=15,
                      headers={"Authorization": f"Bearer {token['access_token']}"})
    except httpx.HTTPError as e:
        raise AuthError(OFFLINE) from e
    if r.status_code == 403:
        raise AuthError("This account is not allowed to use your Spotify app. Log in with the account that created "
                        "it, or add this one in the dashboard under User Management.")
    if r.status_code != 200:
        raise AuthError(f"Spotify did not accept the login ({r.status_code}).")
    return r.json()


# ── Login ──────────────────────────────────────────────────────
PAGE = """<!doctype html><meta charset="utf-8"><title>spot</title>
<body style="background:#1f1f28;color:#dcd7ba;font:20px system-ui;display:grid;place-items:center;height:100vh;margin:0">
<p>{}</p>"""


class _Server(HTTPServer):
    # on Windows this option lets two programs share a port, and one never gets its requests
    allow_reuse_address = not env.IS_WINDOWS


class Login:
    """Browser login. start(), show `url`, wait(), finish()."""

    def __init__(self, cid: str | None = None) -> None:
        self.cid = cid or client_id()
        self.verifier = secrets.token_urlsafe(64)
        self.state = secrets.token_urlsafe(16)
        self.result: dict = {}
        self.done = threading.Event()
        self.server: HTTPServer | None = None
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).rstrip(b"=").decode()
        self.url = AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": self.cid,
            "response_type": "code",
            "redirect_uri": REDIRECT_URI,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
            "scope": SCOPES,
            "state": self.state,
        })

    def start(self) -> None:
        login = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if urllib.parse.urlparse(self.path).path != urllib.parse.urlparse(REDIRECT_URI).path:
                    self.send_error(404)
                    return
                ok = login.submit(self.path)
                body = PAGE.format("Logged in. You can close this tab and go back to spot." if ok
                                   else "That did not work. Go back to spot and try again.").encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        parsed = urllib.parse.urlparse(REDIRECT_URI)
        try:
            self.server = _Server((parsed.hostname, parsed.port), Handler)
        except OSError as e:
            raise AuthError(f"Port {parsed.port} is in use, probably by another spot that is waiting for a login. "
                            "Close it and try again.") from e
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()

    def submit(self, url: str) -> bool:
        """The address Spotify redirected to: from our server, or pasted by the user."""
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url.strip()).query).items()}
        if not secrets.compare_digest(q.get("state", "").encode(), self.state.encode()):
            return False
        if "code" not in q and "error" not in q:
            return False
        self.result = q
        self.done.set()
        return "code" in q

    def wait(self, timeout: float | None = None) -> bool:
        return self.done.wait(timeout)

    def finish(self) -> dict:
        if "code" not in self.result:
            raise AuthError("You did not give spot access, so it cannot continue."
                            if self.result.get("error") == "access_denied"
                            else f"Login failed: {self.result.get('error', 'no answer')}.")
        return _request_token({
            "grant_type": "authorization_code",
            "code": self.result["code"],
            "redirect_uri": REDIRECT_URI,
            "client_id": self.cid,
            "code_verifier": self.verifier,
        })

    def close(self) -> None:
        server, self.server = self.server, None
        if server:
            server.shutdown()
            server.server_close()
