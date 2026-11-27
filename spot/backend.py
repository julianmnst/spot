"""The official Spotify app, running hidden in Hyprland's special:spotify workspace.

It only plays the audio: Spotify refuses audio keys to librespot-based players
for this account. See SPEC.md.
"""

import asyncio
import json
import os
import shutil
import socket
import subprocess

DEVICE_NAME = socket.gethostname()   # how the desktop app shows up in Spotify Connect


def _hyprctl(*args: str) -> str:
    if not shutil.which("hyprctl"):
        return ""
    r = subprocess.run(["hyprctl", *args], capture_output=True, text=True)
    return r.stdout


def is_running() -> bool:
    return subprocess.run(["pgrep", "-x", "spotify"], capture_output=True).returncode == 0


def start() -> None:
    subprocess.Popen(["spotify"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def stop() -> None:
    subprocess.run(["pkill", "-x", "spotify"], capture_output=True)


def hide() -> None:
    """Move the window to special:spotify, close that workspace if it got shown,
    and give the focus back to our terminal."""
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
    for _ in range(int(timeout / 0.25)):
        if window_exists():
            return
        await asyncio.sleep(0.25)
