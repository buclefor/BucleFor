"""The hero from Rafa's own pixel art, animated by hand-written rules instead of the generated walk.

Sources (tools/source/): rafa_hero_front.png and rafa_hero_back.png (his front and back pictures, reduced
to their real pixels, 44 pixels tall) and, for the side and diagonal views, one standing frame each from
his first sheet (rafa_hero_sheet.png). Everything above the hips stays exactly as he drew it, so the cape,
the backpack and the sheathed sword never jump between frames. Only the legs move: seen from the front or
the back the feet lift in turn; seen from the side or a diagonal the legs swing past each other.

Writes the same files as build_hero_sheet.py (hero_walk / hero_attack / their masks / merchant), 64 x 64
frames, so the game code does not change. --preview writes /tmp/hero_drawn_*.png and .gif on white.
"""
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import build_hero_sheet as sheet
from build_hero_sheet import FW, FH, IDLE, STRIKE, TOOLS, hsv, place, breathe, strike_frames, mask_of, merchant

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sheet.OUT
WALK = 8
INK = (36, 18, 22)

# Game direction -> where its standing picture comes from: ("front"/"back") or (row, column) of the old sheet.
SOURCES = {0: "front", 1: (7, 7), 2: (7, 1), 3: (5, 0), 4: "back", 5: (3, 0), 6: (2, 0), 7: (1, 0)}
# How the legs move in each direction: "step" (feet lift in turn) or a swing with the walking side (+1 right).
STYLE = {0: ("step", 0), 4: ("step", 0), 1: ("swing", 1), 2: ("swing", 1), 3: ("swing", 1),
         5: ("swing", -1), 6: ("swing", -1), 7: ("swing", -1)}
SWING = {1: 3.0, 2: 4.0, 3: 3.0, 5: 3.0, 6: 4.0, 7: 3.0}


def load(name):
    return np.array(Image.open(os.path.join(HERE, "source", f"rafa_hero_{name}.png")).convert("RGBA"))


def standing():
    old = sheet.load_sprites()
    out = {}
    for d, src in SOURCES.items():
        out[d] = load(src) if isinstance(src, str) else old[src]
    return out


def leg_mask(sprite):
    """Pixels of the trousers and boots below the tunic's hem (not the cape, the sword or the tunic)."""
    a = sprite[..., 3] > 0
    h, s, v = hsv(sprite)
    teal = (h > 160) & (h < 200) & (s > 0.35) & (v > 0.25)
    rows = np.nonzero((teal & a).any(1))[0]
    ys = np.nonzero(a.any(1))[0]
    bottom = ys[-1]
    hem = rows[-1] + 1 if len(rows) else int(bottom - 9)
    hem = max(hem, bottom - 11)
    red = ((h < 8) | (h > 330)) & (s > 0.55) & (v > 0.3)
    gold = (h > 40) & (h < 70) & (s > 0.5) & (v > 0.6)
    yy = np.arange(a.shape[0])[:, None]
    legs = a & (yy >= hem) & ~red & ~gold & ~teal
    # The sheath sits among the legs on some views: a thin diagonal of browns ending in gold. Keep only what
    # is joined to the boots at the bottom.
    lab, n = ndimage.label(legs, np.ones((3, 3)))
    keep = np.zeros_like(legs)
    for i in range(1, n + 1):
        part = lab == i
        if part[bottom - 3:].any():
            keep |= part
    return keep, hem, bottom


def split(legs, bottom):
    """Which leg pixels belong to the left-hand leg on screen: cut at the gap between the boots."""
    cols = legs[bottom - 3:bottom + 1].any(0)
    xs = np.nonzero(cols)[0]
    if len(xs) == 0:
        return np.zeros_like(legs)
    gaps = [x for x in range(xs[0], xs[-1]) if not cols[x]]
    cut = (gaps[len(gaps) // 2] if gaps else (xs[0] + xs[-1]) / 2)
    xx = np.arange(legs.shape[1])[None, :]
    return legs & (xx < cut)


def outline(img, around):
    """An ink pixel round the moved legs where they now meet empty space."""
    solid = img[..., 3] > 0
    ring = ndimage.binary_dilation(around, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    img[ring] = (*INK, 255)
    return img


def walk_frame(sprite, d, f):
    legs, hem, bottom = leg_mask(sprite)
    left = split(legs, bottom)
    right = legs & ~left
    base = sprite.copy()
    base[legs] = 0
    h, w = sprite.shape[:2]
    out = np.zeros_like(sprite)
    phase = 2 * math.pi * f / WALK
    kind, side = STYLE[d]
    moved = np.zeros((h, w), bool)
    for part, sign in ((left, 1), (right, -1)):
        ys, xs = np.nonzero(part)
        if kind == "step":
            lift = int(round(max(0.0, math.sin(phase) * sign) * 2))
            ny, nx = ys - lift, xs
            keep = ny >= hem - 0           # the lifted leg slides up under the tunic
        else:
            swing = SWING[d] * math.sin(phase) * sign
            t = (ys - hem) / max(1, bottom - hem)
            nx = np.round(xs + swing * side * t).astype(int)
            lift = int(round(max(0.0, math.cos(phase) * sign) * 1.0))
            ny = ys - (lift * (t > 0.5))
            keep = ny >= hem
        keep &= (nx >= 0) & (nx < w) & (ny >= 0) & (ny < h)
        out[ny[keep], nx[keep]] = sprite[ys[keep], xs[keep]]
        moved[ny[keep], nx[keep]] = True
    # The far leg goes behind the near one: draw the leg that is further back first.
    over = base[..., 3] > 0
    out[over] = base[over]
    if kind == "swing":
        out = outline(out, moved & ~over)
    return out


def build():
    stand = standing()
    walk = np.zeros((FH * 8, FW * (IDLE + WALK), 4), np.uint8)
    attack = np.zeros((FH * 8, FW * STRIKE * 9, 4), np.uint8)
    for d in range(8):
        sprite = stand[d]
        placed = place(sprite)
        for f in range(IDLE):
            walk[d * FH:(d + 1) * FH, f * FW:(f + 1) * FW] = breathe(placed, f)
        for f in range(WALK):
            walk[d * FH:(d + 1) * FH, (IDLE + f) * FW:(IDLE + f + 1) * FW] = place(walk_frame(sprite, d, f))
        for t, tool in enumerate(TOOLS):
            for level in range(3):
                for f, frame in enumerate(strike_frames(placed, d, tool, level)):
                    col = (t * 3 + level) * STRIKE + f
                    attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW] = frame
    return walk, attack


def preview(walk, attack):
    z = 4
    names = ["abajo", "abajo-dcha", "derecha", "arriba-dcha", "arriba", "arriba-izq", "izquierda", "abajo-izq"]
    frames = []
    for t in range(WALK):
        img = Image.new("RGBA", (FW * 8 * z, FH * 2 * z), (255, 255, 255, 255))
        for d in range(8):
            a = Image.fromarray(walk[d * FH:(d + 1) * FH, (IDLE + t) * FW:(IDLE + t + 1) * FW]).resize((FW * z, FH * z), Image.NEAREST)
            img.alpha_composite(a, (d * FW * z, 0))
            col = (2 * 3 + 2) * STRIKE + t
            b = Image.fromarray(attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW]).resize((FW * z, FH * z), Image.NEAREST)
            img.alpha_composite(b, (d * FW * z, FH * z))
        frames.append(img.convert("RGB"))
    frames[0].save("/tmp/hero_drawn.gif", save_all=True, append_images=frames[1:], duration=120, loop=0)
    strip = Image.new("RGBA", (FW * 12 * 3, FH * 8 * 3), (255, 255, 255, 255))
    for d in range(8):
        for c in range(12):
            a = Image.fromarray(walk[d * FH:(d + 1) * FH, c * FW:(c + 1) * FW]).resize((FW * 3, FH * 3), Image.NEAREST)
            strip.alpha_composite(a, (c * FW * 3, d * FH * 3))
    strip.save("/tmp/hero_drawn_walk.png")


def main():
    walk, attack = build()
    if "--preview" in sys.argv:
        preview(walk, attack)
        return
    Image.fromarray(walk).save(os.path.join(OUT, "hero_walk.png"))
    Image.fromarray(attack).save(os.path.join(OUT, "hero_attack.png"))
    Image.fromarray(mask_of(walk)).save(os.path.join(OUT, "hero_walk_mask.png"))
    Image.fromarray(mask_of(attack)).save(os.path.join(OUT, "hero_attack_mask.png"))
    Image.fromarray(merchant(walk)).save(os.path.join(OUT, "merchant.png"))


if __name__ == "__main__":
    main()
