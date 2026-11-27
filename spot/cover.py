"""Album cover rendered as color half-blocks (▀): each cell shows 2 pixels."""

import hashlib
import io

import httpx
from PIL import Image, ImageOps
from rich.style import Style
from rich.text import Text

from spot.config import COVER_CACHE


async def fetch(url: str, client: httpx.AsyncClient) -> Image.Image | None:
    if not url:
        return None
    path = COVER_CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".jpg")
    try:
        if path.exists():
            data = path.read_bytes()
        else:
            r = await client.get(url, timeout=15)
            r.raise_for_status()
            data = r.content
            path.write_bytes(data)
        return Image.open(io.BytesIO(data)).convert("RGB")
    except Exception:
        return None


STYLES = ["halfblocks", "pixels", "ascii", "ascii-color", "braille", "braille-color"]

ASCII_RAMP = " .:-=+*#%@"
# braille dot bit for (x, y) inside a 2x4 cell
BRAILLE_BITS = {(0, 0): 0x01, (0, 1): 0x02, (0, 2): 0x04, (1, 0): 0x08,
                (1, 1): 0x10, (1, 2): 0x20, (0, 3): 0x40, (1, 3): 0x80}


def _rgb(p) -> str:
    return f"rgb({p[0]},{p[1]},{p[2]})"


def render(img: Image.Image | None, cols: int, rows: int, placeholder: str = "#363646",
           style: str = "halfblocks", ink: str = "#7e9cd8") -> Text:
    """Square cover fitting in cols x rows cells. A cell is ~1:2, so the cover is
    `size` columns by `size / 2` rows."""
    size = max(1, min(cols, rows * 2))
    size -= size % 2
    size = max(size, 2)
    h = size // 2
    text = Text(no_wrap=True, overflow="crop")

    def newline(y: int) -> None:
        if y < h - 1:
            text.append("\n")

    if img is None:
        for y in range(h):
            text.append("▀" * size, Style(color=placeholder))
            newline(y)
        return text

    if style == "pixels":                      # chunky: 1 pixel = 2 columns x 1 row
        px = img.resize((h, h), Image.LANCZOS).load()
        for y in range(h):
            for x in range(h):
                text.append("██", Style(color=_rgb(px[x, y])))
            newline(y)

    elif style in ("ascii", "ascii-color"):    # 1 char per cell, by brightness
        small = img.resize((size, h), Image.LANCZOS)
        lum = ImageOps.autocontrast(small.convert("L"), cutoff=2).load()
        px = small.load()
        mono = Style(color=ink)
        last = len(ASCII_RAMP) - 1
        for y in range(h):
            for x in range(size):
                ch = ASCII_RAMP[lum[x, y] * last // 255]
                text.append(ch, Style(color=_rgb(px[x, y]), bold=True) if style == "ascii-color" else mono)
            newline(y)

    elif style in ("braille", "braille-color"):  # 2x4 dots per cell, dithered
        dots = ImageOps.autocontrast(img.convert("L").resize((size * 2, h * 4), Image.LANCZOS), cutoff=2)
        dots = dots.convert("1").load()          # Floyd-Steinberg dithering
        px = img.resize((size, h), Image.LANCZOS).load()
        mono = Style(color=ink)
        for y in range(h):
            for x in range(size):
                bits = 0
                for (dx, dy), bit in BRAILLE_BITS.items():
                    if dots[x * 2 + dx, y * 4 + dy]:
                        bits |= bit
                text.append(chr(0x2800 + bits), Style(color=_rgb(px[x, y])) if style == "braille-color" else mono)
            newline(y)

    else:                                        # halfblocks: 2 pixels per cell
        px = img.resize((size, size), Image.LANCZOS).load()
        for y in range(h):
            for x in range(size):
                top, bottom = px[x, y * 2], px[x, y * 2 + 1]
                text.append("▀", Style(color=_rgb(top), bgcolor=_rgb(bottom)))
            newline(y)
    return text
