from PIL import Image

from spot import share, zine
from test_app import make, offline, until  # noqa: F401


def test_zine_images():
    pal = {"bg": "1f1f28", "fg": "dcd7ba", "inactive": "363646", "a1": "7e9cd8"}
    cover = Image.new("RGB", (64, 64), (200, 40, 40))
    for style in ("halfblocks", "ascii", "braille-color"):
        img = zine.cover_image(cover, style, pal)
        assert img.size == (zine.PAGE, zine.PAGE)
        assert img.getpixel((zine.PAGE // 2, zine.PAGE // 2)) != (0, 0, 0) or style == "ascii"
    assert zine.file_name("Björk", "Homogenic / Live?", "cover") == "zine Bjork - Homogenic Live cover.png"
    assert zine.file_name("", "", "code") == "zine album code.png"


async def test_z_saves_the_cover_and_the_code(monkeypatch, tmp_path):
    asked, kept = [], {}

    async def code(uri, http):
        asked.append(uri)
        return Image.new("RGB", zine.CODE)

    def keep(name, write):
        write(tmp_path / name)
        kept[name] = Image.open(tmp_path / name)
        return True, str(tmp_path / name)

    monkeypatch.setattr(zine, "code_image", code)
    monkeypatch.setattr(share, "_keep", keep)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("Z")                 # no album page: the album of the song playing
        await until(pilot, lambda: len(kept) == 2)
    assert asked == ["spotify:album:al1"]
    sizes = {name.split(" - ", 1)[1]: img.size for name, img in kept.items()}
    assert sizes == {"Album cover halfblocks.png": (zine.PAGE, zine.PAGE), "Album code.png": zine.CODE}
    assert all(round(img.info["dpi"][0]) == zine.DPI for img in kept.values())
