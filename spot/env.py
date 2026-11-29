"""Which system spot is running on, and how to reach the user's desktop from it."""

import functools
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"


@functools.cache
def is_wsl() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    try:
        return "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().lower()
    except OSError:
        return False


def platform_name() -> str:
    return "Windows" if IS_WINDOWS else "WSL" if is_wsl() else "Linux"


def _windows_exe(name: str, under: str) -> str | None:
    """Path to a Windows program, also when WSL does not inherit the Windows PATH."""
    found = shutil.which(name)
    if found:
        return found
    if IS_WINDOWS:
        path = Path(os.environ.get("SystemRoot", r"C:\Windows")) / under / name
    else:
        path = Path("/mnt/c/Windows") / under / name
    return str(path) if path.exists() else None


def powershell() -> str | None:
    """Windows PowerShell 5.1: ships with every Windows and can talk to WinRT
    (PowerShell 7 dropped that, so never pick pwsh)."""
    return _windows_exe("powershell.exe", "System32/WindowsPowerShell/v1.0")


def windows_path(path: Path) -> str:
    """A path that Windows programs understand."""
    if IS_WINDOWS:
        return str(path)
    r = subprocess.run(["wslpath", "-w", str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        raise OSError(f"wslpath failed for {path}: {r.stderr.strip()}")
    return r.stdout.strip()


def open_url(url: str) -> bool:
    """Open the browser. Never raises: the caller always shows the link as well."""
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if IS_WINDOWS:
            os.startfile(url)
            return True
        if is_wsl():
            # rundll32 takes the URL as is: no shell that trips over the & in it
            exe = _windows_exe("rundll32.exe", "System32")
            if exe:
                subprocess.Popen([exe, "url.dll,FileProtocolHandler", url], start_new_session=True, **quiet)
                return True
        if shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", url], start_new_session=True, **quiet)
            return True
        return webbrowser.open(url)
    except OSError:
        return False
