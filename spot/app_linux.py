"""The official Spotify app on Linux, kept hidden with Hyprland if that is running."""

import asyncio
import json
import os
import shutil
import signal
import subprocess
from pathlib import Path

PROC = Path("/proc")


def command() -> list[str] | None:
    """How to start Spotify: in PATH (snap, deb, AUR...) or as a flatpak."""
    for name in ("spotify", "/snap/bin/spotify"):
        if exe := shutil.which(name):
            return [exe]
    if shutil.which("flatpak") and subprocess.run(
            ["flatpak", "info", "com.spotify.Client"], capture_output=True).returncode == 0:
        return ["flatpak", "run", "com.spotify.Client"]
    return None


def pids(proc: Path = PROC) -> list[int]:
    """Running Spotify processes. A crashed one can linger as a zombie: not running."""
    found = []
    for stat in proc.glob("[0-9]*/stat"):
        try:
            head, _, rest = stat.read_text().rpartition(")")
        except OSError:
            continue
        if head.partition("(")[2] == "spotify" and rest.split()[0] not in ("Z", "X"):
            found.append(int(stat.parent.name))
    return found


def is_running() -> bool:
    return bool(pids())


def start() -> subprocess.Popen | None:
    cmd = command()
    if not cmd:
        return None
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)


def stop() -> None:
    for pid in pids():
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


# ── Hyprland ───────────────────────────────────────────────────
def _hyprctl(*args: str) -> str:
    if not shutil.which("hyprctl"):
        return ""
    return subprocess.run(["hyprctl", *args], capture_output=True, text=True).stdout


def hide() -> None:
    """Move the window to special:spotify, close that workspace if it got shown,
    and give the focus back to our terminal."""
    if not shutil.which("hyprctl"):
        return
    _hyprctl("dispatch", "movetoworkspacesilent", "special:spotify,class:^(Spotify)$")
    try:
        for m in json.loads(_hyprctl("-j", "monitors") or "[]"):
            if m.get("focused") and m.get("specialWorkspace", {}).get("name") == "special:spotify":
                _hyprctl("dispatch", "togglespecialworkspace", "spotify")
    except ValueError:
        pass
    _hyprctl("dispatch", "focuswindow", f"pid:{os.getppid()}")


def window_exists() -> bool:
    try:
        return any(c.get("class") == "Spotify" for c in json.loads(_hyprctl("-j", "clients") or "[]"))
    except ValueError:
        return False


async def wait_for_window(timeout: float = 20) -> None:
    if not shutil.which("hyprctl"):
        return
    for _ in range(int(timeout / 0.25)):
        if window_exists():
            return
        await asyncio.sleep(0.25)
