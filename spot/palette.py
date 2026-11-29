"""App colors from a cover. Worked out in OKLCH, where the same lightness looks the
same in every hue, so text stays readable whatever the cover."""

import math

from PIL import Image

RGB = tuple[int, int, int]


def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def to_oklch(rgb: RGB) -> tuple[float, float, float]:
    r, g, b = (_linear(v / 255) for v in rgb)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    A = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    B = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360


def _to_rgb(L: float, C: float, h: float) -> list[float]:
    A, B = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3
    m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3
    s = (L - 0.0894841775 * A - 1.2914855480 * B) ** 3
    return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s]


def hex_color(L: float, C: float, h: float) -> str:
    rgb = _to_rgb(L, C, h)
    while C > 0.001 and not all(-0.001 <= v <= 1.001 for v in rgb):    # not on screens: less vivid
        C *= 0.95
        rgb = _to_rgb(L, C, h)
    enc = lambda v: 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    return "".join(f"{round(255 * enc(min(1, max(0, v)))):02x}" for v in rgb)


def contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        r, g, b = (_linear(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def _apart(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def from_image(image: Image.Image, base: dict) -> dict:
    """`base` with the colors of the cover. Green, yellow and red keep their meaning."""
    small = image.convert("RGB").resize((64, 64), Image.BOX).quantize(16, Image.MEDIANCUT).convert("RGB")
    found = [(n / 4096, *to_oklch(rgb)) for n, rgb in small.getcolors(4096)]        # share, L, C, hue
    vivid = [c for c in found if c[2] >= 0.035 and 0.15 < c[1] < 0.97]

    def appeal(c) -> float:          # colorful first, but a speck does not decide
        return min(c[2], 0.2) * math.sqrt(c[0]) * (1 if 0.3 < c[1] < 0.9 else 0.5)

    if not vivid:                    # black and white cover
        h, warm, accent, second = 0.0, 0.0, (0.86, 0.0), (0.72, 0.0)
        h1 = h2 = 0.0
    else:
        first = max(vivid, key=appeal)
        h1 = first[3]
        others = [c for c in vivid if _apart(c[3], h1) > 40]
        h2 = max(others, key=appeal)[3] if others else (h1 + 45) % 360
        # the background leans to the color that covers most
        h = max(vivid, key=lambda c: c[0] * c[2])[3]
        warm = min(1.0, 0.4 + sum(c[0] for c in vivid))
        accent = (min(max(first[1], 0.74), 0.82), min(max(first[2], 0.10), 0.17))
        second = (0.75, 0.10)
    return {
        **base,
        "bg": hex_color(0.19, 0.028 * warm, h),
        "surface": hex_color(0.25, 0.034 * warm, h),
        "inactive": hex_color(0.36, 0.040 * warm, h),
        "muted": hex_color(0.64, 0.035 * warm, h),
        "fg": hex_color(0.93, 0.022 * warm, h),
        "sel": hex_color(0.38, 0.075 * warm, h1),
        "a1": hex_color(*accent, h1),
        "a2": hex_color(*second, h2),
    }
