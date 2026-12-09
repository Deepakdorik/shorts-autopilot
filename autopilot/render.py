"""Draws an original animated explainer for each script and encodes it with ffmpeg."""
import hashlib
import math
import random
import re
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config

W, H = config.WIDTH, config.HEIGHT
GAP_SECONDS = 0.14
# Stay clear of the Shorts title, channel name and right-side buttons
SAFE_LEFT, SAFE_RIGHT = 70, W - 150
STAGE_TOP, STAGE_BOTTOM = 250, 1130
CAPTION_Y = 1240

PALETTES = [
    {"a": (8, 14, 40), "b": (28, 18, 84), "accent": (255, 196, 61), "second": (64, 224, 208)},
    {"a": (5, 32, 38), "b": (6, 78, 82), "accent": (255, 122, 89), "second": (250, 235, 150)},
    {"a": (36, 10, 44), "b": (96, 22, 88), "accent": (120, 240, 170), "second": (255, 205, 86)},
    {"a": (12, 24, 22), "b": (24, 72, 52), "accent": (255, 214, 102), "second": (130, 200, 255)},
    {"a": (40, 18, 12), "b": (112, 44, 24), "accent": (130, 230, 255), "second": (255, 226, 130)},
    {"a": (14, 18, 30), "b": (40, 56, 96), "accent": (255, 105, 135), "second": (130, 255, 214)},
]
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
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor,
              stroke_width=max(2, font.size // 16), stroke_fill=(0, 0, 0))


def centered(draw, y, text, font, fill=WHITE, line_gap=1.16):
    lines = wrap(text, font, SAFE_RIGHT - SAFE_LEFT)
    middle = (SAFE_LEFT + SAFE_RIGHT) / 2
    step = font.size * line_gap
    for index, line in enumerate(lines):
        label(draw, middle, y + index * step, line, font, fill)
    return y + len(lines) * step


def number_text(value: float) -> str:
    if value >= 1000:
        return f"{value:,.0f}"
    return f"{value:g}"


def count_up(value: str, progress: float) -> str:
    """Animate the first number in a string without changing its final text."""
    match = re.search(r"\d[\d,]*(?:\.\d+)?", value)
    if not match or progress >= 1:
        return value
    raw = match.group(0)
    target = float(raw.replace(",", ""))
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    current = target * progress
    shown = f"{current:,.{decimals}f}" if "," in raw else f"{current:.{decimals}f}"
    return value[:match.start()] + shown + value[match.end():]


class Stage:
    """Everything that stays the same within one video."""

    def __init__(self, short: dict):
        seed = int(hashlib.sha256(short["topic"].encode("utf-8")).hexdigest(), 16)
        self.rng = random.Random(seed)
        self.palette = PALETTES[seed % len(PALETTES)]
        self.accent = self.palette["accent"]
        self.second = self.palette["second"]
        self.angle = self.rng.uniform(0.35, 1.2)
        self.motif = seed % 3
        self.stars = [(self.rng.uniform(0, W), self.rng.uniform(0, H), self.rng.uniform(1.5, 5),
                       self.rng.uniform(.2, 1), self.rng.uniform(0, math.tau)) for _ in range(70)]
        self.background = self._background()

    def _background(self) -> Image.Image:
        small_w, small_h = W // 6, H // 6
        ys, xs = np.mgrid[0:small_h, 0:small_w]
        mix = (xs / small_w * math.cos(self.angle) + ys / small_h * math.sin(self.angle))
        mix = np.clip(mix / max(1e-3, abs(math.cos(self.angle)) + abs(math.sin(self.angle))), 0, 1)[..., None]
        a, b = np.array(self.palette["a"]), np.array(self.palette["b"])
        pixels = (a * (1 - mix) + b * mix).astype(np.uint8)
        image = Image.fromarray(pixels, "RGB").resize((W, H), Image.BICUBIC)
        draw = ImageDraw.Draw(image, "RGBA")
        if self.motif == 0:
            for x in range(0, W, 90):
                draw.line((x, 0, x, H), fill=(255, 255, 255, 12), width=2)
            for y in range(0, H, 90):
                draw.line((0, y, W, y), fill=(255, 255, 255, 12), width=2)
        elif self.motif == 1:
            for radius in range(120, 1500, 130):
                draw.ellipse((W - radius, -radius, W + radius, radius), outline=(255, 255, 255, 14), width=3)
        else:
            for x in range(-H, W, 110):
                draw.line((x, H, x + H, 0), fill=(255, 255, 255, 10), width=3)
        return image

    def frame_base(self, seconds: float) -> Image.Image:
        image = self.background.copy()
        for x, y, size, speed, phase in self.stars:
            sy = (y - seconds * speed * 34) % H
            alpha = int(50 + 80 * (0.5 + 0.5 * math.sin(seconds * 1.6 * speed + phase)))
            circle(image, x, sy, size, WHITE, alpha)
        return image


def draw_big_number(img, draw, stage, visual, t):
    grow = pop(t / 0.45)
    value = count_up(visual["value"], ease(t / 1.1))
    final_font = fit(visual["value"], SAFE_RIGHT - SAFE_LEFT, 210, heavy, 70)
    font = heavy(max(30, int(final_font.size * grow)))
    middle = (SAFE_LEFT + SAFE_RIGHT) / 2
    circle(img, middle, 680, 330 + 14 * math.sin(t * 2.4), stage.accent, 34)
    label(draw, middle, 660, value, font, stage.accent)
    if visual["unit"]:
        centered(draw, 850, visual["unit"], fit(visual["unit"], SAFE_RIGHT - SAFE_LEFT, 66))


def draw_bars(img, draw, stage, visual, t):
    items = visual["items"]
    top = max(item["amount"] for item in items)
    track = SAFE_RIGHT - SAFE_LEFT
    step = 620 / len(items)
    for index, item in enumerate(items):
        progress = ease((t - index * .18) / .8)
        y = 450 + index * step
        share = item["amount"] / top
        rrect(img, SAFE_LEFT, y + 56, track, 62, 31, WHITE, 34)
        rrect(img, SAFE_LEFT, y + 56, max(62, track * share * progress), 62, 31,
              stage.accent if index % 2 == 0 else stage.second)
        label(draw, SAFE_LEFT, y + 20, item["label"], fit(item["label"], track - 220, 46), anchor="lm")
        if progress > .55:
            label(draw, SAFE_RIGHT, y + 20, number_text(item["amount"]), bold(44), stage.accent, "rm")
    if min(item["amount"] for item in items) / top * track < 62:
        not_to_scale(draw, 1095)


def not_to_scale(draw, y):
    """Be honest when the smallest item had to be enlarged to stay visible."""
    label(draw, (SAFE_LEFT + SAFE_RIGHT) / 2, y, "Chhota item dikhane ke liye bada kiya gaya", bold(30), (215, 220, 230))


def draw_scale(img, draw, stage, visual, t):
    items = sorted(visual["items"], key=lambda item: item["amount"])
    top = items[-1]["amount"]
    span = SAFE_RIGHT - SAFE_LEFT
    centers = [SAFE_LEFT + span * (index + .5) / len(items) for index in range(len(items))]
    largest = span / len(items) * .47
    if items[0]["amount"] / top * largest < 14:
        not_to_scale(draw, 1060)
    for index, item in enumerate(items):
        progress = pop((t - index * .24) / .55)
        radius = max(14, largest * item["amount"] / top) * progress
        circle(img, centers[index], 690, radius, stage.accent if index == len(items) - 1 else stage.second)
        if progress > .6:
            font = fit(item["label"], int(span / len(items)) - 8, 38)
            label(draw, centers[index], 930, item["label"], font)
            label(draw, centers[index], 985, number_text(item["amount"]), bold(36), stage.accent)


def draw_timeline(img, draw, stage, visual, t):
    items = visual["items"]
    x = SAFE_LEFT + 46
    top, bottom = 460, 1060
    rrect(img, x - 5, top, 10, (bottom - top) * ease(t / 1.1), 5, stage.second)
    for index, item in enumerate(items):
        y = top + (bottom - top) * index / max(1, len(items) - 1)
        progress = pop((t - index * .3) / .4)
        circle(img, x, y, 28 * progress, stage.accent)
        if progress > .5:
            font = fit(item["label"], SAFE_RIGHT - x - 70, 52)
            label(draw, x + 62, y, item["label"], font, anchor="lm")


def draw_flow(img, draw, stage, visual, t):
    items = visual["items"]
    box_h = 122
    gap = (620 - box_h * len(items)) / max(1, len(items) - 1) if len(items) > 1 else 0
    gap = max(44, gap)
    width = SAFE_RIGHT - SAFE_LEFT
    y = 450
    for index, item in enumerate(items):
        progress = ease((t - index * .34) / .4)
        if progress > 0:
            shift = (1 - progress) * 90
            rrect(img, SAFE_LEFT + shift, y, width, box_h, 30, stage.accent if index == len(items) - 1 else stage.second,
                  int(225 * progress))
            draw.text((SAFE_LEFT + width / 2 + shift, y + box_h / 2), item["label"], anchor="mm",
                      font=fit(item["label"], width - 50, 54), fill=(10, 12, 22))
            if index < len(items) - 1 and progress > .7:
                middle = SAFE_LEFT + width / 2
                draw.polygon([(middle - 24, y + box_h + gap * .22), (middle + 24, y + box_h + gap * .22),
                              (middle, y + box_h + gap * .8)], fill=WHITE)
        y += box_h + gap


def draw_orbit(img, draw, stage, visual, t):
    items = visual["items"]
    cx, cy = (SAFE_LEFT + SAFE_RIGHT) / 2, 730
    radius = 300 * ease(t / .6)
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=(255, 255, 255, 90), width=3)
    circle(img, cx, cy, 92 * pop(t / .4), stage.accent)
    for index, item in enumerate(items):
        angle = t * .34 + math.tau * index / len(items) - math.pi / 2
        x, y = cx + radius * math.cos(angle), cy + radius * math.sin(angle)
        circle(img, x, y, 24, stage.second)
    for index, item in enumerate(items):
        angle = t * .34 + math.tau * index / len(items) - math.pi / 2
        x = min(SAFE_RIGHT - 90, max(SAFE_LEFT + 90, cx + radius * math.cos(angle)))
        y = cy + radius * math.sin(angle) + 56
        if t > .3 + index * .12:
            label(draw, x, y, item["label"], fit(item["label"], 300, 46, minimum=34))


def draw_verdict(img, draw, stage, visual, t):
    is_true = visual["value"].upper() == "TRUE"
    color = (70, 225, 130) if is_true else (255, 84, 84)
    middle = (SAFE_LEFT + SAFE_RIGHT) / 2
    scale = pop((t - .25) / .4)
    if t < .25:
        return
    radius = 250 * scale
    circle(img, middle, 680, radius, color)
    if scale > .3:
        line = max(10, int(34 * scale))
        if is_true:
            points = [(middle - 110 * scale, 680), (middle - 28 * scale, 770 * 1 + (scale - 1) * 90),
                      (middle + 125 * scale, 590 - (scale - 1) * 90)]
            draw.line(points, fill=WHITE, width=line, joint="curve")
        else:
            d = 95 * scale
            draw.line((middle - d, 680 - d, middle + d, 680 + d), fill=WHITE, width=line)
            draw.line((middle + d, 680 - d, middle - d, 680 + d), fill=WHITE, width=line)
    if t > .55:
        label(draw, middle, 1010, visual["value"].upper(), heavy(82), color)


def draw_particles(img, draw, stage, visual, t):
    rng = random.Random(len(visual["headline"]) + 7)
    cx, cy = (SAFE_LEFT + SAFE_RIGHT) / 2, 720
    for index in range(90):
        angle = rng.uniform(0, math.tau) + t * rng.uniform(.08, .36)
        distance = rng.uniform(50, 390) * (.86 + .14 * math.sin(t * 1.5 + index)) * ease(t / .8)
        size = rng.uniform(4, 15)
        circle(img, cx + math.cos(angle) * distance, cy + math.sin(angle) * distance, size,
               stage.accent if index % 3 == 0 else stage.second, 200)
    circle(img, cx, cy, 58 + 8 * math.sin(t * 3), WHITE, 225)


DRAWERS = {
    "big_number": draw_big_number,
    "bars": draw_bars,
    "scale": draw_scale,
    "timeline": draw_timeline,
    "flow": draw_flow,
    "orbit": draw_orbit,
    "verdict": draw_verdict,
    "particles": draw_particles,
}


def caption_chunks(caption: str, size: int = 4) -> list[list[str]]:
    words = caption.split()
    return [words[i:i + size] for i in range(0, len(words), size)] or [[]]


def draw_caption(img, draw, stage, caption: str, progress: float):
    chunks = caption_chunks(caption)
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
    font = fit(" ".join(chunk), width * 2 - 80, 74, heavy, 44)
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
            color = stage.accent if word_index == highlight else WHITE
            label(draw, x, y, word, font, color, "lm")
            x += font.getlength(word) + space


def draw_scene(stage: Stage, scene: dict, scene_time: float, duration: float, total_time: float, total: float):
    image = stage.frame_base(total_time)
    draw = ImageDraw.Draw(image, "RGBA")
    visual = scene["visual"]
    headline = visual["headline"].strip()
    if headline:
        font = fit(headline, SAFE_RIGHT - SAFE_LEFT, 74, heavy, 44)
        lift = (1 - ease(scene_time / .3)) * 26
        lines = wrap(headline, font, SAFE_RIGHT - SAFE_LEFT)
        for index, line in enumerate(lines[:2]):
            label(draw, (SAFE_LEFT + SAFE_RIGHT) / 2, STAGE_TOP + 20 + lift + index * font.size * 1.12, line, font)
    DRAWERS[visual["kind"]](image, draw, stage, visual, scene_time)
    draw_caption(image, draw, stage, scene["caption"], min(1, scene_time / max(.1, duration)))
    rrect(image, 0, 0, max(2, W * total_time / total), 8, 0, stage.accent)
    return image


SUBSCRIBE_RED = (230, 33, 23)


def draw_outro(stage: Stage, t: float, total_time: float, total: float) -> Image.Image:
    """The closing card after the explainer: a big thank-you and a red Subscribe button that pops in and pulses."""
    image = stage.frame_base(total_time)
    draw = ImageDraw.Draw(image, "RGBA")
    middle = (SAFE_LEFT + SAFE_RIGHT) / 2
    grow = pop(t / .3)
    size = min(110, 860 * 110 / max(1, heavy(110).getlength("THANK YOU!")))
    label(draw, middle, 470, "THANK YOU!", heavy(int(size * max(.3, grow))), stage.accent)
    label(draw, middle, 600, config.OUTRO_LINE, fit(config.OUTRO_LINE, SAFE_RIGHT - SAFE_LEFT, 56))
    press = pop(max(0.0, t - .25) / .3)
    pulse = 1 + .05 * math.sin(max(0.0, t - .6) * 9) * (t > .6)
    width, height = 560 * press * pulse, 140 * press * pulse
    cy = 860
    if press > .05:
        rrect(image, middle - width / 2, cy - height / 2, width, height, height / 2, SUBSCRIBE_RED)
        label(draw, middle, cy, "SUBSCRIBE", heavy(max(10, int(70 * press * pulse))))
    rrect(image, 0, 0, max(2, W * total_time / total), 8, 0, stage.accent)
    return image


def make_music(seed: int, seconds: float, rate: int) -> np.ndarray:
    """A quiet original pad, different for each video, so there is no Content ID risk."""
    rng = random.Random(seed)
    root = rng.choice([110.0, 123.47, 130.81, 146.83, 164.81])
    scale = rng.choice([[0, 3, 7, 10], [0, 4, 7, 11], [0, 2, 7, 9], [0, 5, 7, 12]])
    chord_seconds = rng.uniform(3.2, 5.2)
    samples = int(seconds * rate)
    t = np.arange(samples) / rate
    pad = np.zeros(samples, dtype=np.float32)
    for chord in range(int(seconds / chord_seconds) + 1):
        start = int(chord * chord_seconds * rate)
        end = min(samples, int((chord + 1.25) * chord_seconds * rate))
        if start >= samples:
            break
        shift = rng.choice([0, 0, 2, -2, 5, 7])
        envelope = np.hanning(end - start).astype(np.float32)
        for step in scale:
            frequency = root * 2 ** ((step + shift) / 12)
            pad[start:end] += (np.sin(math.tau * frequency * t[start:end]) * envelope * .25).astype(np.float32)
    return pad / max(1e-6, float(np.abs(pad).max()))


def mix_audio(clips: list[np.ndarray], seed: int, rate: int):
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
    music_level = .045 if has_speech else .09
    mixed = np.clip(speech * .94 + music * music_level, -1, 1)
    fade = min(len(mixed), int(.25 * rate))
    mixed[-fade:] *= np.linspace(1, 0, fade)
    return (mixed * 32767).astype(np.int16), durations


def render(short: dict, clips: list[np.ndarray], out_path: Path, rate: int = config.TTS_SAMPLE_RATE) -> float:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    seed = int(hashlib.sha256(short["topic"].encode("utf-8")).hexdigest(), 16) % 2**32
    audio, durations = mix_audio(clips, seed, rate)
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

    stage = Stage(short)
    starts = list(np.cumsum([0] + durations[:-1]))
    frames = int(total * config.FPS)
    scene_index = 0
    try:
        for frame in range(frames):
            now = frame / config.FPS
            while scene_index < len(durations) - 1 and now >= starts[scene_index + 1]:
                scene_index += 1
            if scene_index >= len(short["scenes"]):  # the thank-you-and-subscribe line after the explainer
                image = draw_outro(stage, now - starts[scene_index], now, total)
            else:
                image = draw_scene(stage, short["scenes"][scene_index], now - starts[scene_index],
                                   durations[scene_index], now, total)
            ffmpeg.stdin.write(image.tobytes())
    finally:
        ffmpeg.stdin.close()
    if ffmpeg.wait() != 0:
        raise RuntimeError("ffmpeg failed to encode the video")
    wav_path.unlink(missing_ok=True)
    return total
