"""Album cover rendered as color half-blocks (▀): each cell shows 2 pixels."""

import hashlib
import io

import httpx
from PIL import Image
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


def render(img: Image.Image | None, cols: int, rows: int, placeholder: str = "#363646") -> Text:
    """Square cover fitting in cols x rows cells (a cell is ~1:2, so 1 col = 1 px, 1 row = 2 px)."""
    size = max(1, min(cols, rows * 2))
    size -= size % 2
    size = max(size, 2)
    text = Text(no_wrap=True, overflow="crop")
    if img is None:
        style = Style(color=placeholder)
        for _ in range(size // 2):
            text.append("▀" * size, style)
            text.append("\n")
        text.rstrip()
        return text
    px = img.resize((size, size), Image.LANCZOS).load()
    for y in range(0, size, 2):
        for x in range(size):
            top, bottom = px[x, y], px[x, y + 1]
            text.append("▀", Style(color=f"rgb({top[0]},{top[1]},{top[2]})",
                                   bgcolor=f"rgb({bottom[0]},{bottom[1]},{bottom[2]})"))
        if y + 2 < size:
            text.append("\n")
    return text
