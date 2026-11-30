"""`spot doctor`: check everything spot needs and say how to fix what is missing."""

import asyncio
import os
import platform
import sys
import time

from spot import __version__, auth, env, listen, player, settings
from spot.player import PlayerError
from spot.smtc import SmtcPlayer


async def _player_checks(p: player.Player, setting: str) -> list[tuple[bool | None, str, str]]:
    problem = await p.preflight()
    if problem:
        fix = problem.fix + (" 'spot setup' can install it." if problem.install else "")
        return [(False, problem.summary, fix)]
    checks = [(True, f"Spotify: {p.label}" + (" (player = \"auto\")" if setting == "auto" and env.is_wsl() else ""), "")]
    state = await p.poll()
    if state.available:
        checks.append((True, "Playback: " + (f"{state.status}, {state.title}" if state.title else "ready"), ""))
    else:
        checks.append((None, "Spotify is not running right now", "spot starts it when needed."))
    return checks


def _account_checks() -> list[tuple[bool | None, str, str]]:
    setup = "Run 'spot setup': it walks you through it."
    cid = auth.client_id()
    if not cid:
        return [(False, "No Client ID yet", setup)]
    try:
        if not auth.check_client_id(cid):
            return [(False, "Spotify does not know your Client ID", setup)]
        token = auth.load_token()
        if not token:
            return [(True, "Client ID", ""), (False, "Not logged in", setup)]
        if token["expires_at"] - time.time() < 60:
            token = auth.refresh(token)
        me = auth.fetch_me(token)
    except auth.LoginExpired as e:
        return [(True, "Client ID", ""), (False, str(e), setup)]
    except auth.AuthError as e:
        return [(False, str(e), "")]
    checks: list[tuple[bool | None, str, str]] = [(True, "Client ID", ""), (True, "Logged in to Spotify", "")]
    if me.get("product") in ("free", "open"):
        checks.append((False, "This account is not Premium", "Spotify only lets Premium accounts be controlled."))
    elif me.get("product") == "premium":
        checks.append((True, "Premium", ""))
    return checks


async def collect() -> list[tuple[bool | None, str, str]]:
    setting = settings.load().get("player", "auto")
    checks: list[tuple[bool | None, str, str]] = [
        (True, f"spot {__version__} on {env.platform_name()}, Python {platform.python_version()}", "")]
    p = player.create(setting)
    try:
        checks += await _player_checks(p, setting)
    except PlayerError as e:
        checks.append((False, e.problem.summary, e.problem.fix))
    finally:
        await p.detach()          # not close(): that would pause the music
    if not env.IS_WINDOWS and not (env.is_wsl() and isinstance(p, SmtcPlayer)):
        ok = listen.command(linux_app=True)[0] is not None
        checks.append((ok or None, "Sound for the visuals" if ok else "The visuals cannot hear the music",
                       "" if ok else "Install pulseaudio-utils (libpulse on Arch). The rest of spot works without it."))
    checks += await asyncio.to_thread(_account_checks)
    if env.IS_WINDOWS or os.environ.get("COLORTERM") in ("truecolor", "24bit") or os.environ.get("WT_SESSION"):
        checks.append((True, "Terminal colors", ""))
    else:
        checks.append((None, "This terminal may not support true color", "Covers look best in one that does."))
    return checks


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    checks = asyncio.run(collect())
    for ok, title, fix in checks:
        print({True: "✓", False: "✗", None: "·"}[ok], title)
        if fix:
            print("    " + fix)
    failed = sum(ok is False for ok, _, _ in checks)
    print("\nEverything is ready: run 'spot'." if not failed else f"\n{failed} thing(s) to fix.")
    return 1 if failed else 0
