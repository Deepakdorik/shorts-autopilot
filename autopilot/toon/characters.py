"""Draws the cast: humans, dressed-up animals and robots, each built from a generated look (see cast.py).

Every part varies: head shape and size, eyes, nose, hair, outfit, accessories and body shape, so no two episodes
look alike. Each character is drawn flat with simple cel shading; render.py adds the bold outline."""
import math

from PIL import ImageDraw

from .drawing import WHITE, circle, rrect

INK = (28, 22, 30)
MOUTH = (120, 30, 40)
TONGUE = (230, 100, 110)
PINK = (255, 150, 170)
TAILS = ("cat", "fox", "monkey")


def dark(color, k=.78):
    return tuple(int(v * k) for v in color[:3])


def light(color, k=.35):
    return tuple(int(v + (255 - v) * k) for v in color[:3])


def _oval(draw, cx, cy, rx, ry, fill):
    draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=fill)


def _w(value):
    return max(2, int(value))


# ---------- face parts ----------

def _eyes(draw, cx, ey, s, look, blink, emotion, who, lid):
    style = who.get("eyes", "big")
    iris = tuple(who.get("iris", (70, 50, 40)))
    for side in (-1, 1):
        x = cx + side * 40 * s
        if blink:
            draw.arc((x - 20 * s, ey - 12 * s, x + 20 * s, ey + 12 * s), 20, 160, fill=INK, width=_w(7 * s))
            continue
        w, h = (27, 33) if style == "big" else (23, 27)
        if emotion == "shocked":
            w, h = w + 4, h + 6
        draw.ellipse((x - w * s, ey - h * s, x + w * s, ey + h * s), fill=WHITE, outline=INK, width=_w(4 * s))
        px, py = x + look * 7 * s, ey + 3 * s
        ir = (15 if style == "big" else 12) * s * (.75 if emotion == "shocked" else 1)
        _oval(draw, px, py, ir, ir, iris)
        _oval(draw, px, py, ir * .55, ir * .55, INK)
        _oval(draw, px + ir * .3, py - ir * .45, ir * .36, ir * .36, WHITE)
        _oval(draw, px - ir * .35, py + ir * .4, ir * .16, ir * .16, WHITE)
        if style == "sleepy" and emotion not in ("shocked", "angry"):
            draw.chord((x - w * s - 3, ey - h * s - 3, x + w * s + 3, ey + h * s + 3), 180, 360, fill=lid)
            draw.line((x - w * s, ey, x + w * s, ey), fill=INK, width=_w(5 * s))
        if who.get("lashes"):
            for k in range(3):
                angle = math.radians(205 + k * 22) if side < 0 else math.radians(335 - k * 22)
                sx, sy = x + math.cos(angle) * w * s, ey + math.sin(angle) * h * s
                draw.line((sx, sy, sx + math.cos(angle) * 13 * s, sy + math.sin(angle) * 13 * s), fill=INK,
                          width=_w(4 * s))


def _brows(draw, cx, ey, s, emotion, color):
    w = 36 * s
    for side in (-1, 1):
        x = cx + side * 40 * s
        if emotion == "angry":
            inner, outer = ey - 34 * s, ey - 58 * s
        elif emotion == "sad":
            inner, outer = ey - 60 * s, ey - 40 * s
        elif emotion == "shocked":
            inner = outer = ey - 70 * s
        elif emotion == "confused" and side == 1:
            inner, outer = ey - 70 * s, ey - 60 * s
        elif emotion == "smug":
            inner, outer = ey - 50 * s, ey - 56 * s
        else:
            inner, outer = ey - 52 * s, ey - 52 * s
        draw.line((x - side * w / 2, inner, x + side * w / 2, outer), fill=color, width=_w(11 * s))


def _mouth(draw, cx, my, emotion, talk, s):
    if talk > .08:
        h = (16 + 48 * talk) * s
        w = (30 + 16 * talk) * s
        draw.ellipse((cx - w, my - h / 2, cx + w, my + h / 2), fill=MOUTH)
        if h > 30 * s:
            draw.chord((cx - w * .8, my - h / 2, cx + w * .8, my - h / 2 + h * .45), 180, 360, fill=WHITE)
        draw.ellipse((cx - w * .55, my + h * .08, cx + w * .55, my + h / 2), fill=TONGUE)
        return
    width = _w(7 * s)
    if emotion in ("happy", "laughing"):
        draw.chord((cx - 42 * s, my - 34 * s, cx + 42 * s, my + 28 * s), 0, 180, fill=MOUTH)
        draw.chord((cx - 34 * s, my - 4 * s, cx + 34 * s, my + 10 * s), 0, 180, fill=WHITE)
    elif emotion == "sad":
        draw.arc((cx - 32 * s, my, cx + 32 * s, my + 40 * s), 200, 340, fill=INK, width=width)
    elif emotion == "shocked":
        draw.ellipse((cx - 17 * s, my - 18 * s, cx + 17 * s, my + 24 * s), fill=MOUTH)
    elif emotion == "smug":
        draw.arc((cx - 10 * s, my - 30 * s, cx + 46 * s, my + 12 * s), 20, 140, fill=INK, width=width)
    elif emotion == "angry":
        draw.rectangle((cx - 30 * s, my - 6 * s, cx + 30 * s, my + 10 * s), fill=WHITE, outline=INK, width=width)
    elif emotion == "confused":
        draw.line((cx - 26 * s, my + 4 * s, cx + 26 * s, my - 6 * s), fill=INK, width=width)
    else:
        draw.arc((cx - 30 * s, my - 26 * s, cx + 30 * s, my + 12 * s), 30, 150, fill=INK, width=width)


def _glasses(draw, cx, ey, s, style):
    for side in (-1, 1):
        x = cx + side * 40 * s
        if style == "square":
            draw.rounded_rectangle((x - 36 * s, ey - 30 * s, x + 36 * s, ey + 30 * s), radius=int(10 * s) or 1,
                                   outline=INK, width=_w(6 * s))
        else:
            draw.ellipse((x - 35 * s, ey - 35 * s, x + 35 * s, ey + 35 * s), outline=INK, width=_w(6 * s))
    draw.line((cx - 6 * s, ey, cx + 6 * s, ey), fill=INK, width=_w(6 * s))


# ---------- hair ----------

def _hair_back(img, draw, who, hx, hy, r):
    style, color = who.get("hair"), tuple(who.get("hair_color", INK))
    if style == "long":
        rrect(img, hx - r * 1.1, hy - r * .6, r * 2.2, r * 2.05, r * .6, color)
    elif style == "bob":
        rrect(img, hx - r * 1.12, hy - r * .7, r * 2.24, r * 1.45, r * .55, color)
    elif style == "braid":
        rrect(img, hx - r * 1.05, hy - r * .6, r * 2.1, r * 1.1, r * .5, color)
        for k in range(5):
            circle(img, hx + r * .95, hy + r * (.45 + k * .3), r * (.2 - k * .015), color)
    elif style == "afro":
        for k in range(12):
            angle = math.tau * k / 12
            circle(img, hx + math.cos(angle) * r * .85, hy - r * .15 + math.sin(angle) * r * .8, r * .42, color)


def _hair_front(img, draw, who, hx, hy, r):
    style, color = who.get("hair"), tuple(who.get("hair_color", INK))
    shine = light(color, .25)
    if style == "spiky":
        for i in range(-3, 4):
            x = hx + i * r * .29
            draw.polygon([(x - r * .27, hy - r * .55), (x + i * r * .04, hy - r * 1.42), (x + r * .27, hy - r * .55)],
                         fill=color)
        draw.chord((hx - r, hy - r, hx + r, hy + r * .6), 180, 360, fill=color)
    elif style in ("ponytail", "long", "bob", "braid"):
        draw.chord((hx - r * 1.04, hy - r * 1.06, hx + r * 1.04, hy + r * .7), 175, 365, fill=color)
        if style == "ponytail":
            draw.ellipse((hx + r * .7, hy - r * .95, hx + r * 1.4, hy + r * .25), fill=color)
            circle(img, hx + r * .82, hy - r * .58, r * .13, (255, 210, 60))
        if style == "bob":
            draw.rectangle((hx - r * .85, hy - r * .62, hx + r * .85, hy - r * .42), fill=color)  # fringe
    elif style == "bun":
        circle(img, hx, hy - r * 1.05, r * .42, color)
        draw.chord((hx - r * 1.03, hy - r * 1.04, hx + r * 1.03, hy + r * .5), 180, 360, fill=color)
    elif style == "topknot":
        circle(img, hx + r * .1, hy - r * 1.12, r * .3, color)
        draw.chord((hx - r * 1.02, hy - r * 1.02, hx + r * 1.02, hy + r * .45), 180, 360, fill=color)
    elif style == "short":
        draw.chord((hx - r * 1.02, hy - r * 1.04, hx + r * 1.02, hy + r * .55), 180, 360, fill=color)
        draw.polygon([(hx - r * .2, hy - r * .95), (hx + r * .78, hy - r * .6), (hx + r * .1, hy - r * .4)], fill=color)
    elif style == "sidepart":
        draw.chord((hx - r * 1.04, hy - r * 1.08, hx + r * 1.04, hy + r * .5), 180, 360, fill=color)
        draw.polygon([(hx - r * .5, hy - r * 1.0), (hx + r * 1.0, hy - r * .45), (hx + r * .9, hy - r * .15),
                      (hx - r * .1, hy - r * .55)], fill=color)
        draw.line((hx - r * .45, hy - r * .98, hx - r * .2, hy - r * .55), fill=shine, width=_w(r * .06))
    elif style == "curly":
        for i in range(9):
            angle = math.pi * (1.05 + .9 * i / 8)
            circle(img, hx + math.cos(angle) * r * .86, hy + math.sin(angle) * r * .86, r * .3, color)
        draw.chord((hx - r * .98, hy - r * 1.0, hx + r * .98, hy + r * .3), 180, 360, fill=color)
    elif style == "afro":
        draw.chord((hx - r * .98, hy - r * 1.02, hx + r * .98, hy + r * .25), 180, 360, fill=color)
    elif style == "mohawk":
        for i in range(-2, 3):
            x = hx + i * r * .16
            draw.polygon([(x - r * .14, hy - r * .8), (x, hy - r * 1.55 + abs(i) * r * .12), (x + r * .14, hy - r * .8)],
                         fill=color)
        draw.chord((hx - r * .35, hy - r * 1.02, hx + r * .35, hy - r * .2), 180, 360, fill=color)
    elif style == "cap":
        cap = tuple(who.get("cap_color", (30, 144, 255)))
        draw.chord((hx - r * 1.02, hy - r * 1.06, hx + r * 1.02, hy + r * .5), 180, 360, fill=cap)
        draw.rounded_rectangle((hx - r * .2, hy - r * .42, hx + r * 1.35, hy - r * .24), radius=max(1, int(r * .08)),
                               fill=cap)
        circle(img, hx, hy - r * 1.05, r * .1, light(cap, .4))
    elif style == "bald":
        for side in (-1, 1):
            draw.chord((hx + side * r * .78 - r * .32, hy - r * .4, hx + side * r * .78 + r * .32, hy + r * .25),
                       90 if side < 0 else 270, 270 if side < 0 else 450, fill=color)
        circle(img, hx - r * .35, hy - r * .6, r * .16, (255, 255, 255), 90)


# ---------- heads ----------

def _head_shape(img, hx, hy, r, color, shape):
    shade = dark(color, .86)
    if shape == "oval":
        rrect(img, hx - r * .9, hy - r * 1.05, r * 1.8, r * 2.1, r * .9, shade)
        rrect(img, hx - r * .9, hy - r * 1.05, r * 1.66, r * 2.0, r * .84, color)
    elif shape == "wide":
        rrect(img, hx - r * 1.1, hy - r * .92, r * 2.2, r * 1.92, r * .8, shade)
        rrect(img, hx - r * 1.1, hy - r * .92, r * 2.04, r * 1.82, r * .76, color)
    else:
        circle(img, hx, hy, r, shade)
        circle(img, hx - r * .08, hy - r * .05, r * .93, color)


def _human_head(img, draw, who, hx, hy, r, es, emotion, talk, look, blink):
    skin = tuple(who["skin"])
    hair_color = tuple(who.get("hair_color", INK))
    _hair_back(img, draw, who, hx, hy, r)
    for side in (-1, 1):
        circle(img, hx + side * r * .98, hy + r * .1, r * .21, dark(skin, .9))
        if who.get("earrings"):
            circle(img, hx + side * r * .98, hy + r * .38, r * .08, (255, 200, 40))
    _head_shape(img, hx, hy, r, skin, who.get("head", "round"))
    _face(img, draw, who, hx, hy, r, es, emotion, talk, look, blink, skin, hair_color)
    if who.get("freckles"):
        for side in (-1, 1):
            for dx, dy in ((0, 0), (14, 6), (-10, 10)):
                circle(img, hx + side * (62 + dx) * es, hy + (30 + dy) * es, 3.5 * es, dark(skin, .7))
    if who.get("bindi"):
        circle(img, hx, hy - 52 * es, 7 * es, (220, 30, 60))
    if who.get("beard"):
        draw.chord((hx - r * .9, hy - r * .2, hx + r * .9, hy + r * 1.02), 0, 180, fill=hair_color)
        _mouth(draw, hx, hy + 62 * es, emotion, talk, es)
    if who.get("moustache"):
        for side in (-1, 1):
            draw.ellipse((hx + (side * 30 - 32) * es, hy + 32 * es, hx + (side * 30 + 32) * es, hy + 56 * es),
                         fill=dark(hair_color, .9) if hair_color != (226, 226, 232) else (200, 200, 205))
    _hair_front(img, draw, who, hx, hy, r)
    if who.get("headphones"):
        band = tuple(who.get("top2", (40, 40, 50)))
        draw.arc((hx - r * 1.12, hy - r * 1.2, hx + r * 1.12, hy + r * .9), 190, 350, fill=band, width=_w(r * .14))
        for side in (-1, 1):
            rrect(img, hx + side * r * 1.02 - r * .18, hy - r * .2, r * .36, r * .55, r * .14, band)


def _face(img, draw, who, hx, hy, r, es, emotion, talk, look, blink, lid, brow_color):
    ey = hy - 6 * es
    if emotion in ("happy", "laughing", "smug"):
        for side in (-1, 1):
            circle(img, hx + side * 64 * es, hy + 30 * es, 19 * es, (255, 110, 120), 100)
    if emotion == "angry":
        circle(img, hx, hy + r * .1, r * .85, (230, 60, 50), 60)
    _eyes(draw, hx, ey, es, look, blink, emotion, who, lid)
    _brows(draw, hx, ey, es, emotion, brow_color)
    nose = who.get("nose", "dot")
    if nose == "button":
        circle(img, hx, hy + 24 * es, 15 * es, dark(lid, .82))
    elif nose == "long":
        draw.polygon([(hx - 4 * es, hy + 4 * es), (hx + 16 * es, hy + 34 * es), (hx - 8 * es, hy + 36 * es)],
                     fill=dark(lid, .78))
    elif nose != "none":
        circle(img, hx, hy + 24 * es, 10 * es, dark(lid, .75))
    if who.get("glasses"):
        _glasses(draw, hx, ey, es, who.get("glasses_style", "round"))
    _mouth(draw, hx, hy + 64 * es, emotion, talk, es)


def _animal_head(img, draw, who, hx, hy, r, es, emotion, talk, look, blink):
    fur, fur2, species = tuple(who["fur"]), tuple(who["fur2"]), who["species"]
    # Ears sit behind the head
    if species in ("cat", "fox"):
        tall = 1.45 if species == "fox" else 1.25
        for side in (-1, 1):
            draw.polygon([(hx + side * r * .25, hy - r * .8), (hx + side * r * .92, hy - r * tall),
                          (hx + side * r * .98, hy - r * .25)], fill=fur)
            draw.polygon([(hx + side * r * .42, hy - r * .78), (hx + side * r * .85, hy - r * (tall - .18)),
                          (hx + side * r * .86, hy - r * .4)], fill=PINK if species == "cat" else WHITE)
    elif species == "bunny":
        for side in (-1, 1):
            rrect(img, hx + side * r * .42 - r * .22, hy - r * 2.05, r * .44, r * 1.4, r * .22, fur)
            rrect(img, hx + side * r * .42 - r * .11, hy - r * 1.9, r * .22, r * 1.1, r * .11, PINK)
    elif species in ("bear", "panda"):
        ear = INK if species == "panda" else fur
        for side in (-1, 1):
            circle(img, hx + side * r * .72, hy - r * .74, r * .33, ear)
            circle(img, hx + side * r * .72, hy - r * .74, r * .17, PINK if species == "bear" else (70, 64, 76))
    elif species == "monkey":
        for side in (-1, 1):
            circle(img, hx + side * r * 1.02, hy + r * .02, r * .34, fur)
            circle(img, hx + side * r * 1.02, hy + r * .02, r * .2, fur2)
    elif species == "owl":
        for side in (-1, 1):
            draw.polygon([(hx + side * r * .3, hy - r * .85), (hx + side * r * .85, hy - r * 1.3),
                          (hx + side * r * .85, hy - r * .55)], fill=dark(fur, .85))
    _head_shape(img, hx, hy, r, fur, "round")
    # Face markings
    if species == "panda":
        for side in (-1, 1):
            draw.ellipse((hx + side * 40 * es - 30 * es, hy - 40 * es, hx + side * 40 * es + 30 * es, hy + 36 * es),
                         fill=INK)
    elif species == "monkey":
        for side in (-1, 1):
            circle(img, hx + side * 36 * es, hy - 8 * es, 44 * es, fur2)
        _oval(draw, hx, hy + 52 * es, 70 * es, 46 * es, fur2)
    elif species == "owl":
        for side in (-1, 1):
            circle(img, hx + side * 40 * es, hy - 6 * es, 50 * es, fur2)
    elif species == "fox":
        for side in (-1, 1):
            draw.polygon([(hx + side * 10 * es, hy + 20 * es), (hx + side * r * .98, hy + r * .05),
                          (hx + side * r * .55, hy + r * .75)], fill=WHITE)
        _oval(draw, hx, hy + 52 * es, 50 * es, 34 * es, WHITE)
    else:
        _oval(draw, hx, hy + 50 * es, 56 * es, 40 * es, fur2)
    ey = hy - 6 * es
    if emotion in ("happy", "laughing", "smug") and species != "panda":
        for side in (-1, 1):
            circle(img, hx + side * 66 * es, hy + 34 * es, 17 * es, (255, 110, 120), 100)
    _eyes(draw, hx, ey, es, look, blink, emotion, who, fur)
    _brows(draw, hx, ey, es, emotion, dark(fur, .45) if species != "panda" else INK)
    if species == "owl":
        draw.polygon([(hx - 14 * es, hy + 26 * es), (hx + 14 * es, hy + 26 * es), (hx, hy + 50 * es)],
                     fill=(250, 170, 40))
    elif species in ("cat", "bunny"):
        draw.polygon([(hx - 11 * es, hy + 26 * es), (hx + 11 * es, hy + 26 * es), (hx, hy + 38 * es)], fill=PINK)
    else:
        _oval(draw, hx, hy + 30 * es, 15 * es, 11 * es, INK)
    if species in ("cat", "bunny", "fox"):
        for side in (-1, 1):
            for k in (-1, 0, 1):
                draw.line((hx + side * 34 * es, hy + (42 + k * 8) * es, hx + side * 92 * es, hy + (38 + k * 16) * es),
                          fill=dark(fur, .5), width=_w(3 * es))
    _mouth(draw, hx, hy + 66 * es, emotion, talk, es * .9)
    if who.get("glasses"):
        _glasses(draw, hx, ey, es, who.get("glasses_style", "round"))
    if who.get("headphones"):
        band = tuple(who.get("top2", (40, 40, 50)))
        draw.arc((hx - r * 1.12, hy - r * 1.2, hx + r * 1.12, hy + r * .9), 190, 350, fill=band, width=_w(r * .14))
        for side in (-1, 1):
            rrect(img, hx + side * r * 1.02 - r * .18, hy - r * .2, r * .36, r * .55, r * .14, band)


# ---------- bodies ----------

def _arm_end(action, emotion, talk, side, sx, sy, x, shoulder, hip, s, t):
    if action == "facepalm" and side == 1:
        return x + 30 * s, shoulder - 120 * s
    if action == "wave" and side == 1:
        return sx + 70 * s + math.sin(t * 14) * 26 * s, sy - 150 * s
    if emotion in ("angry", "shocked") and talk > .1:
        return sx + side * 90 * s, sy - 60 * s + math.sin(t * 9 + side) * 20 * s
    swing = math.sin(t * 6 + side) * 12 * s if talk > .1 else 0
    return sx + side * 34 * s + swing, hip + 20 * s


def _outfit(img, draw, who, x, shoulder, bottom, hip, s, bw):
    """The torso and its clothes. Returns the sleeve colour."""
    top, top2 = tuple(who["top"]), tuple(who.get("top2", (255, 255, 255)))
    outfit = who.get("outfit", "tee")
    body = light(top2, .6) if outfit == "shirt_tie" else top
    rrect(img, x - bw / 2, shoulder, bw, bottom - shoulder, 70 * s, dark(body, .82))
    rrect(img, x - bw / 2, shoulder, bw * .88, bottom - shoulder - 6 * s, 66 * s, body)
    if outfit == "stripes":
        for k in range(3):
            rrect(img, x - bw * .44, shoulder + (72 + k * 56) * s, bw * .86, 20 * s, 8 * s, top2)
    elif outfit == "hoodie":
        rrect(img, x - bw * .3, hip - 70 * s, bw * .6, 62 * s, 22 * s, dark(top, .85))
        for side in (-1, 1):
            draw.line((x + side * 18 * s, shoulder + 16 * s, x + side * 22 * s, shoulder + 96 * s), fill=top2,
                      width=_w(7 * s))
            circle(img, x + side * 22 * s, shoulder + 98 * s, 7 * s, top2)
    elif outfit == "shirt_tie":
        for side in (-1, 1):
            draw.polygon([(x, shoulder + 14 * s), (x + side * 46 * s, shoulder + 4 * s),
                          (x + side * 30 * s, shoulder + 48 * s)], fill=WHITE)
        draw.polygon([(x - 12 * s, shoulder + 20 * s), (x + 12 * s, shoulder + 20 * s), (x + 20 * s, shoulder + 150 * s),
                      (x, shoulder + 176 * s), (x - 20 * s, shoulder + 150 * s)], fill=top)
    elif outfit == "jacket":
        rrect(img, x - bw * .17, shoulder + 6 * s, bw * .34, bottom - shoulder - 24 * s, 18 * s, top2)
        for side in (-1, 1):
            draw.line((x + side * bw * .17, shoulder + 10 * s, x + side * bw * .05, shoulder + 120 * s),
                      fill=dark(top, .7), width=_w(7 * s))
            circle(img, x + side * bw * .23, shoulder + 170 * s, 8 * s, dark(top, .6))
    elif outfit == "kurta":
        rrect(img, x - 30 * s, shoulder - 4 * s, 60 * s, 26 * s, 12 * s, top2)
        draw.line((x, shoulder + 20 * s, x, shoulder + 150 * s), fill=dark(top, .7), width=_w(5 * s))
        for k in range(3):
            circle(img, x, shoulder + (50 + k * 40) * s, 6 * s, top2)
    else:  # tee with a small badge
        circle(img, x + bw * .2, shoulder + 86 * s, 20 * s, top2)
        circle(img, x + bw * .2, shoulder + 86 * s, 9 * s, light(top2, .5))
    if who.get("scarf"):
        rrect(img, x - 58 * s, shoulder - 14 * s, 116 * s, 40 * s, 20 * s, top2)
        rrect(img, x + 18 * s, shoulder + 10 * s, 30 * s, 90 * s, 12 * s, dark(top2, .85))
    return light(top2, .6) if outfit == "shirt_tie" else top


def _tail(img, draw, who, x, hip, s):
    fur, species = tuple(who["fur"]), who["species"]
    if species == "fox":
        draw.polygon([(x + 40 * s, hip), (x + 210 * s, hip - 150 * s), (x + 240 * s, hip - 60 * s),
                      (x + 70 * s, hip + 40 * s)], fill=fur)
        circle(img, x + 222 * s, hip - 115 * s, 34 * s, WHITE)
    else:
        draw.line((x + 50 * s, hip, x + 170 * s, hip - 40 * s, x + 200 * s, hip - 160 * s),
                  fill=fur, width=_w(24 * s), joint="curve")


def _robot(img, draw, who, x, ground, s, es, emotion, talk, look, blink, action, t):
    metal, glow = tuple(who["top"]), tuple(who.get("glow", (80, 240, 255)))
    steel = (150, 156, 170)
    bw = 210 * s * who["width"]
    hip = ground - 150 * s
    shoulder = hip - 215 * s
    for side in (-1, 1):
        lx = x + side * bw * .22
        rrect(img, lx - 22 * s, hip - 10 * s, 44 * s, ground - hip, 16 * s, steel)
        rrect(img, lx - 44 * s, ground - 30 * s, 88 * s, 36 * s, 12 * s, (50, 54, 66))
    rrect(img, x - bw / 2, shoulder, bw, hip - shoulder + 30 * s, 40 * s, dark(metal, .8))
    rrect(img, x - bw / 2, shoulder, bw * .9, hip - shoulder + 24 * s, 36 * s, metal)
    rrect(img, x - bw * .3, shoulder + 50 * s, bw * .6, 90 * s, 18 * s, (30, 36, 52))
    for k, color in enumerate(((255, 80, 100), (255, 210, 60), glow)):
        on = (int(t * 3) + k) % 3 != 0
        circle(img, x - bw * .17 + k * bw * .17, shoulder + 95 * s, 13 * s, color if on else dark(color, .4))
    for side in (-1, 1):
        sx, sy = x + side * bw * .48, shoulder + 40 * s
        hx, hy = _arm_end(action, emotion, talk, side, sx, sy, x, shoulder, hip, s, t)
        draw.line((sx, sy, hx, hy), fill=steel, width=_w(22 * s))
        circle(img, (sx + hx) / 2, (sy + hy) / 2, 16 * s, dark(steel, .8))
        circle(img, hx, hy, 26 * s, metal)
    r = 104 * es
    hx, hy = x, shoulder - r * .82
    rrect(img, hx - 14 * es, hy + r * .6, 28 * es, r * .5, 8 * es, steel)
    draw.line((hx, hy - r * .85, hx, hy - r * 1.3), fill=steel, width=_w(8 * es))
    circle(img, hx, hy - r * 1.36, (14 + 4 * math.sin(t * 6)) * es, glow)
    for side in (-1, 1):
        circle(img, hx + side * r * 1.08, hy, r * .18, dark(metal, .7))
    rrect(img, hx - r * 1.08, hy - r * .88, r * 2.16, r * 1.76, r * .38, dark(metal, .82))
    rrect(img, hx - r * 1.08, hy - r * .88, r * 2.02, r * 1.68, r * .36, metal)
    rrect(img, hx - r * .82, hy - r * .6, r * 1.64, r * 1.2, r * .26, (22, 28, 44))
    ey = hy - r * .14
    for side in (-1, 1):
        ex = hx + side * r * .36 + look * 5 * es
        if blink:
            draw.line((ex - 18 * es, ey, ex + 18 * es, ey), fill=glow, width=_w(7 * es))
        elif emotion in ("happy", "laughing", "smug"):
            draw.arc((ex - 20 * es, ey - 10 * es, ex + 20 * es, ey + 26 * es), 200, 340, fill=glow, width=_w(8 * es))
        elif emotion == "angry":
            draw.polygon([(ex - 22 * es, ey - 12 * es - side * -8 * es), (ex + 22 * es, ey - 12 * es + side * -8 * es),
                          (ex + 22 * es, ey + 12 * es), (ex - 22 * es, ey + 12 * es)], fill=(255, 80, 80))
        elif emotion == "shocked":
            draw.ellipse((ex - 22 * es, ey - 22 * es, ex + 22 * es, ey + 22 * es), outline=glow, width=_w(7 * es))
        elif emotion == "sad":
            draw.arc((ex - 20 * es, ey - 4 * es, ex + 20 * es, ey + 30 * es), 200, 340, fill=glow, width=_w(7 * es))
            draw.arc((ex - 20 * es, ey - 4 * es, ex + 20 * es, ey + 30 * es), 20, 160, fill=glow, width=_w(7 * es))
        else:
            draw.ellipse((ex - 16 * es, ey - 20 * es, ex + 16 * es, ey + 20 * es), fill=glow)
    my = hy + r * .33
    if talk > .08:
        for k in range(-2, 3):
            h = (8 + 30 * talk * (.55 + .45 * abs(math.sin(t * 22 + k * 1.7)))) * es
            draw.rectangle((hx + k * 18 * es - 6 * es, my - h, hx + k * 18 * es + 6 * es, my + h), fill=glow)
    elif emotion in ("happy", "laughing"):
        draw.arc((hx - 40 * es, my - 30 * es, hx + 40 * es, my + 14 * es), 20, 160, fill=glow, width=_w(7 * es))
    elif emotion in ("sad", "angry"):
        draw.arc((hx - 34 * es, my - 4 * es, hx + 34 * es, my + 30 * es), 200, 340, fill=glow, width=_w(7 * es))
    else:
        draw.line((hx - 30 * es, my, hx + 30 * es, my), fill=glow, width=_w(7 * es))
    return hx, hy - r * 1.36


def draw_person(img, who, x, ground, scale, emotion, talk, look, blink, action, t):
    """Draws one character from its generated look (see cast.py). Returns the top of the head."""
    draw = ImageDraw.Draw(img)
    s = scale * who["height"]
    es = s * who.get("head_size", 1.0)
    kind = who.get("kind", "human")
    if kind == "robot":
        return _robot(img, draw, who, x, ground, s, es, emotion, talk, look, blink, action, t)
    skin = tuple(who["fur"] if kind == "animal" else who["skin"])
    bw = 190 * scale * who["width"]
    hip = ground - 150 * s
    shoulder = hip - 215 * s
    outfit = who.get("outfit", "tee")
    if kind == "animal" and who["species"] in TAILS:
        _tail(img, draw, who, x, hip, s)
    if outfit != "saree":
        for side in (-1, 1):
            lx = x + side * bw * .22
            rrect(img, lx - 26 * s, hip - 10 * s, 52 * s, ground - hip, 20 * s, tuple(who["legs"]))
            rrect(img, lx - 42 * s, ground - 28 * s, 86 * s, 36 * s, 17 * s, tuple(who.get("shoes", INK)))
        bottom = hip + (110 if outfit == "kurta" else 30) * s
        sleeve = _outfit(img, draw, who, x, shoulder, bottom, hip, s, bw)
    else:
        top = tuple(who["top"])
        for side in (-1, 1):
            rrect(img, x + side * bw * .22 - 42 * s, ground - 28 * s, 86 * s, 36 * s, 17 * s, INK)
        draw.polygon([(x - bw * .42, shoulder + 40 * s), (x + bw * .42, shoulder + 40 * s),
                      (x + bw * .64, ground - 20 * s), (x - bw * .64, ground - 20 * s)], fill=top)
        draw.line((x - bw * .64, ground - 34 * s, x + bw * .64, ground - 34 * s), fill=(255, 200, 60), width=_w(16 * s))
        rrect(img, x - bw / 2, shoulder, bw, hip - shoulder + 30 * s, 70 * s, light(tuple(who.get("top2", top)), .2))
        draw.line((x - bw * .3, shoulder + 20 * s, x + bw * .5, hip + 60 * s), fill=top, width=_w(46 * s))
        draw.line((x - bw * .3, shoulder + 20 * s, x + bw * .5, hip + 60 * s), fill=(255, 200, 60), width=_w(8 * s))
        sleeve = light(tuple(who.get("top2", top)), .2)
    hand = 27 * s
    for side in (-1, 1):
        sx, sy = x + side * bw * .46, shoulder + 40 * s
        hx, hy = _arm_end(action, emotion, talk, side, sx, sy, x, shoulder, hip, s, t)
        draw.line((sx, sy, hx, hy), fill=sleeve, width=_w(32 * s))
        circle(img, hx, hy, hand, skin)
    r = 104 * es
    hx, hy = x, shoulder - r * .8
    circle(img, hx, hy + r * .9, 30 * s, dark(skin, .9))  # neck
    if kind == "animal":
        _animal_head(img, draw, who, hx, hy, r, es, emotion, talk, look, blink)
    else:
        _human_head(img, draw, who, hx, hy, r, es, emotion, talk, look, blink)
    if action == "facepalm":
        circle(img, hx + 30 * es, hy + 10 * es, hand * 1.5, skin)
    top_extra = {"bunny": 2.05, "fox": 1.45, "cat": 1.25}.get(who.get("species"), 1.0)
    return hx, hy - r * top_extra
