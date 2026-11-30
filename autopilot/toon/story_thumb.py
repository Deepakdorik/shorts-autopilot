"""Makes a custom thumbnail for every story Short. It is drawn fresh, never a frame from the video: the episode's
main character as a huge shocked face on a bright burst, 2 to 4 bold hook words, and an arrow.

The hook words come from the script writer and are checked like the title: curious, but always true to the video
(misleading thumbnails get Shorts suppressed and can block monetization)."""
import math
from pathlib import Path

from PIL import Image, ImageDraw

from . import cast as casting
from . import config
from .characters import draw_person
from .drawing import heavy, wrap
from .render import _place, screen_text

W, H = config.WIDTH, config.HEIGHT
INK = (18, 14, 22)
YELLOW = (255, 222, 40)
MAX_BYTES = 1_900_000  # YouTube refuses thumbnails over 2 MB


def hook_text(story: dict) -> str:
    text = screen_text(story.get("thumbnail_text") or "")
    if not text:
        text = " ".join(screen_text(story.get("title", "")).split()[:4])
    return text.upper()


def _burst(draw, dark, bright, cx, cy):
    draw.rectangle((0, 0, W, H), fill=dark)
    for k in range(0, 28, 2):
        a0, a1 = k / 28 * math.tau, (k + 1) / 28 * math.tau
        draw.polygon([(cx, cy), (cx + math.cos(a0) * 3000, cy + math.sin(a0) * 3000),
                      (cx + math.cos(a1) * 3000, cy + math.sin(a1) * 3000)], fill=bright)


def _hook_font(text: str):
    size = 170
    while size > 80:
        font = heavy(size)
        lines = wrap(text, font, W - 120)
        if len(lines) <= 2:
            return font, lines
        size -= 8
    font = heavy(80)
    return font, wrap(text, font, W - 120)[:2]


def make(story: dict, out_path: Path) -> Path:
    drawn = casting.generate(story["cast_seed"], story.get("pillar", ""))
    dark, bright = (tuple(color) for color in drawn["theme"]["sky"])
    base = Image.new("RGB", (W, H))
    _burst(ImageDraw.Draw(base), dark, bright, W / 2, H * .6)
    world = base.convert("RGBA")

    # The main character, huge and shocked, filling the middle of the frame
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_person(layer, drawn["looks"]["learner"], W / 2, 2400, 3.0, "shocked", .8, 0, False, "idle", .3)
    _place(world, layer, 1.0)

    image = world.convert("RGB")
    draw = ImageDraw.Draw(image)
    text = hook_text(story)
    font, lines = _hook_font(text)
    y = 150
    for line in lines:
        draw.text((W / 2, y), line, font=font, anchor="mt", fill=YELLOW,
                  stroke_width=max(8, font.size // 11), stroke_fill=INK)
        y += font.size * 1.08
    # A bold red arrow from the words to the face
    tip_x, tip_y = W * .62, y + 170
    draw.line((W * .86, y + 10, tip_x + 40, tip_y - 40), fill=(235, 40, 40), width=34)
    draw.polygon([(tip_x, tip_y), (tip_x + 110, tip_y - 30), (tip_x + 30, tip_y - 110)], fill=(235, 40, 40))
    if "?" in text:
        draw.ellipse((W - 250, H * .55, W - 70, H * .55 + 180), fill=YELLOW, outline=INK, width=10)
        draw.text((W - 160, H * .55 + 92), "?", font=heavy(140), anchor="mm", fill=INK)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    for quality in (90, 80, 70, 60):
        image.save(out_path, "JPEG", quality=quality, optimize=True)
        if out_path.stat().st_size <= MAX_BYTES:
            break
    return out_path
