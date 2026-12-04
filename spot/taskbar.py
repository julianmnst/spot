"""Windows: spot's terminal window gets a taskbar button of its own, with spot's icon,
instead of joining the other terminal windows. Only while spot runs."""

import ctypes
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from spot import env
from spot.config import CACHE_DIR

SCRIPT = Path(__file__).with_name("taskbar.ps1")
BARS = [(0.42, "#1ed760"), (0.78, "#f2c14e"), (0.58, "#e8618c"), (0.92, "#7aa2f7")]


def icon(path: Path) -> Path:
    """spot's icon: four bars of sound on a dark tile."""
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, size - 9, size - 9), radius=52, fill="#16131a")
    width, gap = 34, 16
    left = (size - 4 * width - 3 * gap) // 2
    for i, (height, color) in enumerate(BARS):
        x, top = left + i * (width + gap), round(size - 52 - height * (size - 104))
        d.rounded_rectangle((x, top, x + width, size - 52), radius=10, fill=color)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    return path


def _window() -> int:
    """The window spot's console is shown in (Windows Terminal owns its consoles' windows)."""
    try:
        k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
        k32.GetConsoleWindow.restype = u32.GetAncestor.restype = ctypes.c_void_p
        u32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        console = k32.GetConsoleWindow()
        return (u32.GetAncestor(console, 3) or console or 0) if console else 0     # GA_ROOTOWNER
    except (AttributeError, OSError):
        return 0


HELPER: subprocess.Popen | None = None      # the one own_button started, for full()


def full(on: bool) -> bool:
    """Windows: the terminal window covers the whole monitor, or goes back. False if it cannot."""
    global HELPER
    if HELPER is None or HELPER.poll() is not None:
        HELPER = own_button()               # spot restarted by an update has none yet
    if HELPER is None or HELPER.stdin is None:
        return False
    try:
        HELPER.stdin.write(f"full {int(on)}\n".encode())
        HELPER.stdin.flush()
        return True
    except OSError:
        return False


def own_button() -> subprocess.Popen | None:
    """Keep the returned process until spot quits: when it ends, the window is given back."""
    exe = env.powershell()
    if not exe or not (env.IS_WINDOWS or env.is_wsl()):
        return None
    window = _window() if env.IS_WINDOWS else 0        # from WSL: the window in front, where spot was started
    if env.IS_WINDOWS and not window:
        return None
    relaunch = f'"{Path(sys.argv[0]).with_suffix(".exe")}"' if env.IS_WINDOWS else ""
    kw: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if env.IS_WINDOWS else {"start_new_session": True}
    global HELPER
    try:
        HELPER = subprocess.Popen(
            [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", env.windows_path(SCRIPT), str(window), env.windows_path(icon(CACHE_DIR / "spot.ico")), relaunch],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return HELPER
    except OSError:
        return None
