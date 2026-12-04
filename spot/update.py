"""New versions: notice them, and install them from inside spot.

Only the spot package is replaced, in the environment it runs from. That works on
Windows too, where files in use (Python, Pillow...) cannot be replaced.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import httpx

from spot import __version__, env

ARCHIVE = re.compile(r"^https://github\.com/([\w.-]+/[\w.-]+)/archive/(?:refs/heads/)?(.+)\.zip$")


def source() -> tuple[str, str] | None:
    """(repository, branch) spot was installed from. None for a checkout: git handles that."""
    try:
        url = json.loads(metadata.distribution("spot").read_text("direct_url.json") or "{}").get("url", "")
    except (metadata.PackageNotFoundError, ValueError):
        return None
    m = ARCHIVE.match(url)
    return (m.group(1), m.group(2)) if m else None


def uv() -> str | None:
    name = "uv.exe" if env.IS_WINDOWS else "uv"
    found = shutil.which(name) or str(Path.home() / ".local/bin" / name)
    return found if os.path.exists(found) else None


def parse(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def newer(text: str, than: str = __version__) -> str:
    """The version in spot/__init__.py, if it is newer."""
    m = re.search(r'__version__ = "([\d.]+)"', text)
    return m.group(1) if m and parse(m.group(1)) > parse(than) else ""


async def check(http: httpx.AsyncClient) -> str:
    """The version to update to, or ""."""
    where = source()
    if not where or not uv():
        return ""
    # the API is cached for a minute, raw files for five; raw when the API says no (60 asks an hour)
    for url, headers in ((f"https://api.github.com/repos/{where[0]}/contents/spot/__init__.py?ref={where[1]}",
                          {"Accept": "application/vnd.github.raw"}),
                         (f"https://raw.githubusercontent.com/{where[0]}/{where[1]}/spot/__init__.py", {})):
        try:
            r = await http.get(url, headers=headers, timeout=10)
        except httpx.HTTPError:
            continue
        if r.status_code == 200:
            return newer(r.text)
    return ""


def install() -> bool:
    """Blocking, prints. The old version stays if it fails."""
    where, tool = source(), uv()
    if not where:
        print("This spot runs from a checkout: update it with git pull.")
        return False
    if not tool:
        print("uv is missing. Run the install line from the README once.")
        return False
    print("Updating spot…", flush=True)
    r = subprocess.run([tool, "pip", "install", "--quiet", "--python", sys.executable,
                        "--refresh-package", "spot", "--reinstall-package", "spot",
                        f"spot @ https://github.com/{where[0]}/archive/{where[1]}.zip"])
    if r.returncode:
        print("The update did not work, see above. You still have the version you had.")
        return False
    return True


def restart(owns_app: bool) -> int:
    """The new version, in this terminal."""
    child = {**os.environ, "SPOT_OWNS_APP": "1"} if owns_app else dict(os.environ)
    try:
        return subprocess.call([sys.executable, "-m", "spot"], env=child)
    except KeyboardInterrupt:
        return 0
