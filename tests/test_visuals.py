import io
import struct
import sys
import time

import numpy as np
import pytest
from PIL import Image
from conftest import TRACKS
from test_app import make, offline, until  # noqa: F401

from spot import env, listen, settings, theme, visuals
from spot.band import Pose
from spot.gigs import GIGS, find
from spot.listen import RATE, Listener
from spot.panes import Lyrics
from spot.sound import Analyzer
from spot.stage import Stage
from spot.visuals import INKS, KNOBS, SCENES, World


def song(bpm=124, seconds=12, volume=0.3, gap=(99, 99)):
    t = np.arange(int(seconds * RATE)) / RATE
    beat, rng = 60 / bpm, np.random.default_rng(1)
    on = t % beat
    kick = np.sin(2 * np.pi * 55 * on) * np.exp(-on * 14)
    hat = np.diff(rng.normal(size=len(t)), prepend=0) * np.exp(-(t % (beat / 2)) * 60) * 0.25
    pad = sum(np.sin(2 * np.pi * f * t) for f in (220, 277, 330)) * 0.1
    here = ~((t > gap[0]) & (t < gap[1]))
    x = (kick + hat) * here + pad * (0.4 + 0.6 * here)
    return np.stack([x, x * 0.8], 1).astype(np.float32) * volume


def play(samples, each=None):
    a = Analyzer()
    for i in range(0, len(samples), RATE // 30):
        s = a.feed(samples[i:i + RATE // 30], 1 / 30)
        if each:
            each(i / RATE, s)
    return s


@pytest.mark.parametrize("bpm", [90, 124, 140])
@pytest.mark.parametrize("volume", [0.3, 0.003])
def test_beat_is_found_whatever_the_volume(bpm, volume):
    s = play(song(bpm, volume=volume))
    assert abs(s.bpm - bpm) < 2
    assert abs(s.kicks - 12 * bpm / 60) <= 2


def test_drop_after_a_quiet_part():
    seen = []
    play(song(seconds=24, gap=(12, 18)), lambda t, s: seen.append((t, s.drop, s.calm)))
    assert max(d for t, d, _ in seen if t < 17.5) < 0.05
    assert max(d for t, d, _ in seen if 18 < t < 20) > 0.5
    assert np.mean([c for t, _, c in seen if 15 < t < 18]) > np.mean([c for t, _, c in seen if 8 < t < 12])


def test_silence_is_silence():
    s = play(np.zeros((RATE * 3, 2), np.float32))
    assert s.quiet and s.kicks == 0 and s.level < 0.01
    assert all(np.isfinite(v).all() for v in (s.spectrum, s.wave))


def test_values_stay_in_range():
    noise = np.random.default_rng(0).normal(size=(RATE * 6, 2)).astype(np.float32)

    def check(t, s):
        for name in ("level", "bass", "mid", "high", "kick", "snare", "hat", "bright", "noisy", "width", "energy",
                     "build", "drop", "calm", "beat"):
            assert 0 <= getattr(s, name) <= 1.0001, name

    play(noise, check)


# ── Listening ──────────────────────────────────────────────────
def test_listener_reads_blocks_and_drops_the_old(monkeypatch):
    block = np.full((441, 2), 0.5, "<f4").tobytes()
    code = ("import sys,struct,time\n"
            f"b=struct.pack('<ff',.5,.5)*441\n"
            "for i in range(200): sys.stdout.buffer.write(struct.pack('<I',len(b))+b)\n"
            "sys.stdout.buffer.flush(); sys.stdin.read()")
    monkeypatch.setattr(listen, "command", lambda linux=False: ([sys.executable, "-c", code], True))
    x = Listener()
    x.start()
    for _ in range(100):
        time.sleep(0.05)
        if len(x._blocks) * 441 >= x.KEEP * 0.9:
            break
    got = x.take()
    assert got.shape[1] == 2 and 0 < len(got) <= x.KEEP + 441 and np.allclose(got, 0.5)
    assert len(block) == 441 * 8
    x.stop()
    assert x.proc is None and not len(x.take())


def test_listener_that_cannot_hear_says_so(monkeypatch):
    monkeypatch.setattr(listen, "command", lambda linux=False: ([sys.executable, "-c", "pass"], True))
    x = Listener()
    x.start()
    for _ in range(100):
        time.sleep(0.05)
        if x.problem:
            break
    assert "listen" in x.problem
    monkeypatch.setattr(listen, "command", lambda linux=False: (None, False))
    y = Listener()
    y.start()
    assert y.problem


@pytest.mark.skipif(not env.IS_WINDOWS and not env.is_wsl(), reason="needs Windows")
def test_listen_script_compiles_and_leaves_with_spot():
    cmd, framed = listen.command()
    import subprocess
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate(b"", timeout=60)
    assert p.returncode == 0, err
    assert framed and (not out or struct.unpack("<I", out[:4])[0] % 8 == 0)
    assert io.BytesIO(err).read().find(b"error CS") < 0


# ── Drawing ────────────────────────────────────────────────────
class Deaf:
    problem = ""

    def __init__(self, *a, **kw):
        self.on = False
        self.samples = song(seconds=4)

    def start(self):
        self.on = True

    def stop(self):
        self.on = False

    def take(self):
        if len(self.samples) < 1470:            # the song loops: slow machines hear more of it
            self.samples = song(seconds=4)
        part, self.samples = self.samples[:1470], self.samples[1470:]
        return part


def cover_image():
    im = Image.new("RGB", (64, 64), (20, 30, 90))
    im.paste((240, 120, 40), (16, 16, 48, 48))
    return im


@pytest.mark.parametrize("cls", SCENES)
@pytest.mark.parametrize("style", range(len(INKS)))
@pytest.mark.parametrize("size", [(2, 4), (23, 90), (48, 183)])
def test_scenes_draw_every_cell(cls, style, size):
    rows, cols = size
    stage = Stage(Deaf())
    stage.index = [type(s) for s in stage.scenes].index(cls)
    stage.set_look(cover_image(), theme.load(), True)
    w = stage.world
    w.knobs = stage.knobs[stage.scene.name]
    w.knobs["ink"] = style
    stage.panel = size == (23, 90)
    for i, (lines, active) in enumerate([([], -1), (["a line", "", "日本語の歌詞です", "wörds — “ok”"], 0)] * 2):
        w.lines, w.seed, w.title = lines, i, "Title"
        for j in range(4):
            w.active = min(j, len(lines) - 1)
            w.sound = stage.analyzer.feed(stage.listener.take(), 1 / 30)
            stage.draw(rows, cols, 1 / 30)
            assert len(stage._strips) == rows
            for strip in stage._strips:
                assert sum(seg.cell_length for seg in strip) == cols
                assert not any(ord(c) < 32 for seg in strip for c in seg.text)


def test_words_are_there_to_read():
    stage = Stage(Deaf())
    stage.set_look(None, theme.load(), True)
    w = stage.world
    w.lines, w.active, w.sung = ["HELLO"], 0, 1.0
    w.knobs = stage.knobs["words"]
    w.knobs["ink"] = INKS.index("ascii")
    for _ in range(60):
        stage.draw(30, 100, 1 / 30)
    letters = stage.scene.letters
    places = [np.argwhere(letters == ord(c))[:, 1].mean() for c in "HEO"]
    assert places == sorted(places) and (letters > 0).sum() > 150


def test_colors_come_from_the_cover():
    g = visuals.gradient(cover_image(), theme.load())
    assert g.shape == (256, 3) and g.min() >= 0 and g.max() <= 1
    assert any(r > b + 0.2 for r, _, b in g) and any(b > r + 0.1 for r, _, b in g)
    assert visuals.gradient(None, theme.load()).shape == (256, 3)
    assert visuals.gradient(Image.new("RGB", (64, 64)), theme.load()).max() > 0.4     # all black


def test_knobs_are_kept_and_bad_ones_ignored():
    k = visuals.defaults()
    visuals.nudge(k, "speed", 3)
    visuals.nudge(k, "ink", -1)
    visuals.nudge(k, "mirror", 9)
    assert visuals.parse(visuals.dump(k)) == k
    assert visuals.parse("speed=999 nope=1 chaos=x glow=nan =") == {**visuals.defaults(), "speed": KNOBS["speed"][2]}
    assert visuals.parse(None) == visuals.parse(7) == visuals.defaults()


# ── In the app ─────────────────────────────────────────────────
async def test_visual_mode(monkeypatch):
    monkeypatch.setattr("spot.app.Listener", Deaf)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("x")
        stage = app.query_one(Stage)
        await until(pilot, lambda: stage._strips and len(stage._strips) == stage.size.height == 37)
        assert app.visible_panes() == ["nowplaying", "stage"] and app.listener.on and stage.size.width == 78
        assert app.focused is stage
        first = stage.scene.name
        await pilot.press("right")
        assert stage.scene.name != first
        await pilot.press("e", "right", "right")
        assert stage.knobs[stage.scene.name]["speed"] == 1.2
        saved = settings.load()
        assert saved["visual"] == stage.scene.name and "speed=1.2" in saved[f"visual_{stage.scene.name}"]
        await pilot.press("z", "backspace")
        assert stage.knobs[stage.scene.name] == visuals.defaults(stage.scene.name)
        await pilot.press("space")
        assert "play_pause" in app.player.calls
        await pilot.press("escape")
        assert "stage" not in app.visible_panes() and not app.listener.on and not stage.display
        await pilot.press("x", "v")
        assert app.lyrics_mode and not app.visual_mode and not app.listener.on
        await pilot.press("x")
        assert app.visible_panes() == ["nowplaying", "stage"]
        await pilot.resize_terminal(60, 20)
        await until(pilot, lambda: len(stage._strips) == 18 and stage._strips[0].cell_length == 58)
        assert app.visible_panes() == ["stage"]


async def test_visuals_panel_on_a_wide_window(monkeypatch):
    monkeypatch.setattr("spot.app.Listener", Deaf)
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("x")
        await pilot.pause()
        assert app.visible_panes() == ["items", "queue", "nowplaying", "stage", "lyrics"]
        r = {p: app.query_one(f"#{p}").region for p in app.visible_panes()}
        assert r["items"].x == r["queue"].x == 0 and r["items"].bottom <= r["queue"].y
        assert r["items"].right <= r["nowplaying"].x < r["stage"].x < r["lyrics"].x
        assert r["lyrics"].right == 183 and r["lyrics"].height == r["stage"].height == 47
        await pilot.press("o")                 # an album in the tracks: esc goes back there first
        await until(pilot, lambda: app.history)
        app.query_one("#tracks").focus()
        await pilot.press("escape")
        assert app.visual_mode and not app.history
        await pilot.press("escape")
        assert not app.visual_mode and app.visible_panes() == ["library", "nowplaying", "items", "lyrics", "queue"]



async def test_full_screen_visuals(monkeypatch):
    monkeypatch.setattr("spot.app.Listener", Deaf)
    app = make()
    async with app.run_test(size=(183, 48)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("X")
        await pilot.pause()
        stage = app.query_one("#stage")
        assert app.visible_panes() == ["stage"] and stage.region.width == 183 and stage.region.height == 48
        await pilot.press("X")                 # back to the pane
        await pilot.pause()
        assert app.visible_panes() == ["items", "queue", "nowplaying", "stage", "lyrics"]
        await pilot.press("X", "escape")       # Esc: back to the pane too
        await pilot.pause()
        assert app.visual_mode and len(app.visible_panes()) == 5
        await pilot.press("X", "x")            # x: visuals off
        await pilot.pause()
        assert not app.visual_mode and "stage" not in app.visible_panes()

def test_reel_makes_a_story_video(tmp_path, monkeypatch):
    import av
    from spot import reel, shot
    w = World(title="One", lines=["la la la"], active=0)
    w.knobs = visuals.defaults("words")
    r = reel.Story(SCENES[0](), w, np.zeros(3, np.float32), 0.5)
    noise = song(seconds=1)
    while not r.done:
        r.sound.append(noise[:1470])
        noise = noise[1470:]
        w.position += 1 / 30
        r.add(w, 1 / 30)
        time.sleep(0.02)
    assert r.still().size == shot.STORY
    cards = [Image.new("RGBA", shot.STORY, (0, 0, 0, 0)), Image.new("RGBA", shot.STORY, (255, 0, 0, 255))]
    which = [0] * (len(r.frames) - 3) + [1] * 3           # the card changes at the end
    r.save_with(tmp_path / "s.mp4", cards, which)
    with av.open(str(tmp_path / "s.mp4")) as f:
        v, a = f.streams.video[0], f.streams.audio[0]
        assert (v.codec_context.name, v.width, v.height) == ("h264", 1080, 1920)
        assert (a.codec_context.name, a.rate, a.channels) == ("aac", 44100, 2)
        frames = [fr.to_ndarray(format="rgb24") for fr in f.decode(v)]
        assert len(frames) == 15 and frames[-1][960, 540, 0] > 200 and frames[0][960, 540, 0] < 200
    with av.open(str(tmp_path / "s.mp4")) as f:
        heard = np.concatenate([fr.to_ndarray() for fr in f.decode(audio=0)], 1)
        assert heard.shape[1] > 44100 * 0.4 and np.abs(heard).max() > 0.05


async def test_share_menu_images_and_videos(monkeypatch, tmp_path):
    import av
    from spot import app as app_module
    monkeypatch.setattr("spot.app.Listener", Deaf)
    shared, videos = [], []
    monkeypatch.setattr(app_module.share, "share", lambda img, kind: shared.append((img, kind)) or (True, "x.png"))

    def video(save):
        path = tmp_path / f"{len(videos)}.mp4"
        save(path)
        videos.append(path)
        return True, str(path)

    monkeypatch.setattr(app_module.share, "share_video", video)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        stage = app.query_one(Stage)
        await pilot.press("x")
        await until(pilot, lambda: stage._strips)
        await pilot.press("y", "2")                       # image, lyrics, the visuals behind
        await until(pilot, lambda: shared)
        assert shared[0][0].size == (1080, 1920) and shared[0][1] == "story"
        await pilot.press("escape")
        assert not stage.showing and not app.listener.on

        await pilot.press("y", "4", "3")                  # video with lyrics, until y
        await until(pilot, lambda: stage.reel is not None and app.listener.on)
        await until(pilot, lambda: "recording" in str(app.query_one("KeyHints").render()))
        await until(pilot, lambda: len(stage.reel.frames) > 25)
        await pilot.press("y")
        await until(pilot, lambda: videos, timeout=30)
        assert stage.reel is None and not app.listener.on and "recording" not in str(app.query_one("KeyHints").render())
        with av.open(str(videos[0])) as f:
            v = f.streams.video[0]
            assert (v.width, v.height) == (1080, 1920) and f.streams.audio[0].channels == 2

        await pilot.press("y", "6", "3")                  # the whole window
        await until(pilot, lambda: stage.reel is not None and len(stage.reel.frames) > 20)
        await pilot.press("y")
        await until(pilot, lambda: len(videos) == 2, timeout=30)
        with av.open(str(videos[1])) as f:
            v = f.streams.video[0]
            assert (v.width, v.height) == (1200, 780)     # 120 x 39 rows of 10 x 20: the key hints are left out
        await pilot.press("y", "escape")
        assert len(shared) == 1 and app.last_share == "video window" and app.last_length == "0"


def test_random_odds():
    names = [c.name for c in SCENES]
    rolls = [visuals.roll(names, "words") for _ in range(3000)]
    count = lambda m: sum(luck["mirror"] == m for _, luck in rolls)
    assert count(0) > count(2) > count(1) > 0
    assert {n for n, _ in rolls} == set(names) - {"words"}
    assert {luck["ink"] for n, luck in rolls if n == "cover"} == set(range(len(INKS)))
    assert {luck["ink"] for n, luck in rolls if n == "page"} == {INKS.index("ascii")}


async def test_random_and_fixed_modes(monkeypatch):
    monkeypatch.setattr("spot.app.Listener", Deaf)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("x", "right")
        stage = app.query_one(Stage)
        await until(pilot, lambda: stage.world.title == "One")
        mine, knobs = stage.scene.name, {n: dict(k) for n, k in stage.knobs.items()}
        await pilot.press("d")
        first = stage.scene.name
        assert first != mine and settings.load()["visual_random"] is True
        await pilot.pause(0.3)
        app.apply_settings()                   # any other setting changed
        assert stage.scene.name == first
        app.player.song = TRACKS[1]            # the next song
        await app.poll()
        await until(pilot, lambda: stage.world.title == "Two" and stage.scene.name != first)
        second = stage.scene.name
        await pilot.press("z")
        assert stage.scene.name != second
        assert stage.knobs == knobs and settings.load()["visual"] == mine      # what the user set is kept
        await pilot.press("d")
        assert stage.scene.name == mine and stage.effective() == knobs[mine]
        app.player.song = TRACKS[2]
        await app.poll()
        await until(pilot, lambda: stage.world.title == "Three")
        assert stage.scene.name == mine


async def test_a_frame_while_closing(monkeypatch):
    monkeypatch.setattr("spot.app.Listener", Deaf)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("x")
        stage = app.query_one(Stage)
        await until(pilot, lambda: stage._strips)
        for which in (Lyrics, "#nowplaying"):  # the panes go one by one
            await app.query_one(which).remove()
            stage.tick()
            app.fill_world(World())


async def test_random_mode_is_remembered(monkeypatch):
    monkeypatch.setattr("spot.app.Listener", Deaf)
    settings.update(visual="words", visual_random=True)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        await pilot.press("x")
        stage = app.query_one(Stage)
        await until(pilot, lambda: stage.luck)
        await pilot.pause(0.3)
        assert stage.scene.name != "words"


async def test_visuals_know_the_line(monkeypatch):
    monkeypatch.setattr("spot.app.Listener", Deaf)
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        await until(pilot, lambda: app.current_track == "t1")
        app.query_one(Lyrics).set_lyrics([(0.0, "first"), (10.0, "second")], "")
        app.np.state.set_position(11.0)
        w = World()
        app.fill_world(w)
        assert w.line == "second" and 0 < w.sung <= 1
        app.np.state.set_position(9.6)         # a step back that is not a seek
        app.fill_world(w)
        assert w.line == "second"
        app.np.state.set_position(2.0)
        app.fill_world(w)
        assert w.line == "first"


# ── A stage for each album ─────────────────────────────────────
@pytest.mark.parametrize("artist, album, title, stage", [
    ("Arctic Monkeys", "Tranquility Base Hotel & Casino", "Star Treatment", "on tour 2018"),
    ("Arctic Monkeys", "Tranquility Base Hotel + Casino", "Anything", "on tour 2018"),
    ("Arctic Monkeys", "Live at the Royal Albert Hall", "Four Out Of Five - Live", "on tour 2018"),
    ("Arctic Monkeys", "", "The World’s First Ever Monster Truck Front Flip", "on tour 2018"),
    ("Arctic Monkeys", "AM", "Do I Wanna Know?", "glastonbury 2013"),
    ("Arctic Monkeys", "Whatever People Say I Am, That's What I'm Not", "Mardy Bum", "reading 2006"),
    ("Arctic Monkeys", "Live at the Apollo", "Perhaps Vampires Is A Bit Strong But… (Live)", "reading 2006"),
    ("Arctic Monkeys", "The Car", "Body Paint", "emirates 2023"),
    ("The Strokes", "Is This It", "Last Nite", "mtv 2002"),
    ("The Strokes", "The Singles - Volume 01", "12:51", "new york 2003"),
    ("The Strokes", "Comedown Machine", "80's Comedown Machine", "governors ball 2014"),
    ("The Strokes", "Reality Awaits", "Going Shopping", "on tour 2026"),
    ("The Last Shadow Puppets", "The Age Of The Understatement", "Calm Like You", "liverpool 2008"),
    ("The Last Shadow Puppets, Somebody", "Everything You've Come To Expect (Deluxe Edition)", "Aviation", "alexandra palace 2016"),
    ("Arctic Monkeys", "HELP(2)", "Opening Night", None),
    ("Somebody", "AM", "Science Fiction", None),
    ("The Strokes", "", "", None),
    ("", "", "", None),
])
def test_which_stage_a_song_gets(artist, album, title, stage):
    found = find(artist, album, title)
    assert (found.name if found else None) == stage
    assert visuals.Band.fits(World(artist=artist, album=album, title=title)) is (stage is not None)


def test_stages_do_not_share_songs():
    assert len({g.name for g in GIGS}) == len(GIGS) == 16
    songs = [(g.artist, t) for g in GIGS for t in g.titles]
    assert len(songs) == len(set(songs)) and all(t for _, t in songs)


@pytest.mark.parametrize("gig", GIGS, ids=lambda g: g.name)
def test_every_stage_paints(gig):
    rng = np.random.default_rng(3)
    quiet = gig.paint(Pose())
    assert quiet.size == (320, 180)
    for i in range(12):                                   # any sound, at any time
        a = rng.random(9)
        loud = gig.paint(Pose(time=i * 37.7, sway=a[0], kick=a[1], snare=a[2], hat=a[3], sing=i % 2 == 0, keys=a[4], strum=a[5],
                              pluck=a[6], chord=i, level=a[7], bass=a[8], energy=i / 11, beats=i * 5, lit=i % 3 > 0,
                              bands=rng.random(32), wave=rng.uniform(-1, 1, 256)))
    assert (np.asarray(loud) != np.asarray(quiet)).mean() > 0.02
    assert all(0 <= x <= 320 and 0 <= y <= 180 for x, y in gig.shots.values())


def test_band_is_only_offered_with_its_songs():
    stage = Stage(Deaf())
    names = [s.name for s in stage.scenes]
    w = stage.world

    def play_song(own):
        w.artist, w.album = ("Arctic Monkeys", "Tranquility Base Hotel & Casino") if own else ("Other", "Other")
        w.title, w.seed = ("Batphone", 5) if own else ("Song", 6)
        stage.settle()

    def around():
        seen = set()
        for _ in names:
            stage.action_move(1)
            seen.add(stage.scene.name)
        return seen

    play_song(False)
    assert around() == set(names) - {"band"}
    stage.load({"visual": "cover"})
    play_song(True)
    assert stage.scene.name == "cover"                    # possible, not forced
    while stage.scene.name != "band":
        stage.action_move(1)
    saved = stage.saved()
    assert saved["visual_special"] is True and saved["visual"] != "band"
    play_song(False)
    assert stage.scene.name == saved["visual"]
    again = Stage(Deaf())
    again.load(saved)
    again.world = w
    play_song(True)
    again.settle()
    assert stage.scene.name == again.scene.name == "band"
    stage.action_move(1)                                  # left by choice
    assert stage.scene.name != "band" and not stage.special
    stage.action_mode()
    picked = set()
    for _ in range(80):
        stage.roll()
        picked.add(stage.scene.name)
    assert picked == set(names)
    play_song(False)
    assert stage.scene.name != "band"


def test_band_follows_the_music():
    scene, w = visuals.Band(), World(knobs=visuals.defaults("band"), playing=False)
    still = scene.frame(w, 48, 183, 2, 1, 0.1).copy()
    assert still.std() > 0.05
    assert np.array_equal(still, scene.frame(w, 48, 183, 2, 1, 0.1))
    w.playing = True
    w.sound.kick, w.sound.kicks = 1.0, 1
    assert np.abs(scene.frame(w, 48, 183, 2, 1, 0.1) - still).max() > 0.2
    shots = set()
    for i in range(600):
        w.sound.kicks += 1
        scene.frame(w, 10, 40, 2, 1, 0.2)
        shots.add(scene.shot)
    assert shots == set(scene.gig.shots)


def test_another_album_another_stage():
    scene, w = visuals.Band(), World(knobs=visuals.defaults("band"), artist="The Strokes", album="Angles", title="Games")
    scene.frame(w, 48, 183, 2, 1, 0.1)
    assert scene.gig.name == "paleo 2011" and scene.label(w) == "band: paleo 2011"
    scene.shot = "drums"
    w.album, w.title = "Room On Fire", "Reptilia"
    scene.frame(w, 48, 183, 2, 1, 0.01)
    assert scene.gig.name == "new york 2003" and scene.shot == "room"
