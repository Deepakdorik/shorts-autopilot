"""Makes an eye-catching but honest 1280x720 thumbnail for each long video.

Every word on it comes from the video (thumbnail_text and thumbnail_badge), and the fact-checker sees those words
too, so the thumbnail never promises more than the video shows."""
import hashlib
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import render as shorts
from .render import WHITE, circle, fit, heavy, bold, wrap

TW, TH = 1280, 720
INK = (16, 10, 30)
BADGE_X, BADGE_Y, BADGE_R = 965, 390, 215


def _background(palette) -> Image.Image:
    """A bright diagonal gradient with a glow behind the badge."""
    a = np.array([min(255, int(c * 1.9) + 20) for c in palette["b"]], dtype=float)
    b = np.array(palette["a"], dtype=float)
    ys, xs = np.mgrid[0:TH // 4, 0:TW // 4]
    mix = np.clip((xs / (TW / 4)) * .7 + (ys / (TH / 4)) * .3, 0, 1)[..., None]
    image = Image.fromarray((a * (1 - mix) + b * mix).astype(np.uint8), "RGB").resize((TW, TH), Image.BICUBIC)
    for radius, alpha in ((420, 40), (330, 60), (260, 90)):
        circle(image, BADGE_X, BADGE_Y, radius, palette["accent"], alpha)
    return image


def _rays(draw, color):
    for index in range(18):
        angle = index / 18 * math.tau
        spread = .07
        points = [(BADGE_X, BADGE_Y)]
        for side in (-spread, spread):
            points.append((BADGE_X + math.cos(angle + side) * 900, BADGE_Y + math.sin(angle + side) * 900))
        draw.polygon(points, fill=(*color, 34))


def _arrow(draw, start, end, color, width=30):
    """A thick curved arrow from the words toward the badge."""
    (x1, y1), (x2, y2) = start, end
    cx, cy = (x1 + x2) / 2, max(y1, y2) + 90  # curves underneath, away from the words
    points = [((1 - t) ** 2 * x1 + 2 * (1 - t) * t * cx + t ** 2 * x2,
               (1 - t) ** 2 * y1 + 2 * (1 - t) * t * cy + t ** 2 * y2) for t in np.linspace(0, .86, 30)]
    draw.line(points, fill=INK, width=width + 14, joint="curve")
    draw.line(points, fill=color, width=width, joint="curve")
    (px, py), (qx, qy) = points[-2], points[-1]
    angle = math.atan2(qy - py, qx - px)
    tip = (x2 - math.cos(angle) * 10, y2 - math.sin(angle) * 10)
    head = [tip, (tip[0] - math.cos(angle - .5) * 80, tip[1] - math.sin(angle - .5) * 80),
            (tip[0] - math.cos(angle + .5) * 80, tip[1] - math.sin(angle + .5) * 80)]
    draw.polygon(head, fill=color, outline=INK, width=8)


def make(video: dict, path: Path) -> Path:
    seed = int(hashlib.sha256(video["topic"].encode("utf-8")).hexdigest(), 16)
    palette = shorts.PALETTES[seed % len(shorts.PALETTES)]
    image = _background(palette)
    draw = ImageDraw.Draw(image, "RGBA")
    _rays(draw, WHITE)

    # Badge with the key number (or a big question mark when there is none)
    badge = video.get("thumbnail_badge", "").strip().upper()
    circle(image, BADGE_X, BADGE_Y, BADGE_R + 16, INK)
    circle(image, BADGE_X, BADGE_Y, BADGE_R + 8, WHITE)
    circle(image, BADGE_X, BADGE_Y, BADGE_R, palette["accent"])
    if badge:
        # Try the badge on one line and on two lines, and keep whichever allows the bigger letters
        words = badge.split()
        layouts = [[badge]]
        if len(words) > 1:
            cut = max(1, len(words) // 2)
            layouts.append([" ".join(words[:cut]), " ".join(words[cut:])])
        best = None
        for candidate in layouts:
            for size in range(170, 40, -4):
                font = heavy(size)
                if (max(font.getlength(line) for line in candidate) <= BADGE_R * 1.7
                        and size * 1.05 * len(candidate) <= BADGE_R * 1.45):
                    if best is None or size > best[1].size:
                        best = (candidate, font)
                    break
        lines, font = best or (layouts[0], heavy(40))
        top = BADGE_Y - (len(lines) - 1) * font.size * 1.05 / 2
        for number, line in enumerate(lines):
            draw.text((BADGE_X, top + number * font.size * 1.05), line, font=font, fill=INK, anchor="mm")
    else:
        draw.text((BADGE_X, BADGE_Y + 10), "?", font=heavy(300), fill=INK, anchor="mm")

    # Big words on the left: yellow and white with a thick outline
    text = video["thumbnail_text"].strip().upper()
    width = BADGE_X - BADGE_R - 60 - 70  # everything stays left of the badge
    for size in range(170, 60, -4):
        font = heavy(size)
        lines = wrap(text, font, width)
        if len(lines) <= 3 and all(font.getlength(line) <= width for line in lines):
            break
    top = TH / 2 - (len(lines) - 1) * font.size * 1.02 / 2 - 40
    colours = [(255, 226, 60), WHITE, (255, 226, 60)]
    for number, line in enumerate(lines[:3]):
        draw.text((60, top + number * font.size * 1.02), line, font=font, fill=colours[number], anchor="lm",
                  stroke_width=max(6, font.size // 11), stroke_fill=INK)

    # Arrow starts below the words and curves into the badge's lower left, so it never covers a letter
    below = top + (min(3, len(lines)) - .4) * font.size * 1.02 + 20
    _arrow(draw, (min(420, 60 + font.getlength(lines[-1]) * .6), below),
           (BADGE_X - BADGE_R * .78, BADGE_Y + BADGE_R * .62), (255, 70, 70))

    # Channel name, small, bottom left
    name_font = bold(34)
    name = "SACH MEIN SCIENCE"
    name_w = name_font.getlength(name) + 44
    draw.rounded_rectangle((50, TH - 86, 50 + name_w, TH - 34), radius=26, fill=(*INK, 210))
    draw.text((72, TH - 60), name, font=name_font, fill=palette["accent"], anchor="lm")

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "JPEG", quality=90)
    return path
