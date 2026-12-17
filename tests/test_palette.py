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


@pytest.mark.parametrize("font", [big.CLEAR, big.SMALL, big.PLAIN])
@pytest.mark.parametrize("text", ["Año ¿qué?", "mW.", "It isn't right, but", "Привет Ελλάδα"])
def test_big_letters(font, text):
    assert font.supported(text) and not font.supported("日本")
    rows = font.render(text)
    assert len(rows) == font.rows and {len(r) for r in rows} == {font.width(text)}
    assert "".join(rows).strip()


def test_nothing_is_cut_off():
    for font in (big.CLEAR, big.SMALL, big.PLAIN):
        tail = [r for r in font.glyphs["g"][-2:]]
        assert any("#" in r for r in tail), font.file
        assert any("#" in r for r in font.glyphs["Ñ"][:2]), font.file


def test_letters_differ():
    for font in (big.CLEAR, big.SMALL, big.PLAIN):
        for pair in ("mn", "wu", "MN", "HM", "WU", "MH", "gq", "ij", "vu", "ce"):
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


@pytest.mark.parametrize("vars,windows,modern,wsl,octants", [
    ({"WT_SESSION": "x"}, True, False, False, True),
    ({}, True, True, False, True),                     # Windows Terminal, opened from the Start menu
    ({}, True, False, False, False),                   # the old console
    ({"TERM_PROGRAM": "vscode"}, True, True, False, False),
    ({}, False, False, True, True),
    ({"TERM": "xterm-kitty"}, False, False, False, True),
    ({"TERM": "xterm-256color"}, False, False, False, False),
])
def test_font_for_the_terminal(monkeypatch, vars, windows, modern, wsl, octants):
    for var in ("WT_SESSION", "TERM", "TERM_PROGRAM"):
        monkeypatch.delenv(var, raising=False)
    for var, value in vars.items():
        monkeypatch.setenv(var, value)
    monkeypatch.setattr(big.env, "IS_WINDOWS", windows)
    monkeypatch.setattr(big.env, "is_wsl", lambda: wsl)
    monkeypatch.setattr(big, "_modern_console", lambda: modern)
    assert big.octants_work() is octants
    assert big.font(90, 40) is (big.CLEAR if octants else big.PLAIN)
    assert big.font(60, 14) is (big.SMALL if octants else None)
    assert big.font(30, 40) is None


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


def test_publish_writes_colors_once(tmp_path, monkeypatch):
    import json

    from spot import theme
    target = tmp_path / "colors.json"
    monkeypatch.setattr(theme, "COLORS_FILE", target)
    theme.publish({**theme.DEFAULT, "a1": "123456"})
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["a1"] == "123456" and "name" not in data
    before = target.stat().st_mtime_ns
    theme.publish({**theme.DEFAULT, "a1": "123456"})
    assert target.stat().st_mtime_ns == before
