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
    cx, cy = (x1 + x2) / 2, min(y1, y2) - 120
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
        words = badge.split()
        lines = [" ".join(words[:len(words) // 2 or 1]), " ".join(words[len(words) // 2 or 1:])] if len(words) > 1 else [badge]
        lines = [line for line in lines if line]
        font = heavy(10)
        for size in range(150, 40, -4):
            font = heavy(size)
            if max(font.getlength(line) for line in lines) <= BADGE_R * 1.6 and size * 1.05 * len(lines) <= BADGE_R * 1.5:
                break
        top = BADGE_Y - (len(lines) - 1) * font.size * 1.05 / 2
        for number, line in enumerate(lines):
            draw.text((BADGE_X, top + number * font.size * 1.05), line, font=font, fill=INK, anchor="mm")
    else:
        draw.text((BADGE_X, BADGE_Y + 10), "?", font=heavy(300), fill=INK, anchor="mm")

    # Big words on the left: yellow and white with a thick outline
    text = video["thumbnail_text"].strip().upper()
    width = 620
    font = fit(text, width * 3, 170, heavy, 70)
    lines = wrap(text, font, width)
    while len(lines) > 3 and font.size > 70:
        font = heavy(font.size - 6)
        lines = wrap(text, font, width)
    top = TH / 2 - (len(lines) - 1) * font.size * 1.02 / 2 - 20
    colours = [(255, 226, 60), WHITE, (255, 226, 60)]
    for number, line in enumerate(lines[:3]):
        draw.text((60, top + number * font.size * 1.02), line, font=font, fill=colours[number], anchor="lm",
                  stroke_width=max(6, font.size // 11), stroke_fill=INK)

    last_line_y = top + (min(3, len(lines)) - 1) * font.size * 1.02
    _arrow(draw, (min(640, 80 + font.getlength(lines[min(2, len(lines) - 1)])), last_line_y + font.size * .55),
           (BADGE_X - BADGE_R - 10, BADGE_Y + 60), (255, 70, 70))

    # Channel name, small, bottom left
    name_font = bold(34)
    name = "SACH MEIN SCIENCE"
    name_w = name_font.getlength(name) + 44
    draw.rounded_rectangle((50, TH - 86, 50 + name_w, TH - 34), radius=26, fill=(*INK, 210))
    draw.text((72, TH - 60), name, font=name_font, fill=palette["accent"], anchor="lm")

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "JPEG", quality=90)
    return path
