"""The albums that have a stage of their own, and the stages. `find()` says which one a song gets."""

import functools
import math
import random
import re
from dataclasses import dataclass
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw

from spot import lounge
from spot.band import (AMBER, BAYER, BLACK, BROWN, CREAM, DARK, FAIR, GOLD, TAU, H, Look, Pose, W, X, Y, amp, canvas, crowd,
                       drummer, expose, flames, player, replace, sky, stage_lights, stars, strings, text_width, twinkle, write)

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


def finish(im: Image.Image, p: Pose, beams: tuple = (), edge: tuple | None = (8, 6, 12),
           glows: tuple = ()) -> Image.Image:
    level = round(min(1.0, max(0.0, p.light)) * 8)
    return expose(im, stage_lights(beams, edge, glows, level, round(4 * math.sin(p.time * 0.7))), p.glow)


def boards(d, color: tuple, line: tuple, edge: tuple, front: tuple = (16, 12, 16), top: int = 122) -> None:
    d.rectangle((0, top, W, 158), color)
    d.line((0, top, W, top), edge)
    for i in range(-30, 31):
        d.line((160 + i * 9, top + 1, 160 + i * 17, 158), line)
    d.rectangle((0, 158, W, 160), edge)
    d.rectangle((0, 161, W, H), front)


def bricks(d, box: tuple, colors: list, gap: tuple, seed: int = 1, w: int = 10, h: int = 5) -> None:
    r = random.Random(seed)
    x0, y0, x1, y1 = box
    d.rectangle(box, gap)
    for j, y in enumerate(range(y0, y1, h)):
        for x in range(x0 - (j % 2) * w // 2, x1, w):
            if x + w > x0:
                d.rectangle((max(x0, x), y, min(x1, x + w - 2), min(y1, y + h - 2)), r.choice(colors))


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
def _club() -> Image.Image:
    im, d = canvas((30, 30, 32))
    bricks(d, (0, 14, W, 122), [(98, 98, 100), (108, 108, 110), (88, 88, 90), (118, 118, 118)], (66, 66, 68))
    d.rectangle((0, 0, W, 13), (34, 34, 36))                  # a low ceiling, with pipes
    for y, c in ((14, 120), (19, 84)):
        d.rectangle((0, y, W, y + 2), (c, c, c))
    r = random.Random(3)
    for i, x in enumerate((8, 34, 74, 214, 246, 282)):        # posters
        y, w, h = 34 + r.randint(0, 10), 20 + r.randint(0, 6), 28 + r.randint(0, 6)
        paper = r.choice((190, 214, 60))
        d.rectangle((x, y, x + w, y + h), (paper,) * 3)
        ink = 40 if paper > 100 else 200
        for j in range(4, h - 3, 4):
            d.line((x + 3, y + j, x + r.randint(8, w - 2), y + j), (ink,) * 3, 2 if j == 4 else 1)
    boards(d, (52, 52, 54), (40, 40, 42), (90, 90, 92))
    amp(d, 18, 96, 30, 28, (22, 22, 22), (78, 78, 78))
    amp(d, 272, 96, 30, 28, (22, 22, 22), (78, 78, 78))
    return im


@gig("the club", AM, "Whatever People Say I Am, That's What I'm Not",
     "The View from the Afternoon|I Bet You Look Good on the Dancefloor|Fake Tales of San Francisco|Dancing Shoes|"
     "You Probably Couldn't See for the Lights But You Were Staring Straight at Me|Still Take You Home|Riot Van|"
     "Red Light Indicates Doors Are Secured|Mardy Bum|Perhaps Vampires Is a Bit Strong But...|When the Sun Goes Down|"
     "From the Ritz to the Rubble|A Certain Romance")
def club(p: Pose) -> Image.Image:
    """A small club, in the black and white of the cover."""
    im = _club().copy()
    d = ImageDraw.Draw(im)
    drummer(d, p, Look(BROWN, "mop", (150, 150, 150), shirt=None), 170, (60, 60, 60), (200, 200, 200), (230, 230, 230), (40, 40, 40))
    player(d, p, 52, Look(FAIR, "mop", (180, 180, 180), (130, 130, 130), None, (50, 54, 70)), wood=(230, 230, 220), right=True)
    player(d, p, 104, Look(BROWN, "mop", (62, 62, 66), (40, 40, 44), (210, 210, 210), (60, 64, 80)), wood=(235, 235, 235), right=True, mic=True)
    player(d, p, 238, Look(DARK, "short", (120, 120, 124), (84, 84, 88), None, (44, 46, 56)), "bass", (60, 50, 50))
    crowd(d, p, (12, 12, 13), (120, 120, 120))
    white = (255, 255, 255)
    im = finish(im, p, ((90, 104, white), (170, 170, white), (250, 238, white)))
    im = im.convert("L").convert("RGB")
    d = ImageDraw.Draw(im)                                    # all the color there is: the way out, and a cigarette
    d.rectangle((292, 24, 314, 34), (150, 20, 20) if p.lit else (50, 10, 10))
    d.line((296, 29, 308, 29), (255, 200, 180))
    d.line((305, 27, 308, 29), (255, 200, 180))
    d.line((305, 31, 308, 29), (255, 200, 180))
    d.line((67, 154, 71, 152), (220, 220, 220))
    d.point((72, 152), (255, 120, 40) if p.time % 2 < 1.4 else (170, 60, 20))
    for i in range(22):
        x = 72 + i * 0.16 * math.sin(i * 0.4 - p.time * 2)
        if BAYER[i % 4, int(x) % 4] > i / 26:
            d.point((x, 150 - i), (150, 150, 150))
    return im


_ROOMS = [(x + dx, y) for x in (0, 80, 160, 240) for dx, y in ((12, 34), (46, 34), (12, 76))]


@functools.cache
def _terrace() -> Image.Image:
    im = sky([(0, (16, 18, 44)), (40, (40, 34, 72))])
    d = ImageDraw.Draw(im)
    for i in range(4):
        x = i * 80
        d.polygon([(x, 26), (x + 80, 26), (x + 80, 12), (x, 12)], (44, 40, 52))        # roof
        for y in range(14, 26, 3):
            d.line((x, y, x + 80, y), (36, 32, 44))
        d.rectangle((x + 66, 1, x + 77, 16), (84, 48, 44))
        for c in (68, 73):
            d.rectangle((x + c, -2, x + c + 2, 2), (120, 72, 56))
        bricks(d, (x, 26, x + 79, 122), [(92, 52, 46), (84, 46, 42), (102, 58, 48)], (62, 36, 36), i)
        d.line((x, 26, x, 122), (40, 24, 28))
        d.rectangle((x + 48, 74, x + 66, 122), (206, 196, 176))
        d.rectangle((x + 50, 77, x + 64, 122), [(40, 90, 84), (140, 44, 40), (60, 60, 120), (170, 130, 50)][i])
        d.point((x + 62, 100), GOLD)
    for x, y in _ROOMS:
        d.rectangle((x - 2, y - 2, x + 24, y + 26), (206, 196, 176))
        d.rectangle((x - 3, y + 26, x + 25, y + 28), (170, 160, 144))
    d.rectangle((0, 122, W, 160), (58, 56, 68))               # the street
    d.rectangle((0, 122, W, 126), (110, 106, 112))
    for x in range(0, W, 16):
        d.line((x, 122, x, 126), (80, 78, 86))
    d.rectangle((0, 161, W, H), (22, 20, 30))
    return im


@gig("the terrace", AM, "Favourite Worst Nightmare",
     "Brianstorm|Teddy Picker|D Is for Dangerous|Balaclava|Fluorescent Adolescent|Only Ones Who Know|Do Me a Favour|"
     "This House Is a Circus|If You Were There, Beware|The Bad Thing|Old Yellow Bricks|505", windows=(100, 56))
def terrace(p: Pose) -> Image.Image:
    """Grey houses at night, and every color inside them: a window for each part of the sound."""
    im = _terrace().copy()
    d = ImageDraw.Draw(im)
    paints = [(236, 64, 120), (250, 190, 40), (50, 190, 200), (130, 80, 210), (110, 200, 80), (244, 110, 40)]
    for i, (x, y) in enumerate(_ROOMS):
        v = float(p.bands[(i * 7 + 2) % 32])
        a, b = paints[(i + p.beats // 4) % 6], paints[(i * 5 + 2 + p.beats // 8) % 6]
        dim = 0.35 + 0.65 * v
        shade = lambda c: tuple(int(k * dim) for k in c)
        d.rectangle((x, y, x + 22, y + 24), shade(a))
        for r in range(9, 1, -3):                            # painted from the floor to the ceiling
            wob = math.sin(p.time * 1.5 + i + r)
            d.ellipse((x + 11 - r + wob, y + 12 - r, x + 11 + r + wob, y + 12 + r), shade(b if r // 3 % 2 else a))
        d.line((x + 11, y, x + 11, y + 24), (206, 196, 176))
        d.line((x, y + 12, x + 22, y + 12), (206, 196, 176))
    d.rectangle((26, 60, 28, 148), (24, 26, 34))              # a street lamp
    d.line((27, 60, 40, 57), (24, 26, 34), 2)
    d.rectangle((38, 57, 46, 59), (255, 190, 90))
    drummer(d, p, Look(BROWN, "short", (200, 60, 50), shirt=None), 168, (240, 190, 40), (240, 240, 230), riser=(36, 34, 46))
    player(d, p, 60, Look(FAIR, "mop", (60, 100, 90), (40, 70, 66), None, (40, 44, 60)), wood=(40, 36, 40), right=True)
    player(d, p, 108, Look(BROWN, "mop", (40, 42, 56), (26, 28, 38), (220, 210, 200)), wood=(244, 240, 230), right=True, mic=True)
    player(d, p, 240, Look(DARK, "short", (120, 40, 60), (84, 28, 44), None, (36, 36, 48)), "bass", (200, 90, 40))
    crowd(d, p, (12, 11, 20), (120, 90, 130))
    orange = (255, 180, 90)
    return finish(im, p, ((44, 60, orange), (168, 168, (220, 120, 200)), (270, 240, (100, 200, 220))))


def _joshua(d, x: int, y: int, s: float, color: tuple) -> None:
    def branch(x, y, angle, size, left):
        x1, y1 = x + size * math.sin(angle), y - size * math.cos(angle)
        d.line((x, y, x1, y1), color, max(1, round(size / 5)))
        if not left:
            for k in range(-4, 5):
                d.line((x1, y1, x1 + 6 * s * math.sin(angle + k * 0.45), y1 - 6 * s * math.cos(angle + k * 0.45)), color)
            return
        for turn in (-0.7, 0.55):
            branch(x1, y1, angle + turn, size * 0.68, left - 1)
    branch(x, y, 0.05, 20 * s, 2)


@functools.cache
def _desert() -> Image.Image:
    im = sky([(0, (12, 10, 26)), (50, (38, 22, 52)), (90, (96, 42, 54)), (112, (170, 84, 48))])
    d = ImageDraw.Draw(im)
    d.ellipse((222, 14, 254, 46), (236, 214, 170))            # the moon
    for x, y, r in ((232, 24, 4), (243, 33, 5), (236, 38, 2), (246, 21, 2)):
        d.ellipse((x - r, y - r, x + r, y + r), (212, 184, 138))
    d.polygon([(0, 104), (30, 88), (62, 92), (96, 78), (120, 94), (170, 98), (206, 82), (240, 96), (286, 84), (W, 98), (W, 126), (0, 126)], (54, 26, 42))
    d.polygon([(0, 114), (60, 106), (130, 112), (200, 106), (270, 112), (W, 106), (W, 130), (0, 130)], (36, 18, 32))
    for x, y, s in ((24, 122, 1.4), (92, 112, 0.6), (286, 120, 1.5), (214, 110, 0.6), (128, 110, 0.4)):
        _joshua(d, x, y, s, (20, 10, 22))
    d.rectangle((0, 122, W, H), (74, 40, 36))
    r = random.Random(5)
    for _ in range(260):
        x, y = r.randint(0, W), r.randint(124, 162)
        d.line((x, y, x + r.randint(1, 5), y), r.choice(((92, 52, 42), (58, 30, 32))))
    amp(d, 20, 104, 26, 26)
    amp(d, 276, 104, 26, 26)
    return im


_DESERT_STARS = stars(8, 110, 76)


@gig("the desert", AM, "Humbug",
     "My Propeller|Crying Lightning|Dangerous Animals|Secret Door|Potion Approaching|Fire and the Thud|Cornerstone|"
     "Dance Little Liar|Pretty Visitors|The Jeweller's Hands", window=(232, 50))
def desert(p: Pose) -> Image.Image:
    """The desert it was recorded in, by night, around a fire."""
    im = _desert().copy()
    d = ImageDraw.Draw(im)
    twinkle(d, p, _DESERT_STARS)
    q = p.time % 14                                           # a falling star
    if q < 0.6:
        d.line((60 + q * 120, 10 + q * 40, 48 + q * 120, 6 + q * 40), CREAM)
    dark = (30, 22, 30)
    drummer(d, p, Look(BROWN, "long", (70, 30, 40), shirt=None), 168, (90, 40, 30), (200, 150, 80), riser=(44, 24, 28))
    player(d, p, 58, Look(FAIR, "beard", (72, 60, 44), (50, 40, 32), dark, (34, 34, 48)), wood=(30, 24, 26), right=True)
    player(d, p, 108, Look(DARK, "long", (36, 28, 40), (22, 18, 28), (150, 40, 44)), wood=(200, 110, 50), right=True, mic=True)
    player(d, p, 236, Look(DARK, "long", (60, 44, 60), (42, 30, 44), (180, 160, 130), dark), "bass", (150, 60, 40))
    flames(im, p, 146, 182, 168, 13 + 15 * p.bass + 6 * p.kick)
    d = ImageDraw.Draw(im)
    for x0, x1 in ((144, 182), (182, 146), (150, 176)):
        d.line((x0, 170, x1, 166), (50, 26, 20), 3)
    for i in range(14):                                       # sparks
        q = (p.time * 0.5 + i / 14) % 1
        d.point((164 + 16 * math.sin(i * 5 + q * 4), 158 - q * 80), (255, int(200 - 120 * q), 60))
    crowd(d, p, (14, 8, 14), (200, 100, 50), (12, 46, 82, 118, 212, 248, 284, 312), arms=False)
    fire = (255, 140, 60)
    return finish(im, p, (), (10, 4, 14), ((164, 150, 110, fire), (164, 164, 40, (255, 190, 90)), (238, 60, 150, (170, 160, 210))))


@functools.cache
def _cream() -> Image.Image:
    im = sky([(0, (236, 224, 192)), (112, (244, 234, 206)), (126, (228, 214, 180)), (180, (214, 198, 160))])
    d = ImageDraw.Draw(im)
    for x, f in ((14, 1), (304, -1)):                         # studio lamps
        d.line((x, 60, x, 146), (60, 54, 50), 2)
        d.line((x, 130, x - 9, 148), (60, 54, 50))
        d.line((x, 130, x + 9, 148), (60, 54, 50))
        d.polygon([(x - 6 * f, 52), (x + 8 * f, 46), (x + 12 * f, 66), (x - 4 * f, 68)], (44, 40, 40))
        d.line((x + 9 * f, 46, x + 13 * f, 66), (255, 255, 240), 3)
    return im


@gig("the studio", AM, "Suck It and See",
     "She's Thunderstorms|Black Treacle|Brick by Brick|The Hellcat Spangled Shalalala|Don't Sit Down 'Cause I've Moved Your Chair|"
     "Library Pictures|All My Own Stunts|Reckless Serenade|Piledriver Waltz|Love Is a Laserquest|Suck It and See|"
     "That's Where You're Wrong", title=(160, 44))
def studio(p: Pose) -> Image.Image:
    """Cream, and black letters: the cover, with room for a band."""
    im = _cream().copy()
    d = ImageDraw.Draw(im)
    ink = (34, 28, 28)
    for y, line in ((8, "SUCK IT"), (42, "AND SEE")):
        x = (W - text_width(line, 4)) // 2
        for i, c in enumerate(line):                          # the letters dance, one at a time
            up = 3 * p.kick if (i + (y > 9) * 3) % 7 == p.beats % 7 else 0
            write(d, x, round(y - up), c, ink, 4)
            x += text_width(c, 4) + 8
    soft, denim = (196, 178, 140), (74, 102, 140)
    d.ellipse((120, 118, 212, 128), soft)
    drummer(d, p, Look(BROWN, "quiff", (236, 236, 230), shirt=None), 166, (60, 150, 160), (240, 240, 235), (250, 248, 240), (206, 190, 154))
    player(d, p, 58, Look(FAIR, "short", (60, 60, 66), (40, 40, 46), CREAM, (50, 60, 90)), wood=(230, 150, 60), right=True, shadow=soft)
    player(d, p, 108, Look(DARK, "quiff", denim, (52, 74, 106), (244, 244, 240), (34, 36, 48)), wood=(190, 40, 36), right=True, mic=True, shadow=soft)
    player(d, p, 240, Look(DARK, "short", (150, 50, 44), (110, 34, 32), None, (44, 52, 76)), "bass", (240, 230, 200), shadow=soft)
    level = 0.9 + 0.1 * p.kick
    return finish(im, replace(p, glow=p.glow * level), (), None)


@functools.cache
def _black() -> Image.Image:
    im, d = canvas((7, 7, 10))
    d.rectangle((0, 124, W, 160), (14, 14, 18))
    d.line((0, 124, W, 124), (40, 40, 48))
    d.rectangle((0, 158, W, 159), (54, 54, 62))
    for x in (4, 28, 268, 292):
        amp(d, x, 98, 22, 26, (20, 20, 24), (38, 38, 44))
    return im


@gig("the wave", AM, "AM",
     "Do I Wanna Know?|R U Mine?|One for the Road|Arabella|I Want It All|No. 1 Party Anthem|Mad Sounds|Fireside|"
     "Why'd You Only Call Me When You're High?|Snap Out of It|Knee Socks|I Wanna Be Yours", wave=(160, 50))
def wave(p: Pose) -> Image.Image:
    """Black, and the wave of the cover: the one of what is sounding."""
    im = _black().copy()
    d = ImageDraw.Draw(im)
    xs = np.arange(0, W + 1, 2)
    shape = np.interp(xs / W * 255, np.arange(256), p.wave) * np.sin(xs / W * math.pi) ** 1.5
    ripple = np.sin(xs * 0.16 + p.time * 2) * np.exp(-((xs - 160) / 60) ** 2)
    ys = 46 + 40 * (0.35 + 0.65 * p.level) * shape + (4 + 7 * p.bass) * ripple
    line = [(int(x), int(min(94, max(3, y)))) for x, y in zip(xs, ys)]
    for wide, v in ((7, 24), (4, 70), (2, 255)):
        d.line(line, (v, v, min(255, v + 4)), wide)
    d.line([(x, 141 - (y - 46) // 4) for x, y in line], (34, 34, 42), 2)      # the floor shines
    suit, dark = (44, 44, 54), (26, 26, 34)
    drummer(d, p, Look(BROWN, "quiff", (150, 30, 40), shirt=None), 166, (30, 30, 36), (200, 200, 206), (240, 240, 240), (22, 22, 28))
    player(d, p, 60, Look(FAIR, "quiff", (70, 62, 60), (46, 42, 42), (230, 230, 230)), wood=(120, 30, 30), right=True, shadow=(4, 4, 6))
    player(d, p, 108, Look(DARK, "quiff", suit, dark, (236, 236, 240)), wood=(206, 116, 44), right=True, mic=True, shadow=(4, 4, 6))
    player(d, p, 240, Look(DARK, "quiff", (54, 54, 70), (34, 34, 46), (20, 20, 24)), "bass", (220, 210, 190), shadow=(4, 4, 6))
    crowd(d, p, (3, 3, 5), (90, 90, 100))
    white = (220, 224, 255)
    return finish(im, p, ((60, 60, white), (108, 108, white), (166, 166, (255, 190, 170)), (240, 240, white)), (0, 0, 0))


@functools.cache
def _rooftop() -> Image.Image:
    im = sky([(0, (92, 116, 140)), (50, (160, 158, 160)), (84, (226, 184, 150)), (104, (240, 206, 160))])
    d, r = ImageDraw.Draw(im), random.Random(12)
    for layer, (base, color, window) in enumerate(((40, (140, 134, 142), (166, 158, 160)), (62, (96, 94, 108), (212, 180, 130)))):
        x = -6
        while x < W:
            w, h = r.randint(18, 34), r.randint(0, 26)
            d.rectangle((x, base + h, x + w - 2, 124), color)
            for wy in range(base + h + 4, 112, 6):
                for wx in range(x + 3, x + w - 5, 5):
                    if r.random() < 0.6:
                        d.rectangle((wx, wy, wx + 2, wy + 2), window if r.random() < 0.5 else tuple(c - 18 for c in color))
            x += w
    d.rectangle((0, 108, W, 124), (150, 146, 142))            # the parapet, and the car park
    d.line((0, 108, W, 108), (190, 184, 176))
    d.rectangle((0, 125, W, H), (112, 110, 112))
    for x in range(-40, W + 60, 44):
        d.line((x + 12, 126, x - 12, 160), (206, 204, 196), 2)
    r2 = random.Random(2)
    for _ in range(140):
        x, y = r2.randint(0, W), r2.randint(126, 178)
        d.line((x, y, x + r2.randint(1, 4), y), (100, 98, 100))
    return im


def _car(d, x: int, y: int) -> None:
    body, shade, glass = (232, 230, 224), (180, 178, 176), (52, 60, 70)
    d.ellipse((x - 2, y + 22, x + 100, y + 32), (72, 70, 74))
    d.polygon([(x + 24, y + 9), (x + 36, y - 3), (x + 66, y - 3), (x + 80, y + 9)], body)
    d.polygon([(x + 28, y + 8), (x + 38, y - 1), (x + 50, y - 1), (x + 50, y + 8)], glass)
    d.polygon([(x + 53, y + 8), (x + 53, y - 1), (x + 65, y - 1), (x + 75, y + 8)], glass)
    d.rounded_rectangle((x, y + 8, x + 98, y + 23), 4, body)
    d.rectangle((x + 1, y + 17, x + 97, y + 22), shade)
    d.line((x + 51, y + 9, x + 51, y + 21), shade)
    d.line((x + 42, y + 12, x + 47, y + 12), (120, 120, 120))
    d.rectangle((x, y + 11, x + 3, y + 14), (255, 236, 170))
    d.rectangle((x + 95, y + 11, x + 98, y + 14), (200, 40, 36))
    for wx in (x + 20, x + 77):
        d.ellipse((wx - 8, y + 14, wx + 8, y + 30), (28, 26, 30))
        d.ellipse((wx - 4, y + 18, wx + 4, y + 26), (190, 190, 190))


@gig("the car park", AM, "The Car",
     "There'd Better Be a Mirrorball|I Ain't Quite Where I Think I Am|Sculptures of Anything Goes|Jet Skis on the Moat|"
     "Body Paint|The Car|Big Ideas|Hello You|Mr Schwartz|Perfect Sense", car=(196, 146), mirrorball=(160, 40))
def car_park(p: Pose) -> Image.Image:
    """The roof of a car park at the end of the day, a white car, and a mirrorball."""
    im = _rooftop().copy()
    d = ImageDraw.Draw(im)
    d.line((160, 0, 160, 18), (50, 50, 60))
    ball(d, 160, 32, 15, p)
    brown, dark = (110, 78, 56), (78, 54, 40)
    drummer(d, p, Look(BROWN, "short", (60, 76, 66), shirt=CREAM), 170, (110, 60, 40), (226, 200, 150), riser=(88, 86, 90))
    player(d, p, 56, Look(FAIR, "beard", (66, 70, 84), (46, 50, 62), CREAM), wood=(190, 120, 60), right=True, shadow=(80, 78, 82))
    player(d, p, 108, Look(BROWN, "long", brown, dark, (240, 236, 226), shades=True), wood=(230, 214, 180), right=True, mic=True, shadow=(80, 78, 82))
    player(d, p, 240, Look(DARK, "short", (90, 60, 66), (62, 42, 48), (200, 190, 180)), "bass", (60, 40, 36), shadow=(80, 78, 82))
    _car(d, 146, 148)
    specks(im, p, (255, 246, 226))
    return finish(im, p, ((108, 108, (255, 220, 170)), (170, 170, (255, 220, 170))), (70, 50, 70))


# ── The Last Shadow Puppets ────────────────────────────────────
TLSP = "the last shadow puppets"


@functools.cache
def _square() -> Image.Image:
    im = sky([(0, (88, 98, 116)), (60, (136, 144, 156)), (110, (186, 188, 190))])
    d = ImageDraw.Draw(im)
    for x, top, w, color in ((92, 40, 9, (74, 96, 110)), (228, 40, 9, (84, 104, 90)), (126, 26, 11, (150, 72, 56)),
                             (194, 26, 11, (90, 110, 120)), (160, 8, 13, (176, 136, 62))):
        wall = (124, 82, 76)
        d.rectangle((x - w + 3, top + 24, x + w - 3, 122), wall)
        d.rectangle((x - w + 3, top + 24, x - w + 5, 122), (100, 66, 64))
        for y in range(top + 32, 104, 14):
            d.rectangle((x - 2, y, x + 2, y + 7), (50, 40, 48))
            d.point((x, y - 1), (50, 40, 48))
        d.rectangle((x - w + 1, top + 22, x + w - 1, top + 24), (220, 222, 226))
        d.ellipse((x - w, top + 6, x + w, top + 23), color)   # an onion
        d.polygon([(x - w + 3, top + 10), (x, top - 5), (x + w - 3, top + 10)], color)
        for i in range(-w + 3, w - 1, 4):
            d.line((x + i * 0.4, top + 2, x + i, top + 15), tuple(c * 3 // 4 for c in color))
        d.line((x, top - 10, x, top - 4), GOLD)
        d.line((x - 2, top - 8, x + 2, top - 8), GOLD)
    d.rectangle((84, 88, 236, 122), (112, 74, 70))
    for x in range(90, 232, 14):
        d.rectangle((x, 98, x + 6, 112), (60, 46, 52))
    d.rectangle((84, 86, 236, 88), (226, 228, 232))
    d.rectangle((0, 100, 83, 122), (104, 92, 98))             # the walls of the square
    d.rectangle((237, 100, W, 122), (104, 92, 98))
    for x in (*range(0, 80, 8), *range(240, W, 8)):
        d.rectangle((x, 95, x + 4, 100), (104, 92, 98))
        d.line((x, 94, x + 4, 94), (230, 232, 236))
    d.rectangle((0, 122, W, H), (214, 218, 226))
    r = random.Random(4)
    for _ in range(120):
        x, y = r.randint(0, W), r.randint(124, 178)
        d.line((x, y, x + r.randint(2, 9), y), (194, 200, 212))
    return im


def _tank(d, x: int, y: int, p: Pose) -> None:
    c, s = (74, 84, 66), (50, 58, 48)
    y += round(p.kick)
    d.line((x + 30, y - 6, x + 62, y - 9), s, 3)
    d.pieslice((x + 10, y - 13, x + 36, y + 9), 180, 360, c)
    d.polygon([(x, y), (x + 50, y), (x + 56, y + 6), (x - 4, y + 6)], c)
    d.rounded_rectangle((x - 6, y + 6, x + 58, y + 17), 5, s)
    for i in range(5):
        d.ellipse((x - 3 + i * 12, y + 7, x + 6 + i * 12, y + 16), (90, 98, 82))
    d.regular_polygon((x + 22, y - 5, 4), 5, fill=(180, 50, 44))


@gig("the square", TLSP, "The Age of the Understatement",
     "The Age of the Understatement|Standing Next to Me|Calm Like You|Separate and Ever Deadly|The Chamber|Only the Truth|"
     "My Mistakes Were Made for You|Black Plant|I Don't Like You Any More|I Don't Like You Anymore|In My Room|Meeting Place|"
     "The Meeting Place|The Time Has Come Again", singer=(118, 112), towers=(160, 50))
def square(p: Pose) -> Image.Image:
    """Snow over domes and tanks, an orchestra, and two in long coats."""
    im = _square().copy()
    d = ImageDraw.Draw(im)
    _tank(d, 4, 112, p)
    strings(d, p, (252, 274, 296), 92, (30, 30, 38))
    drummer(d, p, Look(DARK, "mop", (40, 40, 50), shirt=CREAM), 180, (120, 34, 34), (220, 200, 160), riser=(120, 118, 128))
    snow = (180, 186, 200)
    coat = Look(BROWN, "mop", (36, 34, 42), (22, 20, 28), (236, 236, 236), tie=(20, 20, 24), coat=True)
    player(d, p, 84, coat, wood=(170, 60, 40), right=True, mic=True, shadow=snow)
    player(d, p, 132, replace(coat, hair=DARK, top=(104, 84, 62), dark=(76, 60, 46)), wood=(40, 34, 36), mic=True, shadow=snow)
    player(d, p, 238, Look(DARK, "mop", (60, 60, 74), (42, 42, 54), CREAM, tie=(120, 30, 30)), "bass", (120, 60, 34), shadow=snow)
    crowd(d, p, (44, 44, 56), (226, 230, 238), arms=False)
    im = finish(im, p, ((84, 84, (255, 240, 214)), (132, 132, (255, 240, 214))), (60, 66, 88))
    d = ImageDraw.Draw(im)
    for i in range(150):
        pace = 9 + i % 5 * 5
        y = (i * 47 + p.time * pace) % H
        x = (i * 71 + 8 * math.sin(p.time * 0.7 + i) + p.time * 5) % W
        d.rectangle((x, y, x + (i % 5 == 0), y + (i % 5 == 0)), (244, 246, 252))
    return im


@functools.cache
def _riviera() -> Image.Image:
    im = sky([(0, (120, 62, 60)), (40, (206, 108, 56)), (80, (246, 178, 76)), (98, (255, 216, 124))])
    d = ImageDraw.Draw(im)
    d.ellipse((132, 54, 188, 110), (255, 238, 170))
    d.rectangle((0, 98, W, 124), (150, 84, 62))
    d.polygon([(0, 98), (0, 84), (30, 88), (54, 98)], (120, 62, 56))
    d.polygon([(W, 98), (W, 80), (290, 86), (262, 98)], (120, 62, 56))
    d.rectangle((0, 122, W, 160), (228, 184, 120))            # a terrace of tiles
    for i in range(-20, 21):
        d.line((160 + i * 16, 124, 160 + i * 30, 160), (204, 156, 96))
    for y in (128, 135, 145):
        d.line((0, y, W, y), (204, 156, 96))
    d.rectangle((0, 122, W, 123), (255, 236, 190))
    d.rectangle((0, 160, W, 162), (255, 236, 190))
    d.rectangle((0, 163, W, H), (40, 130, 140))               # and the pool
    return im


def _palm(d, x: int, y: int, tall: int, lean: float, p: Pose) -> None:
    color = (62, 32, 36)
    tx, ty = x + lean * tall, y - tall
    d.line([(x, y), (x + lean * tall * 0.4, y - tall * 0.55), (tx, ty)], color, 4)
    for k in range(9):
        a = -math.pi + k * math.pi / 8 + 0.06 * math.sin(p.time + k)
        ax, ay = tx + 16 * math.cos(a), ty + 9 * math.sin(a) - 2
        d.line([(tx, ty), (ax, ay), (tx + 27 * math.cos(a), ty + 12 * math.sin(a) + 10)], color, 3)


@gig("the riviera", TLSP, "Everything You've Come to Expect",
     "Aviation|Miracle Aligner|Dracula Teeth|Everything You've Come to Expect|The Element of Surprise|Bad Habits|"
     "Sweet Dreams, TN|Used to Be My Girl|She Does the Woods|Pattern|The Dream Synopsis|Les Cactus|Is This What You Wanted|"
     "Totally Wired|This Is Your Life", singer=(118, 112), sea=(160, 76))
def riviera(p: Pose) -> Image.Image:
    """All gold: a terrace over the sea, a pool, silk and strings."""
    im = _riviera().copy()
    d = ImageDraw.Draw(im)
    for i in range(46):                                       # the sun on the sea
        y = 100 + i * 5 % 21
        half = 10 + (y - 98) * 2.2
        x = 160 + half * math.sin(i * 2.7 + p.time * (0.4 + i % 3 * 0.2))
        d.line((x, y, x + 2 + 4 * float(p.bands[i % 32]), y), (255, 226, 140))
    _palm(d, 22, 134, 84, 0.16, p)
    _palm(d, 304, 134, 96, -0.14, p)
    strings(d, p, (252, 274, 296), 92, (240, 232, 214), BROWN)
    drummer(d, p, Look(DARK, "short", (244, 236, 220), shirt=(60, 40, 40)), 180, (226, 170, 70), (255, 240, 200), riser=(196, 146, 90))
    shade = (176, 126, 80)
    player(d, p, 84, Look(DARK, "quiff", (112, 34, 60), (80, 22, 44), (30, 20, 26)), wood=(240, 230, 210), right=True, mic=True, shadow=shade)
    player(d, p, 132, Look(BROWN, "short", (232, 214, 180), (194, 172, 136), (90, 30, 40)), wood=(60, 30, 30), mic=True, shadow=shade)
    player(d, p, 238, Look(DARK, "short", (50, 74, 84), (34, 52, 62), CREAM), "bass", (200, 100, 50), shadow=shade)
    for i in range(40):                                       # the pool moves with the bass
        y = 165 + i * 7 % 15
        x = (i * 53 + 6 * math.sin(p.time * 1.4 + i)) % W
        d.line((x, y, x + 6 + 10 * p.bass, y), (130, 214, 206) if i % 3 else (255, 230, 160))
    return finish(im, p, ((84, 84, (255, 226, 150)), (132, 132, (255, 226, 150))), (90, 34, 40))


# ── The Strokes ────────────────────────────────────────────────
STROKES = "the strokes"
NICK, ALBERT, NIKOLAI, FAB, JULIAN = 44, 226, 272, 164, 104        # where each one stands


def strokes(d, p: Pose, looks: tuple, kit: dict, shadow: tuple, wood: tuple = ((176, 90, 40), (240, 236, 226), (150, 60, 40))) -> None:
    nick, julian, fab, albert, nikolai = looks
    drummer(d, p, fab, FAB, **kit)
    player(d, p, NICK, nick, wood=wood[0], right=True, shadow=shadow)
    player(d, p, ALBERT, albert, wood=wood[1], shadow=shadow)
    player(d, p, NIKOLAI, nikolai, "bass", wood[2], shadow=shadow)
    player(d, p, JULIAN, julian, "nothing", right=True, mic=True, shadow=shadow)


JEANS, CHARCOAL = (54, 66, 96), (44, 42, 50)
YOUNG = (
    Look(DARK, "mop", (30, 28, 34), (20, 18, 24), (180, 40, 40), (40, 40, 52), tie=(20, 20, 24)),
    Look(BROWN, "mop", (62, 74, 58), (44, 54, 42), (30, 28, 30), JEANS),
    Look(DARK, "curly", (170, 50, 46), shirt=None),
    Look(BROWN, "curly", (112, 88, 66), (84, 64, 48), (240, 236, 226), tie=(140, 30, 34)),
    Look(BROWN, "short", (40, 46, 70), (28, 32, 50), None, (50, 50, 60)),
)


@functools.cache
def _tracks() -> list[list[tuple[float, float]]]:
    """What particles leave when they crash into each other: curls, and lines nearly straight."""
    r, out = random.Random(21), []
    for i in range(26):
        a, turn = r.uniform(0, TAU), r.choice((-1, 1)) * r.uniform(0.004, 0.07)
        x, y, path = 160 + r.uniform(-50, 50), 58 + r.uniform(-16, 16), []
        for _ in range(130):
            path.append((x, y))
            x, y, a, turn = x + 2 * math.cos(a), y + 2 * math.sin(a), a + turn, max(-0.16, min(0.16, turn * 1.012))
        out.append(path)
    return out


@functools.cache
def _cellar() -> tuple[Image.Image, Image.Image]:
    im, d = canvas((30, 20, 24))
    bricks(d, (0, 0, W, 122), [(84, 40, 36), (74, 34, 32), (94, 48, 40)], (48, 24, 26), 6)
    d.rectangle((52, 10, 268, 106), (16, 12, 18))
    boards(d, (70, 46, 36), (54, 34, 28), (110, 74, 50))
    for x in (8, 284):
        amp(d, x, 96, 28, 28)
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).rectangle((55, 13, 265, 103), 255)
    return im, mask


@gig("the cellar", STROKES, "Is This It",
     "Is This It|The Modern Age|Soma|Barely Legal|Someday|Alone, Together|Last Nite|Hard to Explain|New York City Cops|"
     "When It Started|Trying Your Luck|Take It or Leave It", screen=(160, 58))
def cellar(p: Pose) -> Image.Image:
    """A bar under New York; behind them, the tracks of particles of the cover, drawn by the drums."""
    room, screen = _cellar()
    im, (back, d) = room.copy(), canvas((18, 44, 120))
    colors = [(250, 190, 50), (240, 110, 40), (120, 200, 240), (250, 236, 180), (60, 120, 210)]
    for i, path in enumerate(_tracks()):
        age = (p.time * 0.22 + i / 26) % 1                    # each grows, stays, and goes
        end = int(len(path) * min(1, age * 2.5))
        start = int(len(path) * max(0, age * 2.5 - 1.5))
        if end - start > 1:
            hot = float(p.bands[i % 32])
            d.line(path[start:end], tuple(int(c * (0.5 + 0.5 * hot)) for c in colors[i % 5]), 1 + (hot > 0.6))
            d.point(path[end - 1], (255, 255, 255))
    if p.snare > 0.5:
        d.ellipse((156, 54, 164, 62), (255, 250, 220))
    im.paste(back, (0, 0), screen)
    d = ImageDraw.Draw(im)
    for i in range(27):                                       # a string of lights
        x, y = i * 12 + 4, 6 + 5 * abs(math.sin(i * 0.52))
        d.point((x, y - 1), (60, 50, 50))
        d.rectangle((x, y, x + 1, y + 1), [(255, 90, 60), (255, 200, 90), (90, 200, 120), (90, 150, 240)][i % 4]
                    if (i + p.beats) % 4 else (255, 250, 220))
    strokes(d, p, YOUNG, dict(shell=(200, 196, 190), trim=(230, 226, 220), riser=(44, 28, 28)), (40, 24, 22))
    crowd(d, p, (14, 9, 12), (170, 80, 50))
    red = (255, 150, 90)
    return finish(im, p, ((80, 60, red), (110, 104, (255, 220, 170)), (240, 240, red)))


@functools.cache
def _panels() -> Image.Image:
    im, d = canvas((150, 104, 40))
    gold, red, black, cream = (196, 144, 52), (168, 38, 30), (24, 18, 20), (232, 212, 170)
    r = random.Random(7)
    for i, x in enumerate(range(0, W, 40)):
        d.rectangle((x, 0, x + 39, 122), (gold, red, cream, black)[i % 4])
        if i % 4 == 0:
            for k in range(6):
                d.rectangle((x + (k % 2) * 20, k * 20, x + (k % 2) * 20 + 19, k * 20 + 19), black)
        elif i % 4 == 1:
            for y in range(4, 122, 30):
                d.regular_polygon((x + 20, y + 14, 13), 5, fill=cream)
        elif i % 4 == 2:
            for y in range(0, 122, 24):
                d.polygon([(x, y), (x + 20, y + 12), (x, y + 24)], red)
                d.polygon([(x + 39, y), (x + 20, y + 12), (x + 39, y + 24)], black)
        else:
            for k in range(14, 2, -4):
                for y in (30, 86):
                    d.ellipse((x + 20 - k, y - k, x + 20 + k, y + k), (gold, red, cream)[k // 4 % 3])
    for _ in range(900):                                      # the strokes of a brush
        x, y = r.randint(0, W - 1), r.randint(0, 121)
        c = im.getpixel((x, y))
        d.line((x, y, x + r.randint(-1, 1), y + r.randint(2, 7)), tuple(max(0, min(255, v + r.choice((-14, 12)))) for v in c))
    boards(d, (92, 36, 28), (70, 26, 22), (220, 160, 60))
    return im


@gig("the room", STROKES, "Room on Fire",
     "What Ever Happened?|Whatever Happened|Reptilia|Automatic Stop|12:51|You Talk Way Too Much|Between Love & Hate|"
     "Meet Me in the Bathroom|Under Control|The Way It Is|The End Has No End|I Can't Win", walls=(160, 60))
def room(p: Pose) -> Image.Image:
    """A room of pop art, on fire. The louder, the higher."""
    im = _panels().copy()
    flames(im, p, 0, W, 123, 16 + 34 * p.energy + 26 * p.bass + 12 * p.kick)
    d = ImageDraw.Draw(im)
    looks = (YOUNG[0], replace(YOUNG[1], top=(36, 34, 44), dark=(22, 20, 28), shirt=(220, 210, 190)),
             replace(YOUNG[2], top=(236, 226, 200)), replace(YOUNG[3], top=(50, 46, 56), dark=(32, 30, 38), tie=(220, 170, 60)),
             replace(YOUNG[4], top=(90, 30, 34), dark=(62, 20, 26)))
    strokes(d, p, looks, dict(shell=(30, 24, 28), trim=(232, 180, 70), riser=(60, 24, 24)), (50, 18, 18))
    for i in range(34):
        q = (p.time * 0.35 + i / 34) % 1
        d.point(((i * 97 + 14 * math.sin(q * 6 + i)) % W, 120 - q * 118), (255, int(210 - 130 * q), 60))
    crowd(d, p, (18, 8, 10), (250, 130, 50))
    fire = (255, 150, 60)
    return finish(im, p, ((104, 104, (255, 220, 160)), (164, 164, fire)), (40, 6, 6))


@functools.cache
def _orbit() -> Image.Image:
    im, d = canvas((8, 8, 16))
    stripe = [(196, 60, 44), (232, 150, 50), (236, 220, 180), (60, 140, 140), (40, 60, 120)]
    for side in (0, 1):                                       # painted lines, closer and closer
        x, gap = 0.0, 8.0
        k = 0
        while x < 74:
            at = x if not side else W - 1 - x
            d.line((at, 0, at, 122), stripe[k % 5], max(1, round(gap / 3)))
            x, gap, k = x + gap, gap * 0.93, k + 1
    y = Y[:124, 74:246]
    x = X[:124, 74:246]
    a = np.array(im)
    space = a[:124, 74:246]
    away = np.hypot(x - 160, (y - 190)) - 104                 # the Earth, big, under them
    land = np.sin(x * 0.09 + y * 0.05) + np.sin(x * 0.05 - y * 0.12 + 1) + 0.5 * np.sin(x * 0.23)
    earth = np.where((land > 0.6)[..., None], (74, 124, 74), (38, 88, 156))
    earth = np.where((np.sin(x * 0.12 + y * 0.4) + np.sin(x * 0.07 - 2) > 1.1)[..., None], (220, 228, 232), earth)
    space[away < 0] = earth[away < 0]
    space[(away >= 0) & (away < 7 * (1 - BAYER[:124, 74:246]))] = (70, 130, 200)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 122, W, 160), (62, 64, 78))               # a platform
    for i in range(-20, 21):
        d.line((160 + i * 16, 123, 160 + i * 30, 158), (48, 50, 62))
    for y0 in (131, 143):
        d.line((0, y0, W, y0), (48, 50, 62))
    d.rectangle((0, 122, W, 123), (160, 166, 184))
    d.rectangle((0, 158, W, 160), (160, 166, 184))
    d.rectangle((0, 161, W, H), (14, 14, 24))
    return im


_ORBIT_STARS = [(74 + x * 171 // W, y, f) for x, y, f in stars(31, 70, 84)]


@gig("the orbit", STROKES, "First Impressions of Earth",
     "You Only Live Once|Juicebox|Heart in a Cage|Razorblade|On the Other Side|Vision of Division|Ask Me Anything|"
     "Electricityscape|Killing Lies|Fear of Sleep|15 Minutes|Ize of the World|Evening Sun|Red Light", saucer=(160, 44))
def orbit(p: Pose) -> Image.Image:
    """The Earth, as somebody who comes from far away sees it first."""
    im = _orbit().copy()
    d = ImageDraw.Draw(im)
    twinkle(d, p, [s for s in _ORBIT_STARS if math.hypot(s[0] - 160, s[1] - 190) > 114])
    x, y = 160 + round(46 * math.sin(p.time * 0.35)), 24 + round(5 * math.sin(p.time * 0.9))
    if p.bass > 0.25:                                         # the light under the saucer
        wide = 16 + 16 * p.bass
        ray = np.abs(X[y:122] - x) < 4 + (Y[y:122] - y) / 98 * wide
        a = np.array(im)
        part = a[y:122]
        lit = ray & (BAYER[y:122] < 0.25 + 0.4 * p.bass)
        part[lit] = (part[lit] * 0.4 + np.array((150, 240, 170)) * 0.6).astype(np.uint8)
        im = Image.fromarray(a)
        d = ImageDraw.Draw(im)
    d.pieslice((x - 8, y - 10, x + 8, y + 6), 180, 360, (150, 220, 220))
    d.ellipse((x - 20, y - 4, x + 20, y + 5), (150, 154, 170))
    d.ellipse((x - 20, y - 4, x + 20, y + 2), (196, 200, 214))
    for i in range(6):
        d.rectangle((x - 16 + i * 6, y, x - 15 + i * 6, y + 1), (255, 90, 70) if (i + p.beats) % 3 == 0 else (255, 220, 120))
    looks = (replace(YOUNG[0], shirt=(230, 230, 230)), replace(YOUNG[1], top=(40, 38, 44), dark=(26, 24, 30), shirt=(170, 40, 40), legs=(36, 36, 46)),
             replace(YOUNG[2], top=(60, 110, 120)), replace(YOUNG[3], top=(206, 200, 190), dark=(160, 154, 146), shirt=(50, 50, 60)),
             replace(YOUNG[4], top=(70, 70, 80), dark=(48, 48, 58)))
    strokes(d, p, looks, dict(shell=(190, 60, 44), trim=(236, 220, 180), riser=(44, 46, 58)), (36, 38, 48))
    crowd(d, p, (8, 8, 14), (110, 160, 200), arms=False)
    return finish(im, p, ((104, 104, (190, 220, 255)), (236, 236, (255, 200, 150))), (4, 4, 12))


@gig("the angles", STROKES, "Angles",
     "Machu Picchu|Under Cover of Darkness|Two Kinds of Happiness|You're So Right|Taken for a Fool|Games|Call Me Back|"
     "Gratisfaction|Metabolism|Life Is Simple in the Moonlight", walls=(160, 60))
def angles(p: Pose) -> Image.Image:
    """Cubes that cannot be, up or down as you look. They move with the beat."""
    im, d = canvas((28, 14, 44))
    light = [(250, 90, 150), (90, 220, 200), (250, 214, 80), (240, 240, 235)]
    mid = [(170, 40, 130), (30, 130, 150), (230, 120, 50), (150, 130, 200)]
    dark = [(84, 24, 96), (22, 62, 104), (150, 50, 60), (70, 50, 130)]
    s = 16
    for j in range(-1, 6):
        for i in range(-1, 13):
            x, y = i * 28 + (j % 2) * 14, j * 24
            k = (i // 2 + j + p.beats // 2 * (1 if j % 2 else 3)) % 4
            v = float(p.bands[(i * 3 + j * 5) % 32])
            tone = lambda c: tuple(int(a * (0.5 + 0.5 * v)) for a in c)
            flip = (i + j + p.beats // 4) % 5 == 0            # this one is seen from below
            a, b, c = (dark, light, mid) if flip else (light, mid, dark)
            d.polygon([(x, y - s), (x + 14, y - s / 2), (x, y), (x - 14, y - s / 2)], tone(a[k]))
            d.polygon([(x - 14, y - s / 2), (x, y), (x, y + s), (x - 14, y + s / 2)], tone(b[k]))
            d.polygon([(x + 14, y - s / 2), (x, y), (x, y + s), (x + 14, y + s / 2)], tone(c[k]))
    boards(d, (44, 26, 66), (32, 18, 52), (250, 90, 150), (18, 10, 30))
    for i in range(8):                                        # stairs that go nowhere
        for f, at in ((1, 0), (-1, W - 1)):
            x = at + f * i * 6
            d.rectangle(sorted((x, x + f * 5))[:1] + [84 + i * 5] + sorted((x, x + f * 5))[1:] + [122], (90, 220, 200) if i % 2 else (44, 120, 140))
            d.line((x, 84 + i * 5, x + f * 5, 84 + i * 5), (240, 240, 235))
    looks = (Look(DARK, "mop", (24, 22, 30), (14, 12, 20), (240, 240, 235)), Look(BROWN, "mop", (190, 40, 50), (130, 26, 40), (20, 18, 26), (30, 28, 40), shades=True),
             Look(DARK, "curly", (240, 240, 235), shirt=None), Look(BROWN, "curly", (240, 236, 226), (190, 186, 180), (40, 40, 60), tie=(250, 90, 150)),
             Look(BROWN, "short", (50, 60, 120), (34, 42, 88), None, (30, 28, 40)))
    strokes(d, p, looks, dict(shell=(90, 220, 200), trim=(250, 214, 80), riser=(30, 16, 48)), (24, 12, 40))
    crowd(d, p, (12, 6, 22), (250, 90, 150))
    return finish(im, p, ((104, 104, (255, 190, 230)), (164, 164, (150, 255, 240)), (240, 240, (255, 230, 150))), (16, 4, 34))


@functools.cache
def _box() -> Image.Image:
    im, d = canvas((190, 32, 34))
    r = random.Random(3)
    for _ in range(700):                                      # worn cardboard
        x, y = r.randint(0, W), r.randint(0, 121)
        d.line((x, y, x + r.randint(1, 6), y), r.choice(((180, 28, 32), (198, 40, 40))))
    d.rectangle((0, 0, W, 6), (140, 22, 28))
    d.rectangle((92, 10, 228, 34), CREAM)                     # the label
    d.rectangle((94, 12, 226, 32), CREAM, (190, 32, 34))
    write(d, (W - text_width("COMEDOWN")) // 2, 14, "COMEDOWN", (40, 24, 28))
    write(d, (W - text_width("MACHINE")) // 2, 24, "MACHINE", (190, 32, 34))
    boards(d, (120, 22, 28), (98, 18, 24), CREAM, (40, 8, 14))
    return im


@gig("the tape", STROKES, "Comedown Machine",
     "Tap Out|All the Time|One Way Trigger|Welcome to Japan|80's Comedown Machine|80s Comedown Machine|50/50|50 50|Slow Animals|"
     "Partners in Crime|Chances|Happy Ending|Call It Fate, Call It Karma|Call It Fate Call It Karma", reels=(160, 60))
def tape(p: Pose) -> Image.Image:
    """The box of a tape, all red, with the tape running."""
    im = _box().copy()
    d = ImageDraw.Draw(im)
    black, silver = (34, 20, 24), (222, 210, 196)
    for x, full in ((52, 30), (268, 22)):
        d.ellipse((x - 41, 21, x + 41, 103), black)
        d.ellipse((x - 39, 23, x + 39, 101), silver)
        a = p.time * 1.6
        for k in range(3):                                    # the holes show the tape
            b = a + k * TAU / 3
            cx, cy = x + 24 * math.cos(b), 62 + 24 * math.sin(b)
            d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), (92, 50, 40) if full > 25 else (130, 26, 30))
        d.ellipse((x - 9, 53, x + 9, 71), CREAM)
        d.ellipse((x - 3, 59, x + 3, 65), black)
        d.line((x, 62, x + 8 * math.cos(a), 62 + 8 * math.sin(a)), black, 2)
    d.line([(76, 96), (120, 106), (200, 106), (246, 95)], (92, 50, 40), 2)
    for i in range(20):                                       # needles are for the lounge: here, lights
        on = float(p.bands[i + 4]) * 5
        for j in range(5):
            if j < on:
                d.rectangle((111 + i * 5, 50 - j * 3, 113 + i * 5, 51 - j * 3), CREAM if j < 4 else (255, 200, 60))
    looks = (Look(DARK, "mop", (36, 24, 30), (22, 14, 20), CREAM), Look(DARK, "mop", (30, 26, 34), (18, 16, 22), (190, 32, 34), (40, 34, 44)),
             Look(DARK, "curly", (236, 220, 190), shirt=None), Look(BROWN, "curly", (232, 214, 180), (188, 168, 136), (40, 24, 28), tie=(190, 32, 34)),
             Look(BROWN, "short", (70, 50, 54), (50, 34, 40), CREAM))
    strokes(d, p, looks, dict(shell=(240, 218, 172), trim=(40, 24, 28), skin=(250, 240, 220), riser=(84, 16, 22)), (70, 12, 18))
    crowd(d, p, (24, 6, 12), (240, 120, 90))
    warm = (255, 210, 170)
    return finish(im, p, ((104, 104, warm), (164, 164, warm), (240, 240, warm)), (50, 4, 10))


@functools.cache
def _wall(frame: int) -> Image.Image:
    """A painted wall. Its lines are drawn again and again, so they tremble."""
    im, d = canvas((230, 190, 52))
    r = random.Random(17)
    for box, color in (((0, 0, 92, 60), (52, 110, 176)), ((92, 0, 210, 34), (236, 226, 200)), ((226, 0, W, 70), (206, 62, 48)),
                       ((0, 60, 60, 122), (30, 28, 34)), ((250, 70, W, 122), (72, 150, 130)), ((120, 34, 226, 122), (232, 196, 70))):
        d.rectangle(box, color)
        for _ in range(70):
            x, y = r.randint(box[0], box[2]), r.randint(box[1], box[3])
            d.line((x, y, min(box[2], x + r.randint(3, 16)), y + r.randint(-1, 1)), tuple(max(0, min(255, c + r.choice((-16, 14)))) for c in color))
    shake = random.Random(frame)
    j = lambda v: v + shake.uniform(-0.9, 0.9)
    pen = lambda points, color, wide=2: d.line([(j(x), j(y)) for x, y in points], color, wide)
    ink, white = (22, 18, 22), (244, 240, 230)
    # a big bird, looking left
    d.polygon([(118, 58), (138, 42), (166, 44), (196, 66), (214, 88), (176, 92), (142, 84)], (40, 60, 110))
    pen([(98, 56), (118, 50), (132, 36), (148, 40), (168, 44), (198, 66), (220, 92), (178, 94), (142, 86), (120, 66), (98, 56)], ink, 3)
    pen([(98, 56), (120, 58)], ink)
    for k in range(5):
        pen([(150 + k * 11, 54 + k * 5), (160 + k * 11, 84)], (230, 120, 50) if k % 2 else white)
    d.ellipse((129, 44, 136, 51), white, ink)
    d.point((132, 47), ink)
    pen([(152, 88), (150, 106), (142, 110)], ink)
    pen([(168, 92), (168, 108), (160, 112)], ink)
    pen([(122, 30), (120, 16), (128, 24), (134, 12), (140, 24), (148, 16), (146, 30), (122, 30)], (206, 62, 48), 2)      # a crown
    for k in range(6):                                        # words crossed out, sums and boxes
        pen([(8, 8 + k * 7), (20 + k * 11 % 44, 9 + k * 7)], white, 1)
        pen([(270 + k % 2 * 4, 80 + k * 6), (312, 80 + k * 6)], ink, 1)
    pen([(6, 22), (50, 24)], ink)
    pen([(60, 12), (82, 12), (82, 34), (60, 34), (60, 12), (82, 34)], white)
    pen([(240, 14), (262, 10), (270, 28), (252, 40), (238, 28), (240, 14)], white)        # a face
    pen([(246, 20), (250, 22)], ink)
    pen([(258, 19), (262, 20)], ink)
    for k in range(5):
        pen([(246 + k * 4, 29), (246 + k * 4, 33)], white, 1)
    for k in range(4):
        pen([(10 + k * 12, 70), (16 + k * 12, 92), (8 + k * 12, 112)], [(230, 190, 52), (206, 62, 48), white, (52, 110, 176)][k])
    boards(d, (92, 82, 80), (76, 66, 66), (244, 240, 230), (24, 20, 26))
    for _ in range(60):
        x, y = r.randint(0, W), r.randint(125, 156)
        d.rectangle((x, y, x + r.randint(0, 3), y + 1), r.choice(((230, 190, 52), (206, 62, 48), (52, 110, 176), white)))
    return im


@gig("the wall", STROKES, "The New Abnormal",
     "The Adults Are Talking|Selfless|Brooklyn Bridge to Chorus|Bad Decisions|Eternal Summer|At the Door|"
     "Why Are Sundays So Depressing|Not the Same Anymore|Ode to the Mets", painting=(160, 60))
def wall(p: Pose) -> Image.Image:
    """A wall in New York, painted in a hurry."""
    im = _wall(int(p.time * 5) % 4).copy()
    d = ImageDraw.Draw(im)
    looks = (Look(DARK, "mop", (30, 28, 34), (18, 16, 22), (230, 226, 220)), Look(DARK, "short", (240, 236, 226), (190, 184, 176), (206, 62, 48), (40, 38, 50)),
             Look(DARK, "curly", (72, 150, 130), shirt=None), Look(BROWN, "curly", (196, 60, 90), (140, 40, 66), CREAM, (40, 38, 50)),
             Look(BROWN, "short", (60, 70, 100), (42, 50, 76), None, (36, 34, 44)))
    strokes(d, p, looks, dict(shell=(52, 110, 176), trim=(244, 240, 230), riser=(52, 46, 52)), (56, 50, 54))
    crowd(d, p, (16, 13, 18), (244, 220, 150))
    white = (255, 244, 220)
    return finish(im, p, ((104, 104, white), (164, 164, white), (240, 240, white)), (24, 16, 34))


@functools.cache
def _prairie() -> Image.Image:
    im = sky([(0, (44, 60, 116)), (36, (130, 90, 130)), (66, (226, 120, 90)), (96, (252, 190, 110)), (112, (255, 226, 160))])
    d, r = ImageDraw.Draw(im), random.Random(14)
    for x, y, w in ((30, 22, 60), (120, 14, 80), (226, 30, 70), (70, 42, 44)):                 # clouds
        for k in range(7):
            cx = x + r.randint(0, w)
            d.ellipse((cx - 12, y - r.randint(1, 4), cx + 12, y + r.randint(2, 4)), (240, 156, 130))
    d.ellipse((196, 76, 228, 108), (255, 244, 200))
    for x0, x1, top in ((10, 60, 74), (68, 92, 82), (258, 312, 70)):       # mesas
        d.polygon([(x0 - 12, 112), (x0, top), (x1, top), (x1 + 14, 112)], (150, 70, 74))
        d.polygon([(x1 - 8, top), (x1, top), (x1 + 14, 112), (x1 - 2, 112)], (112, 50, 66))
        for y in range(top + 6, 108, 7):
            d.line((x0 - 2, y, x1, y), (132, 60, 70))
    d.rectangle((0, 110, W, 124), (176, 96, 62))
    d.rectangle((0, 122, W, H), (196, 124, 74))
    for _ in range(300):
        x, y = r.randint(0, W), r.randint(112, 178)
        d.line((x, y, x + r.randint(1, 6), y), r.choice(((214, 144, 88), (168, 98, 62))))
    for x, y, s in ((14, 134, 1.0), (306, 138, 1.2)):         # cactus
        c = (54, 74, 60)
        d.rounded_rectangle((x - 3 * s, y - 34 * s, x + 3 * s, y + 8), 3, c)
        for f, up in ((-1, 14), (1, 20)):
            d.line([(x, y - up * s), (x + 9 * f * s, y - up * s), (x + 9 * f * s, y - (up + 10) * s)], c, 4)
    return im


def _rider(d, x: float, p: Pose) -> None:
    """At full gallop, against the light."""
    c, t = (62, 28, 44), p.time * 11
    y = 92 - round(2 * abs(math.sin(t / 2)))
    d.ellipse((x, y, x + 24, y + 9), c)
    d.line((x + 21, y + 4, x + 30, y - 6), c, 5)
    d.line((x + 29, y - 6, x + 36, y - 3), c, 4)
    d.line((x + 2, y + 3, x - 8, y + 1 + 2 * math.sin(t)), c, 2)
    for at, phase in ((4, 0), (7, 0.9), (18, 2.6), (21, 3.4)):
        a = 0.9 * math.sin(t + phase)
        kx, ky = x + at + 7 * math.sin(a), y + 7 + 6 * math.cos(a)
        b = a - 0.6 - 0.5 * math.cos(t + phase)
        d.line([(x + at, y + 6), (kx, ky), (kx + 7 * math.sin(b), ky + 7 * math.cos(b))], c, 2)
    d.line((x + 12, y + 2, x + 14, y - 9), c, 4)
    d.line((x + 13, y - 7, x + 24, y - 3), c, 2)
    d.ellipse((x + 12, y - 15, x + 17, y - 10), c)
    d.line((x + 8, y - 14, x + 21, y - 14), c)
    d.rectangle((x + 12, y - 18, x + 17, y - 14), c)
    for i in range(12):
        q = (p.time * 1.6 + i / 12) % 1
        r = 1 + 3 * q
        d.ellipse((x - 4 - q * 30 - r, 112 - q * 6 - r * (i % 3) - r, x - 4 - q * 30 + r, 112 - q * 6 - r * (i % 3) + r), (226, 160, 112))


@gig("the prairie", STROKES, "Reality Awaits",
     "Psycho Shit|Dine N'Dash|Lonely in the Future|Falling Out of Love|Going to Babble On|Going Shopping|Liar's Remorse|"
     "The Fruits of Conquest|Tyrants of the Mellow Moon", horizon=(160, 80))
def prairie(p: Pose) -> Image.Image:
    """The cowboy of the cover rides by, behind the band."""
    im = _prairie().copy()
    d = ImageDraw.Draw(im)
    _rider(d, p.time * 22 % 420 - 50, p)
    looks = (Look(DARK, "mop", (40, 36, 44), (26, 22, 30), (220, 210, 196), hat=(50, 36, 34)), Look(DARK, "short", (150, 60, 44), (108, 42, 34), CREAM, (50, 60, 92), shades=True),
             Look(DARK, "curly", (226, 210, 180), shirt=None), Look(BROWN, "curly", (92, 120, 150), (64, 88, 116), CREAM, (60, 50, 56)),
             Look(BROWN, "short", (120, 84, 56), (86, 60, 42), (40, 34, 40), (50, 60, 92), hat=(210, 184, 140)))
    strokes(d, p, looks, dict(shell=(170, 70, 44), trim=(250, 220, 160), riser=(132, 78, 54)), (146, 86, 56))
    crowd(d, p, (52, 24, 36), (255, 190, 120), arms=False)
    sun = (255, 220, 150)
    return finish(im, p, (), (70, 24, 60), ((212, 92, 90, sun),))


# the one that was here first
gig("the lounge", AM, ("Tranquility Base Hotel & Casino", "Tranquility Base Hotel and Casino"),
    "Star Treatment|One Point Perspective|American Sports|Tranquility Base Hotel & Casino|Golden Trunks|Four Out of Five|"
    "The World's First Ever Monster Truck Front Flip|Science Fiction|She Looks Like Fun|Batphone|The Ultracheese|Anyways",
    singer=(72, 112), drums=(160, 96), left=(110, 116), window=(200, 62))(lounge.paint)
