"""Keep a picture where the user finds it, and put it on the clipboard."""

import os
import shutil
import subprocess
import time
from pathlib import Path

from PIL import Image

from spot import env
from spot.config import CACHE_DIR

COPY = Path(__file__).with_name("copy.ps1")


def _pictures() -> Path:
    if shutil.which("xdg-user-dir"):
        r = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip() not in ("", str(Path.home())):
            return Path(r.stdout.strip())
    return Path.home() / "Pictures"


def _windows_copy(path: Path) -> str | None:
    exe = env.powershell()
    if not exe:
        return None
    kw: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if env.IS_WINDOWS else {"start_new_session": True}
    try:
        r = subprocess.run(
            [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-ExecutionPolicy", "Bypass",
             "-File", env.windows_path(COPY), env.windows_path(path), path.name],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, **kw)
    except (OSError, subprocess.TimeoutExpired):
        return None
    where = r.stdout.decode("utf-8", "replace").strip()
    return where if r.returncode == 0 and where else None


def _linux_copy(path: Path) -> bool:
    for tool, command in (("wl-copy", ["wl-copy", "--type", "image/png"]),
                          ("xclip", ["xclip", "-selection", "clipboard", "-t", "image/png"])):
        if (tool == "wl-copy" and not os.environ.get("WAYLAND_DISPLAY")) or not shutil.which(tool):
            continue
        with open(path, "rb") as f:          # both stay behind to serve the clipboard
            p = subprocess.Popen(command, stdin=f, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        try:
            if p.wait(1) == 0:
                return True
        except subprocess.TimeoutExpired:
            return True
    return False


def _keep(name: str, write) -> tuple[bool, str]:
    """Write a file where the user finds it, and put it on the clipboard: (copied, where)."""
    if env.IS_WINDOWS or env.is_wsl():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_DIR / name
        write(tmp)
        where = _windows_copy(tmp)
        if where:
            tmp.unlink(missing_ok=True)
            return True, where
        return False, str(tmp)
    folder = _pictures() / "spot"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    write(path)
    return path.suffix == ".png" and _linux_copy(path), str(path)


def share(img: Image.Image, kind: str) -> tuple[bool, str]:
    """(is it on the clipboard, where the file is). Blocking."""
    return _keep(f"spot-{kind}-{time.strftime('%Y%m%d-%H%M%S')}.png", img.save)


def share_video(reel, cards: list[Image.Image], which: list[int]) -> tuple[bool, str]:
    """The story video: on Windows the file is copied, to paste it like any file. Blocking."""
    return _keep(f"spot-story-{time.strftime('%Y%m%d-%H%M%S')}.mp4", lambda path: reel.save(path, cards, which))
