"""What the music is doing, in numbers that pictures can follow. All go from 0 to 1.

Each band is measured against the loudest it got lately, so the volume does not matter.
"""

import math
from dataclasses import dataclass, field

import numpy as np

from spot.listen import RATE

HOP = 441                  # 10 ms
WINDOW = 2048
BANDS = 32
_HZ = np.fft.rfftfreq(WINDOW, 1 / RATE)
_EDGES = np.geomspace(35, 15000, BANDS + 1)
_HANN = np.hanning(WINDOW).astype(np.float32)
# the bins of each band, as rows of weights
_WEIGHTS = np.zeros((BANDS, len(_HZ)), np.float32)
for _i in range(BANDS):
    _in = (_HZ >= _EDGES[_i]) & (_HZ < _EDGES[_i + 1])
    if not _in.any():
        _in[np.argmin(abs(_HZ - math.sqrt(_EDGES[_i] * _EDGES[_i + 1])))] = True
    _WEIGHTS[_i] = _in / _in.sum()
_CENTER = np.sqrt(_EDGES[1:] * _EDGES[:-1])
BASS = _CENTER < 160
MID = (_CENTER >= 160) & (_CENTER < 2500)
HIGH = _CENTER >= 2500
SILENCE = 1e-5             # rms: nothing is sounding


@dataclass
class Sound:
    """Live sound."""
    level: float = 0.0     # loudness
    bass: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    kick: float = 0.0      # jumps to 1 on a hit, then fades
    snare: float = 0.0
    hat: float = 0.0
    bright: float = 0.0    # dark sound .. bright sound
    noisy: float = 0.0     # a clear tone .. noise
    width: float = 0.0     # mono .. wide stereo
    spectrum: np.ndarray = field(default_factory=lambda: np.zeros(BANDS, np.float32))
    wave: np.ndarray = field(default_factory=lambda: np.zeros(256, np.float32))
    # Over time
    energy: float = 0.0    # how intense the last seconds were
    build: float = 0.0     # it is growing
    drop: float = 0.0      # it just burst; fades in a few seconds
    calm: float = 1.0      # a quiet passage
    beat: float = 0.0      # 0 on the beat, up to 1 just before the next
    bpm: float = 0.0       # 0: not known
    section: int = 0       # goes up when the music changes
    kicks: int = 0         # counters: hits since the start
    snares: int = 0
    quiet: bool = True     # nothing sounds


class _Hits:
    """Onsets of some bands: a rise well above the usual ones, not too soon after the last."""

    def __init__(self, gap: float, factor: float) -> None:
        self.gap, self.factor = gap, factor
        self.recent = np.zeros(100, np.float32)        # one second
        self.n = 0
        self.last = -9.0

    def __call__(self, flux: float, now: float) -> bool:
        usual = float(np.median(self.recent)) * self.factor + float(self.recent.std()) * 0.9 + 0.03
        top = self.recent[(self.n - 1) % 100]
        self.recent[self.n % 100] = flux
        self.n += 1
        if flux > usual and flux >= top and now - self.last > self.gap:
            self.last = now
            return True
        return False


class Analyzer:
    def __init__(self) -> None:
        self.out = Sound()
        self.reset()

    def reset(self) -> None:
        self.buffer = np.zeros((WINDOW, 2), np.float32)
        self.pending = np.zeros((0, 2), np.float32)
        self.prev = np.zeros(BANDS, np.float32)
        self.peak = np.full(BANDS, 1e-6, np.float32)
        self.loudest = 1e-6
        self.now = 0.0
        self.kick, self.snare, self.hat = _Hits(0.16, 2.0), _Hits(0.16, 2.0), _Hits(0.07, 1.8)
        self.onsets = np.zeros(800, np.float32)        # eight seconds, to find the beat
        self.hops = 0
        self.fast = self.mid_avg = self.slow = 0.0
        self.sound_mean = np.zeros(BANDS, np.float32)  # what this section sounds like
        self.sound_fast = np.zeros(BANDS, np.float32)
        self.changed = 0.0
        self.beat_at, self.period = 0.0, 0.0
        self.low_since = 0.0

    def feed(self, samples: np.ndarray, dt: float) -> Sound:
        """New samples, and the seconds since the last call."""
        s = self.out
        s.kick *= math.exp(-dt / 0.14)
        s.snare *= math.exp(-dt / 0.12)
        s.hat *= math.exp(-dt / 0.07)
        s.drop *= math.exp(-dt / 1.8)
        data = np.concatenate([self.pending, samples])
        n = len(data) // HOP
        for i in range(n):
            self._hop(data[i * HOP:(i + 1) * HOP])
        self.pending = data[n * HOP:]
        if not n:
            return s
        if self.period:
            s.beat = ((self.now - self.beat_at) / self.period) % 1.0
            s.bpm = 60 / self.period
        mono = self.buffer[-1024:].mean(1)
        s.wave = mono[::4] / (max(abs(mono).max(), self.loudest) + 1e-6)
        return s

    def _hop(self, block: np.ndarray) -> None:
        s = self.out
        self.buffer = np.concatenate([self.buffer[HOP:], block])
        self.now += HOP / RATE
        self.hops += 1
        rms = float(np.sqrt(np.mean(block ** 2)))
        s.quiet = rms < SILENCE
        self.loudest = max(self.loudest * 0.9997, rms * 1.0, SILENCE * 4)
        mono = self.buffer.mean(1)
        mag = np.abs(np.fft.rfft(mono * _HANN)) / (WINDOW / 4)
        raw = np.sqrt(_WEIGHTS @ (mag ** 2))
        # every band keeps its own range, but stays tied to the rest: hiss is not a melody
        self.peak = np.maximum(self.peak * 0.9996, raw)
        ceiling = np.maximum(self.peak, self.peak.max() * 0.015) + 1e-7
        bands = np.zeros(BANDS, np.float32) if s.quiet else np.clip(raw / ceiling, 0, 1) ** 0.7
        flux = np.maximum(bands - self.prev, 0)
        self.prev = bands
        up, down = 0.6, 0.12
        s.spectrum = s.spectrum + (bands - s.spectrum) * np.where(bands > s.spectrum, up, down).astype(np.float32)

        def follow(old: float, new: float, rise: float = 0.5, fall: float = 0.08) -> float:
            return old + (new - old) * (rise if new > old else fall)

        s.level = follow(s.level, min(1.0, rms / self.loudest))
        s.bass = follow(s.bass, float(bands[BASS].mean()))
        s.mid = follow(s.mid, float(bands[MID].mean()))
        s.high = follow(s.high, float(bands[HIGH].mean()))
        total = float(mag.sum()) + 1e-9
        if not s.quiet:
            center = float((mag * _HZ).sum()) / total
            s.bright = follow(s.bright, min(1.0, max(0.0, math.log2(max(center, 100) / 300) / 4.5)), 0.1, 0.1)
            power = mag[8:700] ** 2 + 1e-12
            s.noisy = follow(s.noisy, min(1.0, 4 * float(np.exp(np.log(power).mean()) / power.mean())), 0.1, 0.1)
            side = float(np.abs(self.buffer[-HOP:, 0] - self.buffer[-HOP:, 1]).mean())
            both = float(np.abs(self.buffer[-HOP:]).mean()) + 1e-7
            s.width = follow(s.width, min(1.0, side / both), 0.1, 0.1)

        low, middle, high = (float(flux[b].mean()) for b in (BASS, MID, HIGH))
        if self.kick(low, self.now):
            s.kick, s.kicks = 1.0, s.kicks + 1
            self._on_beat()
        if self.snare(middle * 0.7 + high * 0.3, self.now) and s.kick < 0.9:
            s.snare, s.snares = 1.0, s.snares + 1
        if self.hat(high, self.now):
            s.hat = 1.0
        self.onsets[self.hops % 800] = low + 0.5 * middle
        self._over_time(rms, bands)
        if self.hops % 100 == 0 and self.hops > 400:
            self._tempo()

    # ── Over time ──────────────────────────────────────────────
    def _over_time(self, rms: float, bands: np.ndarray) -> None:
        s, dt = self.out, HOP / RATE
        now = 0.5 * min(1.0, rms / self.loudest) + 0.5 * float(bands.mean())
        self.fast += (now - self.fast) * dt / 0.5
        self.mid_avg += (now - self.mid_avg) * dt / 4
        self.slow += (now - self.slow) * dt / min(14, max(2, self.now))
        s.energy = min(1.0, self.mid_avg * 1.6)
        s.calm += (min(1.0, max(0.0, 1.2 - self.fast * 2.6)) - s.calm) * dt / 0.8
        growing = (self.mid_avg - self.slow) * 6
        s.build += (min(1.0, max(0.0, growing)) - s.build) * dt / 1.0
        if self.fast < self.slow * 0.75:
            self.low_since = self.low_since or self.now
        held_back = self.low_since and self.now - self.low_since > 0.6
        if self.fast > self.slow * 1.12 and self.fast > 0.25:
            if held_back and self.now - self.low_since < 20 and self.now > 4:
                s.drop = 1.0
                self._new_section()
            self.low_since = 0.0
        self.sound_fast += (bands - self.sound_fast) * dt / 2.0
        self.sound_mean += (bands - self.sound_mean) * dt / 10.0
        a, b = self.sound_fast - self.sound_fast.mean(), self.sound_mean - self.sound_mean.mean()
        size = float(np.linalg.norm(a) * np.linalg.norm(b))
        apart = 1 - float(a @ b) / size if size > 1e-6 else 0.0
        if apart > 0.28:
            self._new_section()

    def _new_section(self) -> None:
        if self.now - self.changed > 7 and not self.out.quiet:
            self.changed = self.now
            self.out.section += 1
            self.sound_mean[:] = self.sound_fast

    def _tempo(self) -> None:
        """Autocorrelation of the onsets: the delay at which they look like themselves."""
        n = self.hops % 800
        x = np.concatenate([self.onsets[n + 1:], self.onsets[:n + 1]])
        x = x - x.mean()
        if float(x.std()) < 1e-3:
            self.period, self.out.bpm = 0.0, 0.0
            return
        spec = np.fft.rfft(x, 1600)
        ac = np.fft.irfft(np.abs(spec) ** 2)[:200]
        ac = ac / (ac[0] + 1e-9)
        lags = np.arange(30, 120)                      # 50 to 200 bpm
        like = np.exp(-0.5 * (np.log2(lags / 50) / 0.6) ** 2)      # 120 is the usual one
        score = (ac[lags] + 0.4 * np.interp(lags * 1.5, np.arange(200), ac)) * like
        best = int(lags[score.argmax()])
        if ac[best] > 0.08:
            a, b, c = ac[best - 1], ac[best], ac[best + 1]
            curve = a - 2 * b + c
            fine = best + (0.5 * (a - c) / curve if abs(curve) > 1e-6 else 0.0)
            new = fine * HOP / RATE
            self.period = new if not self.period or abs(new - self.period) > 0.08 * self.period \
                else self.period * 0.7 + new * 0.3

    def _on_beat(self) -> None:
        """A kick near the expected beat pulls it."""
        if not self.period:
            self.beat_at = self.now
            return
        off = (self.now - self.beat_at) / self.period
        error = off - round(off)
        if abs(error) < 0.25 or off > 8:
            self.beat_at = self.now - error * self.period * 0.6
