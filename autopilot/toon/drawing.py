"""Drawing helpers shared by the cartoon renderer: fonts, rounded shapes, text and karaoke captions."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import config

W, H = config.WIDTH, config.HEIGHT
# Stay clear of the Shorts title, channel name and right-side buttons
SAFE_LEFT, SAFE_RIGHT = 70, W - 150
CAPTION_Y = 1490  # just below the characters' feet, above the Shorts title and buttons

WHITE = (255, 255, 255)
BOLD_FONTS = (
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
HEAVY_FONTS = (
    "C:/Windows/Fonts/seguibl.ttf",
    "C:/Windows/Fonts/impact.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def _first_font(paths) -> str:
    for path in paths:
        if Path(path).exists():
            return path
    raise FileNotFoundError("No bold font found. On Linux install fonts-liberation.")


@lru_cache(maxsize=128)
def bold(size: int):
    return ImageFont.truetype(_first_font(BOLD_FONTS), size)


@lru_cache(maxsize=128)
def heavy(size: int):
    return ImageFont.truetype(_first_font(HEAVY_FONTS), size)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def pop(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2


@lru_cache(maxsize=512)
def _round_mask(width: int, height: int, radius: int) -> Image.Image:
    scale = 3
    mask = Image.new("L", (width * scale, height * scale), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, width * scale - 1, height * scale - 1), radius=radius * scale, fill=255)
    return mask.resize((width, height), Image.LANCZOS)


def rrect(img, x, y, width, height, radius, color, alpha=255):
    width, height = int(width), int(height)
    if width < 2 or height < 2:
        return
    radius = min(int(radius), width // 2, height // 2)
    if img.mode == "RGBA" and len(color) == 3:
        color = (*color, 255)
    mask = _round_mask(width, height, radius)
    if alpha < 255:
        mask = mask.point(lambda v: v * alpha // 255)
    img.paste(color, (int(x), int(y)), mask)


def circle(img, cx, cy, radius, color, alpha=255):
    radius = int(radius)
    if radius >= 1:
        rrect(img, cx - radius, cy - radius, radius * 2, radius * 2, radius, color, alpha)


def fit(text: str, max_width: int, start: int, font_fn=bold, minimum: int = 26):
    size = start
    while size > minimum and font_fn(size).getlength(text) > max_width:
        size -= 2
    return font_fn(size)


def wrap(text: str, font, max_width: int) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if font.getlength(trial) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    return lines + ([current] if current else [])


def label(draw, x, y, text, font, fill=WHITE, anchor="mm"):
    # Light words get a black outline; dark words (on the highlight box) look cleaner without one
    outline = max(2, font.size // 16) if sum(fill[:3]) >= 200 else 0
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor, stroke_width=outline, stroke_fill=(0, 0, 0))


def centered(draw, y, text, font, fill=WHITE, line_gap=1.16):
    lines = wrap(text, font, SAFE_RIGHT - SAFE_LEFT)
    middle = (SAFE_LEFT + SAFE_RIGHT) / 2
    step = font.size * line_gap
    for index, line in enumerate(lines):
        label(draw, middle, y + index * step, line, font, fill)
    return y + len(lines) * step


def caption_chunks(caption: str, size: int = 4) -> list[list[str]]:
    words = caption.split()
    return [words[i:i + size] for i in range(0, len(words), size)] or [[]]


def draw_caption(img, draw, stage, caption: str, progress: float):
    chunks = caption_chunks(caption, getattr(config, "CAPTION_WORDS", 4))
    weights = [sum(len(word) + 1 for word in chunk) for chunk in chunks]
    total = sum(weights) or 1
    marker, position, active = progress * total, 0, len(chunks) - 1
    for index, weight in enumerate(weights):
        if marker < position + weight:
            active = index
            break
        position += weight
    chunk = chunks[active]
    if not chunk:
        return
    inside = (marker - position) / max(1, weights[active])
    highlight = min(len(chunk) - 1, int(inside * len(chunk)))
    width = SAFE_RIGHT - SAFE_LEFT
    font = fit(" ".join(chunk), width * 2 - 80, getattr(config, "CAPTION_SIZE", 74), heavy, 44)
    lines, current = [], []
    for word_index, word in enumerate(chunk):
        trial = " ".join(w for _, w in current + [(word_index, word)])
        if current and font.getlength(trial) > width:
            lines.append(current)
            current = []
        current.append((word_index, word))
    lines.append(current)
    space = font.getlength(" ")
    for line_index, line in enumerate(lines):
        line_width = sum(font.getlength(word) for _, word in line) + space * (len(line) - 1)
        x = (SAFE_LEFT + SAFE_RIGHT) / 2 - line_width / 2
        y = CAPTION_Y + line_index * font.size * 1.22
        for word_index, word in line:
            word_width = font.getlength(word)
            if word_index == highlight:
                # The word being spoken sits in a bright box, the caption style viewers know from popular Shorts
                rrect(img, x - 14, y - font.size * .66, word_width + 28, font.size * 1.3, 18, stage.accent)
                label(draw, x, y, word, font, (24, 18, 28), "lm")
            else:
                label(draw, x, y, word, font, WHITE, "lm")
            x += word_width + space
