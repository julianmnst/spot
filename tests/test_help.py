import pytest
from test_app import make, offline, until  # noqa: F401
from textual.binding import Binding
from textual.containers import VerticalScroll

from spot.app import SpotApp
from spot.help import SECTIONS, Help
from spot.panes import VIM_LIST, Items
from spot.stage import Stage
from spot.visuals import KNOBS


def test_every_key_and_knob_is_explained():
    said = {k for _, rows in SECTIONS for row in rows for k in row[2].split()}
    used = [b for cls in (SpotApp, Stage, Items) for b in cls.BINDINGS if isinstance(b, Binding)] + VIM_LIST
    assert not {k for b in used for k in b.key.split(",")} - said
    words = {row[0] for _, rows in SECTIONS for row in rows}
    assert set(KNOBS) <= words


@pytest.mark.parametrize("size", [(120, 40), (60, 16)])
async def test_help_opens_scrolls_and_closes(size):
    app = make()
    async with app.run_test(size=size) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        assert not isinstance(app.screen, Help)
        for key in ("question_mark", "f1"):
            await pilot.press(key)
            await until(pilot, lambda: isinstance(app.screen, Help))
            box = app.screen.query_one(VerticalScroll)
            await until(pilot, lambda: box.max_scroll_y > 0)
            await pilot.press("down", "space")
            assert box.scroll_y > 0 and app.player.calls.count("play_pause") == 0
            await pilot.press("question_mark" if key == "f1" else "escape")
            await until(pilot, lambda: not isinstance(app.screen, Help))


async def test_help_over_the_visuals(monkeypatch):
    from test_visuals import Deaf
    monkeypatch.setattr("spot.app.Listener", Deaf)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("x", "question_mark")
        await until(pilot, lambda: isinstance(app.screen, Help))
        await pilot.press("escape")
        await until(pilot, lambda: not isinstance(app.screen, Help))
        assert app.visual_mode and app.listener.on
