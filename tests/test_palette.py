import colorsys
import random
import sys
import unicodedata

import pytest
from PIL import Image

from spot import big, minis, palette, theme

BASE = theme.load()


def flat(rgb):
    return Image.new("RGB", (64, 64), rgb)


COVERS = [flat((0, 0, 0)), flat((255, 255, 255)), flat((128, 128, 128)), flat((255, 255, 0)), flat((0, 0, 255)),
          flat((250, 240, 235)), flat((20, 5, 5))]
COVERS += [flat(tuple(int(255 * v) for v in colorsys.hsv_to_rgb(h / 12, 1, 1))) for h in range(12)]
random.seed(1)
for _ in range(10):
    noise = Image.new("RGB", (8, 8))
    noise.putdata([tuple(random.randrange(256) for _ in range(3)) for _ in range(64)])
    COVERS.append(noise)


@pytest.mark.parametrize("image", COVERS)
def test_always_readable(image):
    p = palette.from_image(image, BASE)
    assert p.keys() == BASE.keys()
    assert all(len(p[k]) == 6 and int(p[k], 16) >= 0 for k in p if k != "name")
    c = palette.contrast
    assert c(p["fg"], p["bg"]) > 12 and c(p["a1"], p["bg"]) > 5.5 and c(p["a2"], p["bg"]) > 5.5
    assert c(p["muted"], p["bg"]) > 4.5 and c(p["fg"], p["sel"]) > 5.5 and c(p["a1"], p["sel"]) > 2.5
    assert 1.2 < c(p["inactive"], p["bg"]) < 3


@pytest.mark.parametrize("rgb", [(200, 30, 30), (30, 160, 60), (40, 70, 210), (230, 200, 20)])
def test_accent_has_the_hue_of_the_cover(rgb):
    p = palette.from_image(flat(rgb), BASE)
    accent = tuple(int(p["a1"][i:i + 2], 16) for i in (0, 2, 4))
    assert palette._apart(palette.to_oklch(accent)[2], palette.to_oklch(rgb)[2]) < 12


def test_gray_covers_stay_gray():
    p = palette.from_image(flat((120, 120, 120)), BASE)
    for k in ("bg", "fg", "a1", "muted"):
        v = [int(p[k][i:i + 2], 16) for i in (0, 2, 4)]
        assert max(v) - min(v) <= 3


@pytest.mark.parametrize("font", [big.FINE, big.COARSE])
@pytest.mark.parametrize("text", ["Año ¿qué?", "mW.", "It isn't right, but", "Привет Ελλάδα"])
def test_big_letters(font, text):
    assert font.supported(text) and not font.supported("日本")
    top, bottom = font.render(text)
    assert len(top) == len(bottom) == font.width(text)
    assert top.strip() or bottom.strip()


def test_letters_differ():
    for font in (big.FINE, big.COARSE):
        for pair in ("mn", "wu", "MN", "HM", "WU", "MH"):
            assert font.render(pair[0]) != font.render(pair[1])


def test_block_characters():
    assert len(set(big.OCTANTS)) == 256
    if sys.version_info >= (3, 14):                # its Unicode has their names
        for bits, ch in enumerate(big.OCTANTS):
            if 0x1CD00 <= ord(ch) <= 0x1CDE5:
                digits = "".join(str(i + 1) for i in range(8) if bits >> i & 1)
                assert unicodedata.name(ch) == f"BLOCK OCTANT-{digits}"
    for bits in range(256):
        assert big.pixels(big.OCTANTS[bits]) == (bits, 4)
    for bits in range(64):
        ch = big.sextant(bits)
        if ch not in " ▌▐█":
            assert big.pixels(ch) == (bits, 3)
        from rich.cells import cell_len
        assert cell_len(ch) == cell_len(big.OCTANTS[bits]) == 1


@pytest.mark.parametrize("name,value,fine", [("WT_SESSION", "x", True), ("TERM", "xterm-kitty", True), ("TERM", "dumb", False)])
def test_font_for_the_terminal(monkeypatch, name, value, fine):
    for var in ("WT_SESSION", "TERM", "TERM_PROGRAM"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv(name, value)
    assert big.font() is (big.FINE if fine else big.COARSE)


def test_miniature_keeps_its_two_halves():
    img = Image.new("RGB", (64, 64), (255, 0, 0))
    img.paste((0, 0, 255), (32, 0, 64, 64))
    cells = minis.shrink(img)
    assert len(cells) == minis.ROWS and len(cells[0]) == minis.COLS
    assert all(c == cells[0][0] for c in (cells[0][0], cells[1][0]))
    assert cells[0][0][1:] != cells[0][3][1:]


@pytest.mark.parametrize("saved,mode", [(True, "some"), (False, "off"), ("all", "all"), ("x", "some"), (None, "some")])
def test_miniature_setting(saved, mode):
    assert minis.mode(saved) == mode
