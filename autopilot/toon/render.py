"""Draws an animated explainer for each episode: a new cast and colour theme, lip-synced characters, a close-up hook
in the first second, info cards, quick cuts and dissolves between places. Then it encodes the video with ffmpeg."""
import hashlib
import math
import random
import re
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import cast as casting
from . import config
from .characters import draw_person  # people, dressed-up animals and robots
from .drawing import (CAPTION_Y, SAFE_LEFT, SAFE_RIGHT, WHITE, bold, circle, draw_caption, ease, fit, heavy,
                      label, pop, rrect, wrap)

W, H = config.WIDTH, config.HEIGHT
BASE_GROUND = 1180  # where the floor is drawn in the scenery
SCENE_SHIFT = 170  # the whole scene sits this much lower, so it fills the frame instead of leaving an empty bottom
GROUND = BASE_GROUND + SCENE_SHIFT
GAP_SECONDS = 0.12
INK = (28, 22, 30)
SOFT_INK = (60, 56, 72)
OUTLINE = (22, 16, 26)
SERIES_NAME = config.SERIES_NAME
SHADE_TOP = 1390
CUT_EVERY = 1.7  # seconds between hard cuts from the wide shot to a close-up of the speaker
CARD_TOP = 250
CARD_SCALE = .8  # characters step back while an info card is on screen
ORDER = ("learner", "friend", "guide")  # left to right on stage
# The first second (22 Dec 2026: Studio showed 58.5% of this channel's viewers swiping away, with the old slow
# pull-out and a 3-line title block). The cartoon channel's fix for the same problem: open close on the speaker's
# reaction with 2 to 4 huge hook words, then glide out into the story.
HOOK_SECONDS = 1.6  # how long the opening close-up and the big hook words last
HOOK_SETTLE = .5  # the glide from the opening close-up into the first wide shot
BLEND_SECONDS = .25  # a new place dissolves in from the last one (it used to flash white)
OUTRO_BLEND = .3  # the story dissolves into the thank-you card
HEADLINE_TOP = 128
WAIT_LINE = "ASLI JAWAB END MEIN..."  # true: the last scene always gives the answer
STRONG = ("shocked", "angry", "laughing")
_RING = [min(255, v * 6) for v in range(256)]
_OFF_FONT = re.compile(r"[^\x20-\x7E -ɏ–—‘-‟•…]")


def screen_text(text: str) -> str:
    """Text the bundled fonts can draw: the rupee sign becomes Rs, and emoji are dropped."""
    text = _OFF_FONT.sub("", (text or "").replace("₹", "Rs "))
    return re.sub(r"\s+", " ", text).strip()


def has_card(scene: dict) -> bool:
    return (scene.get("card") or {}).get("kind", "none") != "none"


def hook_words(story: dict) -> str:
    """The 2 to 4 big words shown on the first frame: the thumbnail's hook, or the title's first words."""
    text = screen_text(story.get("thumbnail_text") or "")
    return (text or " ".join(screen_text(story.get("title", "")).split()[:4])).upper()


def hook_lines(story: dict):
    """The hook words in at most 2 lines, as big as fits (up to 118 px), so every word shows: a 22-character hook
    such as "COOKER KYUN CHILLATA?" needs 3 lines at 118 px, and the third line would be cut off."""
    return _fit_lines(hook_words(story), SAFE_RIGHT - SAFE_LEFT - 40, 118, 72, 2, heavy)


def smooth(t: float) -> float:
    """Smootherstep: starts and ends at rest, for dissolves and glides that never jerk."""
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6 - 15) + 10)


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------- backgrounds ----------

def _sky(draw, top, bottom, a, b, scale):
    for y in range(0, bottom * scale, 4):
        t = y / (bottom * scale)
        color = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
        draw.rectangle((0, y, W * scale, y + 4), fill=color)


def _window(draw, x, y, w, h, s, sky=(140, 210, 255)):
    draw.rounded_rectangle((x * s, y * s, (x + w) * s, (y + h) * s), 14 * s, fill=(250, 244, 230))
    draw.rectangle(((x + 18) * s, (y + 18) * s, (x + w - 18) * s, (y + h - 18) * s), fill=sky)
    draw.rectangle(((x + w / 2 - 6) * s, (y + 18) * s, (x + w / 2 + 6) * s, (y + h - 18) * s), fill=(250, 244, 230))


def _tree(draw, x, y, s, size=1.0):
    draw.rectangle(((x - 22 * size) * s, (y - 160 * size) * s, (x + 22 * size) * s, y * s), fill=(120, 80, 50))
    for dx, dy, r in ((0, -260, 120), (-90, -200, 90), (90, -200, 90)):
        draw.ellipse(((x + (dx - r) * size) * s, (y + (dy - r) * size) * s,
                      (x + (dx + r) * size) * s, (y + (dy + r) * size) * s), fill=(60, 170, 90))


# ---------- topic scenes: the place the science happens, so the picture shows the story ----------

def _box(d, x0, y0, x1, y1, s, fill, radius=0):
    if radius:
        d.rounded_rectangle((x0 * s, y0 * s, x1 * s, y1 * s), radius * s, fill=fill)
    else:
        d.rectangle((x0 * s, y0 * s, x1 * s, y1 * s), fill=fill)


def _dot(d, x, y, r, s, fill):
    d.ellipse(((x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s), fill=fill)


def _gear(d, cx, cy, r, s, color, hole):
    for k in range(10):
        angle = k / 10 * math.tau
        _dot(d, cx + math.cos(angle) * r, cy + math.sin(angle) * r, r * .24, s, color)
    _dot(d, cx, cy, r, s, color)
    _dot(d, cx, cy, r * .35, s, hole)


def _scene_lift(d, floor, s):
    """Inside a lift: steel walls, closed doors, the floor display and the button panel."""
    _box(d, 0, 0, W, floor, s, (176, 184, 198))
    for x in range(0, W, 130):
        _box(d, x, 0, x + 5, floor, s, (150, 158, 174))
    _box(d, 290, 360, 790, floor, s, (200, 208, 220))
    _box(d, 536, 360, 544, floor, s, (96, 102, 118))
    _box(d, 430, 230, 650, 320, s, (28, 28, 38), 14)
    d.polygon([(540 * s, 250 * s), (575 * s, 300 * s), (505 * s, 300 * s)], fill=(255, 80, 80))
    _box(d, 870, 540, 970, 880, s, (126, 132, 148), 16)
    for row in range(5):
        _dot(d, 920, 590 + row * 60, 18, s, (255, 214, 90) if row == 2 else (226, 230, 238))
    _box(d, 0, 930, 250, 950, s, (226, 228, 236), 8)
    d.rectangle((0, floor * s, W * s, H * s), fill=(84, 88, 100))


def _scene_lab(d, floor, s):
    """A science lab: shelves of bottles, a bench with glowing flasks."""
    _box(d, 0, 0, W, floor, s, (222, 238, 250))
    for y in (380, 560):
        _box(d, 60, y, 1020, y + 18, s, (150, 120, 90))
        for k, x in enumerate(range(100, 1000, 120)):
            color = [(90, 200, 255), (255, 120, 160), (140, 230, 120), (255, 200, 80)][k % 4]
            _box(d, x, y - 70, x + 44, y, s, color, 10)
    _box(d, 0, 880, W, 940, s, (70, 80, 100))
    for k, x in enumerate((160, 420, 700, 900)):
        color = [(90, 230, 200), (255, 110, 150), (160, 140, 255), (255, 210, 70)][k]
        _dot(d, x, 840, 44, s, color)
        _box(d, x - 12, 760, x + 12, 812, s, (220, 236, 245))
    d.rectangle((0, floor * s, W * s, H * s), fill=(182, 192, 206))


def _scene_space(d, floor, s):
    """Space: deep sky, stars, a ringed planet; the characters stand on a grey moon."""
    _sky(d, 0, floor, (6, 8, 30), (46, 22, 90), s)
    rng = random.Random("space")
    for _ in range(120):
        _dot(d, rng.uniform(0, W), rng.uniform(0, floor - 60), rng.uniform(1.5, 4), s, (255, 250, 230))
    _dot(d, 760, 420, 120, s, (255, 170, 90))
    d.ellipse((560 * s, 400 * s, 960 * s, 450 * s), outline=(255, 220, 160), width=10 * s)
    _dot(d, 200, 260, 50, s, (200, 210, 230))
    d.rectangle((0, floor * s, W * s, H * s), fill=(128, 128, 142))
    for x, y, r in ((160, floor + 60, 40), (620, floor + 140, 60), (940, floor + 40, 30)):
        d.ellipse(((x - r) * s, (y - r * .4) * s, (x + r) * s, (y + r * .4) * s), fill=(104, 104, 118))


def _scene_sea(d, floor, s):
    """The sea: sky, sun, waves and a small boat; the characters stand on sand."""
    _sky(d, 0, floor, (110, 196, 255), (220, 244, 255), s)
    _dot(d, 860, 240, 80, s, (255, 222, 90))
    _box(d, 0, 620, W, floor, s, (40, 130, 200))
    for y in range(650, floor, 60):
        shift = (y // 60 % 2) * 70
        for x in range(0, W, 140):
            d.arc(((x + shift) * s, y * s, (x + 100 + shift) * s, (y + 30) * s), 200, 340,
                  fill=(200, 236, 255), width=5 * s)
    d.polygon([(220 * s, 640 * s), (440 * s, 640 * s), (400 * s, 690 * s), (260 * s, 690 * s)], fill=(150, 90, 50))
    d.polygon([(330 * s, 470 * s), (330 * s, 630 * s), (420 * s, 630 * s)], fill=(250, 250, 250))
    d.rectangle((0, floor * s, W * s, H * s), fill=(236, 212, 160))


def _scene_sky(d, floor, s):
    """Open nature: blue sky, clouds, birds and green hills."""
    _sky(d, 0, floor, (100, 180, 255), (210, 240, 255), s)
    for cx, cy in ((220, 300), (720, 220), (900, 420)):
        for dx, r in ((-60, 50), (0, 70), (60, 50)):
            _dot(d, cx + dx, cy, r, s, (255, 255, 255))
    for x, y in ((420, 360), (470, 330), (520, 370)):
        d.arc(((x - 20) * s, y * s, (x + 20) * s, (y + 20) * s), 200, 340, fill=(40, 40, 60), width=4 * s)
    for cx, r, color in ((200, 360, (110, 190, 110)), (760, 420, (90, 170, 100))):
        d.ellipse(((cx - r) * s, (floor - r * .5) * s, (cx + r) * s, (floor + r * .5) * s), fill=color)
    d.rectangle((0, floor * s, W * s, H * s), fill=(110, 200, 100))


def _scene_factory(d, floor, s):
    """A factory: big gears, pipes and a conveyor belt."""
    _box(d, 0, 0, W, floor, s, (84, 92, 108))
    for y in (200, 260):
        _box(d, 0, y, W, y + 26, s, (190, 120, 60))
    _gear(d, 230, 520, 110, s, (150, 156, 170), (84, 92, 108))
    _gear(d, 400, 400, 70, s, (200, 170, 80), (84, 92, 108))
    _gear(d, 860, 560, 90, s, (150, 156, 170), (84, 92, 108))
    _box(d, 60, 860, 1020, 900, s, (40, 40, 48), 20)
    for x in range(100, 1000, 110):
        _dot(d, x, 880, 14, s, (120, 126, 140))
    for x in (300, 600):
        _box(d, x, 790, x + 90, 860, s, (220, 170, 90), 8)
    d.rectangle((0, floor * s, W * s, H * s), fill=(62, 66, 78))


EXTRA_SCENES = {"lift": _scene_lift, "lab": _scene_lab, "space": _scene_space, "sea": _scene_sea,
                "sky": _scene_sky, "factory": _scene_factory}


def _studio(d, theme, floor, s):
    """A bright show-set backdrop in this episode's colours."""
    top_color, bottom_color = theme["sky"]
    _sky(d, 0, floor, top_color, bottom_color, s)
    rng = random.Random(theme["name"])
    for _ in range(9):
        cx, cy, r = rng.uniform(0, W), rng.uniform(150, floor - 150), rng.uniform(60, 210)
        d.ellipse(((cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s), fill=_mix(bottom_color, WHITE, .18))
    for x in range(50, W, 90):
        for y in range(80, floor - 60, 90):
            d.ellipse(((x - 5) * s, (y - 5) * s, (x + 5) * s, (y + 5) * s), fill=_mix(top_color, WHITE, .35))
    for k, y in enumerate((floor - 330, floor - 260)):
        d.rectangle((0, y * s, W * s, (y + 26) * s), fill=_mix(theme["accent"], bottom_color, .35 * k))
    d.rectangle((0, floor * s, W * s, H * s), fill=_mix(top_color, (0, 0, 0), .35))
    d.rectangle((0, floor * s, W * s, (floor + 16) * s), fill=theme["accent"])


@lru_cache(maxsize=32)
def background(setting: str, theme_name: str = "electric") -> Image.Image:
    """Static scenery, drawn at 2x and scaled down for smooth edges."""
    s = 2
    img = Image.new("RGB", (W * s, H * s), (255, 255, 255))
    d = ImageDraw.Draw(img)
    floor = BASE_GROUND + 20
    if setting in EXTRA_SCENES:
        EXTRA_SCENES[setting](d, floor, s)
    elif setting == "studio":
        _studio(d, next(t for t in casting.THEMES if t["name"] == theme_name), floor, s)
    elif setting in ("home", "kitchen", "office"):
        wall = {"home": (255, 226, 180), "kitchen": (200, 236, 226), "office": (214, 226, 246)}[setting]
        d.rectangle((0, 0, W * s, floor * s), fill=wall)
        d.rectangle((0, floor * s, W * s, H * s), fill={"home": (170, 110, 70), "kitchen": (150, 150, 160),
                                                        "office": (110, 120, 140)}[setting])
        if setting == "home":
            _window(d, 120, 330, 330, 300, s)
            d.rounded_rectangle((600 * s, 380 * s, 880 * s, 560 * s), 10 * s, fill=(250, 200, 90))
            d.rounded_rectangle((620 * s, 400 * s, 860 * s, 540 * s), 6 * s, fill=(110, 180, 230))
            d.rounded_rectangle((560 * s, 930 * s, 1040 * s, 1100 * s), 40 * s, fill=(200, 70, 70))
            d.rounded_rectangle((540 * s, 860 * s, 1060 * s, 960 * s), 40 * s, fill=(220, 90, 90))
        elif setting == "kitchen":
            for x in range(0, W, 90):
                for y in range(260, 760, 90):
                    d.rectangle((x * s + 4, y * s + 4, (x + 88) * s, (y + 88) * s), fill=(220, 246, 238))
            d.rectangle((0, 900 * s, W * s, 960 * s), fill=(120, 90, 70))
            d.rectangle((0, 960 * s, W * s, floor * s), fill=(170, 130, 100))
            d.rounded_rectangle((700 * s, 760 * s, 860 * s, 900 * s), 30 * s, fill=(170, 170, 180))
            d.rectangle((770 * s, 720 * s, 790 * s, 760 * s), fill=(60, 60, 60))
        else:
            d.rounded_rectangle((80 * s, 860 * s, 1000 * s, 920 * s), 10 * s, fill=(150, 100, 60))
            d.rounded_rectangle((640 * s, 640 * s, 900 * s, 840 * s), 12 * s, fill=(40, 44, 56))
            d.rectangle((660 * s, 660 * s, 880 * s, 820 * s), fill=(90, 200, 250))
            d.ellipse((150 * s, 330 * s, 330 * s, 510 * s), fill=WHITE, outline=INK, width=8 * s)
            d.line((240 * s, 420 * s, 240 * s, 360 * s), fill=INK, width=8 * s)
            d.line((240 * s, 420 * s, 290 * s, 420 * s), fill=INK, width=8 * s)
    else:
        night = setting == "night_terrace"
        _sky(d, 0, floor, (20, 24, 70) if night else (120, 200, 255), (70, 60, 140) if night else (220, 244, 255), s)
        rng = random.Random(setting)
        if night:
            for _ in range(70):
                x, y = rng.uniform(0, W), rng.uniform(150, 800)
                d.ellipse(((x - 3) * s, (y - 3) * s, (x + 3) * s, (y + 3) * s), fill=(255, 250, 220))
            d.ellipse((760 * s, 260 * s, 920 * s, 420 * s), fill=(255, 246, 200))
            d.rectangle((0, 980 * s, W * s, floor * s), fill=(150, 140, 160))
            d.rectangle((120 * s, 760 * s, 330 * s, 980 * s), fill=(60, 60, 70))
        else:
            d.ellipse((800 * s, 200 * s, 960 * s, 360 * s), fill=(255, 222, 90))
        if setting in ("street", "market"):
            for i, x in enumerate(range(-40, W, 230)):
                h = 380 + rng.randint(0, 260)
                color = rng.choice([(255, 180, 120), (180, 140, 220), (120, 200, 190), (250, 210, 110)])
                d.rectangle((x * s, (floor - h) * s, (x + 210) * s, floor * s), fill=color)
                for wy in range(floor - h + 40, floor - 120, 110):
                    for wx in (x + 30, x + 120):
                        d.rectangle((wx * s, wy * s, (wx + 60) * s, (wy + 70) * s), fill=(255, 246, 210))
        if setting == "market":
            for i, x in enumerate((60, 400, 740)):
                for k in range(6):
                    color = (230, 60, 60) if k % 2 == 0 else WHITE
                    d.rectangle(((x + k * 47) * s, 760 * s, (x + (k + 1) * 47) * s, 840 * s), fill=color)
                d.rectangle((x * s, 840 * s, (x + 280) * s, floor * s), fill=(150, 100, 60))
                for k in range(5):
                    fruit = [(250, 150, 30), (240, 60, 60), (120, 200, 60)][(i + k) % 3]
                    d.ellipse(((x + 20 + k * 52) * s, 860 * s, (x + 66 + k * 52) * s, 906 * s), fill=fruit)
        if setting == "park":
            _tree(d, 150, floor, s, 1.1)
            _tree(d, 930, floor, s, .9)
            d.rounded_rectangle((420 * s, 1000 * s, 760 * s, 1040 * s), 8 * s, fill=(150, 100, 60))
        if setting == "railway":
            d.rounded_rectangle((-40 * s, 520 * s, (W + 40) * s, 1000 * s), 40 * s, fill=(40, 90, 170))
            for x in range(40, W, 200):
                d.rounded_rectangle((x * s, 600 * s, (x + 140) * s, 740 * s), 16 * s, fill=(210, 236, 255))
            d.rectangle((0, 880 * s, W * s, 920 * s), fill=(250, 200, 40))
        ground = {"street": (110, 110, 120), "market": (190, 160, 120), "park": (110, 200, 100),
                  "night_terrace": (120, 110, 130), "railway": (170, 170, 170)}[setting]
        d.rectangle((0, floor * s, W * s, H * s), fill=ground)
        if setting == "street":
            for x in range(0, W, 200):
                d.rectangle((x * s, (floor + 150) * s, (x + 110) * s, (floor + 170) * s), fill=WHITE)
    # A darker line where the floor meets the wall or road gives the scene depth
    d.rectangle((0, (floor - 4) * s, W * s, (floor + 6) * s), fill=(0, 0, 0))
    img = img.resize((W, H), Image.LANCZOS)
    # Move the whole scene down so the characters fill the frame; the top strip of wall or sky is stretched to fill
    shifted = Image.new("RGB", (W, H))
    shifted.paste(img.crop((0, 0, W, 40)).resize((W, SCENE_SHIFT), Image.BILINEAR), (0, 0))
    shifted.paste(img.crop((0, 0, W, H - SCENE_SHIFT)), (0, SCENE_SHIFT))
    shifted.paste((10, 8, 20), (0, 0, W, H), _vignette())
    return shifted.convert("RGBA")


@lru_cache(maxsize=1)
def _vignette() -> Image.Image:
    """Soft dark corners that pull the eye to the characters."""
    y, x = np.ogrid[0:H, 0:W]
    distance = np.sqrt(((x - W / 2) / (W * .78)) ** 2 + ((y - H * .42) / (H * .72)) ** 2)
    return Image.fromarray(np.clip((distance - .55) * 300, 0, 110).astype(np.uint8), "L")


@lru_cache(maxsize=1)
def _bottom_shade() -> Image.Image:
    """Gradient behind the captions so they stay readable on any scenery, even while the camera moves."""
    rows = np.clip((np.arange(H - SHADE_TOP) / 180) * 150, 0, 150).astype(np.uint8)
    return Image.fromarray(np.repeat(rows[:, None], W, axis=1), "L")


# ---------- effects ----------

def draw_effect(img, draw, emotion, x, top, t, accent=None):
    """Small effects that live in the scene itself (they move with the camera)."""
    if emotion == "angry":
        for side in (-1, 1):
            puff = 20 + (t * 60) % 40
            circle(img, x + side * 90, top - 10 - puff, 22 + puff / 3, (240, 240, 240), 170)
    elif emotion == "sad":
        drop = (t * 160) % 120
        circle(img, x - 40, top + 150 + drop, 12, (120, 200, 255))


@lru_cache(maxsize=64)
def _font(size: int):
    return heavy(max(10, size))


def _star(cx, cy, radius, spin=0.0, points=5, inner=.45):
    return [(cx + math.cos(spin + i * math.pi / points) * radius * (1 if i % 2 == 0 else inner),
             cy + math.sin(spin + i * math.pi / points) * radius * (1 if i % 2 == 0 else inner))
            for i in range(points * 2)]


def _exclaim(draw, x, y, height, tilt):
    """A big red '!' (a tapered bar and a dot) with a black outline, tilted by `tilt` radians."""
    def at(u, v):
        return (x + (u * math.cos(tilt) - v * math.sin(tilt)) * height,
                y + (u * math.sin(tilt) + v * math.cos(tilt)) * height)

    line = max(2, int(height * .06))
    draw.polygon([at(-.17, -.5), at(.17, -.5), at(.09, .22), at(-.09, .22)], fill=(240, 48, 48), outline=OUTLINE,
                 width=line)
    cx, cy = at(0, .42)
    r = height * .11
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(240, 48, 48), outline=OUTLINE, width=line)


def _heart(draw, x, y, r, fill=(255, 84, 140)):
    for grow, color in ((1.18, OUTLINE), (1.0, fill)):
        rr = r * grow
        for side in (-1, 1):
            draw.ellipse((x + side * r * .5 - rr * .58, y - r * .2 - rr * .58, x + side * r * .5 + rr * .58,
                          y - r * .2 + rr * .58), fill=color)
        draw.polygon([(x - rr * 1.04, y), (x + rr * 1.04, y), (x, y + rr * 1.12)], fill=color)


def draw_reaction(draw, x, y, emotion: str, t: float, size: float) -> None:
    """The speaker's cartoon reaction beside the top of their head (x, y on screen): a red '!' and shock lines on
    a shock, '?' marks bobbing when confused, 'HA' letters bubbling up from a laugh, hearts floating up when happy,
    a little rain cloud when sad and sparkles round a smug grin. They replaced the comic 'KYA?!' stars, which
    looked dated (the same change as the cartoon channel, 21-22 Dec 2026)."""
    side = 1 if x < W / 2 else -1  # towards the middle of the frame, where there is room
    if emotion == "shocked":
        grow = pop(t / .22) * (1 - ease(max(0.0, t - 1.5) / .25))
        if grow > .05:
            tilt = side * .14 + math.sin(t * 9) * .1 * max(0.0, 1 - t)
            _exclaim(draw, x + side * 125 * size, y - 20 * size, 140 * size * grow, tilt)
        if t < .5:
            reach = 30 + 70 * ease(t / .2)
            for k in range(3):
                a = math.radians(-90 - side * (40 + 30 * k))
                draw.line((x + math.cos(a) * 40 * size, y + math.sin(a) * 40 * size,
                           x + math.cos(a) * (40 + reach) * size, y + math.sin(a) * (40 + reach) * size),
                          fill=OUTLINE, width=max(2, int(8 * size)))
    elif emotion == "confused":
        for k, (offset, big) in enumerate(((110, 100), (-70, 76))):
            grow = pop((t - k * .3) / .25)
            if grow > .05:
                bob = math.sin(t * 4 + k * 1.7) * 10 * size
                label(draw, x + side * offset * size, y - (50 + 40 * k) * size + bob, "?",
                      _font(int(big * size * grow)), (120, 214, 255))
    elif emotion == "laughing":
        for k in range(3):
            age = (t * .95 + k / 3) % 1.0
            grow = min(1.0, age / .15) * (1 - max(0.0, age - .75) / .25)
            if grow > .05:
                px = x + side * (90 + 50 * age) * size * (1 if k % 2 == 0 else -.6)
                label(draw, px, y - (10 + 230 * age) * size, "HA", _font(int(66 * size * grow)), (255, 214, 40))
    elif emotion == "happy":
        for k in range(3):
            age = (t * .7 + k / 3) % 1.0
            grow = min(1.0, age / .2) * (1 - max(0.0, age - .7) / .3)
            if grow > .05:
                _heart(draw, x + (k - 1) * 80 * size + math.sin(age * 6 + k) * 24 * size, y - (20 + 220 * age) * size,
                       26 * size * grow)
    elif emotion == "sad":
        cy = y - 120 * size + math.sin(t * 2) * 6 * size
        for k in range(5):
            age = (t * 2.6 + k / 5) % 1.0
            rx, ry = x + (k - 2) * 34 * size, cy + (30 + 150 * age) * size
            draw.line((rx, ry, rx - 6 * size, ry + 26 * size), fill=(110, 170, 255), width=max(2, int(6 * size)))
        puffs = ((-62, 8, 46), (0, -14, 60), (64, 6, 48), (0, 22, 50))
        for grow, color in ((6, OUTLINE), (0, (128, 136, 156))):
            for dx, dy, radius in puffs:
                rr = radius * size + grow
                draw.ellipse((x + dx * size - rr, cy + dy * size - rr, x + dx * size + rr, cy + dy * size + rr),
                             fill=color)
    elif emotion == "smug" and t > .42:
        for k, (dx, dy) in enumerate(((115, 30), (-100, -25))):
            twinkle = abs(math.sin(t * 5 + k * 1.3))
            draw.polygon(_star(x + side * dx * size, y + dy * size, (14 + 22 * twinkle) * size, 0.0, 4, .3),
                         fill=(255, 250, 200), outline=OUTLINE, width=max(2, int(3 * size)))


def _speed_lines(draw, cx, cy, strength, seed):
    """Manga-style focus lines that rush toward the face on big moments."""
    rng = random.Random(seed)
    for i in range(40):
        angle = i / 40 * math.tau + rng.uniform(-.05, .05)
        inner = rng.uniform(430, 600)
        width = rng.uniform(.006, .018)
        points = [(cx + math.cos(angle) * 1700, cy + math.sin(angle) * 1700),
                  (cx + math.cos(angle + width) * 1700, cy + math.sin(angle + width) * 1700),
                  (cx + math.cos(angle + width / 2) * inner, cy + math.sin(angle + width / 2) * inner)]
        draw.polygon(points, fill=(255, 255, 255, int(150 * strength)))


# ---------- info cards ----------

def _fit_lines(text, width, start, minimum, max_lines, font_fn=bold):
    size = start
    while True:
        font = font_fn(size)
        lines = wrap(text, font, width)
        if len(lines) <= max_lines or size <= minimum:
            return font, lines[:max_lines]
        size -= 2


def _mark(image, draw, cx, cy, good):
    circle(image, cx, cy, 28, (40, 180, 90) if good else (230, 60, 60))
    if good:
        draw.line((cx - 13, cy + 1, cx - 3, cy + 12, cx + 15, cy - 11), fill=WHITE, width=7, joint="curve")
    else:
        draw.line((cx - 11, cy - 11, cx + 11, cy + 11), fill=WHITE, width=7)
        draw.line((cx - 11, cy + 11, cx + 11, cy - 11), fill=WHITE, width=7)


def card_rows(card: dict, duration: float) -> list[dict]:
    """What the card shows, row by row, and when each row appears (seconds into the scene)."""
    kind = card.get("kind", "none")
    lines = [screen_text(line) for line in card.get("lines", []) if screen_text(line)]
    if kind == "none" or not lines:
        return []
    inner = SAFE_RIGHT - SAFE_LEFT - 80
    rows = []
    if kind == "number":
        rows.append({"text": [lines[0]], "font": fit(lines[0], inner, 130, heavy, 60), "fill": INK, "reveal": .15})
        if len(lines) > 1:
            font, wrapped = _fit_lines(lines[1], inner, 44, 32, 2)
            rows.append({"text": wrapped, "font": font, "fill": SOFT_INK, "reveal": .4})
    elif kind == "word":
        font, wrapped = _fit_lines(lines[0], inner, 48, 34, 2)
        rows.append({"text": wrapped, "font": font, "fill": INK, "reveal": .15})
        if len(lines) > 1:
            font, wrapped = _fit_lines(lines[1], inner, 42, 30, 2)
            rows.append({"text": wrapped, "font": font, "fill": SOFT_INK, "reveal": max(.5, duration * .4)})
    elif kind == "steps":
        step = max(.45, duration * .55 / len(lines))
        for index, line in enumerate(lines[:3]):
            line = re.sub(r"^(step\s*)?\d+\s*[.):-]\s*", "", line, flags=re.IGNORECASE) or line  # the badge shows it
            font, wrapped = _fit_lines(line, inner - 80, 44, 32, 2)
            rows.append({"text": wrapped, "font": font, "fill": INK, "reveal": .25 + index * step,
                         "badge": str(index + 1)})
    elif kind == "wrong_right":
        for index, line in enumerate(lines[:2]):
            font, wrapped = _fit_lines(line, inner - 80, 44, 32, 2)
            rows.append({"text": wrapped, "font": font, "fill": INK,
                         "reveal": .15 if index == 0 else max(.6, duration * .4), "mark": index == 1})
    else:  # tip
        for index, line in enumerate(lines[:2]):
            font, wrapped = _fit_lines(line, inner, 46, 32, 2)
            rows.append({"text": wrapped, "font": font, "fill": INK,
                         "reveal": .15 if index == 0 else max(.5, duration * .35)})
    for row in rows:
        row["height"] = len(row["text"]) * row["font"].size * 1.18 + 16
    return rows


def draw_card(image, draw, stage, card: dict, t: float, duration: float):
    """An info card that slides down from the top: a heading pill, then rows that appear as they are said."""
    rows = card_rows(card, duration)
    if not rows:
        return
    x0, width = SAFE_LEFT, SAFE_RIGHT - SAFE_LEFT
    height = 18 + 78 + 16 + sum(row["height"] for row in rows) + 22
    y = CARD_TOP - (1 - ease(t / .25)) * (CARD_TOP + height + 40)
    rrect(image, x0 - 6, y - 6, width + 12, height + 12, 40, INK)
    rrect(image, x0, y, width, height, 34, WHITE)
    rrect(image, x0 + 18, y + 18, width - 36, 78, 39, stage.accent)
    heading = screen_text(card.get("heading", "")).upper() or stage.series_name.upper()
    label(draw, x0 + width / 2, y + 57, heading, fit(heading, width - 90, 50, heavy, 28), INK)
    top = y + 18 + 78 + 16
    right_shown = any(row.get("mark") and t >= row["reveal"] for row in rows)
    for row in rows:
        if t >= row["reveal"]:
            font = row["font"]
            middle = top + row["height"] / 2
            marked = "badge" in row or "mark" in row
            if "badge" in row:
                circle(image, x0 + 68, middle, 28, stage.accent)
                label(draw, x0 + 68, middle, row["badge"], heavy(34), INK)
            elif "mark" in row:
                _mark(image, draw, x0 + 68, middle, row["mark"])
            for k, line in enumerate(row["text"]):
                ly = top + 8 + font.size * (.59 + k * 1.18)
                if marked:
                    label(draw, x0 + 118, ly, line, font, row["fill"], "lm")
                    if row.get("mark") is False and right_shown:
                        draw.line((x0 + 112, ly, x0 + 124 + font.getlength(line), ly), fill=(230, 60, 60), width=6)
                else:
                    label(draw, x0 + width / 2, ly, line, font, row["fill"])
        top += row["height"]


# ---------- characters on stage ----------

def _paste_clipped(dest, sprite, x, y):
    """alpha_composite that also works when the sprite hangs off the frame edge."""
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(sprite.width, W - x), min(sprite.height, H - y)
    if right <= left or bottom <= top:
        return
    if (left, top, right, bottom) != (0, 0, sprite.width, sprite.height):
        sprite = sprite.crop((left, top, right, bottom))
    dest.alpha_composite(sprite, (x + left, y + top))


def _place(world, layer, squash):
    """Adds a bold cartoon outline around a character, squashes or stretches it, and puts it in the scene."""
    box = layer.getbbox()
    if not box:
        return
    pad = 12
    left, top = max(0, box[0] - pad), max(0, box[1] - pad)
    right, bottom = min(W, box[2] + pad), min(H, box[3] + pad)
    sprite = layer.crop((left, top, right, bottom))
    width, height = sprite.size
    small = sprite.getchannel("A").resize((max(1, width // 2), max(1, height // 2)), Image.BILINEAR)
    ring = small.filter(ImageFilter.MaxFilter(7)).resize((width, height), Image.BILINEAR).point(_RING)
    outlined = Image.new("RGBA", (width, height), OUTLINE + (0,))
    outlined.putalpha(ring)
    outlined.alpha_composite(sprite)
    if abs(squash - 1) > .004:
        outlined = outlined.resize((max(1, round(width / squash)), max(1, round(height * squash))), Image.BILINEAR)
    middle = (left + right) / 2
    _paste_clipped(world, outlined, int(middle - outlined.width / 2), int(bottom - outlined.height))


# ---------- scenes ----------

class Stage:
    def __init__(self, story: dict):
        self.story = story
        drawn = casting.generate(story["cast_seed"], story.get("pillar", ""))
        self.looks, self.theme = drawn["looks"], drawn["theme"]
        self.accent = tuple(self.theme["accent"])
        roles = [role for role in dict.fromkeys(story["cast"]) if role in self.looks][:3]
        self.cast = sorted(roles, key=ORDER.index)
        positions = {1: [500], 2: [300, 720], 3: [200, 530, 850]}[len(self.cast)]
        self.home = dict(zip(self.cast, positions))
        self.scale = {1: 1.45, 2: 1.35, 3: 1.16}[len(self.cast)]
        self.series_name = SERIES_NAME
        series = config.PILLARS.get(story.get("pillar", ""), {}).get("label", "")
        episode = story.get("episode")
        self.series_label = f"{series.upper()} • EP {episode}" if series and episode else series.upper()

    def face(self, key) -> tuple[float, float]:
        """Roughly where a character's face is, so the camera can cut to it."""
        if key not in self.home:
            return W / 2, GROUND - 420 * self.scale
        return self.home[key], GROUND - 470 * self.scale * self.looks[key]["height"]


def _offset(action, t):
    """Where the acting character moves this frame: (dx, dy)."""
    if action == "jump":
        return 0, -abs(math.sin(min(t, 1.0) * math.pi * 2)) * 90 * (1 - min(t, 1.0) * .5)
    if action == "shake":
        return math.sin(t * 45) * 16 * max(0.0, 1 - t / 1.2), 0
    if action == "walk_in":
        progress = ease(t / .7)
        return (1 - progress) * 700, -abs(math.sin(t * 14)) * 20 * (1 - progress)
    if action == "squash":
        return 0, 30 * math.sin(min(t, .6) / .6 * math.pi)
    return 0, 0


def _focus_key(stage, speaker):
    return speaker if speaker in stage.home else None


def camera(stage: Stage, scene: dict, t: float, duration: float, first: bool, last: bool):
    """Zoom and centre for this frame. A close-up of the speaker's reaction on the opening hook that glides out into
    the story, quick hard cuts between a wide shot and a close-up of the speaker, a punch-in on big reactions, a hard
    zoom on the final line, and a steady wide shot while an info card is on screen."""
    if has_card(scene):
        return 1.0 + .04 * ease(t / max(.1, duration)), W / 2, H / 2
    fx, fy = stage.face(_focus_key(stage, scene["speaker"]))
    mx, my = W / 2, GROUND - 380 * stage.scale
    strong = scene["emotion"] in STRONG or scene["action"] in ("jump", "shake", "squash")
    clock = t - HOOK_SECONDS if first else t  # the first line's cuts start once the opening close-up is over
    if first and t < HOOK_SECONDS:
        # Open close on the reaction, then settle: the old slow pull-out from a wide shot lost 58.5% of viewers
        zoom, blend = 1.36 - .22 * ease(t / HOOK_SECONDS), .85
    elif last and t > duration - .9:
        k = pop((t - (duration - .9)) / .3)
        zoom, blend = 1.12 + .28 * k, .35 + .6 * min(1.0, k)
    elif strong and not first and t < CUT_EVERY:
        zoom, blend = 1.06 + .2 * pop(t / .28), .75
    else:
        shot = int(clock / CUT_EVERY)
        since = clock - shot * CUT_EVERY
        if shot % 2:
            zoom, blend = 1.3, .95  # hard cut to a close-up
        else:
            zoom, blend = 1.06 + .05 * ease(since / CUT_EVERY), .4
        if first and shot == 0 and since < HOOK_SETTLE:
            k = smooth(since / HOOK_SETTLE)  # glide out of the opening close-up instead of jumping
            zoom, blend = 1.14 + (zoom - 1.14) * k, .85 + (blend - .85) * k
        else:
            zoom *= 1 + .05 * (1 - ease(since / .18))  # a small punch on every cut
    cx, cy = mx + (fx - mx) * blend, my + (fy - my) * blend
    if (scene["emotion"] in ("shocked", "angry") or scene["action"] == "shake") and t < .45:
        fade = 1 - t / .45
        cx += math.sin(t * 70) * 18 * fade
        cy += math.cos(t * 55) * 12 * fade
    return zoom, cx, cy


def _apply_camera(world, zoom, cx, cy):
    width, height = W / zoom, H / zoom
    left = min(max(cx - width / 2, 0), W - width)
    top = min(max(cy - height / 2, 0), H - height)
    frame = world.resize((W, H), Image.BILINEAR, box=(left, top, left + width, top + height))
    return frame, (left, top, zoom)


def draw_black(stage: Stage, scene: dict, scene_time: float, duration: float, total_time: float,
               total: float) -> Image.Image:
    """A quiet black screen with the narrator's line in big white text, its words appearing as they are spoken.
    Story channels open (and close) like this: one striking line, nothing else on screen."""
    image = Image.new("RGB", (W, H), (8, 8, 12))
    draw = ImageDraw.Draw(image)
    text = screen_text(scene["caption"])
    font, lines = _fit_lines(text, SAFE_RIGHT - SAFE_LEFT - 40, 84, 50, 5)
    words_total = max(1, len(text.split()))
    shown = min(words_total, int(min(1.0, scene_time / max(.1, duration * .8)) * words_total) + 1)
    fade = ease(scene_time / .35)
    step = font.size * 1.3
    y = H * .44 - (len(lines) - 1) * step / 2
    count = 0
    for line in lines:
        visible = []
        for word in line.split():
            count += 1
            if count <= shown:
                visible.append(word)
        if visible:
            shade = int(255 * fade)
            left = (SAFE_LEFT + SAFE_RIGHT) / 2 - font.getlength(line) / 2  # the line never shifts as words appear
            label(draw, left, y, " ".join(visible), font, (shade, shade, shade), "lm")
        y += step
    rrect(image, 0, 0, max(2, W * total_time / total), 8, 0, stage.accent)
    return image


def draw_scene(stage: Stage, scene: dict, scene_time: float, duration: float, talk: float, total_time: float,
               total: float, first: bool, previous: dict | None = None, last: bool = False) -> Image.Image:
    if scene["setting"] == "black":
        return draw_black(stage, scene, scene_time, duration, total_time, total)
    world = background(scene["setting"], stage.theme["name"]).copy()
    world_draw = ImageDraw.Draw(world, "RGBA")
    speaker = scene["speaker"]
    card_on = has_card(scene)
    scale = stage.scale * (CARD_SCALE if card_on else 1)
    heads = []
    for key in stage.cast:
        who = stage.looks[key]
        x = stage.home[key]
        acting = key == speaker
        emotion = scene["emotion"] if acting or speaker == "narrator" else (
            "confused" if scene["emotion"] == "confused" else "neutral")
        dx, dy = _offset(scene["action"], scene_time) if acting else (0, 0)
        if acting and scene["action"] == "walk_in" and x < W / 2:
            dx = -dx  # characters on the left walk in from the left edge
        breathe = math.sin(total_time * 2.4 + x) * 4
        bounce = -abs(math.sin(total_time * 9)) * 10 * talk if acting else 0
        target = stage.home.get(speaker, W / 2)
        look = 0 if key == speaker else (1 if target > x else -1 if target < x else 0)
        blink = (total_time + x / 300) % 3.4 < .12
        mouth = talk if key == speaker else 0
        ground = GROUND + dy + breathe + bounce

        # Squash and stretch: breathing, talking, and the bigger actions
        squash = 1 + .012 * math.sin(total_time * 2.4 + x)
        if acting:
            squash += .035 * talk * math.sin(total_time * 18)
            if scene["action"] == "squash":
                squash -= .14 * math.sin(min(scene_time, .6) / .6 * math.pi)
            elif scene["action"] == "jump" and dy < -15:
                squash += .07

        # A soft shadow that shrinks when the character jumps
        lift = min(1.0, max(0.0, -dy) / 90)
        spread = 150 * scale * (1 - .35 * lift)
        world_draw.ellipse((x + dx - spread, GROUND - 16, x + dx + spread, GROUND + 22),
                           fill=(0, 0, 0, int(80 * (1 - .4 * lift))))

        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        top = draw_person(layer, who, x + dx, ground, scale, emotion, mouth, look, blink,
                          scene["action"] if acting else "idle", total_time)
        _place(world, layer, squash)
        if acting:
            heads.append((top, emotion))
            if emotion in ("angry", "sad"):
                draw_effect(world, world_draw, emotion, top[0], top[1], scene_time)

    zoom, cx, cy = camera(stage, scene, scene_time, duration, first, last)
    frame, (left, top_edge, zoom) = _apply_camera(world, zoom, cx, cy)
    image = frame.convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")

    def on_screen(point):
        return (point[0] - left) * zoom, (point[1] - top_edge) * zoom

    # Big-moment effects, drawn on top of the moving camera (not while a card is being read)
    if not card_on:
        face = on_screen(stage.face(_focus_key(stage, speaker)))
        punchline = last and scene_time > duration - .9
        if (scene["emotion"] in ("shocked", "angry") and scene_time < .5) or punchline:
            strength = 1 - scene_time / .5 if not punchline else min(1.0, (scene_time - (duration - .9)) / .2)
            _speed_lines(draw, face[0], face[1], max(0.0, strength), int(total_time * 15))
        for head, emotion in heads:
            sx, sy = on_screen(head)
            draw_reaction(draw, sx, sy, emotion, scene_time, zoom * scale / 1.35)
    # A change of place no longer flashes white: render() dissolves the last frame into the new place

    image.paste((12, 10, 20), (0, SHADE_TOP, W, H), _bottom_shade())
    # Speaker name chip slides in, in the character's own colour, then the karaoke caption
    if speaker in stage.looks:
        name, chip_color = stage.looks[speaker]["name"], tuple(stage.looks[speaker]["top"])
    else:
        name, chip_color = "Narrator", (60, 60, 70)
    font = bold(44)
    width = font.getlength(name) + 56
    slide = -(1 - ease(scene_time / .22)) * 340
    rrect(image, SAFE_LEFT + slide, CAPTION_Y - 120, width, 70, 35, chip_color)
    label(draw, SAFE_LEFT + slide + width / 2, CAPTION_Y - 85, name, font)
    draw_caption(image, draw, stage, screen_text(scene["caption"]), min(1, scene_time / max(.1, duration)))
    hooking = first and total_time < HOOK_SECONDS
    # The question stays on top as a headline (it replaced the channel and series chips: YouTube already shows the
    # channel name under every Short). Hidden while the hook words or an info card are up.
    if not hooking and not card_on:
        draw_headline(image, draw, stage)
    draw_card(image, draw, stage, scene.get("card") or {}, scene_time, duration)
    # 2 to 4 huge hook words (the thumbnail's) slam in on frame one, over the close-up of the reaction. The full title
    # used to sit here as a 3-line block for 2.5 s; YouTube already shows the title under every Short.
    if hooking:
        font, lines = hook_lines(stage.story)
        alpha = int(255 * min(1, (HOOK_SECONDS - total_time) / .3))
        top = 240 - (1 - ease(min(1.0, total_time / .12))) * 90  # snaps down into place almost at once
        height = len(lines) * font.size * 1.15 + 40
        rrect(image, SAFE_LEFT - 10, top, SAFE_RIGHT - SAFE_LEFT + 20, height, 30, (20, 18, 30), min(230, alpha))
        for number, line in enumerate(lines):
            label(draw, (SAFE_LEFT + SAFE_RIGHT) / 2, top + 20 + font.size * (.6 + number * 1.15), line, font,
                  stage.accent if number == 0 else WHITE)
    rrect(image, 0, 0, max(2, W * total_time / total), 8, 0, stage.accent)
    return image


def draw_headline(image, draw, stage: Stage) -> None:
    """The question's hook words stay at the top for the whole video, with a line saying the answer comes at the end,
    so a viewer who lands mid-video still knows what is being answered and waits for it. The cartoon channel's
    headline, from a study of Hindi cartoon Shorts with 1-10M views (they all keep one hook line on screen)."""
    text = hook_words(stage.story)
    font = fit(text, SAFE_RIGHT - SAFE_LEFT - 60, 74, heavy, 40)
    rrect(image, SAFE_LEFT - 10, HEADLINE_TOP, SAFE_RIGHT - SAFE_LEFT + 20, 150, 28, (20, 18, 30), 215)
    label(draw, (SAFE_LEFT + SAFE_RIGHT) / 2, HEADLINE_TOP + 52, text, font, stage.accent)
    label(draw, (SAFE_LEFT + SAFE_RIGHT) / 2, HEADLINE_TOP + 113, WAIT_LINE, bold(38))


SUBSCRIBE_RED = (230, 33, 23)


def outro_host(stage: Stage) -> str:
    """The main character: whoever speaks first on screen."""
    for scene in stage.story["scenes"]:
        if scene["speaker"] in stage.home:
            return scene["speaker"]
    return stage.cast[0]


def draw_outro(stage: Stage, t: float, duration: float, talk: float, total_time: float, total: float) -> Image.Image:
    """The closing card after the story: the main character waves and says thank you over a big red Subscribe
    button."""
    settings = [scene["setting"] for scene in stage.story["scenes"] if scene["setting"] != "black"]
    world = (background(settings[-1], stage.theme["name"]).copy() if settings
             else Image.new("RGBA", (W, H), (20, 18, 30, 255)))
    world.paste((12, 10, 20), (0, 0, W, H), Image.new("L", (W, H), 140))  # dim the scenery so the words stand out
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bounce = -abs(math.sin(total_time * 9)) * 10 * talk
    draw_person(layer, stage.looks[outro_host(stage)], W / 2, GROUND - 40 + bounce, stage.scale * 1.05, "happy", talk,
                0, (total_time % 3.4) < .12, "wave", total_time)
    _place(world, layer, 1 + .03 * talk * math.sin(total_time * 18))
    image = world.convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    middle = (SAFE_LEFT + SAFE_RIGHT) / 2
    grow = pop(t / .3)
    size = min(110, 860 * 110 / max(1, heavy(110).getlength("THANK YOU!")))
    rrect(image, SAFE_LEFT - 10, 230, SAFE_RIGHT - SAFE_LEFT + 20, 300, 34, (20, 18, 30), 225)
    label(draw, middle, 320, "THANK YOU!", heavy(int(size * max(.3, grow))), stage.accent)
    label(draw, middle, 455, config.OUTRO_LINE, fit(config.OUTRO_LINE, SAFE_RIGHT - SAFE_LEFT - 20, 52))
    # The button pops in a moment later, then pulses like it is being tapped
    press = pop(max(0.0, t - .25) / .3)
    pulse = 1 + .05 * math.sin(max(0.0, t - .6) * 9) * (t > .6)
    width, height = 560 * press * pulse, 140 * press * pulse
    cy = CAPTION_Y + 60
    if press > .05:
        rrect(image, middle - width / 2, cy - height / 2, width, height, height / 2, SUBSCRIBE_RED)
        label(draw, middle, cy, "SUBSCRIBE", heavy(max(10, int(70 * press * pulse))))
    rrect(image, 0, 0, max(2, W * total_time / total), 8, 0, stage.accent)
    return image


# ---------- audio ----------

def make_music(seed: int, seconds: float, rate: int) -> np.ndarray:
    """A bouncy original plucked loop, different for each video, so there is no Content ID risk."""
    rng = random.Random(seed)
    root = rng.choice([196.0, 220.0, 246.94, 261.63])
    scale = [0, 2, 4, 7, 9, 12]
    beat = 60 / rng.choice([108, 116, 124])
    samples = int(seconds * rate)
    out = np.zeros(samples + rate, dtype=np.float32)
    pattern = [rng.choice(scale) for _ in range(8)]
    note_len = int(beat / 2 * rate)
    t = np.arange(note_len) / rate
    pluck_env = np.exp(-t * 9).astype(np.float32)
    bass_env = np.exp(-t * 5).astype(np.float32)
    # A light kick and hi-hat give the loop a modern, punchy groove
    kick_t = t[:min(note_len, int(.18 * rate))]
    kick = np.sin(math.tau * np.cumsum(50 + 110 * np.exp(-kick_t * 30)) / rate) * np.exp(-kick_t * 16)
    hat_t = t[:min(note_len, int(.05 * rate))]
    hat = np.random.default_rng(seed).uniform(-1, 1, len(hat_t)) * np.exp(-hat_t * 70)
    step = 0
    while step * note_len < samples:
        start = step * note_len
        freq = root * 2 ** (pattern[step % 8] / 12)
        out[start:start + note_len] += np.sin(math.tau * freq * t) * pluck_env * .5
        if step % 2 == 0:
            bass = root / 2 * 2 ** (([0, 0, 5, 7][(step // 8) % 4]) / 12)
            out[start:start + note_len] += np.sin(math.tau * bass * t) * bass_env * .6
            out[start:start + len(kick)] += kick * .7
        else:
            out[start:start + len(hat)] += hat * .18
        step += 1
    out = out[:samples]
    return out / max(1e-6, float(np.abs(out).max()))


def chime(rate: int) -> np.ndarray:
    """A bright two-note 'ding' under the takeaway line."""
    parts = []
    for freq, length in ((880.0, .14), (1318.5, .5)):
        t = np.arange(int(length * rate)) / rate
        parts.append(np.sin(math.tau * freq * t) * np.exp(-t * 6) * .6)
    return np.concatenate(parts).astype(np.float32)


def boing(rate: int) -> np.ndarray:
    t = np.arange(int(.35 * rate)) / rate
    freq = 300 + 260 * np.sin(t * 40) * np.exp(-t * 6)
    return (np.sin(math.tau * np.cumsum(freq) / rate) * np.exp(-t * 7) * .5).astype(np.float32)


@lru_cache(maxsize=4)
def whoosh(rate: int) -> np.ndarray:
    """An airy swoosh for scene changes: noise whose brightness sweeps up and back down."""
    rng = np.random.default_rng(3)
    n = int(.32 * rate)
    noise = rng.uniform(-1, 1, n)
    brightness = .02 + .33 * np.sin(np.linspace(0, math.pi, n))
    out, level = np.empty(n), 0.0
    for i in range(n):
        level += brightness[i] * (noise[i] - level)
        out[i] = level
    out *= np.sin(np.linspace(0, math.pi, n)) ** 2
    return (out / max(1e-6, float(np.abs(out).max())) * .7).astype(np.float32)


def pop_sound(rate: int) -> np.ndarray:
    """A cartoon 'pop' for the reaction bubbles and info cards."""
    t = np.arange(int(.09 * rate)) / rate
    freq = 950 - 4500 * t
    return (np.sin(math.tau * np.cumsum(freq) / rate) * np.exp(-t * 30) * .7).astype(np.float32)


def mix_audio(clips: list[np.ndarray], story: dict, seed: int, rate: int):
    gap = np.zeros(int(GAP_SECONDS * rate), dtype=np.float32)
    parts, durations = [], []
    for clip in clips:
        parts.extend((clip, gap))
        durations.append((len(clip) + len(gap)) / rate)
    speech = np.concatenate(parts)
    music = make_music(seed, len(speech) / rate, rate)
    # The music is built from a rounded duration and can be a sample short or long: match the speech exactly
    music = np.pad(music[:len(speech)], (0, max(0, len(speech) - len(music))))
    has_speech = np.max(np.abs(speech)) > 1e-4
    mixed = speech * .92 + music * (.05 if has_speech else .1)
    starts = np.cumsum([0] + durations[:-1])
    effects = []
    previous = None
    for scene, start in zip(story["scenes"], starts):
        if scene["action"] in ("jump", "squash"):
            effects.append((start, boing(rate)))
        if previous is not None and previous["setting"] != scene["setting"]:
            effects.append((start - .12, whoosh(rate)))
        if scene["emotion"] in (*STRONG, "confused") or has_card(scene):
            effects.append((start + .05, pop_sound(rate)))
        previous = scene
    last = len(story["scenes"]) - 1  # the thank-you line, when there is one, comes after this
    effects.append((starts[last] + durations[last] - .9, chime(rate)))
    if len(clips) > len(story["scenes"]):
        effects.append((starts[-1] + .05, pop_sound(rate)))  # the Subscribe button popping in
    for start, sound in effects:
        at = max(0, int(start * rate))
        end = min(len(mixed), at + len(sound))
        mixed[at:end] += sound[:end - at] * .28
    mixed = np.clip(mixed, -1, 1)
    fade = min(len(mixed), int(.2 * rate))
    mixed[-fade:] *= np.linspace(1, 0, fade)
    return (mixed * 32767).astype(np.int16), durations


def mouth_track(clip: np.ndarray, rate: int, frames: int) -> np.ndarray:
    """How open the mouth is on each frame, from the loudness of the speech."""
    if len(clip) == 0 or float(np.abs(clip).max()) < 1e-4:
        return np.clip(np.abs(np.sin(np.arange(frames) * 1.3)) * 1.2, 0, 1) * (np.arange(frames) % 9 < 7)
    step = rate / config.FPS
    levels = np.array([np.sqrt(np.mean(clip[int(i * step):int((i + 1) * step)] ** 2) or 0) if int(i * step) < len(clip)
                       else 0 for i in range(frames)])
    peak = max(1e-6, float(np.percentile(levels, 90)))
    return np.clip(levels / peak, 0, 1)


def render(story: dict, clips: list[np.ndarray], out_path: Path, rate: int = config.TTS_SAMPLE_RATE) -> float:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    seed = int(hashlib.sha256(story["topic"].encode("utf-8")).hexdigest(), 16) % 2**32
    audio, durations = mix_audio(clips, story, seed, rate)
    total = len(audio) / rate
    if not config.MIN_SECONDS <= total <= config.MAX_SECONDS:
        raise ValueError(f"Video is {total:.1f}s; must be {config.MIN_SECONDS} to {config.MAX_SECONDS}s")

    wav_path = out_path.with_suffix(".wav")
    with wave.open(str(wav_path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(audio.tobytes())

    ffmpeg = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(config.FPS), "-i", "-",
        "-i", str(wav_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_path),
    ], stdin=subprocess.PIPE)

    stage = Stage(story)
    starts = list(np.cumsum([0] + durations[:-1]))
    tracks = [mouth_track(clip, rate, int(d * config.FPS) + 2) for clip, d in zip(clips, durations)]
    frames = int(total * config.FPS)
    index, shown, carry, story_frame = 0, -1, None, None
    try:
        for frame in range(frames):
            now = frame / config.FPS
            while index < len(durations) - 1 and now >= starts[index + 1]:
                index += 1
            if index != shown:
                carry, shown = story_frame, index  # the last frame of the line before, to dissolve from
            local = now - starts[index]
            track = tracks[index]
            talk = float(track[min(len(track) - 1, int(local * config.FPS))])
            scenes = story["scenes"]
            if index >= len(scenes):  # the thank-you-and-subscribe line after the story
                image = draw_outro(stage, local, durations[index], talk, now, total)
                if carry is not None and local < OUTRO_BLEND:
                    image = Image.blend(carry, image, smooth(local / OUTRO_BLEND))
                ffmpeg.stdin.write(image.tobytes())
                continue
            previous = scenes[index - 1] if index else None
            image = draw_scene(stage, scenes[index], local, durations[index], talk, now, total, index == 0,
                               previous, index == len(scenes) - 1)
            if (carry is not None and previous is not None and previous["setting"] != scenes[index]["setting"]
                    and local < BLEND_SECONDS):
                image = Image.blend(carry, image, smooth(local / BLEND_SECONDS))  # a new place dissolves in
            story_frame = image
            ffmpeg.stdin.write(image.tobytes())
    finally:
        ffmpeg.stdin.close()
    if ffmpeg.wait() != 0:
        raise RuntimeError("ffmpeg failed to encode the video")
    wav_path.unlink(missing_ok=True)
    return total
