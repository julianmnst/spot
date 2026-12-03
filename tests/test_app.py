import pytest
from conftest import CID, TOKEN, TRACKS, FakeApi, FakePlayer, track
from PIL import Image

from spot import app as app_module
from spot import auth, lyrics, settings
from spot.api import SpotifyError
from spot.app import SpotApp
from spot.config import REDIRECT_URI
from spot.details import Details
from spot.pagehead import PageHeader
from spot.panes import Items, album_item, track_item
from spot.player import PlayerError, Problem
from spot.setup import SetupScreen


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def no_lyrics(*a):
        return [], ""

    async def no_cover(*a):
        return None

    monkeypatch.setattr(lyrics, "fetch", no_lyrics)
    monkeypatch.setattr(app_module.cover, "fetch", no_cover)
    monkeypatch.setattr(auth, "check_client_id", lambda cid: cid == CID)
    monkeypatch.setattr(auth, "fetch_me", lambda token: {"product": "premium"})
    monkeypatch.setattr(auth, "refresh", lambda token: token)
    monkeypatch.setattr(auth.Login, "start", lambda self: None)
    monkeypatch.setattr(auth.Login, "finish", lambda self: {**TOKEN, "access_token": self.result["code"]})


def make(configured=True, **kw):
    if configured:
        settings.update(client_id=CID)
    return SpotApp(FakeApi(dict(TOKEN) if configured else None), FakePlayer(**kw))


async def until(pilot, condition, timeout=8):
    for _ in range(int(timeout / 0.05)):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError("timed out")


def text(app, wid):
    return str(app.screen.query_one(wid).render())


@pytest.mark.parametrize("size", [(90, 23), (90, 48), (183, 48), (183, 23), (40, 12)])
async def test_layouts(size):
    app = make()
    async with app.run_test(size=size) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        assert app.np.state.title == "One"


async def test_track_without_id_is_found_and_marked():
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.np.position_text == "Track 1/3")
        assert app.np.year == "1995"
        app.player.song = TRACKS[1]
        await until(pilot, lambda: app.current_track == "t2" and app.np.position_text == "Track 2/3")
        assert app.query_one(Items).current_uri == "spotify:track:t2"


async def test_keys():
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.current_track == "t1" and app.np.state.volume == 0.8)
        app.np.state.set_position(30.0)
        await pilot.press("space", "full_stop", "comma", "minus", "s")
        await pilot.pause(0.5)
        assert [c for c in app.player.calls if c != "open"] == ["play_pause", "seek 10", "seek -10", "shuffle True"]
        assert "volume 75" in app.api.calls and app.np.state.volume == 0.75


async def test_seeking_stops_at_the_ends_of_the_song():
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        length = app.np.state.length

        async def seek(at: float, key: str) -> list[str]:
            app.player.calls.clear()
            app.np.state.status = "Paused"
            app.np.state.set_position(at)
            await app.run_action(f"seek({10 if key == '.' else -10})")
            return app.player.calls

        assert await seek(4.0, ",") == ["seek -4.0"]            # back to the start, not further
        assert await seek(0.0, ",") == []                       # held down at the start: nothing
        assert await seek(length - 3, ".") == ["seek 2.0"]
        assert await seek(length - 1, ".") == []


async def test_play_finds_the_device_again_after_spotify_restarts():
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.query_one(Items).items and app.current_track)
        app.api.play_error = SpotifyError("404 Device not found", 404)
        await app.play_track(app.query_one(Items).items[1])
        assert len([c for c in app.api.calls if c[0] == "play"]) == 2


async def test_pages_and_details():
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.query_one(Items).items and app.current_track)
        app.query_one(Items).focus()
        await pilot.press("i")
        await until(pilot, lambda: isinstance(app.screen, Details))
        await pilot.press("escape")
        await until(pilot, lambda: not isinstance(app.screen, Details))
        await pilot.press("o")
        await until(pilot, lambda: app.query_one(PageHeader).title == "Album")


@pytest.mark.parametrize("size", [(183, 48), (90, 40), (40, 14)])
async def test_lyrics_mode(size):
    app = make()
    async with app.run_test(size=size) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        before = app.visible_panes()
        await pilot.press("v")
        await pilot.pause()
        assert app.visible_panes() == ["nowplaying", "lyrics"]
        np, pane = app.np.region, app.query_one("#lyrics").region
        assert np.height >= 4 and pane.height >= 4 and not np.overlaps(pane)
        await pilot.press("v")
        assert app.visible_panes() == before


@pytest.mark.parametrize("key,size", [(("y", "2"), (1080, 1920)), (("y", "1"), (1080, 1920)), (("Y",), None)])
async def test_share(monkeypatch, key, size):
    shared = []
    monkeypatch.setattr(app_module.share, "share", lambda img, kind: shared.append((img, kind)) or (True, "x.png"))
    app = make()
    async with app.run_test(size=(90, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("v", *key)
        await until(pilot, lambda: shared)
        assert size is None or shared[0][0].size == size
        assert len(shared[0][0].getcolors(1 << 24)) > 3          # something got drawn


async def test_resizing_a_scrolled_list_with_covers(monkeypatch):
    async def art(*a):
        return Image.new("RGB", (64, 64), (200, 30, 30))

    monkeypatch.setattr(app_module.cover, "fetch", art)
    songs = [track(f"S{i}", album=f"A{i}", tid=f"s{i}") for i in range(60)]
    for i, t in enumerate(songs):
        t["album"]["images"] = [{"url": "big"}, {"url": f"small{i}"}]
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.query_one(Items).items and app.current_track)
        app.change_setting("miniatures", "all", "")
        items = app.query_one(Items)
        items.set_items([track_item(t) for t in songs])
        await until(pilot, lambda: items.minis and "rgb(200,30,30)" in str(items.get_cell("0", "art").spans))
        items.focus()
        items.move_cursor(row=40)
        await until(pilot, lambda: items.scroll_y > 20 and "rgb(200,30,30)" in str(items.get_cell("40", "art").spans))
        await pilot.resize_terminal(150, 40)             # redrawn while scrolled: no crash
        await pilot.press("x")
        await pilot.resize_terminal(183, 48)
        await pilot.pause(0.3)
        assert items.row_count == 60


async def test_miniatures(monkeypatch):
    async def art(*a):
        return Image.new("RGB", (64, 64), (200, 30, 30))

    monkeypatch.setattr(app_module.cover, "fetch", art)
    songs = [track(f"S{i}", album=f"A{i}", tid=f"s{i}") for i in range(30)]
    for i, t in enumerate(songs):
        t["album"]["images"] = [{"url": "big"}, {"url": f"small{i}"}]
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.query_one(Items).items and app.current_track)
        items = app.query_one(Items)
        assert not items.minis                                   # an album: one cover for all
        albums = [album_item({**t["album"], "id": t["id"]}) for t in songs[:3]]
        items.set_items([track_item(t) for t in songs] + albums)
        assert items.minis and items.get_row_height("0") == 1 and items.get_row_height("30") == 3
        red = lambda key: "rgb(200,30,30)" in str(items.get_cell(key, "art").spans)
        await until(pilot, lambda: red("31"))
        assert not red("0")
        await pilot.press("m")                                   # tracks too
        await until(pilot, lambda: items.get_row_height("0") == 3)
        await until(pilot, lambda: red("0"))
        assert settings.load()["miniatures"] == "all"
        await pilot.press("m")
        await until(pilot, lambda: not items.minis and items.get_row_height("30") == 1)
        await pilot.press("m")
        await until(pilot, lambda: items.get_row_height("30") == 3)


async def test_colors_follow_the_cover(monkeypatch):
    from spot import theme
    images = {"red": Image.new("RGB", (64, 64), (200, 30, 30)), "blue": Image.new("RGB", (64, 64), (30, 60, 210))}

    async def art(url, *a):
        return images.get(url)

    monkeypatch.setattr(app_module.cover, "fetch", art)
    monkeypatch.setitem(TRACKS[0]["album"], "images", [{"url": "red"}])
    monkeypatch.setitem(TRACKS[1]["album"], "images", [{"url": "blue"}])
    app = make()
    base = theme.load()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.np.pal["a1"] != base["a1"])
        red = dict(app.np.pal)
        assert app.screen.styles.background.hex.lower() == "#" + red["bg"]
        app.player.song = TRACKS[1]
        await until(pilot, lambda: app.np.pal["a1"] not in (base["a1"], red["a1"]))
        await pilot.press("t")
        await until(pilot, lambda: app.np.pal == base)
        assert app.screen.styles.background.hex.lower() == "#" + base["bg"]
        await pilot.press("t")
        await until(pilot, lambda: app.np.pal != base)


async def test_hide_panes():
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("exclamation_mark", "dollar_sign", "section_sign")
        assert app.visible_panes() == ["nowplaying", "items"] and not app.query_one("#queue").display
        assert settings.load()["hidden_panes"] == ["library", "lyrics", "queue"]
        await pilot.press("1")                                   # still there with its key
        assert app.visible_panes() == ["library"]
        await pilot.press("escape")
        assert app.visible_panes() == ["nowplaying", "items"]
        await pilot.press("at")
        assert app.visible_panes() == ["nowplaying"]
        await pilot.press("v")                                   # lyrics mode shows them anyway
        assert app.visible_panes() == ["nowplaying", "lyrics"]
        await pilot.press("escape")
        assert app.visible_panes() == ["nowplaying"]
        await pilot.press("exclamation_mark", "quotation_mark", "number_sign", "dollar_sign")
        assert len(app.visible_panes()) == 5 and settings.load()["hidden_panes"] == []


async def test_hidden_panes_come_back_hidden():
    settings.update(hidden_panes=["queue", "nonsense"])
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await pilot.pause(0.2)
        assert "queue" not in app.visible_panes() and len(app.visible_panes()) == 4


async def test_escape_goes_back_from_any_pane():
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.query_one(Items).items and app.current_track)
        first = app.view["title"]
        app.query_one(Items).focus()
        await pilot.press("o")
        await until(pilot, lambda: app.history)
        app.query_one("#library").focus()
        await pilot.press("slash")
        await pilot.press("escape")                              # closes the search, nothing else
        assert app.history and not app.query_one("#search").has_class("visible")
        app.query_one("#library").focus()
        await pilot.press("escape")
        assert not app.history and app.view["title"] == first


async def test_queue_fits_and_keeps_its_place():
    from spot.panes import Queue
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        queue = app.query_one(Queue)
        queue.set_queue([track("A very long song name " * 5, tid=f"q{i}") for i in range(9)])
        queue.highlighted = 4
        await pilot.resize_terminal(250, 48)
        await pilot.pause(0.2)
        assert queue.highlighted == 4
        assert queue.get_option_at_index(0).prompt.cell_len == queue.label_width() > 40


async def test_player_problem_is_explained_and_retried():
    app = make(open_error=PlayerError(Problem("Spotify is broken.", "Fix it like this.")))
    async with app.run_test(size=(120, 23)) as pilot:
        app.player.available = False
        await until(pilot, lambda: app.np.notice[:2] == ["Spotify is broken.", "Fix it like this."])
        assert "Fix it like this." in app.np.render().plain


async def test_login_expires_while_running():
    app = make()
    async with app.run_test(size=(120, 48)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        app.api.on_login_expired()
        await until(pilot, lambda: isinstance(app.screen, SetupScreen) and app.screen.login)
        await pilot.pause()
        assert "log in again" in text(app, "#error")
        login = app.screen.login
        login.submit(f"{REDIRECT_URI}?code=fresh&state={login.state}")
        await until(pilot, lambda: not isinstance(app.screen, SetupScreen))
        assert app.api.token["access_token"] == "fresh"


# ── Guided setup ───────────────────────────────────────────────
async def setup_at(pilot, app, step):
    await until(pilot, lambda: isinstance(app.screen, SetupScreen) and app.screen.step == step)
    await pilot.pause(0.1)


async def test_first_run(opened):
    app = make(configured=False)
    async with app.run_test(size=(120, 40)) as pilot:
        await setup_at(pilot, app, "client")
        assert REDIRECT_URI in text(app, "#body")
        await pilot.press("enter")                        # Open dashboard
        await pilot.pause()
        assert "developer.spotify.com" in opened[0]
        assert app.focused.id == "entry"
        app.focused.value = f" {CID} "                    # paste: no Enter needed
        await setup_at(pilot, app, "login")
        await until(pilot, lambda: app.screen.login and len(opened) == 2)
        assert "accounts.spotify.com" in opened[1] and settings.load()["client_id"] == CID
        login = app.screen.login
        app.screen.query_one("#entry").value = f"{REDIRECT_URI}?code=ok&state={login.state}"
        await until(pilot, lambda: app.current_track == "t1")
        assert app.api.token["access_token"] == "ok"


async def test_wrong_client_id():
    app = make(configured=False)
    async with app.run_test(size=(120, 40)) as pilot:
        await setup_at(pilot, app, "client")
        app.screen.query_one("#entry").focus()
        app.screen.query_one("#entry").value = "not it"
        await pilot.press("enter")
        await until(pilot, lambda: "32 characters" in text(app, "#error"))
        app.screen.query_one("#entry").value = "f" * 32
        await until(pilot, lambda: "does not know" in text(app, "#error"))
        assert not settings.load()["client_id"]


async def test_client_id_from_windows():
    app = make(configured=False, shared=CID)
    async with app.run_test(size=(120, 40)) as pilot:
        await setup_at(pilot, app, "login")
        assert settings.load()["client_id"] == CID


async def test_spotify_missing_then_installed(opened):
    app = make(configured=False, problem=Problem("Spotify is not installed.", "Get it.", url="https://example.com"))
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: "not installed" in text(app, "#body"))
        await pilot.press("tab", "enter")
        await pilot.pause()
        assert opened == ["https://example.com"]
        app.player.problem = None
        await pilot.press("shift+tab", "enter")
        await setup_at(pilot, app, "client")


@pytest.mark.parametrize("code,message", [(1, "did not work"), (0, "")])
async def test_automatic_install(opened, code, message):
    import sys
    problem = Problem("Not installed.", "Get it.", install=[sys.executable, "-c", f"raise SystemExit({code})"],
                      url="https://example.com")
    app = make(configured=False, problem=problem)
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: "Not installed" in text(app, "#body"))
        if code == 0:
            app.player.problem = None
        await pilot.press("enter")
        if code:
            await until(pilot, lambda: message in text(app, "#error"))
            assert opened == ["https://example.com"]
        else:
            await setup_at(pilot, app, "client")


async def test_denied_then_again(monkeypatch):
    app = make(configured=False, shared=CID)

    def finish(self):
        if "error" in self.result:
            raise auth.AuthError("You did not give spot access.")
        return dict(TOKEN)

    monkeypatch.setattr(auth.Login, "finish", finish)
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: isinstance(app.screen, SetupScreen) and app.screen.login)
        first = app.screen.login
        first.submit(f"{REDIRECT_URI}?error=access_denied&state={first.state}")
        await until(pilot, lambda: "did not give" in text(app, "#error"))
        await pilot.press("enter")
        await until(pilot, lambda: app.screen.login and app.screen.login is not first)


async def test_not_premium(monkeypatch):
    monkeypatch.setattr(auth, "fetch_me", lambda token: {"product": "free"})
    app = make(configured=False, shared=CID)
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: isinstance(app.screen, SetupScreen) and app.screen.login)
        login = app.screen.login
        login.submit(f"{REDIRECT_URI}?code=ok&state={login.state}")
        await until(pilot, lambda: "not Premium" in text(app, "#error"))


async def test_player_keys_are_off_during_setup():
    app = make(configured=False, problem=Problem("Not installed.", "Get it."))
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: "Not installed" in text(app, "#body"))
        await pilot.press("n", "1", "slash", "s")
        await pilot.pause(0.2)
        assert app.player.calls == [] and isinstance(app.screen, SetupScreen)


async def test_setup_fits_a_small_terminal():
    app = make(configured=False)
    async with app.run_test(size=(60, 18)) as pilot:
        await setup_at(pilot, app, "client")
        assert app.focused.id == "primary" and app.focused.region.height > 0
