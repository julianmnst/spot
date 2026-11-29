import pytest
from textual.app import App

from spot.panes import Lyrics

LINES = [(float(i * 3), f"line {i} " + ("日本 " if i % 5 == 0 else "word ") * (i % 4 * 8)) for i in range(40)]      # some wrap, some do not


class Host(App):
    def compose(self):
        yield Lyrics()


def current_row(pane):
    """Where on screen the highlighted line is, and how many rows it takes."""
    rows = [y for y in range(pane.size.height) if any(
        s.style and s.style.bold and s.text.strip() for s in pane.app.screen._compositor.render_strips()[y])]
    return rows


@pytest.mark.parametrize("size", [(40, 20), (90, 41), (30, 11)])
@pytest.mark.parametrize("centered", [False, True])
async def test_current_line_stays_in_the_middle(size, centered):
    app = Host()
    async with app.run_test(size=size) as pilot:
        pane = app.query_one(Lyrics)
        pane.set_centered(centered)
        pane.set_lyrics(LINES, "")
        for i in (0, 1, 2, 3, 12, 13, 14, 38, 39):
            pane.update_position(LINES[i][0] + 1)
            await pilot.pause(0.4)
            rows = current_row(pane)
            assert len(rows) == sum(bool(r.plain.strip()) for r in pane._rows[i]), i
            assert abs((rows[0] + rows[-1]) / 2 - size[1] / 2) <= 1.5, (i, rows)


async def test_small_steps_back_do_not_bounce_but_seeks_do():
    app = Host()
    async with app.run_test(size=(60, 20)):
        pane = app.query_one(Lyrics)
        pane.set_lyrics(LINES, "")
        pane.update_position(9.0)
        assert pane.active == 3
        pane.update_position(8.2)
        assert pane.active == 3
        pane.update_position(4.0)
        assert pane.active == 1


async def test_scrolling_by_hand_wins_for_a_while():
    app = Host()
    async with app.run_test(size=(60, 20)) as pilot:
        pane = app.query_one(Lyrics)
        pane.HOLD = 0.6
        pane.set_lyrics(LINES, "")
        pane.update_position(31)
        await pilot.pause(0.4)
        pane.focus()
        await pilot.press("j", "j", "j")
        await pilot.pause(0.3)
        moved = pane.scroll_y
        assert moved > pane.target()
        pane.update_position(33.5)
        await pilot.pause(0.1)
        assert pane.scroll_y == moved
        await pilot.pause(0.6)
        pane.update_position(34)
        await pilot.pause(0.5)
        assert pane.scroll_y == pane.target()


async def test_resize_keeps_the_place():
    app = Host()
    async with app.run_test(size=(60, 20)) as pilot:
        pane = app.query_one(Lyrics)
        pane.set_lyrics(LINES, "")
        pane.update_position(61)
        await pilot.resize_terminal(34, 30)
        await pilot.pause(0.4)
        rows = current_row(pane)
        assert rows and abs((rows[0] + rows[-1]) / 2 - 15) <= 1.5
