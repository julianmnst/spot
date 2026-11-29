import colorsys
import random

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


def test_big_letters():
    top, bottom = big.render("Año ¿qué?")
    assert len(top) == len(bottom) == 9 * big.COLS
    assert len(big.render("mW")[0]) == big.width("mW") == 6
    assert big.supported("Привет Ελλάδα ñ ç") and not big.supported("日本")
    for bits in range(1, 63):
        assert big.sextant_bits(big.sextant(bits)) == bits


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
