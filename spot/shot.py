"""Draw terminal cells as an image: the whole window, or a 9:16 card to share.

Cells are drawn here instead of photographing the screen, so the result is sharp
and the same in every terminal. Blocks, lines and braille are drawn as shapes: no
gaps between cells, whatever the font.
"""

import functools
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from rich.text import Text

from spot import big, cover
from spot.env import is_wsl
from spot.textfit import wrap

FONTS = Path(__file__).with_name("fonts")
RGB = tuple[int, int, int]
STORY = (1080, 1920)
CELL = (20, 40)          # card cell: 54 x 48 cells make the whole card
LYRIC_CELL = (25, 50)    # lyrics are larger
LYRIC_COLS, LYRIC_ROWS = 33, 9


def rgb(hex_color: str) -> RGB:
    h = hex_color.lstrip("#")
    return int(h[:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def blend(a: RGB, b: RGB, f: float) -> RGB:
    return tuple(int(x + (y - x) * f) for x, y in zip(a, b))


# ── Fonts ──────────────────────────────────────────────────────
def _system_fonts() -> list[Path]:
    """For scripts the bundled fonts lack (Japanese, Korean, emoji...)."""
    names = ["seguisym.ttf", "msgothic.ttc", "YuGothM.ttc", "malgun.ttf", "msyh.ttc", "segoeui.ttf", "seguiemj.ttf"]
    folders = [Path("C:/Windows/Fonts")] if sys.platform == "win32" else \
        [Path("/mnt/c/Windows/Fonts")] if is_wsl() else []
    found = [d / n for d in folders for n in names if (d / n).exists()]
    if not folders:
        for d in (Path("/usr/share/fonts"), Path.home() / ".local/share/fonts"):
            for pattern in ("NotoSansCJK-Regular*", "NotoSansMonoCJK*", "NotoSansSymbols2*", "wqy*", "NotoEmoji*"):
                found += sorted(p for p in d.rglob(pattern) if p.suffix in (".ttf", ".ttc", ".otf"))[:1]
    return found


@functools.cache
def _font(path: Path, size: int) -> ImageFont.FreeTypeFont | None:
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return None


@functools.cache
def _has(path: Path, ch: str) -> bool:
    """Fonts draw the same box for everything they lack."""
    f = _font(path, 24)
    if f is None:
        return False
    missing, mask = f.getmask("\U0010ffff"), f.getmask(ch)
    return mask.getbbox() is not None and (mask.size, bytes(mask)) != (missing.size, bytes(missing))


@functools.cache
def _font_for(ch: str, bold: bool) -> Path:
    main = FONTS / f"JetBrainsMonoNL-{'Bold' if bold else 'Regular'}.ttf"
    for path in [main, FONTS / "DejaVuSansMono.ttf", *_system_fonts()]:
        if _has(path, ch):
            return path
    return main


# ── Cells ──────────────────────────────────────────────────────
LINES = {  # left, right, up, down
    "─": (1, 1, 0, 0), "│": (0, 0, 1, 1), "┌": (0, 1, 0, 1), "┐": (1, 0, 0, 1), "└": (0, 1, 1, 0), "┘": (1, 0, 1, 0),
    "━": (2, 2, 0, 0),
}
EIGHTHS = "▁▂▃▄▅▆▇█"
BRAILLE = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3)]


def _shape(d: ImageDraw.ImageDraw, ch: str, x: int, y: int, w: int, h: int, fg: RGB) -> bool:
    if ch in LINES:
        left, right, up, down = LINES[ch]
        t = max(1, w // 10) * (2 if 2 in LINES[ch] else 1)
        cx, cy = x + (w - t) // 2, y + (h - t) // 2
        if left or right:
            d.rectangle((x if left else cx, cy, (x + w if right else cx + t) - 1, cy + t - 1), fill=fg)
        if up or down:
            d.rectangle((cx, y if up else cy, cx + t - 1, (y + h if down else cy + t) - 1), fill=fg)
    elif ch == "▀":
        d.rectangle((x, y, x + w - 1, y + h // 2 - 1), fill=fg)
    elif ch == "▔":
        d.rectangle((x, y, x + w - 1, y + max(1, h // 8) - 1), fill=fg)
    elif ch in EIGHTHS:
        d.rectangle((x, y + h - round(h * (EIGHTHS.index(ch) + 1) / 8), x + w - 1, y + h - 1), fill=fg)
    elif 0x2800 <= ord(ch) <= 0x28FF:
        bits, r = ord(ch) - 0x2800, max(1, w // 7)
        for i, (dx, dy) in enumerate(BRAILLE):
            if bits >> i & 1:
                cx, cy = x + w * (2 * dx + 1) / 4, y + h * (2 * dy + 1) / 8
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fg)
    elif (found := big.pixels(ch)) is not None:
        bits, rows = found
        for i in range(2 * rows):
            if bits >> i & 1:
                dx, dy = i % 2, i // 2
                d.rectangle((x + dx * w // 2, y + dy * h // rows, x + (dx + 1) * w // 2 - 1,
                             y + (dy + 1) * h // rows - 1), fill=fg)
    else:
        return False
    return True


def _colors(style: Style | None, fg: RGB, bg: RGB | None) -> tuple[RGB, RGB | None, bool]:
    if style is None:
        return fg, bg, False
    if style.color and not style.color.is_default:
        fg = tuple(style.color.get_truecolor())
    if style.bgcolor and not style.bgcolor.is_default:
        bg = tuple(style.bgcolor.get_truecolor())
    if style.reverse:
        fg, bg = bg or (0, 0, 0), fg
    if style.dim:
        fg = blend(fg, bg or (0, 0, 0), 0.45)
    return fg, bg, bool(style.bold)


def draw_rows(img: Image.Image, rows: list[list[Segment]], fg: RGB, cell: tuple[int, int],
              origin: tuple[int, int] = (0, 0)) -> None:
    """Segments on a grid of cells. Cells without a background keep the image below."""
    d = ImageDraw.Draw(img)
    w, h = cell
    size = round(h * 0.75)
    for j, row in enumerate(rows):
        col = 0
        for seg in row:
            if seg.control:
                continue
            ink, paper, bold = _colors(seg.style, fg, None)
            for ch in seg.text:
                n = cell_len(ch)
                if n == 0 or ch in "\r\n":
                    continue
                x, y = origin[0] + col * w, origin[1] + j * h
                col += n
                if paper is not None:
                    d.rectangle((x, y, x + n * w - 1, y + h - 1), fill=paper)
                if ch == " " or _shape(d, ch, x, y, w, h, ink):
                    continue
                font = _font(_font_for(ch, bold), size)
                if font is None:
                    continue
                wide = font.getlength(ch)
                if wide > n * w * 1.02:          # from another font: make it fit its cell
                    font = _font(_font_for(ch, bold), max(6, int(size * n * w / wide))) or font
                    wide = font.getlength(ch)
                d.text((x + (n * w - wide) / 2, y + h * 0.77), ch, font=font, fill=ink, anchor="ls",
                       embedded_color=True)


def window(rows: list[list[Segment]], cols: int, pal: dict, cell: tuple[int, int] = (14, 28)) -> Image.Image:
    """The spot window as it is, with a margin."""
    pad = cell[1]
    img = Image.new("RGB", (cols * cell[0] + 2 * pad, len(rows) * cell[1] + 2 * pad), rgb(pal["bg"]))
    draw_rows(img, rows, rgb(pal["fg"]), cell, (pad, pad))
    return img


# ── Card ───────────────────────────────────────────────────────
def _segments(t: Text) -> list[Segment]:
    """A one-line Text, without a console: its styles are all explicit."""
    styles = [Style()] * len(t.plain)
    base = Style.parse(t.style) if isinstance(t.style, str) else t.style
    for i in range(len(styles)):
        styles[i] = base
    for start, end, style in t.spans:
        s = Style.parse(style) if isinstance(style, str) else style
        for i in range(start, min(end, len(styles))):
            styles[i] = styles[i] + s
    return [Segment(ch, s) for ch, s in zip(t.plain, styles)]


def lyric_rows(synced: list[tuple[float, str]], active: int, width: int, height: int, pal: dict) -> list[Text]:
    """The current line in the middle, with what comes before and after."""
    rows: list[Text] = []
    middle = 0
    for i in range(max(0, active - height), min(len(synced), active + height + 1)):
        style = f"bold #{pal['a1']}" if i == active else f"#{pal['muted'] if i < active else pal['fg']}"
        if i == max(active, 0):
            middle = len(rows) + len(wrap(synced[i][1] or "♪", width)) // 2
        rows += [Text(line, style=style) for line in wrap(synced[i][1] or "♪", width)]
    top = max(0, min(middle - height // 2, len(rows) - height))
    return rows[top:top + height]


def card(image: Image.Image | None, info: list[Text], lyrics: list[Text], pal: dict, style: str,
         under: Image.Image | None = None) -> Image.Image:
    """A 1080x1920 story: spot's player, inside the part Instagram leaves free.

    `under` goes behind it instead of the blurred cover (the visuals); then the
    player lets a little of it through. Transparent, it makes a layer to put on top."""
    w, h = CELL
    bg = rgb(pal["bg"])
    if under is not None:
        img = under.convert("RGBA")
    elif image is not None:                    # the cover, blurred, behind the player
        back = ImageOps.fit(image, (STORY[0] // 8, STORY[1] // 8)).filter(ImageFilter.GaussianBlur(10))
        img = ImageEnhance.Brightness(back.resize(STORY, Image.BICUBIC)).enhance(0.55)
    else:
        img = Image.new("RGB", STORY, blend(bg, (0, 0, 0), 0.3))

    cols, inner = 46, 40
    cover_cols = 28 if lyrics else 40
    body: list[list[Segment]] = [[]]
    for line in cover.render(image, cover_cols, cover_cols // 2, "#" + pal["inactive"], style, "#" + pal["a1"]).split("\n"):
        body.append([Segment(" " * ((cols - cover_cols) // 2)), *_segments(line)])
    left = Segment(" " * ((cols - inner) // 2))
    body.append([])
    body += [[left, *_segments(t)] for t in info]
    words_at = len(body) + 1
    if lyrics:
        body += [[]] * (1 + -(-len(lyrics) * LYRIC_CELL[1] // h))
    body.append([])

    total = len(body) + 2
    x0, y0 = (STORY[0] - cols * w) // 2, (STORY[1] - total * h) // 2
    box = (x0 - w, y0 - h // 2, x0 + cols * w + w - 1, y0 + total * h + h // 2 - 1)
    if under is None:
        ImageDraw.Draw(img).rectangle(box, fill=bg)
    else:
        veil = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(veil).rectangle(box, fill=(*bg, 215))
        img = Image.alpha_composite(img, veil)
    edge, name = Style(color="#" + pal["a1"]), Style(color="#" + pal["a1"], bold=True)
    frame = [[Segment("┌─", edge), Segment(" spot ", name), Segment("─" * (cols - 9) + "┐", edge)]]
    frame += [[Segment("│", edge), Segment(" " * (cols - 2)), Segment("│", edge)] for _ in body]
    frame.append([Segment("└" + "─" * (cols - 2) + "┘", edge)])
    draw_rows(img, frame, rgb(pal["fg"]), CELL, (x0, y0))
    draw_rows(img, body, rgb(pal["fg"]), CELL, (x0, y0 + h))
    for i, t in enumerate(lyrics):
        x = (STORY[0] - cell_len(t.plain) * LYRIC_CELL[0]) // 2
        draw_rows(img, [_segments(t)], rgb(pal["fg"]), LYRIC_CELL, (x, y0 + h * (1 + words_at) + i * LYRIC_CELL[1]))
    return img
