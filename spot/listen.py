"""What is sounding right now, as samples. Only kept for as long as it takes to look at it.

Windows and WSL: listen.ps1, which hears the Spotify app alone. Linux: the monitor of
the speakers, with parec or pw-record.
"""

import shutil
import struct
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

from spot import env

SCRIPT = Path(__file__).with_name("listen.ps1")
RATE = 44100
CHUNK = RATE // 100 * 8            # bytes in 10 ms, stereo float


def command(linux_app: bool = False) -> tuple[list[str] | None, bool]:
    """(what to run, does it send a length before each block)."""
    if env.IS_WINDOWS or (env.is_wsl() and not linux_app):
        exe = env.powershell()
        return ([exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", env.windows_path(SCRIPT)] if exe else None), True
    if shutil.which("parec"):
        return ["parec", "-d", "@DEFAULT_MONITOR@", "--format=float32le", f"--rate={RATE}", "--channels=2",
                "--latency-msec=20"], False
    if shutil.which("pw-record"):
        return ["pw-record", "-P", "{ stream.capture.sink=true }", "--format=f32", f"--rate={RATE}",
                "--channels=2", "-"], False
    return None, False


class Listener:
    """A thread reads the sound; take() hands over what came since the last call."""
    KEEP = RATE // 2               # samples: a slow drawer does not pile up old sound

    def __init__(self, linux_app: bool = False) -> None:
        self.linux_app = linux_app
        self.proc: subprocess.Popen | None = None
        self.problem = ""          # words for the user, when there is no way to hear
        self.started = 0.0
        self.heard = False
        self._blocks: list[bytes] = []
        self._lock = threading.Lock()

    def start(self) -> None:
        if self.proc is not None:
            return
        self.problem, self.heard, self.started = "", False, time.monotonic()
        try:
            cmd, framed = command(self.linux_app)
            if not cmd:
                self.problem = "The visuals need parec to hear the music: install pulseaudio-utils (libpulse on Arch)." \
                    if not env.IS_WINDOWS else "Windows PowerShell was not found, so the visuals cannot hear the music."
                return
            kw: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if env.IS_WINDOWS else {"start_new_session": True}
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, bufsize=0, **kw)
        except OSError as e:
            self.problem = f"The visuals cannot hear the music ({e})."
            return
        threading.Thread(target=self._read, args=(self.proc, framed), daemon=True).start()

    def _read(self, proc: subprocess.Popen, framed: bool) -> None:
        def exactly(n: int) -> bytes:
            got = b""
            while len(got) < n:
                part = proc.stdout.read(n - len(got))
                if not part:
                    raise EOFError
                got += part
            return got

        try:
            while True:
                data = exactly(struct.unpack("<I", exactly(4))[0] if framed else CHUNK)
                with self._lock:
                    self.heard = True
                    self._blocks.append(data)
                    extra = sum(map(len, self._blocks)) - self.KEEP * 8
                    while extra > 0 and len(self._blocks) > 1:
                        extra -= len(self._blocks.pop(0))
        except (EOFError, OSError, ValueError, struct.error):
            pass
        if self.proc is proc:      # nobody closed it
            self.proc = None
            if not self.heard:
                self.problem = "Could not listen to the music, so the visuals only follow the song and its lyrics."

    def take(self) -> np.ndarray:
        """New samples, floats from -1 to 1, shape (n, 2)."""
        with self._lock:
            data, self._blocks = b"".join(self._blocks), []
        return np.nan_to_num(np.frombuffer(data[:len(data) // 8 * 8], "<f4").reshape(-1, 2))

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            proc.stdin.close()     # listen.ps1 leaves by itself
            if not (env.is_wsl() and not self.linux_app):
                proc.terminate()
            threading.Thread(target=proc.wait, daemon=True).start()
        except OSError:
            pass
        with self._lock:
            self._blocks = []
