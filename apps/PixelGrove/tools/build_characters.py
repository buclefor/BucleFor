#!/usr/bin/env python3
"""Draw the hero and the zombies as detailed pixel-art sprite sheets.

Each sheet is a grid of 24x40 frames:
  rows    0 down, 1 up, 2 right (left is mirrored in the game)
  columns 0-3 walk cycle, 4-7 walk cycle while aiming (hero) or lunging (zombie)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(sys.argv[1])
FW, FH = 24, 40
OUTLINE = (21, 18, 26)


def rgb(value):
    return ((value >> 16) & 255, (value >> 8) & 255, value & 255)


def shade(color, factor):
    return tuple(int(max(0, min(255, c * factor))) for c in color)


class Frame:
    def __init__(self):
        self.px = np.zeros((FH, FW, 4), dtype=np.uint8)

    def put(self, x, y, color):
        if 0 <= x < FW and 0 <= y < FH:
            self.px[y, x, :3] = color
            self.px[y, x, 3] = 255

    def rect(self, x0, y0, x1, y1, color, light=True):
        """Filled box with a lit left column and a shaded right column."""
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                factor = 1.0
                if light and x1 > x0:
                    if x == x0:
                        factor = 1.15
                    elif x == x1:
                        factor = 0.75
                self.put(x, y, shade(color, factor))

    def outline(self):
        alpha = self.px[..., 3] > 0
        grown = alpha.copy()
        grown[1:] |= alpha[:-1]
        grown[:-1] |= alpha[1:]
        grown[:, 1:] |= alpha[:, :-1]
        grown[:, :-1] |= alpha[:, 1:]
        edge = grown & ~alpha
        self.px[edge, :3] = OUTLINE
        self.px[edge, 3] = 255


HERO = {
    "skin": rgb(0xE2AC7E), "hair": rgb(0x2E1E14), "top": rgb(0x2C3E66), "top_detail": rgb(0xF0F0F0),
    "pants": rgb(0x4A6894), "shoes": rgb(0xF2F2F2), "sole": rgb(0x9A9A9A), "eyes": rgb(0x1A1A1A),
    "backpack": rgb(0x3A3A40), "zombie": False,
}
ZOMBIES = [
    {"skin": rgb(0x8FA27C), "hair": rgb(0x3A3A2E), "top": rgb(0xD8D4C8), "top_detail": rgb(0x6A1414),
     "pants": rgb(0x55565C), "shoes": rgb(0x2A2420), "sole": rgb(0x1A1614), "eyes": rgb(0xF2EE9A), "zombie": True},
    {"skin": rgb(0x9AA884), "hair": rgb(0x5A4A30), "top": rgb(0x2E6B4A), "top_detail": rgb(0xE8E8E8),
     "pants": rgb(0x2E6B4A), "shoes": rgb(0xD8D8D8), "sole": rgb(0x7A7A7A), "eyes": rgb(0xE84A3A), "zombie": True},
    {"skin": rgb(0x86987A), "hair": rgb(0x1E1A16), "top": rgb(0xA8322E), "top_detail": rgb(0x5A0E0E),
     "pants": rgb(0x3E5478), "shoes": rgb(0x4A3A2A), "sole": rgb(0x2A2018), "eyes": rgb(0xF2EE9A), "zombie": True},
]
PISTOL = rgb(0x2A2C32)
BLOOD = rgb(0x6A1010)


def legs_front(f, s, phase):
    lift = {0: (0, 0), 1: (2, 0), 2: (0, 0), 3: (0, 2)}[phase]
    for side, x0 in ((0, 8), (1, 12)):
        bottom = 36 - lift[side]
        f.rect(x0, 25, x0 + 3, bottom, s["pants"])
        f.rect(x0, bottom + 1, x0 + 3, bottom + 2, s["shoes"], light=False)
        for x in range(x0, x0 + 4):
            f.put(x, bottom + 3, s["sole"])
    f.put(11, 26, shade(s["pants"], 0.6))
    f.put(12, 26, shade(s["pants"], 0.6))


def legs_side(f, s, phase):
    stride = {0: 0, 1: 3, 2: 0, 3: -3}[phase]
    for offset, factor in ((-stride, 0.8), (stride, 1.0)):
        x0 = 10 + offset
        for y in range(25, 37):
            t = (y - 25) / 12
            x = int(round(10 + offset * t))
            for dx in range(4):
                f.put(x + dx, y, shade(s["pants"], factor * (1.1 if dx == 0 else 0.8 if dx == 3 else 1)))
        x_end = int(round(10 + offset))
        for dx in range(5):
            f.put(x_end + dx, 37, shade(s["shoes"], factor))
            f.put(x_end + dx, 38, shade(s["shoes"], factor * 0.9))
            f.put(x_end + dx, 39, s["sole"])


def torso_front(f, s, back=False):
    f.rect(7, 14, 16, 25, s["top"])
    for y in range(14, 26):
        f.put(7, y, shade(s["top"], 1.2))
    if s["zombie"]:
        rng = np.random.default_rng(hash(s["top"]) % 1000)
        for _ in range(6):
            f.put(int(rng.integers(8, 16)), int(rng.integers(16, 25)), s["top_detail"])
        f.put(9, 24, s["skin"])
        f.put(14, 20, s["skin"])
    elif back:
        f.rect(8, 15, 15, 23, s["backpack"])
        f.rect(9, 16, 14, 18, shade(s["backpack"], 1.25), light=False)
        f.put(11, 21, shade(s["backpack"], 0.6))
        f.put(12, 21, shade(s["backpack"], 0.6))
    else:
        for y in range(15, 25):
            f.put(11, y, shade(s["top"], 0.65))  # zip
        f.put(10, 15, s["top_detail"])
        f.put(10, 16, s["top_detail"])
        f.put(13, 15, s["top_detail"])
        f.put(13, 16, s["top_detail"])
        f.rect(9, 21, 14, 23, shade(s["top"], 0.85), light=False)  # front pocket
    f.rect(7, 25, 16, 25, shade(s["pants"], 0.7), light=False)  # waistband


def arms_front(f, s, phase, aim, back=False):
    swing = {0: 0, 1: 1, 2: 0, 3: -1}[phase]
    if s["zombie"] and aim:
        for x0 in (5, 16):  # arms reaching toward the camera
            f.rect(x0, 15, x0 + 2, 21, s["top"])
            f.rect(x0, 22, x0 + 2, 24, s["skin"])
        return
    for side, x0 in ((0, 4), (1, 17)):
        length = 9 + (swing if side == 0 else -swing)
        f.rect(x0 + (1 if side == 0 else 0), 15, x0 + (3 if side == 0 else 2), 15 + length, s["top"])
        f.rect(x0 + (1 if side == 0 else 0), 16 + length, x0 + (3 if side == 0 else 2), 17 + length, s["skin"])
    if aim and not back:
        f.rect(10, 20, 13, 22, s["skin"])
        f.rect(10, 23, 13, 26, PISTOL, light=False)
        f.put(11, 26, rgb(0x0E0E10))
    if aim and back:
        f.rect(16, 9, 18, 15, s["top"])
        f.rect(16, 6, 18, 8, PISTOL, light=False)


def head_front(f, s, back=False, tilt=0):
    x0 = 7 + tilt
    f.rect(x0 + 2, 12, x0 + 7, 13, shade(s["skin"], 0.8), light=False)  # neck
    f.rect(x0 + 1, 3, x0 + 8, 11, s["skin"])
    f.put(x0, 7, shade(s["skin"], 0.85))
    f.put(x0 + 9, 7, shade(s["skin"], 0.7))
    if back:
        f.rect(x0 + 1, 2, x0 + 8, 10, s["hair"])
        for x in range(x0 + 2, x0 + 8, 2):
            f.put(x, 4, shade(s["hair"], 1.5))
        if not s["zombie"]:
            f.rect(x0, 12, x0 + 9, 14, s["top"])  # hood resting on the back
        return
    f.rect(x0 + 1, 2, x0 + 8, 4, s["hair"])
    f.put(x0 + 1, 5, s["hair"])
    f.put(x0 + 8, 5, s["hair"])
    f.put(x0 + 3, 2, shade(s["hair"], 1.6))
    f.put(x0 + 4, 2, shade(s["hair"], 1.6))
    f.put(x0 + 2, 6, shade(s["hair"], 0.9))
    f.put(x0 + 3, 6, shade(s["hair"], 0.9))
    f.put(x0 + 6, 6, shade(s["hair"], 0.9))
    f.put(x0 + 7, 6, shade(s["hair"], 0.9))
    f.put(x0 + 3, 7, s["eyes"])
    f.put(x0 + 6, 7, s["eyes"])
    f.put(x0 + 4, 9, shade(s["skin"], 0.8))
    f.put(x0 + 5, 9, shade(s["skin"], 0.8))
    if s["zombie"]:
        f.put(x0 + 3, 10, BLOOD)
        f.put(x0 + 6, 10, BLOOD)
        f.put(x0 + 7, 4, shade(s["skin"], 0.6))
    elif not back:
        f.rect(x0, 11, x0 + 9, 13, s["top"], light=False)  # hood collar


def side_frame(f, s, phase, aim):
    tilt = 1 if s["zombie"] else 0
    legs_side(f, s, phase)
    swing = {0: 0, 1: -2, 2: 0, 3: 2}[phase]
    # Back arm, torso, head, front arm.
    if not aim:
        for y in range(15, 24):
            f.put(10 - swing // 2, y, shade(s["top"], 0.7))
    f.rect(8, 14, 14, 25, s["top"])
    if not s["zombie"]:
        f.rect(6, 15, 8, 23, s["backpack"])
    else:
        f.put(11, 19, s["top_detail"])
        f.put(12, 22, s["top_detail"])
    f.rect(8, 25, 14, 25, shade(s["pants"], 0.7), light=False)
    x0 = 8 + tilt
    f.rect(x0 + 2, 12, x0 + 5, 13, shade(s["skin"], 0.8), light=False)
    f.rect(x0, 3, x0 + 7, 11, s["skin"])
    f.put(x0 + 8, 8, s["skin"])  # nose
    f.rect(x0, 2, x0 + 6, 4, s["hair"])
    f.rect(x0, 5, x0 + 2, 8, s["hair"])
    f.put(x0 + 3, 2, shade(s["hair"], 1.6))
    f.put(x0 + 3, 6, shade(s["skin"], 0.75))  # ear
    f.put(x0 + 6, 7, s["eyes"])
    f.put(x0 + 6, 10, shade(s["skin"], 0.8))
    if aim:
        f.rect(13, 16, 20, 18, s["top"] if s["zombie"] else s["top"])
        f.rect(21, 16, 22, 18, s["skin"])
        if not s["zombie"]:
            f.rect(21, 14, 23, 16, PISTOL, light=False)
            f.put(23, 15, rgb(0x0E0E10))
    else:
        for y in range(15, 24):
            x = 11 + swing * (y - 15) // 8
            f.put(x, y, s["top"])
            f.put(x + 1, y, shade(s["top"], 0.8))
        f.put(11 + swing, 24, s["skin"])
        f.put(12 + swing, 24, s["skin"])


def frame(s, direction, phase, aim):
    f = Frame()
    if direction == 2:
        side_frame(f, s, phase, aim)
    else:
        back = direction == 1
        tilt = (1 if phase in (1, 2) else 0) if s["zombie"] else 0
        legs_front(f, s, phase)
        if back:
            arms_front(f, s, phase, aim, back=True)
            torso_front(f, s, back=True)
            head_front(f, s, back=True, tilt=tilt)
        else:
            torso_front(f, s)
            head_front(f, s, tilt=tilt)
            arms_front(f, s, phase, aim)
    f.outline()
    return f.px


def sheet(style, name):
    out = np.zeros((FH * 3, FW * 8, 4), dtype=np.uint8)
    for direction in range(3):
        for column in range(8):
            out[direction * FH:(direction + 1) * FH, column * FW:(column + 1) * FW] = frame(style, direction, column % 4, column >= 4)
    Image.fromarray(out, "RGBA").save(OUT / f"{name}.png")


sheet(HERO, "hero")
for index, style in enumerate(ZOMBIES):
    sheet(style, f"zombie_{index}")
print("sheets written")
