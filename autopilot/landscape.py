"""Draws the 1920x1080 landscape explainers for the long videos.

The animated visuals (big numbers, bars, timelines, orbits ...) are the same tested drawers the Shorts use: they are
drawn on a "screen" card on the right. The left side shows the chapter and live karaoke captions."""
import hashlib
import math
import random
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import config
from . import render as shorts
from .render import WHITE, bold, circle, ease, fit, heavy, label, rrect, wrap

LW, LH = 1920, 1080
FPS = 25
MIN_SECONDS, MAX_SECONDS = 120, 330
# The Shorts' visuals live in this band of their 1080 x 1920 canvas
VIS_TOP, VIS_BOTTOM = 200, 1150
PANEL_H = 860
PANEL_W = int(shorts.W * PANEL_H / (VIS_BOTTOM - VIS_TOP))
PANEL_X, PANEL_Y = LW - PANEL_W - 50, 110
TEXT_LEFT, TEXT_RIGHT = 90, PANEL_X - 60
CAPTION_TOP, CAPTION_BOTTOM = 400, 930
INTRO_SECONDS = 3.2
DIM = (175, 182, 200)


def flatten(video: dict):
    """All scenes in order, and the section each one belongs to."""
    scenes, owners = [], []
    for index, section in enumerate(video["sections"]):
        for scene in section["scenes"]:
            scenes.append(scene)
            owners.append(index)
    return scenes, owners


class LStage:
    """Everything that stays the same within one video: colours, background and stars."""

    def __init__(self, video: dict):
        seed = int(hashlib.sha256(video["topic"].encode("utf-8")).hexdigest(), 16)
        rng = random.Random(seed)
        self.palette = shorts.PALETTES[seed % len(shorts.PALETTES)]
        self.accent = self.palette["accent"]
        self.second = self.palette["second"]
        self.card = tuple(min(255, int(c * 1.25) + 8) for c in self.palette["b"])
        angle = rng.uniform(0.35, 1.2)
        small_w, small_h = LW // 6, LH // 6
        ys, xs = np.mgrid[0:small_h, 0:small_w]
        mix = xs / small_w * math.cos(angle) + ys / small_h * math.sin(angle)
        mix = np.clip(mix / max(1e-3, abs(math.cos(angle)) + abs(math.sin(angle))), 0, 1)[..., None]
        a, b = np.array(self.palette["a"]), np.array(self.palette["b"])
        self.background = Image.fromarray((a * (1 - mix) + b * mix).astype(np.uint8), "RGB").resize((LW, LH), Image.BICUBIC)
        self.stars = [(rng.uniform(0, LW), rng.uniform(0, LH), rng.uniform(1.5, 4.5), rng.uniform(.2, 1),
                       rng.uniform(0, math.tau)) for _ in range(80)]
        self.panel_mask = shorts._round_mask(PANEL_W, PANEL_H, 40)

    def frame_base(self, seconds: float) -> Image.Image:
        image = self.background.copy()
        for x, y, size, speed, phase in self.stars:
            sx = (x - seconds * speed * 22) % LW
            alpha = int(40 + 70 * (0.5 + 0.5 * math.sin(seconds * 1.6 * speed + phase)))
            circle(image, sx, y, size, WHITE, alpha)
        return image


def _visual_panel(stage: LStage, scene: dict, scene_time: float) -> Image.Image:
    """Draws the scene's visual exactly as in a Short, then cuts out the part that holds it."""
    layer = Image.new("RGB", (shorts.W, VIS_BOTTOM), stage.card)
    draw = ImageDraw.Draw(layer, "RGBA")
    visual = scene["visual"]
    headline = visual["headline"].strip()
    if headline:
        width = shorts.SAFE_RIGHT - shorts.SAFE_LEFT
        font = fit(headline, width, 74, heavy, 44)
        lift = (1 - ease(scene_time / .3)) * 26
        for index, line in enumerate(wrap(headline, font, width)[:2]):
            label(draw, (shorts.SAFE_LEFT + shorts.SAFE_RIGHT) / 2, shorts.STAGE_TOP + 20 + lift + index * font.size * 1.12,
                  line, font)
    shorts.DRAWERS[visual["kind"]](layer, draw, stage, visual, scene_time)
    return layer.crop((0, VIS_TOP, shorts.W, VIS_BOTTOM)).resize((PANEL_W, PANEL_H), Image.BILINEAR)


def _captions(draw, stage: LStage, caption: str, progress: float):
    """The whole line of narration on the left: spoken words white, the current word in colour, the rest dim."""
    words = caption.split()
    if not words:
        return
    width, height = TEXT_RIGHT - TEXT_LEFT, CAPTION_BOTTOM - CAPTION_TOP
    size = 58
    while size > 34:
        font = bold(size)
        lines = wrap(caption, font, width)
        if len(lines) * size * 1.3 <= height:
            break
        size -= 2
    font = bold(size)
    lines = wrap(caption, font, width)
    weights = [len(word) + 1 for word in words]
    marker = progress * sum(weights)
    current, position = len(words) - 1, 0
    for index, weight in enumerate(weights):
        if marker < position + weight:
            current = index
            break
        position += weight
    space = font.getlength(" ")
    index = 0
    for line_number, line in enumerate(lines):
        x = TEXT_LEFT
        y = CAPTION_TOP + line_number * size * 1.3
        for word in line.split():
            color = stage.accent if index == current else WHITE if index < current else DIM
            label(draw, x, y, word, font, color, "lm")
            x += font.getlength(word) + space
            index += 1


def draw_frame(stage: LStage, video: dict, scene: dict, section_index: int, scene_time: float, duration: float,
               total_time: float, total: float, section_first: bool, section_starts: list[float]) -> Image.Image:
    image = stage.frame_base(total_time)
    draw = ImageDraw.Draw(image, "RGBA")

    # The visual "screen" on the right
    rrect(image, PANEL_X - 12, PANEL_Y - 12, PANEL_W + 24, PANEL_H + 24, 48, WHITE, 26)
    image.paste(_visual_panel(stage, scene, scene_time), (PANEL_X, PANEL_Y), stage.panel_mask)

    # Chapter: "PART n" and its heading, sliding in when a new chapter starts
    slide = -(1 - ease(scene_time / .45)) * 80 if section_first else 0
    pill = f"PART {section_index + 1}"
    pill_font = bold(34)
    pill_w = pill_font.getlength(pill) + 50
    rrect(image, TEXT_LEFT + slide, PANEL_Y, pill_w, 58, 29, stage.accent)
    draw.text((TEXT_LEFT + slide + pill_w / 2, PANEL_Y + 29), pill, font=pill_font, fill=(12, 12, 24), anchor="mm")
    heading = video["sections"][section_index]["heading"].strip()
    heading_font = fit(heading, (TEXT_RIGHT - TEXT_LEFT) * 2 - 40, 72, heavy, 44)
    for number, line in enumerate(wrap(heading, heading_font, TEXT_RIGHT - TEXT_LEFT)[:2]):
        label(draw, TEXT_LEFT + slide, PANEL_Y + 125 + number * heading_font.size * 1.12, line, heading_font, WHITE, "lm")

    _captions(draw, stage, scene["caption"], min(1, scene_time / max(.1, duration)))
    label(draw, TEXT_LEFT, LH - 70, "Sach Mein Science", bold(30), stage.accent, "lm")

    # Progress bar with a tick at every chapter
    rrect(image, 0, 0, max(2, LW * total_time / total), 10, 0, stage.accent)
    for start in section_starts[1:]:
        x = LW * start / total
        draw.rectangle((x - 2, 0, x + 2, 16), fill=WHITE)

    # Title card over the first seconds, as the hook
    if total_time < INTRO_SECONDS:
        fade = min(1.0, (INTRO_SECONDS - total_time) / .5)
        draw.rectangle((0, 0, LW, LH), fill=(6, 8, 20, int(200 * fade)))
        font = fit(video["title"], 1500 * 3, 96, heavy, 56)
        lines = wrap(video["title"], font, 1500)[:3]
        top = LH / 2 - len(lines) * font.size * 1.15 / 2 + font.size * .5
        for number, line in enumerate(lines):
            color = stage.accent if number == 0 else WHITE
            label(draw, LW / 2, top + number * font.size * 1.15, line, font, color if fade > .3 else DIM)
    return image


def render(video: dict, clips: list[np.ndarray], out_path: Path, rate: int = config.TTS_SAMPLE_RATE):
    """Encodes the video. Returns its length in seconds and the start time of each chapter."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    scenes, owners = flatten(video)
    seed = int(hashlib.sha256(video["topic"].encode("utf-8")).hexdigest(), 16) % 2**32
    audio, durations = shorts.mix_audio(clips, seed, rate)
    total = len(audio) / rate
    if not MIN_SECONDS <= total <= MAX_SECONDS:
        raise ValueError(f"Video is {total:.1f}s; must be {MIN_SECONDS} to {MAX_SECONDS}s")

    wav_path = out_path.with_suffix(".wav")
    with wave.open(str(wav_path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(audio.tobytes())

    starts = [float(s) for s in np.cumsum([0] + durations[:-1])]
    first_scene = {}
    for index, owner in enumerate(owners):
        first_scene.setdefault(owner, index)
    section_starts = [starts[first_scene[section]] for section in range(len(video["sections"]))]

    ffmpeg = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LW}x{LH}", "-r", str(FPS), "-i", "-",
        "-i", str(wav_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_path),
    ], stdin=subprocess.PIPE)
    stage = LStage(video)
    index = 0
    try:
        for frame in range(int(total * FPS)):
            now = frame / FPS
            while index < len(durations) - 1 and now >= starts[index + 1]:
                index += 1
            image = draw_frame(stage, video, scenes[index], owners[index], now - starts[index], durations[index],
                               now, total, first_scene[owners[index]] == index, section_starts)
            ffmpeg.stdin.write(image.tobytes())
    finally:
        ffmpeg.stdin.close()
    if ffmpeg.wait() != 0:
        raise RuntimeError("ffmpeg failed to encode the video")
    wav_path.unlink(missing_ok=True)
    return total, section_starts

