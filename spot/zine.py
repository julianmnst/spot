"""Z on an album: two images for a printed zine, the cover in spot's style and its Spotify Code.

Sized for an A4 sheet folded into 8 pages (74 x 105 mm each), at 300 dpi.
"""

import re
import unicodedata
from io import BytesIO

import httpx
from PIL import Image

from spot import cover, shot

DPI = 300
PAGE = 877                      # 74 mm at 300 dpi: a page's width
CODE = (PAGE, PAGE // 4)        # Spotify Codes are 4:1
CELL = (14, 28)
CODE_URL = "https://scannables.scdn.co/uri/plain/png/{bg}/{bars}/2000/{uri}"


def cover_image(img: Image.Image | None, style: str, pal: dict) -> Image.Image:
    """The cover as spot draws it, square, on black, PAGE pixels wide."""
    cols = PAGE // CELL[0] - 1
    cols -= cols % 2
    bg = (0, 0, 0) if style in ("ascii", "braille") else shot.rgb(pal["bg"])     # as cover.MONO_BG
    out = Image.new("RGB", (PAGE, PAGE), (0, 0, 0))
    text = cover.render(img, cols, cols // 2, "#" + pal["inactive"], style, "#" + pal["a1"])
    rows = [shot._segments(line) for line in text.split("\n")]
    side = cols * CELL[0]
    o = ((PAGE - side) // 2, (PAGE - side) // 2)
    out.paste(Image.new("RGB", (side, side), bg), o)
    shot.draw_rows(out, rows, shot.rgb(pal["fg"]), CELL, o)
    return out


async def code_image(uri: str, http: httpx.AsyncClient) -> Image.Image:
    """The album's Spotify Code (scan it with the camera in the Spotify app): white bars on black."""
    r = await http.get(CODE_URL.format(bg="000000", bars="white", uri=uri), timeout=20)
    r.raise_for_status()
    return Image.open(BytesIO(r.content)).convert("RGB").resize(CODE, Image.LANCZOS)


def file_name(artist: str, album: str, what: str) -> str:
    plain = unicodedata.normalize("NFKD", f"{artist} - {album}").encode("ascii", "ignore").decode()
    words = re.sub(r"[^\w\- ]+", "", plain).strip(" -") or "album"
    return f"zine {re.sub(r' +', ' ', words)[:80]} {what}.png"


def save_png(img: Image.Image):
    """Writes with the dpi, so printing keeps the size."""
    return lambda path: img.save(path, dpi=(DPI, DPI))

