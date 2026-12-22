"""The albums that have a stage of their own, and the stages. `find()` says which one a song gets.

Each one follows a real show of the tour of that album, from its photos, its videos or what was written about it."""

import functools
import math
import re
from dataclasses import dataclass
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw

from spot.band import (BROWN, CREAM, DARK, FAIR, GOLD, TAU, H, Look, Pose, W, amp, canvas, crowd, drummer, limb,
                       player, replace, sky, strings, text_width, write)
from spot.lights import Haze, bolt, drape, floor, keyboard, lit, monitors, par, raised, truss

# where the camera looks; the middle of each shot
SHOTS = {"room": (160, 80), "singer": (112, 112), "drums": (164, 96), "left": (72, 116), "right": (240, 116)}


@dataclass(frozen=True)
class Gig:
    name: str
    artist: str
    albums: tuple[str, ...]
    titles: frozenset[str]             # also when they come from a single, a live album or a compilation
    paint: Callable[[Pose], Image.Image]
    shots: dict


GIGS: list[Gig] = []


def plain(text: str) -> str:
    """A title without what changes from one release to another."""
    text = re.split(r" - | [(\[]", text.casefold().replace("’", "'").replace("‘", "'"))[0]
    return re.sub(r"[ .…?!,]+", " ", re.sub(r"[&+]", " and ", text)).strip()


def find(artist: str, album: str, title: str) -> Gig | None:
    artist, album, title = artist.casefold(), plain(album), plain(title)
    theirs = [g for g in GIGS if g.artist in artist]
    return (next((g for g in theirs if album in g.albums), None)
            or next((g for g in theirs if title and title in g.titles), None))


def gig(name: str, artist: str, albums: str | tuple, titles: str, **shots):
    """The function under it paints the stage of that album."""
    albums = (albums,) if isinstance(albums, str) else albums

    def add(paint):
        GIGS.append(Gig(name, artist, tuple(map(plain, albums)), frozenset(plain(t) for t in titles.split("|")), paint,
                        {**SHOTS, **shots}))
        return paint
    return add


LOOK = 16                          # kicks until the lights change


def look(p: Pose, n: int) -> int:
    return p.beats // LOOK % n


def ball(d, x: int, y: int, r: int, p: Pose, dark: tuple = (90, 96, 116), light: tuple = (240, 244, 255)) -> None:
    """A mirrorball."""
    d.ellipse((x - r, y - r, x + r, y + r), dark)
    turn = int(p.time * 5)
    for j in range(-r + 1, r, 3):
        half = int(math.sqrt(r * r - j * j))
        for k, i in enumerate(range(-half, half - 1, 3)):
            v = ((i * 7 + j * 13 + turn * 5) % 23) / 23 * 0.8 + (0.35 if i + j < 0 else 0)
            v = min(1.0, v)
            d.rectangle((x + i, y + j, x + i + 1, y + j + 1), tuple(int(a + (b - a) * v) for a, b in zip(dark, light)))


def specks(im: Image.Image, p: Pose, color: tuple, n: int = 60) -> None:
    """What a mirrorball throws around the place."""
    d = ImageDraw.Draw(im)
    for i in range(n):
        a = i * 2.4 + p.time * 0.35
        r = 24 + i * 37 % 190
        x, y = 160 + r * math.cos(a), 78 + r * 0.45 * math.sin(a)
        d.rectangle((x, y, x + 2, y + 1), color)


# ── Arctic Monkeys ─────────────────────────────────────────────
AM = "arctic monkeys"


@functools.cache
def _bare():
    im, d = canvas((8, 9, 18))
    for x in range(0, W, 23):
        d.line((x, 0, x, 122), (12, 13, 26))
    truss(d, 0, 6, W)
    for x in (6, 306):
        for y in range(0, 122, 7):
            d.line((x, y, x + 6, y + 7), (44, 44, 54))
            d.line((x + 6, y, x, y + 7), (44, 44, 54))
        d.line((x, 0, x, 122), (56, 56, 66))
        d.line((x + 6, 0, x + 6, 122), (56, 56, 66))
    floor(d)
    for x in (24, 50, 216, 242, 268):
        amp(d, x, 97, 24, 26)
    return im


@gig("reading 2006", AM, "Whatever People Say I Am, That's What I'm Not",
     "The View from the Afternoon|I Bet You Look Good on the Dancefloor|Fake Tales of San Francisco|Dancing Shoes|"
     "You Probably Couldn't See for the Lights But You Were Staring Straight at Me|Still Take You Home|Riot Van|"
     "Red Light Indicates Doors Are Secured|Mardy Bum|Perhaps Vampires Is a Bit Strong But...|"
     "When the Sun Goes Down|From the Ritz to the Rubble|A Certain Romance",
     lamps=(160, 44))
def reading06(p: Pose) -> Image.Image:
    """No set at all: a dark stage, blue, and strong colors from the sides."""
    im, h = _bare().copy(), Haze()
    a, b, c = [((40, 90, 255), (255, 200, 40), (255, 50, 50)), ((40, 90, 255), (60, 220, 170), (255, 190, 60)), ((60, 60, 220), (255, 60, 60), (60, 160, 255))][look(p, 3)]
    d = ImageDraw.Draw(im)
    for i, x in enumerate(range(28, W - 20, 33)):
        col = (a, b, a, c)[i % 4]
        par(d, x, 14, 3, col, 0.5 + 0.5 * p.kick)
        h.beam(x, 15, (160 - x) * 0.12 + 7 * math.sin(p.time * 0.6 + i), col, 0.16 + 0.22 * p.energy, 0.09)
    h.beam(8, 92, 78, b, 0.65, 0.12, 190)
    h.beam(312, 88, -80, c, 0.6, 0.12, 190)
    h.cloud(160, 70, 200, 80, a, 0.4 + 0.12 * p.kick)
    im = h.over(im, p.glow)

    def people(d, im):
        drummer(d, p, Look(BROWN, "short", (230, 230, 235), shirt=None), 170, (150, 30, 40), (210, 210, 214), (236, 236, 236), (30, 30, 38))
        player(d, p, 52, Look(FAIR, "mop", (70, 110, 96), (46, 78, 70), None, (50, 56, 80)), wood=(230, 226, 210), right=True)
        player(d, p, 106, Look(BROWN, "mop", (84, 50, 96), (58, 34, 70), None, (56, 62, 88)), wood=(240, 240, 236), right=True, mic=True)
        player(d, p, 240, Look(DARK, "mop", (130, 50, 74), (92, 34, 54), (30, 26, 34), (44, 48, 66)), "bass", (170, 40, 40))
    im = lit(im, people, (0.82, 0.84, 1.05), b)
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (5, 5, 10), a)
    return im


_FANS = ((36, 74, 11), (66, 84, 9), (118, 78, 9), (218, 80, 10), (252, 86, 9), (284, 72, 11))


@functools.cache
def _apollo():
    im, d = canvas((13, 12, 13))
    for x in range(0, W, 14):
        d.line((x, 0, x, 122), (17, 16, 17))
    floor(d, (32, 30, 30), (54, 52, 52), (24, 22, 22))
    for x in (10, 36, 262, 288):
        amp(d, x, 98, 25, 26)
        amp(d, x, 88, 25, 10, (30, 28, 30), (44, 40, 42))
    return im


@gig("apollo 2007", AM, "Favourite Worst Nightmare",
     "Brianstorm|Teddy Picker|D Is for Dangerous|Balaclava|Fluorescent Adolescent|Only Ones Who Know|"
     "Do Me a Favour|This House Is a Circus|If You Were There, Beware|The Bad Thing|Old Yellow Bricks|505",
     lamps=(66, 86))
def apollo07(p: Pose) -> Image.Image:
    """At the Apollo: black, smoke, and big round lamps like the ones on the cover, on stands."""
    im, h = _apollo().copy(), Haze()
    white = (255, 232, 196)
    main = [white, (255, 74, 40), white, (50, 110, 255)][look(p, 4)]
    for i, x in enumerate((40, 104, 160, 216, 280)):
        h.beam(x, -4, (160 - x) * 0.06 + 4 * math.sin(p.time * 0.5 + i * 2), main, 0.17 + 0.2 * p.energy, 0.12)
    h.cloud(160, 60, 190, 80, main, 0.2 + 0.1 * p.kick)
    level = [0.35 + 0.65 * float(p.bands[(i * 5 + 3) % 32]) for i in range(6)]
    for (x, y, r), v in zip(_FANS, level):
        h.lamps([(x, y)], r * 2.3, main, 0.6 * v)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for (x, y, r), v in zip(_FANS, level):
        d.line((x, y + r, x, 122), (60, 58, 60), 2)
        d.ellipse((x - r, y - r, x + r, y + r), (24, 22, 22), (120, 116, 112))
        for k in range(8):
            a = k * TAU / 8
            d.line((x, y, x + (r - 1) * math.cos(a), y + (r - 1) * math.sin(a)), tuple(int(c * (0.2 + 0.5 * v)) for c in main))
        d.ellipse((x - r // 2, y - r // 2, x + r // 2, y + r // 2), tuple(int(c * v) for c in main))
        d.ellipse((x - 2, y - 2, x + 2, y + 2), tuple(int(120 + 135 * v) for _ in range(3)))

    def people(d, im):
        drummer(d, p, Look(BROWN, "short", (90, 130, 160), shirt=None), 166, (196, 196, 196), (220, 220, 220), (28, 28, 30), (40, 38, 40))
        player(d, p, 54, Look(FAIR, "mop", (190, 190, 186), (140, 140, 138), None, (40, 42, 56)), wood=(30, 28, 32), right=True)
        player(d, p, 106, Look(DARK, "mop", (232, 224, 204), (180, 172, 154), (20, 18, 22), (44, 50, 72)), wood=(26, 24, 30), right=True, mic=True)
        player(d, p, 240, Look(DARK, "short", (30, 28, 34), (18, 17, 22), None, (36, 38, 50)), "bass", (120, 50, 34))
    im = lit(im, people, tuple(0.5 + 0.42 * c / 255 for c in main), main)
    im2 = Haze()
    im2.lamps([(138, 117), (196, 117)], 13, (255, 150, 60), 0.9)
    im = im2.over(im)
    d = ImageDraw.Draw(im)
    for x in (138, 196):
        d.rectangle((x - 2, 115, x + 2, 118), (255, 226, 160))
    monitors(d)
    crowd(d, p, (6, 5, 6), tuple(c // 2 for c in main))
    return im


@functools.cache
def _reading09():
    im, d = canvas((12, 7, 20))
    truss(d, 0, 2, W)
    floor(d, (34, 24, 42), (70, 50, 84), (26, 18, 34))
    for x in (74, 226):
        amp(d, x, 97, 22, 26)
    return im


@gig("reading 2009", AM, "Humbug",
     "My Propeller|Crying Lightning|Dangerous Animals|Secret Door|Potion Approaching|Fire and the Thud|Cornerstone|"
     "Dance Little Liar|Pretty Visitors|The Jeweller's Hands",
     singer=(114, 112), right=(224, 116), lamps=(160, 44))
def reading09(p: Pose) -> Image.Image:
    """Purple smoke, towers of four lamps, white pillars behind and an arc of lamps over it all."""
    im, h = _reading09().copy(), Haze()
    main, second = [((150, 40, 255), (255, 60, 210)), ((255, 176, 84), (255, 220, 160)), ((60, 90, 255), (190, 210, 255))][look(p, 3)]
    d = ImageDraw.Draw(im)
    pillars = (96, 126, 198, 226)
    for i, x in enumerate(pillars):
        v = 0.45 + 0.55 * float(p.bands[i * 6 + 2])
        c = tuple(int((90 + 165 * v) * (0.55 + 0.45 * k / 255)) for k in second)
        d.rounded_rectangle((x - 7, 64, x + 7, 122), 3, c)
        d.line((x - 4, 66, x - 4, 120), tuple(min(255, k + 40) for k in c), 2)
        h.cloud(x, 92, 26, 44, second, 0.32 * v)
    arc = [(160 + 132 * math.cos(a), 74 - 62 * math.sin(a)) for a in np.linspace(0.42, math.pi - 0.42, 9)]
    for i, (x, y) in enumerate(arc):
        par(d, int(x), int(y), 4, (255, 226, 180), 0.35 + 0.65 * p.kick)
        h.beam(int(x), int(y), (160 - x) * 0.22 + 9 * math.sin(p.time * 0.5 + i), main, 0.2 + 0.25 * p.energy, 0.08)
    h.lamps(arc, 13, (255, 210, 150), 0.25 + 0.6 * p.kick)
    towers = [(x, 72 + k * 13) for x in (22, 298) for k in range(4)]
    h.lamps(towers, 17, second, 0.5 + 0.4 * p.bass)
    h.cloud(160, 100, 170, 62, second, 0.35 + 0.2 * p.bass)
    h.cloud(160, 60, 230, 110, main, 0.4)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for x in (22, 298):
        d.rectangle((x - 7, 63, x + 7, 122), (16, 12, 20))
    for i, (x, y) in enumerate(towers):
        par(d, x, y, 5, second, 0.5 + 0.5 * float(p.bands[(i * 3) % 32]))

    def people(d, im):
        drummer(d, p, Look(BROWN, "short", (30, 30, 44), shirt=None), 162, (180, 180, 190), (220, 220, 230), (236, 236, 240), (30, 20, 40))
        player(d, p, 60, Look(FAIR, "long", (40, 36, 44), (26, 24, 30), None, (34, 34, 48)), wood=(120, 60, 30), right=True)
        player(d, p, 108, Look(BROWN, "long", (34, 30, 36), (22, 20, 26), (70, 60, 74), (36, 36, 50)), wood=(228, 172, 70), right=True, mic=True)
        player(d, p, 214, Look(DARK, "long", (60, 56, 66), (40, 38, 46), None, (36, 36, 48)), "bass", (210, 200, 180))
        d.rectangle((250, 104, 280, 124), (60, 34, 30))        # the organ
        d.rectangle((248, 102, 282, 105), (90, 54, 44))
        d.line((252, 109, 278, 109), CREAM)
        d.rectangle((253, 124, 256, 146), (44, 26, 24))
        d.rectangle((274, 124, 277, 146), (44, 26, 24))
    im = lit(im, people, tuple(0.42 + 0.5 * c / 255 for c in main), second)
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (9, 5, 14), main)
    return im


_GRID = [(x + dx * 9, 58 + r * 9) for x in (20, 218) for dx in range(10) for r in range(6)]


@functools.cache
def _cardiff():
    im, d = canvas((18, 10, 24))
    truss(d, 40, 4, 280)
    floor(d, (38, 28, 46), (74, 58, 84), (28, 20, 36))
    d.rectangle((16, 52, 106, 109), (26, 22, 32))
    d.rectangle((214, 52, 304, 109), (26, 22, 32))
    return im


@gig("cardiff 2011", AM, "Suck It and See",
     "She's Thunderstorms|Black Treacle|Brick by Brick|The Hellcat Spangled Shalalala|"
     "Don't Sit Down 'Cause I've Moved Your Chair|Library Pictures|All My Own Stunts|Reckless Serenade|"
     "Piledriver Waltz|Love Is a Laserquest|Suck It and See|That's Where You're Wrong",
     lamps=(64, 80))
def cardiff11(p: Pose) -> Image.Image:
    """Two walls of round lamps beside the drums, and the whole room in one color: violet or red."""
    im, h = _cardiff().copy(), Haze()
    main, lamp = [((180, 90, 255), (236, 200, 255)), ((255, 34, 20), (255, 150, 60))][look(p, 2)]
    h.cloud(160, 74, 230, 120, main, 0.55 + 0.12 * p.kick)
    for i, x in enumerate((120, 160, 200)):
        h.beam(x, 6, (x - 160) * 0.1 + 5 * math.sin(p.time * 0.7 + i * 2), (255, 240, 255), 0.32, 0.05)
    top = [(x, 10) for x in range(60, 270, 20)]
    h.lamps(top, 15, lamp, 0.35 + 0.5 * p.kick)
    on = []
    for i, (x, y) in enumerate(_GRID):
        band_ = i // 6 % 10                                    # they work as a spectrum
        v = float(p.bands[band_ * 3 + (i >= 60)])
        on.append(max(0.12, min(1, 1.2 * (v * 7 - (5 - i % 6)))))
    h.lamps([g for g, v in zip(_GRID, on) if v > 0.5], 7, lamp, 0.35)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for (x, y), v in zip(_GRID, on):
        par(d, x, y, 3, lamp, v, tuple(c // 2 + 30 for c in lamp))
    for x, y in top:
        par(d, x, y, 3, lamp, 0.5 + 0.5 * p.kick)

    def people(d, im):
        d.rectangle((122, 106, 206, 124), (40, 34, 46))
        raised(im, p, Look(BROWN, "short", (40, 38, 46), shirt=None), 7, cx=164, shell=(200, 40, 44), trim=(230, 230, 236), skin=(244, 240, 232))
        d.rectangle((154, 98, 175, 102), (150, 34, 40))        # words on the big drum
        player(d, p, 58, Look(FAIR, "beard", (74, 60, 50), (50, 42, 36), CREAM, (44, 48, 70)), wood=(210, 130, 50), right=True)
        player(d, p, 108, Look(DARK, "quiff", (26, 24, 30), (14, 13, 18), (226, 222, 214), (70, 84, 120)), wood=(30, 28, 32), right=True, mic=True)
        player(d, p, 240, Look(DARK, "long", (190, 186, 180), (130, 126, 124), None, (40, 42, 58)), "bass", (226, 170, 60))
    im = lit(im, people, tuple(0.55 + 0.42 * c / 255 for c in main), lamp)
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (9, 5, 12), main)
    return im


def _bulbs(points, step=4.0):
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
    return out


_AM = [b for o in (0, 5) for b in (_bulbs([(34 + o, 121), (72 + o * .3, 24)]) + _bulbs([(76 - o * .3, 24), (114 - o, 121)])
                                   + _bulbs([(196 + o, 121), (224 + o * .3, 24)]) + _bulbs([(224 - o * .3, 24), (241, 58 - o)])
                                   + _bulbs([(241, 58 - o), (258 + o * .3, 24)]) + _bulbs([(258 - o * .3, 24), (286 - o, 121)]))]


@functools.cache
def _pyramid():
    im, d = canvas((22, 15, 10))
    truss(d, 0, 0, W, (40, 34, 30))
    for x in (74, 241):
        d.rectangle((x - 12, 6, x + 12, 20), (30, 24, 22))
    floor(d, (26, 20, 20), (56, 44, 34), (20, 15, 16))
    return im


@gig("glastonbury 2013", AM, "AM",
     "Do I Wanna Know?|R U Mine?|One for the Road|Arabella|I Want It All|No. 1 Party Anthem|Mad Sounds|Fireside|"
     "Why'd You Only Call Me When You're High?|Snap Out of It|Knee Socks|I Wanna Be Yours",
     letters=(160, 60))
def glastonbury13(p: Pose) -> Image.Image:
    """A giant A and a giant M, made of light bulbs, in golden smoke, with white beams above."""
    im, h = _pyramid().copy(), Haze()
    gold = (255, 170, 70)
    second = look(p, 2)
    h.cloud(160, 80, 230, 120, gold, 0.34 + 0.12 * p.bass)
    for i in range(14):
        x = 10 + i * 23
        h.beam(x, 0, (160 - x) * 0.13 + 10 * math.sin(p.time * 0.5 + i * 0.7), (200, 220, 255), 0.42 + 0.2 * p.energy, 0.018, 90)
    level = 0.6 + 0.4 * p.kick if p.lit else 0.15
    h.lamps(_AM[::2], 9, gold, 0.24 * level)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    if second:                                                # Finsbury Park, 2014: the wave of the cover, in LED
        xs = np.arange(0, W + 1, 3)
        ys = 74 + 34 * np.interp(xs / W * 255, np.arange(256), p.wave) * np.sin(xs / W * math.pi) + 5 * np.sin(xs * 0.17 + p.time * 3) * np.exp(-((xs - 155) / 50) ** 2)
        pts = [(int(x), int(y)) for x, y in zip(xs, ys)]
        d.line(pts, (110, 80, 50), 4)
        d.line(pts, (255, 250, 236), 2)
    c = tuple(int(v * level) for v in (255, 226, 150))
    for x, y in _AM:
        d.rectangle((x - 0.5, y - 0.5, x + 0.5, y + 0.5), c)

    def people(d, im):
        drummer(d, p, Look(BROWN, "quiff", (60, 60, 80), shirt=None), 158, (70, 70, 90), (200, 200, 220), (220, 220, 230), (24, 20, 24))
        player(d, p, 54, Look(FAIR, "quiff", (70, 66, 80), (46, 44, 56), (220, 220, 230)), wood=(120, 40, 40), right=True)
        player(d, p, 108, Look(DARK, "quiff", (170, 170, 200), (120, 120, 150), (24, 22, 28), (36, 34, 46)), wood=(130, 30, 40), right=True, mic=True)
        player(d, p, 232, Look(DARK, "short", (60, 60, 84), (40, 40, 58), (20, 20, 26)), "bass", (210, 190, 150))
    im = lit(im, people, (0.42, 0.40, 0.95), (255, 190, 110))
    d = ImageDraw.Draw(im)
    monitors(d, c=(12, 9, 10))
    crowd(d, p, (8, 5, 5), (180, 116, 50))
    return im


@functools.cache
def _hall(k):
    im, d = canvas((16, 15, 16))
    cloth = drape([(214, 26, 34), (24, 176, 70)][k], 0.8)
    im.paste(Image.fromarray(cloth).crop((52, 22, 268, 66)), (52, 22))
    d.rectangle((52, 66, 268, 122), (22, 20, 22))
    for i in range(6):                                        # fins, each lower than the last
        for x, f in ((6 + i * 15, 1), (W - 7 - i * 15, -1)):
            top = 40 + i * 6 if f > 0 else 34 + i * 7
            a, b = sorted((x, x + 12 * f))
            d.rectangle((a, top, b, 122), (150, 138, 118))
            d.rectangle((a, top, a + 3, 122), (184, 172, 148))
            d.rectangle((b - 2, top, b, 122), (104, 94, 80))
    floor(d, (44, 38, 34), (110, 96, 76), (34, 29, 27))
    return im


def _hexagon(cx, cy, w, h):
    return [(cx - w, cy - h * 0.36), (cx, cy - h), (cx + w, cy - h * 0.36), (cx + w, cy + h * 0.36), (cx, cy + h), (cx - w, cy + h * 0.36)]


@gig("on tour 2018", AM, ("Tranquility Base Hotel & Casino", "Tranquility Base Hotel and Casino"),
     "Star Treatment|One Point Perspective|American Sports|Tranquility Base Hotel & Casino|Golden Trunks|"
     "Four Out of Five|The World's First Ever Monster Truck Front Flip|Science Fiction|She Looks Like Fun|Batphone|"
     "The Ultracheese|Anyways",
     singer=(118, 112), hexagon=(160, 48))
def sheffield18(p: Pose) -> Image.Image:
    """The hexagon that came down over the band, beige fins in steps, a curtain and the MONKEYS sign."""
    k = look(p, 2)
    im, h = _hall(k).copy(), Haze()
    warm = (255, 214, 160)
    d = ImageDraw.Draw(im)
    cy = 47 + round(9 * math.sin(p.time * 0.35))
    x0 = (W - text_width("MONKEYS", 2)) // 2                   # over the stage
    write(d, x0, 3, "MONKEYS", (255, 244, 214) if p.lit else (90, 70, 50), 2)
    h.lamps([(x0 + i * 15, 10) for i in range(7)], 14, warm, 0.3)
    v = 0.72 + 0.28 * p.kick
    outer, inner = _hexagon(160, cy, 76, 32), _hexagon(160, cy, 54, 19)
    d.polygon(outer, (34, 28, 28))
    h.lamps(_bulbs(outer + outer[:1], 13), 17, (255, 226, 200), 0.33 * v)
    for i, x in enumerate((20, 90, 230, 300)):
        h.beam(x, 0, (160 - x) * 0.1 + 6 * math.sin(p.time * 0.4 + i), warm, 0.22, 0.12)
    h.cloud(160, 118, 170, 34, warm, 0.28)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    glow = tuple(int(c * v) for c in (255, 246, 230))
    for ring, wide in ((outer, 4), (_hexagon(160, cy, 65, 26), 2), (inner, 3)):
        d.line(ring + ring[:2], glow, wide)
    for (ax, ay), (bx, by) in zip(outer, inner):
        d.line((ax, ay, bx, by), (90, 70, 66))
    d.polygon(_hexagon(160, cy, 50, 16), [(150, 20, 28), (18, 120, 50)][k])
    for y, c in ((118, (255, 220, 160)), (121, (120, 96, 66))):   # light in the steps
        d.line((96, y, 224, y), c)

    def people(d, im):
        drummer(d, p, Look(BROWN, "short", (120, 38, 36)), 166, (150, 70, 40), (226, 190, 120), (240, 226, 196), (50, 42, 38))
        keyboard(d, p, 82, Look(DARK, "short", (40, 74, 120), shirt=CREAM))
        player(d, p, 48, Look(BROWN, "beard", (60, 74, 70), (40, 52, 50), CREAM), wood=(190, 110, 50), right=True)
        player(d, p, 116, Look((50, 32, 26), "beard", (44, 70, 52), (30, 50, 38), (240, 220, 160)), "nothing", right=True, mic=True)
        player(d, p, 244, Look(DARK, "long", (60, 56, 76), (42, 40, 56), CREAM), "bass", (220, 180, 120))
    im = lit(im, people, (1.0, 0.95, 0.88), warm)
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (8, 7, 8), (170, 140, 100), arms=False)
    return im


@functools.cache
def _deco():
    im, d = canvas((18, 16, 18))
    for r, c in ((74, (120, 104, 84)), (66, (168, 148, 120)), (58, (206, 186, 152))):
        d.ellipse((220 - r, 66 - r, 220 + r, 66 + r), c)
    d.rectangle((140, 122, W, H), (18, 16, 18))
    for i, x in enumerate(range(0, 140, 12)):                 # ribs, of a beige that has light behind
        c = 66 + (i % 2) * 14
        d.rectangle((x, 84, x + 11, 122), (c + 26, c + 14, c))
    d.pieslice((-34, 84, 46, 164), 180, 360, (150, 132, 106))
    d.pieslice((-24, 94, 36, 154), 180, 360, (92, 80, 66))
    floor(d, (40, 36, 40), (220, 200, 164), (30, 27, 31))
    return im


@gig("emirates 2023", AM, "The Car",
     "There'd Better Be a Mirrorball|I Ain't Quite Where I Think I Am|Sculptures of Anything Goes|"
     "Jet Skis on the Moat|Body Paint|The Car|Big Ideas|Hello You|Mr Schwartz|Perfect Sense",
     singer=(118, 112), screen=(220, 66), mirrorball=(142, 40))
def emirates23(p: Pose) -> Image.Image:
    """An art deco TV set: a round screen in beige rings, boxes of lamps and, at its hour, the mirrorball."""
    im, h = _deco().copy(), Haze()
    k = look(p, 3)
    main = [(255, 176, 96), (70, 120, 255), (255, 150, 170)][k]
    d = ImageDraw.Draw(im)
    d.ellipse((168, 14, 272, 118), (10, 12, 18))
    if k == 0:
        for i, c in enumerate("MONKEYS"):                     # leaning, like the real one
            write(d, 220 - 48 + i * 14, 58 - i % 2, c, (255, 250, 240), 2)
    else:                                                     # the camera, in one color
        big = Image.new("RGB", (W, H), tuple(c // 5 for c in main))
        player(ImageDraw.Draw(big), p, 100, Look(BROWN, "long", (40, 40, 46), (26, 26, 32), (230, 230, 230), shades=True), wood=(150, 60, 50), right=True, mic=True)
        view = big.crop((76, 82, 128, 134)).resize((104, 104), 0).convert("L")
        a = np.asarray(view, np.float32)[..., None] / 255
        view = Image.fromarray(np.minimum(a * np.array(main) * 1.25, 255).astype(np.uint8))
        mask = Image.new("L", (104, 104))
        ImageDraw.Draw(mask).ellipse((0, 0, 103, 103), 255)
        im.paste(view, (168, 14), mask)
        for r in (40, 28):
            d.arc((220 - r, 66 - r, 220 + r, 66 + r), 200, 20, tuple(c // 2 for c in main))
    boxes = [(16 + i * 27, 24 + j * 14) for i in range(4) for j in range(4)]
    bulbs = [(x + 6 + b * 10, y + 4) for x, y in boxes for b in (0, 1)]
    on = [0.25 + 0.75 * float(p.bands[(i * 7) % 32]) for i in range(len(bulbs))]
    h.lamps([b for b, v in zip(bulbs, on) if v > 0.5], 11, (255, 190, 110) if k != 1 else (150, 190, 255), 0.6)
    h.cloud(220, 66, 104, 90, main, 0.28)
    h.beam(120, -4, 10 + 5 * math.sin(p.time * 0.5), (230, 236, 255), 0.4, 0.13)
    h.cloud(80, 100, 150, 60, main, 0.22)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for x, y in boxes:
        d.rectangle((x, y, x + 22, y + 9), None, (120, 112, 104))
    for (x, y), v in zip(bulbs, on):
        d.rectangle((x - 1, y - 1, x + 1, y + 1), tuple(int(c * v) for c in (255, 236, 190)))
    down = 20 + round(8 * math.sin(p.time * 0.3))
    d.line((142, 0, 142, down - 13), (70, 70, 78))
    ball(d, 142, down, 13, p)
    specks(im, p, (255, 246, 226), 46)

    def people(d, im):
        drummer(d, p, Look(BROWN, "short", (60, 60, 70)), 172, (120, 64, 40), (220, 196, 150), (240, 230, 206), (56, 48, 46))
        keyboard(d, p, 78, Look(DARK, "beard", (60, 60, 72), shirt=CREAM))
        player(d, p, 44, Look((120, 66, 40), "long", (44, 38, 38), (28, 24, 26), CREAM, (40, 40, 50)), wood=(40, 32, 34), right=True)
        player(d, p, 114, Look(BROWN, "long", (54, 56, 70), (36, 38, 50), (244, 242, 236), shades=True), wood=(156, 60, 40), right=True, mic=True)
        player(d, p, 250, Look(DARK, "short", (84, 60, 60), (58, 42, 44), CREAM), "bass", (230, 210, 170))
    im = lit(im, people, tuple(0.6 + 0.38 * c / 255 for c in main), (255, 236, 200))
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (8, 7, 9), main)
    return im


# ── The Last Shadow Puppets ────────────────────────────────────
TLSP = "the last shadow puppets"


@functools.cache
def _philharmonic():
    im, d = canvas((14, 12, 26))
    for i in range(4):                                        # the choir's steps, round the stage
        y = 58 + i * 15
        d.pieslice((-60 + i * 8, y - 22, W + 60 - i * 8, y + 150), 180, 360, [(46, 36, 52), (40, 30, 44), (54, 42, 56), (44, 34, 46)][i])
        d.arc((-60 + i * 8, y - 22, W + 60 - i * 8, y + 150), 180, 360, (96, 76, 88))
    floor(d, (176, 118, 66), (214, 156, 92), (150, 98, 54))
    return im


def _orchestra(d, p, y, places, seed):
    for i, x in enumerate(places):
        dress = [(30, 24, 32), (70, 24, 34), (24, 24, 36)][(i + seed) % 3]
        hair = [DARK, FAIR, BROWN, (170, 120, 70)][(i * 3 + seed) % 4]
        bow = 3 * math.sin(p.time * 4 + seed) * min(1, 0.3 + p.keys)
        yy = y + round(abs(x - 160) * 0.045)
        d.rectangle((x - 4, yy + 8, x + 4, yy + 19), dress)
        d.ellipse((x - 3, yy, x + 3, yy + 7), (214, 160, 122))
        d.pieslice((x - 4, yy - 2, x + 4, yy + 7), 170, 370, hair)
        d.ellipse((x, yy + 8, x + 5, yy + 12), (164, 84, 38))
        d.line((x + 1 + bow, yy + 4, x + 5 + bow, yy + 15), CREAM)
        d.line((x - 7, yy + 13, x - 7, yy + 22), (80, 76, 86))
        d.rectangle((x - 10, yy + 11, x - 5, yy + 15), (230, 226, 214))


@gig("liverpool 2008", TLSP, "The Age of the Understatement",
     "The Age of the Understatement|Standing Next to Me|Calm Like You|Separate and Ever Deadly|The Chamber|"
     "Only the Truth|My Mistakes Were Made for You|Black Plant|I Don't Like You Any More|I Don't Like You Anymore|"
     "In My Room|Meeting Place|The Meeting Place|The Time Has Come Again",
     singer=(104, 112), left=(84, 112), right=(244, 112), orchestra=(160, 64))
def liverpool08(p: Pose) -> Image.Image:
    """A concert hall: an orchestra of sixteen on the steps, a wooden floor, black suits and the name in blue."""
    im, h = _philharmonic().copy(), Haze()
    main = [(60, 90, 255), (255, 44, 40), (150, 70, 255)][look(p, 3)]
    h.cloud(160, 50, 230, 100, main, 0.42)
    for i, (x, a) in enumerate(((6, 52), (30, 34), (76, 12), (244, -12), (292, -34), (314, -52))):
        h.beam(x, 2 if 40 < x < 280 else 22, a + 5 * math.sin(p.time * 0.5 + i), (214, 226, 255), 0.42 + 0.16 * p.kick, 0.075, 150)
    im = h.over(im, p.glow)

    def orchestra(d, im):
        _orchestra(d, p, 52, range(48, 290, 32), 0)
        _orchestra(d, p, 74, (30, 62, 94, 126, 212, 242, 272, 302), 1)
    im = lit(im, orchestra, tuple(0.45 + 0.5 * c / 255 for c in main), main)
    d = ImageDraw.Draw(im)
    text = "THE LAST SHADOW PUPPETS"
    x = (W - text_width(text)) // 2
    g = Haze()
    g.lamps([(x + i * 8, 28) for i in range(20)], 13, (60, 120, 255), 0.3 + 0.3 * p.kick)
    im = g.over(im)
    write(ImageDraw.Draw(im), x, 24, text, (190, 220, 255) if p.lit else (40, 60, 120))

    def people(d, im):
        drummer(d, p, Look(BROWN, "mop", (230, 226, 220), shirt=None), 172, (210, 206, 200), (226, 226, 226), (244, 240, 230), (92, 70, 60))
        shadow = (120, 78, 44)
        suit = Look(BROWN, "mop", (36, 34, 42), (22, 20, 28), (240, 238, 234), tie=(18, 16, 22))
        player(d, p, 78, replace(suit, hair=DARK), wood=(60, 30, 26), right=True, mic=True, shadow=shadow)
        player(d, p, 128, replace(suit, top=(52, 48, 56), dark=(34, 32, 40), shirt=(22, 20, 26), tie=None), wood=(206, 130, 60), mic=True, shadow=shadow)
        player(d, p, 248, replace(suit, top=(44, 42, 54)), "bass", (150, 60, 40), shadow=shadow)
    im = lit(im, people, (0.95, 0.93, 1.0), (214, 226, 255))
    d = ImageDraw.Draw(im)
    monitors(d, (52, 104, 156, 214))
    crowd(d, p, (8, 7, 14), main, arms=False)
    return im


@functools.cache
def _drapes(k):
    a = drape([(226, 112, 46), (206, 74, 60)][k], 0.2)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)
    for f in (1, -1):                                         # white cloth from the dome
        for i in range(5):
            x = 160 + f * (26 + i * 34)
            d.polygon([(160 + f * 4 * i, -4), (160 + f * (4 * i + 5), -4), (x + 12 * f, 26 + i * 7), (x - 8 * f, 22 + i * 6)], (236, 226, 214) if i % 2 else (212, 200, 190))
    floor(d, (72, 52, 48), (150, 104, 74), (58, 41, 40))
    return im


@gig("alexandra palace 2016", TLSP, "Everything You've Come to Expect",
     "Aviation|Miracle Aligner|Dracula Teeth|Everything You've Come to Expect|The Element of Surprise|Bad Habits|"
     "Sweet Dreams, TN|Used to Be My Girl|She Does the Woods|Pattern|The Dream Synopsis|Les Cactus|"
     "Is This What You Wanted|Totally Wired|This Is Your Life",
     singer=(108, 112), left=(88, 112), right=(262, 108), mirrorball=(160, 44))
def allypally16(p: Pose) -> Image.Image:
    """An orange curtain, white cloth from the ceiling, film lamps, a string quartet, a mirrorball and pink confetti."""
    k = look(p, 2)
    im, h = _drapes(k).copy(), Haze()
    lamps = [(x + dx * 7, 82 + r * 8) for x in (22, 108, 210, 284) for dx in (0, 1) for r in range(3)]
    warm = (255, 214, 140)
    h.cloud(160, 96, 200, 60, [(255, 170, 60), (255, 90, 110)][k], 0.3 + 0.1 * p.kick)
    h.lamps(lamps, 13, warm, 0.35 + 0.35 * p.kick)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for x in (22, 108, 210, 284):
        d.line((x + 3, 104, x + 3, 124), (40, 34, 36), 2)
        d.rectangle((x - 5, 77, x + 12, 103), (30, 26, 28))
    for i, (x, y) in enumerate(lamps):
        par(d, x, y, 3, warm, 0.55 + 0.45 * float(p.bands[i % 32]))
    d.line((160, 0, 160, 14), (90, 80, 80))
    ball(d, 160, 30, 16, p, (120, 90, 90), (255, 240, 226))
    specks(im, p, (255, 236, 206), 50)

    def people(d, im):
        strings(d, p, (244, 262, 280, 298), 90, (30, 26, 34), BROWN)
        drummer(d, p, Look(DARK, "short", (60, 40, 60), shirt=CREAM), 176, (150, 60, 44), (236, 214, 170), (246, 236, 214), (62, 44, 42))
        shadow = (50, 34, 34)
        player(d, p, 80, Look(DARK, "short", (150, 186, 220), (108, 142, 178), (244, 244, 240)), wood=(40, 30, 32), right=True, mic=True, shadow=shadow)
        player(d, p, 130, Look(DARK, "quiff", (238, 160, 160), (196, 116, 120), (24, 20, 26), (46, 54, 46)), "nothing", mic=True, shadow=shadow)
        player(d, p, 226, Look(BROWN, "beard", (214, 190, 150), (170, 148, 114), CREAM, (70, 56, 50)), "bass", (120, 50, 34), shadow=shadow)
    im = lit(im, people, (1.0, 0.94, 0.9), warm)
    d = ImageDraw.Draw(im)
    for i in range(70):
        y = (i * 53 + p.time * (12 + i % 4 * 5)) % 160
        x = (i * 71 + 7 * math.sin(p.time * 1.5 + i)) % W
        if i % 3 or p.kick > 0.3:
            d.rectangle((x, y, x + 1, y + (i + int(p.time * 4)) % 2), ((255, 150, 190), (255, 196, 214), (240, 110, 160))[i % 3])
    monitors(d, (58, 106, 156, 206))
    crowd(d, p, (18, 9, 12), (230, 130, 90))
    return im


# ── The Strokes ────────────────────────────────────────────────
STROKES = "the strokes"
JEANS = (54, 66, 96)


def strokes(d, p, julian, nick, albert, nikolai, shadow, at=(44, 104, 226, 272), wood=((210, 130, 50), (240, 236, 226), (60, 40, 40))):
    player(d, p, at[0], nick, wood=wood[0], right=True, shadow=shadow)
    player(d, p, at[2], albert, wood=wood[1], shadow=shadow)
    player(d, p, at[3], nikolai, "bass", wood[2], shadow=shadow)
    player(d, p, at[1], julian, "nothing", right=True, mic=True, shadow=shadow)


@gig("mtv 2002", STROKES, "Is This It",
     "Is This It|The Modern Age|Soma|Barely Legal|Someday|Alone, Together|Last Nite|Hard to Explain|"
     "New York City Cops|When It Started|Trying Your Luck|Take It or Leave It",
     right=(246, 116))
def mtv02(p: Pose) -> Image.Image:
    """In the middle of the crowd, on a square floor of white light, with orange all around."""
    im = sky([(0, (120, 34, 20)), (50, (226, 88, 44)), (96, (190, 60, 36)), (130, (60, 18, 20))])
    d = ImageDraw.Draw(im)
    if look(p, 2):
        im = Image.fromarray((np.asarray(im) * np.array((0.45, 0.38, 0.5))).astype(np.uint8))
        d = ImageDraw.Draw(im)
    for row, (y, c) in enumerate(((66, (92, 28, 24)), (78, (58, 18, 20)), (90, (30, 10, 14)))):      # people behind, too
        for i in range(30):
            x = i * 11 + row * 5 - 4
            up = y + (i * 7 + row * 3) % 5 - round(2 * p.kick * ((i + row) % 3 == 0))
            d.ellipse((x - 4, up, x + 4, up + 9), c)
            d.rectangle((x - 6, up + 9, x + 6, 124), c)
    v = 0.82 + 0.18 * p.kick
    white = tuple(int(c * v) for c in (255, 246, 232))
    d.polygon([(52, 104), (268, 104), (326, 164), (-6, 164)], (196, 44, 34))
    d.polygon([(60, 107), (260, 107), (308, 158), (12, 158)], white)
    for i in range(1, 5):
        d.line((60 + i * 40, 107, 12 + i * 59.2, 158), tuple(int(c * 0.93) for c in white))
    for y in (118, 134):
        t = (y - 107) / 51
        d.line((60 - 48 * t, y, 260 + 48 * t, y), tuple(int(c * 0.93) for c in white))
    h = Haze()
    h.cloud(160, 118, 190, 60, (255, 236, 214), 0.42 * v)
    im = h.over(im, p.glow)

    def people(d, im):
        layer = Image.new("RGBA", (W, H))
        drummer(ImageDraw.Draw(layer), p, Look(DARK, "curly", (150, 40, 40), shirt=None), 166, (30, 28, 32), (220, 220, 220), (236, 230, 220))
        px = layer.load()
        for y in range(112, 125):                             # on the floor: no riser
            for x in range(126, 206):
                if px[x, y][:3] in ((62, 28, 26), GOLD, (220, 220, 220)) and not 150 < x < 183:
                    px[x, y] = (0, 0, 0, 0)
        im.paste(layer, (0, 2), layer)
        for x in (112, 204):
            amp(d, x, 100, 22, 20, (24, 20, 22), (70, 62, 58))
        strokes(d, p, Look(BROWN, "mop", (40, 38, 46), (26, 24, 30), (206, 190, 150), (34, 34, 44)),
                Look(DARK, "mop", (34, 32, 38), (22, 20, 26), (226, 222, 214), tie=(150, 30, 34)),
                Look(DARK, "curly", (62, 54, 50), (42, 36, 34), (240, 236, 226), tie=(24, 22, 28)),
                Look(BROWN, "short", (44, 44, 56), (30, 30, 40), None), (206, 192, 178), (62, 112, 226, 266))
    im = lit(im, people, (0.82, 0.76, 0.74), (255, 170, 110))
    d = ImageDraw.Draw(im)
    crowd(d, p, (16, 6, 9), (240, 110, 60), y=163)
    return im


def _claw(d, p, color, power):
    """The rig that hung over them: arms that open and close."""
    lamps = []
    open_ = 0.12 * math.sin(p.time * 0.5) + 0.05 * p.kick
    d.ellipse((132, -14, 188, 14), (44, 42, 50), (92, 90, 100))
    for i, a in enumerate((-1.25, -0.8, -0.35, 0.35, 0.8, 1.25)):
        a += open_ * (1 if a > 0 else -1)
        x, y = 160 + 18 * math.sin(a), 8
        pts = [(x, y), (160 + 104 * math.sin(a), 18 + 10 * math.cos(a)), (160 + 118 * math.sin(a), 48 + 14 * math.cos(a))]
        d.line(pts, (62, 60, 70), 5, joint="curve")
        d.line(pts, (104, 102, 114), 1)
        tx, ty = pts[-1]
        d.polygon([(tx - 4, ty - 2), (tx + 4, ty - 2), (tx - 3 * math.sin(a), ty + 12)], (84, 82, 94))
        for t in (0.35, 0.75):
            lamps.append((pts[0][0] + (pts[1][0] - pts[0][0]) * t, pts[0][1] + (pts[1][1] - pts[0][1]) * t + 4))
        lamps.append((tx, ty))
    for x, y in lamps:
        par(d, int(x), int(y), 3, color, power)
    return lamps


@functools.cache
def _msg():
    im, d = canvas((14, 8, 12))
    a = (drape((60, 14, 20), 0.3))
    im.paste(Image.fromarray(a).crop((0, 0, W, 122)), (0, 0))
    floor(d, (40, 24, 28), (96, 50, 46), (30, 18, 22))
    for x in (64, 210):
        amp(d, x, 97, 28, 26)
    return im


@gig("new york 2003", STROKES, "Room on Fire",
     "What Ever Happened?|Whatever Happened|Reptilia|Automatic Stop|12:51|You Talk Way Too Much|"
     "Between Love & Hate|Meet Me in the Bathroom|Under Control|The Way It Is|The End Has No End|I Can't Win",
     drums=(164, 84), claw=(160, 46))
def newyork03(p: Pose) -> Image.Image:
    """The drums very high and, over the band, a rig of lights like the claw of an iron giant."""
    im, h = _msg().copy(), Haze()
    main, second = [((255, 40, 30), (255, 190, 110)), ((255, 130, 30), (255, 230, 170)), ((60, 90, 255), (255, 60, 50))][look(p, 3)]
    d = ImageDraw.Draw(im)
    lamps = _claw(d, p, second, 0.55 + 0.45 * p.kick)
    h.lamps(lamps, 13, second, 0.4 + 0.4 * p.kick)
    for i, (x, y) in enumerate(lamps[2::3]):
        h.beam(int(x), int(y), (160 - x) * 0.3 + 6 * math.sin(p.time * 0.6 + i), main, 0.42, 0.12)
    h.cloud(160, 96, 200, 80, main, 0.42 + 0.12 * p.bass)
    im = h.over(im, p.glow)

    def people(d, im):
        d.rectangle((120, 96, 208, 124), (34, 30, 36))
        for x in range(124, 206, 12):
            d.rectangle((x, 100, x + 8, 120), (48, 42, 50))
        d.line((120, 96, 208, 96), (200, 190, 180))
        raised(im, p, Look(DARK, "curly", (226, 220, 206), shirt=None), 17, cx=164, shell=(40, 36, 42), trim=(214, 210, 206), skin=(236, 230, 220))
        strokes(d, p, Look(BROWN, "mop", (62, 70, 60), (42, 48, 42), (220, 206, 180), JEANS),
                Look(DARK, "mop", (40, 38, 46), (26, 24, 30), (232, 228, 220), (40, 42, 58), tie=(140, 28, 34)),
                Look(DARK, "curly", (150, 120, 84), (112, 88, 60), (240, 236, 226)),
                Look(BROWN, "short", (180, 176, 170), (130, 126, 122), None, (44, 46, 60)), (24, 14, 18))
    im = lit(im, people, tuple(0.62 + 0.36 * c / 255 for c in main), second)
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (10, 5, 8), main)
    return im


@functools.cache
def _tour06():
    im, d = canvas((16, 14, 10))
    for x in (56, 160, 264):                                  # three-sided towers
        for y in range(0, 122, 8):
            d.line((x - 6, y, x + 6, y + 8), (56, 52, 44))
            d.line((x + 6, y, x - 6, y + 8), (56, 52, 44))
        d.line((x - 6, 0, x - 6, 122), (76, 70, 58))
        d.line((x + 6, 0, x + 6, 122), (76, 70, 58))
    floor(d, (46, 38, 28), (110, 96, 54), (36, 29, 22))
    for x in (12, 78, 214, 284):
        amp(d, x, 97, 24, 26)
    return im


@gig("on tour 2006", STROKES, "First Impressions of Earth",
     "You Only Live Once|Juicebox|Heart in a Cage|Razorblade|On the Other Side|Vision of Division|Ask Me Anything|"
     "Electricityscape|Killing Lies|Fear of Sleep|15 Minutes|Ize of the World|Evening Sun|Red Light",
     drums=(164, 80), lights=(160, 46))
def tour06(p: Pose) -> Image.Image:
    """The drums on a tower of planks, acid yellow against magenta, and bars of LED on the trusses."""
    im, h = _tour06().copy(), Haze()
    main, second = [((236, 220, 40), (240, 40, 190)), ((255, 60, 40), (255, 210, 60)), ((60, 220, 120), (90, 80, 255))][look(p, 3)]
    for i, x in enumerate((30, 84, 130, 186, 236, 290)):
        h.beam(x, -6, (x - 160) * 0.05 + 9 * math.sin(p.time * 0.55 + i * 1.7), main if i % 2 == 0 else second, 0.55 + 0.15 * p.kick, 0.15)
    h.cloud(164, 78, 90, 70, main, 0.5)
    h.cloud(270, 60, 110, 80, second, 0.3)
    bars = [(x, y) for x in (56, 160, 264) for y in range(20, 74, 6)]
    h.lamps(bars, 10, second, 0.2 + 0.25 * p.bass)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for i, (x, y) in enumerate(bars):
        v = 0.3 + 0.7 * float(p.bands[(i * 3 + p.beats) % 32])
        for dx in (-3, 0, 3):
            d.line((x + dx, y, x + dx, y + 4), tuple(int(c * v + 60 * v) if c * v + 60 * v < 255 else 255 for c in second))

    def people(d, im):
        d.rectangle((124, 92, 206, 124), (104, 78, 44))
        for y in range(94, 124, 6):
            d.rectangle((124, y, 206, y + 3), (166, 130, 72))
            d.line((124, y + 4, 206, y + 4), (60, 44, 28))
        raised(im, p, Look(DARK, "curly", (220, 206, 160), shirt=None), 21, cx=164, shell=(60, 56, 50), trim=(230, 224, 200), skin=(240, 232, 206))
        strokes(d, p, Look(DARK, "long", (50, 42, 46), (32, 28, 32), (90, 40, 44), (40, 42, 58)),
                Look(FAIR, "long", (56, 50, 50), (38, 34, 34), (226, 220, 206), (46, 50, 68)),
                Look((130, 86, 50), "curly", (70, 50, 46), (48, 34, 34), (220, 196, 150), (60, 54, 60)),
                Look(BROWN, "short", (50, 54, 70), (34, 38, 50), None), (28, 22, 18), wood=((190, 120, 50), (226, 176, 90), (60, 40, 40)))
    im = lit(im, people, tuple(0.6 + 0.4 * c / 255 for c in main), main)
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (8, 7, 8), second)
    return im


@functools.cache
def _paleo():
    im, d = canvas((6, 8, 28))
    truss(d, 0, 2, W, (30, 34, 70))
    floor(d, (16, 18, 48), (40, 48, 110), (12, 13, 38))
    for x in (74, 226):
        amp(d, x, 97, 22, 26, (10, 12, 30), (26, 30, 66))
    return im


@gig("paleo 2011", STROKES, "Angles",
     "Machu Picchu|Under Cover of Darkness|Two Kinds of Happiness|You're So Right|Taken for a Fool|Games|"
     "Call Me Back|Gratisfaction|Metabolism|Life Is Simple in the Moonlight",
     screens=(160, 62))
def paleo11(p: Pose) -> Image.Image:
    """Everybody in the dark against flat screens of pure color, with grids of red points between them."""
    im, h = _paleo().copy(), Haze()
    colors = [((40, 50, 255), (255, 110, 210)), ((255, 110, 210), (40, 50, 255)), ((60, 200, 255), (255, 50, 60))][look(p, 3)]
    d = ImageDraw.Draw(im)
    panels = ((8, 60), (132, 196), (260, 312))
    for i, (x0, x1) in enumerate(panels):
        c = colors[i % 2]
        for y in range(16, 112, 4):                           # LED, with few and fat pixels
            for x in range(x0, x1, 4):
                n = math.sin(x * 0.09 + p.time * 1.6 + i) + math.sin(y * 0.13 - p.time * 1.1) + math.sin((x + y) * 0.06 + p.time)
                v = 0.62 + 0.13 * round(n) + 0.12 * p.kick
                d.rectangle((x, y, x + 2, y + 2), tuple(min(255, int(k * v)) for k in c))
        h.cloud((x0 + x1) // 2, 64, 62, 74, c, 0.34)
    dots = [(x, y) for x0 in (68, 204) for x in range(x0, x0 + 58, 7) for y in range(20, 92, 7)]
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for i, (x, y) in enumerate(dots):
        v = float(p.bands[(x // 7) % 32])
        hot = (92 - y) / 72 < 0.25 + v
        d.rectangle((x, y, x + 1, y + 1), (255, 56, 50) if hot else (110, 20, 40))

    def people(d, im):
        drummer(d, p, Look(BROWN, "curly", (120, 120, 140), shirt=None), 164, (90, 90, 120), (190, 190, 220), (200, 200, 220), (16, 18, 46))
        strokes(d, p, Look(DARK, "mop", (44, 42, 54), (28, 26, 36), (24, 22, 30), (40, 40, 56), shades=True),
                Look(DARK, "curly", (60, 60, 80), (42, 42, 58), (160, 160, 180), (40, 42, 60)),
                Look(DARK, "short", (190, 190, 210), (140, 140, 160), None, (50, 50, 74)),
                Look(BROWN, "mop", (50, 50, 74), (34, 34, 54), None, (36, 36, 54)), (8, 9, 26))
    im = lit(im, people, tuple(0.34 + 0.4 * c / 255 for c in colors[0]), colors[1])
    d = ImageDraw.Draw(im)
    monitors(d, c=(8, 9, 20))
    crowd(d, p, (4, 5, 14), colors[0])
    return im


_ROWS = [(24 + i * 13 + (r % 2) * 6, 62 + r * 10) for r in range(4) for i in range(21)]


@functools.cache
def _govball():
    im, d = canvas((10, 7, 10))
    truss(d, 10, 4, 310)
    for x in (66, 160, 254):
        d.polygon([(x - 8, 0), (x + 8, 0), (x + 5, 26), (x - 5, 26)], (70, 58, 50))
    floor(d, (34, 28, 32), (80, 62, 66), (26, 21, 25))
    return im


@gig("governors ball 2014", STROKES, "Comedown Machine",
     "Tap Out|All the Time|One Way Trigger|Welcome to Japan|80's Comedown Machine|80s Comedown Machine|50/50|50 50|"
     "Slow Animals|Partners in Crime|Chances|Happy Ending|Call It Fate, Call It Karma|Call It Fate Call It Karma",
     lamps=(160, 78))
def newyork14(p: Pose) -> Image.Image:
    """Rows and rows of red lamps, white amplifiers, a yellow lightning bolt and that Hawaiian shirt."""
    im, h = _govball().copy(), Haze()
    red = (255, 40, 34)
    second = [(255, 40, 34), (90, 230, 210)][look(p, 2)]
    on = []
    for i, (x, y) in enumerate(_ROWS):
        row = i // 21
        v = (0.75 + 0.25 * p.kick) if row == 0 else max(0.0, 1.5 * float(p.bands[(i * 5) % 32]) - 0.2 * row - 0.2)
        on.append(min(1.0, v))
    h.lamps([b for b, v in zip(_ROWS, on) if v > 0.4], 12, red, 0.42)
    for i, x in enumerate(range(24, 312, 34)):
        h.beam(x, 6, (x - 160) * -0.06 + 14 * math.sin(p.time * 0.5) + 4 * (i % 2), second if i % 2 else red, 0.4 + 0.18 * p.energy, 0.05)
    h.cloud(160, 84, 190, 56, red, 0.3 + 0.14 * p.kick)
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for (x, y), v in zip(_ROWS, on):
        par(d, x, y, 4, red, v, (150, 140, 144))

    def people(d, im):
        for x in (62, 206):
            for dx in (0, 23):
                amp(d, x + dx, 98, 21, 12, (226, 222, 214), (196, 190, 182))
                amp(d, x + dx, 110, 21, 14, (232, 230, 224), (210, 206, 198))
        bolt(d, 22, 98, (240, 236, 40), 1.4)
        drummer(d, p, Look(DARK, "curly", (170, 170, 176), shirt=None), 164, (60, 130, 140), (226, 226, 226), (226, 220, 206), (30, 25, 29))
        player(d, p, 104, Look(DARK, "mop", (60, 160, 214), (34, 110, 170), (226, 170, 60), (150, 170, 200)), "nothing", right=True, mic=True, shadow=(20, 16, 20))
        for x, y, c in ((99, 104, (226, 70, 60)), (107, 110, (240, 190, 70)), (100, 115, (240, 230, 210)), (108, 119, (226, 70, 60))):
            d.rectangle((x + round(2.2 * math.sin(TAU * p.sway + 104)), y, x + 2 + round(2.2 * math.sin(TAU * p.sway + 104)), y + 1), c)
        player(d, p, 44, Look(DARK, "long", (232, 228, 220), (180, 176, 170), None, (60, 62, 80)), wood=(226, 130, 50), right=True, shadow=(20, 16, 20))
        player(d, p, 228, Look(DARK, "short", (226, 222, 214), (176, 172, 166), None, (34, 34, 44)), wood=(240, 238, 230), shadow=(20, 16, 20))
        player(d, p, 272, Look(BROWN, "mop", (54, 60, 66), (36, 42, 48), (240, 210, 60), (40, 42, 56), shades=True), "bass", (60, 44, 40), shadow=(20, 16, 20))
    im = lit(im, people, (1.0, 0.86, 0.86), (255, 90, 76))
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (10, 5, 8), (255, 60, 50))
    return im


@functools.cache
def _roundhouse():
    im = Image.fromarray(drape((70, 40, 120), 0.34))
    d = ImageDraw.Draw(im)
    truss(d, 0, 12, W, (110, 104, 130))
    truss(d, 0, 22, W, (84, 78, 104))
    floor(d, (40, 34, 54), (92, 80, 124), (31, 26, 43))
    return im


@gig("roundhouse 2020", STROKES, "The New Abnormal",
     "The Adults Are Talking|Selfless|Brooklyn Bridge to Chorus|Bad Decisions|Eternal Summer|At the Door|"
     "Why Are Sundays So Depressing|Not the Same Anymore|Ode to the Mets",
     lamps=(160, 50))
def roundhouse20(p: Pose) -> Image.Image:
    """A low truss full of lamps, violet curtains, green and white beams, and bolts on the amplifiers."""
    im, h = _roundhouse().copy(), Haze()
    a, b = [((150, 90, 255), (240, 240, 255)), ((130, 240, 70), (170, 110, 255)), ((80, 110, 255), (255, 120, 200))][look(p, 3)]
    d = ImageDraw.Draw(im)
    lamps = [(16 + i * 24, 30) for i in range(13)]
    for i, (x, y) in enumerate(lamps):
        c = a if i % 2 else b
        d.rectangle((x - 3, y - 5, x + 3, y), (30, 28, 36))
        par(d, x, y, 3, c, 0.6 + 0.4 * p.kick)
        h.beam(x, y, (x - 160) * 0.1 + 16 * math.sin(p.time * 0.45 + (i % 3)), c, 0.36 + 0.15 * p.energy, 0.085)
    h.lamps(lamps, 12, b, 0.45)
    h.lamps([(62, 116), (258, 116)], 34, (240, 244, 255), 0.35 + 0.5 * p.kick)
    h.cloud(160, 70, 220, 90, a, 0.3)
    im = h.over(im, p.glow)

    def people(d, im):
        for x in (60, 86, 208, 234):
            amp(d, x, 96, 24, 28, (34, 32, 38), (60, 56, 66))
        for x in (68, 242):
            bolt(d, x, 103, (214, 236, 80), 1.0)
        drummer(d, p, Look(DARK, "curly", (60, 60, 70), shirt=None), 164, (70, 66, 80), (220, 220, 230), (230, 228, 230), (34, 30, 44))
        strokes(d, p, Look(DARK, "quiff", (96, 34, 48), (64, 22, 34), (226, 222, 220), (28, 26, 32), coat=True, shades=True),
                Look(DARK, "long", (44, 40, 48), (28, 26, 32), None, (40, 40, 52)),
                Look(DARK, "curly", (236, 232, 224), (186, 182, 176), None, (170, 150, 60)),
                Look(FAIR, "mop", (40, 38, 46), (26, 25, 31), CREAM, (40, 40, 52)), (22, 18, 30), wood=((170, 90, 40), (214, 226, 200), (60, 40, 40)))
    im = lit(im, people, tuple(0.62 + 0.36 * c / 255 for c in a), b)
    d = ImageDraw.Draw(im)
    monitors(d)
    crowd(d, p, (9, 7, 14), a)
    return im


def _tower(x, f):
    """One of the zigzag towers: its edges, and where its lamps go. f: which way it bends."""
    ys = (125, 101, 78, 54)
    xs = [x, x + 8 * f, x, x + 8 * f]
    left, right = ([(a + side, y) for a, y in zip(xs, ys)] for side in (-7, 7))
    lamps = [(xs[k] + (xs[k + 1] - xs[k]) * t, ys[k] + (ys[k + 1] - ys[k]) * t) for k in range(3) for t in (0.18, 0.5, 0.82)]
    return left, right, lamps


_TOWERS = [_tower(x, 1) for x in (12, 34, 56)] + [_tower(x, -1) for x in (308, 286, 264)]
_HUNG = [(x, y) for x in range(80, 242, 20) for y in range(16, 90, 14)]       # small lamps behind them, in columns
_STEPS = ((110, 118, 204), (114, 106, 214), (118, 92, 226), (122, 78, 240))
_RED, _GREEN, _BLUE, _CYAN, _WHITE = (255, 40, 50), (90, 255, 90), (50, 90, 255), (60, 240, 255), (255, 236, 220)
_TOUR = (                                                     # smoke, lamps of the towers, neon, hung lamps, lasers
    ((230, 40, 90), (_GREEN, _RED, (90, 130, 255)), (_CYAN, (190, 255, 60), _BLUE, _RED), ((255, 60, 60), (255, 220, 60), (120, 70, 255)), None),
    ((255, 130, 20), ((255, 190, 110),) * 3, ((255, 200, 200),) * 4, ((255, 170, 50),), None),
    ((20, 80, 230), ((130, 230, 255),) * 3, (_CYAN,) * 4, ((170, 40, 255), (60, 120, 255)), (190, 60, 255)),
    ((230, 20, 30), ((255, 110, 80),) * 3, (_RED,) * 4, ((70, 60, 255),), _RED),
    ((255, 150, 60), ((60, 255, 220),) * 3, ((40, 240, 200),) * 4, (_WHITE, (255, 170, 80)), None),
)


def overcoat(d, p, x, look, trim=(66, 62, 74)):
    """Over a singer already drawn: a loose coat, nearly to the ankles, collar up, and dark gloves."""
    sway = TAU * p.sway + x
    X_, y = x + round(2.2 * math.sin(sway)), 88 + round(p.kick * 0.9)
    lag = round(2.4 * math.sin(sway - 0.9))                    # the hem arrives late
    hem = 143
    d.polygon([(X_ - 9, y + 13), (X_ + 9, y + 13), (X_ + 9, y + 30), (X_ + 13 + lag, hem), (X_ - 13 + lag, hem), (X_ - 9, y + 30)], look.top)
    d.polygon([(X_ + 1, y + 34), (X_ + 5 + lag, hem), (X_ + lag, hem)], look.legs)          # open below
    d.line([(X_, y + 20), (X_ + 1, y + 34), (X_ + lag, hem)], trim)
    for a, b in ((-5, -8), (7, 10)):                          # folds
        d.line([(X_ + a, y + 32), (X_ + b + lag, hem - 1)], look.dark)
    d.polygon([(X_ - 3, y + 13), (X_ + 3, y + 13), (X_, y + 20)], look.shirt)
    d.polygon([(X_ - 7, y + 8), (X_ - 2, y + 13), (X_ - 1, y + 20), (X_ - 7, y + 14)], trim)
    d.polygon([(X_ + 6, y + 9), (X_ + 2, y + 13), (X_ + 1, y + 20), (X_ + 7, y + 14)], trim)
    d.line((x + 9, 149, X_ + 8, y + 9), (150, 140, 130))       # the stand is in front
    d.rectangle((X_ + 6, y + 7, X_ + 8, y + 9), (70, 66, 70))
    glove = (92, 86, 98)
    limb(d, [(X_ + 8, y + 15), (X_ + 14, y + 23), (X_ + 8, y + 14)], look.top, 5)
    d.rectangle((X_ + 6, y + 10, X_ + 9, y + 13), glove)
    away = round(3 * p.energy + 2 * p.kick)
    limb(d, [(X_ - 8, y + 15), (X_ - 13, y + 25), (X_ - 10 - away, y + 34 - away)], look.dark, 5)
    d.rectangle((X_ - 11 - away, y + 33 - away, X_ - 8 - away, y + 36 - away), glove)


@gig("on tour 2026", STROKES, "Reality Awaits",
     "Psycho Shit|Dine N'Dash|Lonely in the Future|Falling Out of Love|Going to Babble On|Going Shopping|"
     "Liar's Remorse|The Fruits of Conquest|Tyrants of the Mellow Moon",
     singer=(218, 110), left=(80, 114), right=(262, 108), towers=(52, 84), lamps=(160, 50))
def tour26(p: Pose) -> Image.Image:
    """Zigzag towers with neon edges, steps of neon, little lamps hung in columns and, at the sides, tall screens."""
    smoke, lamp, neon, hung, laser = _TOUR[look(p, len(_TOUR))]
    im, d = canvas(tuple(c // 14 for c in smoke))
    truss(d, 0, 0, W, (46, 42, 50))
    floor(d, (24, 21, 28), (50, 46, 56), (18, 16, 22), 124)
    big = Image.new("RGB", (W, H), (255, 255, 255))           # the camera on the singer, burnt to two colors
    singer = Look(DARK, "mop", (60, 60, 60), (40, 40, 40), (90, 90, 90), (40, 40, 40), shades=True)
    player(ImageDraw.Draw(big), p, 114, singer, "nothing", right=True, mic=True, shadow=(255, 255, 255))
    overcoat(ImageDraw.Draw(big), p, 114, singer)
    view = np.asarray(big.crop((103, 85, 125, 117)).resize((32, 46), 0).convert("L"))
    tone = np.select([view > 230, view > 105], [0.62 + 0.2 * p.kick, 0.42], 0.1)[..., None]
    lines = 0.8 + 0.2 * ((np.arange(46) + int(p.time * 20)) % 3 > 0)[:, None, None]         # like a tape
    shown = Image.fromarray((np.array(neon[0], np.float32) * tone * lines).astype(np.uint8))
    for x in (3, 285):
        im.paste(shown, (x, 3))
        d.rectangle((x - 1, 2, x + 32, 49), None, (30, 28, 34))

    h = Haze()
    level = 0.4 + 0.6 * p.kick
    h.cloud(160, 84, 230, 100, smoke, 0.34 + 0.12 * p.bass)
    for i, (x, y) in enumerate(_HUNG):                        # each with a little light under it
        if (i // 6 + i % 6) % 2 == 0:
            h.beam(x, y, (160 - x) * 0.2 + 12 * math.sin(p.time * 0.5), hung[(i // 6 + i) % len(hung)], 0.26 + 0.34 * float(p.bands[i % 32]), 0.2, 44)
    for i, x in enumerate((100, 140, 180, 220)):
        h.beam(x, 4, (160 - x) * 0.1 + 12 * math.sin(p.time * 0.6 + i), hung[i % len(hung)], 0.22 + 0.2 * p.energy, 0.09)
    power = [min(1.0, level * (0.7 + 0.6 * float(p.bands[i * 5]))) for i in range(6)]
    for i, (_, _, ls) in enumerate(_TOWERS):
        h.lamps(ls, 15, lamp[i % 3], 0.3 * power[i])
    im = h.over(im, p.glow)
    d = ImageDraw.Draw(im)
    for i, (x, y) in enumerate(_HUNG):
        c = hung[(i // 6 + i) % len(hung)]
        d.rectangle((x - 1, y - 1, x + 2, y + 1), tuple(int(v * 0.4 + 150 * float(p.bands[i % 32])) for v in c))
        d.line((x, y, x + 1, y), _WHITE)
    if laser and p.lit:
        for i in range(8):
            x = 160 + (i - 3.5) * 16
            d.line((x, 124, x + 150 * math.tan(0.13 * (i - 3.5) + 0.3 * math.sin(p.time * 0.5)), 0), laser)
    for i, (left, right, ls) in enumerate(_TOWERS):
        d.polygon(left + right[::-1], (18, 16, 22))
        c = lamp[i % 3]
        for x, y in ls:
            for side in (-3, 3):
                d.rectangle((x + side - 1.5, y - 2, x + side + 1.5, y + 2), tuple(int(v * (0.35 + 0.65 * power[i])) for v in c))
                if power[i] > 0.6:
                    d.rectangle((x + side - 0.5, y - 1, x + side + 0.5, y + 1), tuple((v + 510) // 3 for v in c))
        edge = neon[i % 3] if p.lit else (50, 44, 54)
        d.line(left, edge)
        d.line(right, neon[(i + 1) % 3] if p.lit else edge)

    def people(d, im):
        for y, x0, x1 in _STEPS:
            d.rectangle((x0, y, x1, y + 4), (22, 19, 26))
        raised(im, p, Look((90, 70, 56), "curly", (226, 224, 220), shirt=None), 2, cx=160, shell=(56, 52, 60), trim=(220, 220, 226), skin=(24, 22, 28))
    im = lit(im, people, tuple(0.55 + 0.4 * c / 255 for c in smoke), hung[0])
    d = ImageDraw.Draw(im)
    for i, (y, x0, x1) in enumerate(_STEPS):
        d.line((x0, y, x1, y), neon[3 - i] if p.lit else (50, 44, 54))
    for f in (-1, 1):                                         # and a peak at each end
        d.line([(160 + 56 * f, 114), (160 + 68 * f, 106), (160 + 90 * f, 118)], neon[3] if p.lit else (50, 44, 54))

    def front(d, im):
        shadow = (12, 11, 16)
        player(d, p, 60, Look(BROWN, "mop", (176, 44, 48), (124, 30, 36), (30, 28, 34), (206, 196, 184), shades=True), "bass", (206, 90, 50), right=True, shadow=shadow)
        player(d, p, 104, Look(DARK, "curly", (44, 42, 52), (28, 27, 34), (150, 140, 134), (36, 36, 48)), wood=(40, 32, 34), right=True, shadow=shadow)
        player(d, p, 264, Look((90, 66, 46), "curly", (214, 170, 140), (166, 128, 104), None, (32, 30, 36)), wood=(90, 200, 226), shadow=shadow)
        coat = Look(DARK, "mop", (40, 38, 46), (24, 23, 29), (16, 15, 20), (22, 21, 27), shades=True)
        player(d, p, 218, coat, "nothing", right=True, mic=True, shadow=shadow)
        overcoat(d, p, 218, coat)
    im = lit(im, front, tuple(0.62 + 0.36 * c / 255 for c in smoke), lamp[2])
    d = ImageDraw.Draw(im)
    monitors(d, (38, 82, 132, 178, 246, 288), (10, 9, 13))
    crowd(d, p, (7, 5, 9), smoke)
    return im
