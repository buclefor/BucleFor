"""Title screen art: the Farbound logo and a pixel landscape behind it (wide and tall versions).

Run from anywhere: python3 tools/build_title.py
Writes into ../Resources. Needs numpy, Pillow, scipy and the DejaVu Serif Bold font.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

import build_world

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "Resources")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
RNG = np.random.default_rng(11)

OUTLINE = (34, 18, 30)
GOLD = [(255, 248, 196), (255, 226, 120), (250, 186, 60), (226, 132, 38), (168, 78, 30)]


def text_mask(text, size, spacing=1):
    """Hard-edged letters: the font drawn at pixel size with no anti-aliasing."""
    font = ImageFont.truetype(FONT, size)
    widths = [font.getbbox(ch)[2] - font.getbbox(ch)[0] for ch in text]
    width = sum(widths) + spacing * (len(text) - 1) + 8
    image = Image.new("L", (width, size * 2), 0)
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"
    x = 4
    for ch, w in zip(text, widths):
        draw.text((x - font.getbbox(ch)[0], 4), ch, font=font, fill=255)
        x += w + spacing
    mask = np.array(image) > 127
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    return mask[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def logo():
    """Chunky gold serif letters with a bevel, a dark outline and a drop shadow, over a sword and a ribbon."""
    letters = text_mask("FARBOUND", 34, spacing=1)
    h, w = letters.shape
    pad = 10
    W, H = w + pad * 2, h + pad * 2 + 18
    px = np.zeros((H, W, 4), np.uint8)
    top = pad
    m = np.zeros((H, W), bool)
    m[top:top + h, pad:pad + w] = letters
    # The first letter stands a little taller, like old adventure titles.
    first_end = pad + np.where(letters.any(axis=0))[0][0]
    col_sum = letters.any(axis=0)
    gap = np.where(~col_sum)[0]
    first_end = pad + (gap[0] if len(gap) else w // 8)

    # Sword behind the letters, from left to right.
    sword_y = top + h // 2 + 1
    blade = np.zeros((H, W), bool)
    blade[sword_y - 1:sword_y + 2, 4:W - 14] = True
    tip = [(W - 14 + k, sword_y - 1 + (k // 4), sword_y + 2 - (k // 4)) for k in range(8)]
    for x, y0, y1 in tip:
        if y1 > y0:
            blade[y0:y1, x] = True
    guard = np.zeros((H, W), bool)
    guard[sword_y - 5:sword_y + 6, 12:15] = True
    hilt = np.zeros((H, W), bool)
    hilt[sword_y - 1:sword_y + 2, 2:12] = True
    pommel = np.zeros((H, W), bool)
    pommel[sword_y - 2:sword_y + 3, 0:3] = True

    def paint(mask, color):
        px[mask] = (*color, 255)

    sword = blade | guard | hilt | pommel
    sword_outline = ndimage.binary_dilation(sword, np.ones((3, 3))) & ~sword
    paint(sword_outline, OUTLINE)
    paint(blade, (196, 212, 230))
    paint(blade & (np.arange(H)[:, None] == sword_y - 1), (246, 252, 255))
    paint(blade & (np.arange(H)[:, None] == sword_y + 1), (120, 138, 168))
    paint(guard, (232, 176, 60))
    paint(hilt, (120, 70, 40))
    paint(hilt & ((np.arange(W)[None, :] % 2) == 0), (90, 50, 30))
    paint(pommel, (220, 60, 70))

    # Letters: shadow, thick outline, gold gradient, bevel highlight.
    shadow = np.zeros_like(m)
    shadow[3:, 2:] = m[:-3, :-2]
    thick = ndimage.binary_dilation(m, np.ones((5, 5)))
    shadow_thick = np.zeros_like(thick)
    shadow_thick[3:, 2:] = thick[:-3, :-2]
    paint(shadow_thick & ~thick, (20, 10, 26))
    paint(thick & ~m, OUTLINE)
    inner_ring = ndimage.binary_dilation(m, np.ones((3, 3))) & ~m
    paint(inner_ring, (92, 40, 30))
    yy = np.arange(H)[:, None].repeat(W, axis=1)
    t = np.clip((yy - top) / max(h - 1, 1), 0, 1)
    band = np.minimum((t * len(GOLD)).astype(int), len(GOLD) - 1)
    for k, color in enumerate(GOLD):
        paint(m & (band == k), color)
    # Light along the top-left edges, shade along the bottom-right.
    up = np.zeros_like(m)
    up[1:, :] = m[:-1, :]
    left = np.zeros_like(m)
    left[:, 1:] = m[:, :-1]
    paint(m & ~(up & left), (255, 255, 230))
    down = np.zeros_like(m)
    down[:-1, :] = m[1:, :]
    paint(m & ~down & (band >= 2), (130, 56, 26))
    # A shine line across the middle of the letters.
    paint(m & (yy == top + h // 3) & ((np.arange(W)[None, :] + yy) % 5 != 0), (255, 252, 220))

    # Sparkles on the gold.
    for x, y in [(pad + w - 6, top + 2), (pad + 10, top + h - 4), (pad + w // 2, top - 2)]:
        for dx, dy in [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]:
            if 0 <= y + dy < H and 0 <= x + dx < W:
                px[y + dy, x + dx] = (255, 255, 255, 255)
        for dx, dy in [(2, 0), (-2, 0), (0, 2), (0, -2)]:
            if 0 <= y + dy < H and 0 <= x + dx < W:
                px[y + dy, x + dx] = (255, 250, 210, 200)
    return Image.fromarray(px, "RGBA")


GLYPHS = {
    "A": ["010", "101", "111", "101", "101"], "B": ["110", "101", "110", "101", "110"],
    "D": ["110", "101", "101", "101", "110"], "E": ["111", "100", "110", "100", "111"],
    "H": ["101", "101", "111", "101", "101"], "I": ["111", "010", "010", "010", "111"],
    "L": ["100", "100", "100", "100", "111"], "N": ["1001", "1101", "1011", "1001", "1001"],
    "O": ["010", "101", "101", "101", "010"], "S": ["011", "100", "010", "001", "110"],
    "T": ["111", "010", "010", "010", "010"], "Y": ["101", "101", "010", "010", "010"],
    " ": ["00", "00", "00", "00", "00"],
}


def small_text(text):
    cols = []
    for ch in text:
        glyph = np.array([[c == "1" for c in row] for row in GLYPHS[ch]])
        cols.append(glyph)
        cols.append(np.zeros((5, 1), bool))
    return np.concatenate(cols[:-1], axis=1)


# MARK: - Landscape

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16


def landscape(W, H):
    """Sunset sky, far mountains, a sea with floating islands, a near cliff with trees and a path."""
    px = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    horizon = int(H * 0.58)

    # Sky in dithered bands from deep blue to warm gold near the horizon.
    sky = [(40, 52, 120), (74, 86, 168), (132, 112, 190), (226, 136, 150), (255, 190, 120), (255, 226, 150)]
    t = np.clip(yy / horizon, 0, 1) * (len(sky) - 1)
    base = np.floor(t).astype(int)
    frac = t - base
    dither = BAYER[yy % 4, xx % 4]
    index = np.minimum(base + (frac > dither), len(sky) - 1)
    for k, color in enumerate(sky):
        px[index == k] = color

    # Stars up high.
    for _ in range(W * H // 900):
        x, y = RNG.integers(0, W), RNG.integers(0, int(horizon * 0.35))
        px[y, x] = (255, 255, 230)

    # The sun sinking behind the sea.
    sx, sy, sr = int(W * 0.68), int(horizon - H * 0.2), max(10, min(W, H) // 9)
    sun = (xx - sx) ** 2 + (yy - sy) ** 2 <= sr ** 2
    px[sun & (yy < horizon)] = (255, 244, 196)
    glow = ((xx - sx) ** 2 + (yy - sy) ** 2 <= (sr + 4) ** 2) & ~sun & (yy < horizon) & (dither < 0.5)
    px[glow] = (255, 214, 150)

    # Far mountains, two layers: lit on the slopes facing the sun, darker and hazier toward their feet.
    for layer, (color, height, rough, seed) in enumerate([((120, 100, 172), 0.22, 0.05, 1.3), ((88, 76, 142), 0.14, 0.04, 4.1)]):
        ridge = horizon - H * height * (0.6 + 0.4 * np.sin(xx[0] * 0.021 * 384 / W + seed) * np.cos(xx[0] * 0.009 * 384 / W + seed * 2)) \
            - H * rough * np.abs(np.sin(xx[0] * 0.07 * 384 / W + seed))
        ridge_i = ridge.astype(int)
        mask = (yy >= ridge_i[None, :]) & (yy < horizon)
        slope = np.gradient(ridge)
        depth = np.clip((yy - ridge_i[None, :]) / (H * 0.18), 0, 1)
        lit = np.clip(-slope * (1 if True else 0), -1, 1)[None, :]
        tone = 0.12 * np.tanh(lit * 2) * (1 - depth) - 0.10 * depth
        haze = (255, 196, 170)
        shaded = np.empty((H, W, 3))
        for c in range(3):
            target = haze[c] if True else 0
            shaded[..., c] = color[c] * (1 + tone) + (target - color[c]) * 0.18 * depth
        dith = BAYER[yy % 4, xx % 4]
        q = np.clip(np.round(shaded / 6 + (dith[..., None] - 0.5)) * 6, 0, 255).astype(np.uint8)
        px[mask] = q[mask]
        light = mask & (yy < ridge_i[None, :] + 3) & (slope[None, :] < 0.2)
        px[light] = lerp(color, (255, 214, 180), 0.45)

    # Sea with lines of light.
    sea = yy >= horizon
    st = np.clip((yy - horizon) / (H - horizon), 0, 1)
    sea_colors = [(70, 96, 170), (52, 110, 186), (40, 124, 196), (34, 136, 200)]
    sidx = np.minimum((st * len(sea_colors) + BAYER[yy % 4, xx % 4] * 0.9).astype(int), len(sea_colors) - 1)
    for k, color in enumerate(sea_colors):
        px[sea & (sidx == k)] = color
    for _ in range(W * (H - horizon) // 240):
        x, y = RNG.integers(0, W - 6), RNG.integers(horizon + 1, H)
        near_sun = abs(x - sx) < sr * (1.2 + (y - horizon) / 30)
        length = RNG.integers(3, 10)
        px[y, x:x + length] = (255, 226, 170) if near_sun else (120, 180, 230)

    # Floating islands far away, with tiny trees and waterfalls.
    def island(cx, cy, r):
        top = (((xx - cx) / r) ** 2 + ((yy - cy) / (r * 0.28)) ** 2 <= 1) & (yy <= cy)
        under = ((np.abs(xx - cx) <= r * (1 - (yy - cy) / (r * 0.9))) & (yy > cy) & (yy < cy + r * 0.9))
        px[under] = (116, 84, 96)
        px[under & ((xx + yy) % 3 == 0)] = (92, 66, 84)
        px[top] = (96, 176, 96)
        px[top & (yy <= cy - r * 0.18)] = (140, 210, 110)
        fall_x = int(cx + r * 0.35)
        px[int(cy):int(cy + r * 1.3), fall_x:fall_x + 2] = (200, 230, 255)
        for k in range(-1, 2):
            tx = int(cx + k * r * 0.45)
            ty = int(cy - r * 0.2)
            tree = ((xx - tx) ** 2 + ((yy - (ty - 3)) * 1.3) ** 2 <= 9)
            px[tree] = (60, 130, 80)
            px[ty - 1:ty + 1, tx] = (110, 70, 50)

    island(int(W * 0.2), int(horizon - H * 0.2), max(10, W // 22))
    island(int(W * 0.84), int(horizon - H * 0.3), max(7, W // 34))
    island(int(W * 0.45), int(horizon - H * 0.12), max(5, W // 50))

    # Near cliff on the left with grass, flowers and trees.
    edge = (W * 0.42 + 18 * np.sin(yy[:, 0] * 0.08) + (H - yy[:, 0]) * 0.25).astype(int)
    cliff_top = int(H * 0.72)
    ground = (xx <= edge[:, None]) & (yy >= cliff_top + 8 * np.sin(xx * 0.05) + (xx / W) * 14)
    # Grass shaded from a sunlit top to a darker front, with tufts of blades.
    gt = np.clip((yy - cliff_top) / (H - cliff_top), 0, 1)
    grass_hi, grass_lo = np.array((150, 214, 104)), np.array((70, 140, 70))
    shade = grass_hi[None, None, :] * (1 - gt[..., None]) + grass_lo[None, None, :] * gt[..., None]
    q = np.clip(np.round(shade / 8 + (BAYER[yy % 4, xx % 4][..., None] - 0.5)) * 8, 0, 255).astype(np.uint8)
    px[ground] = q[ground]
    for _ in range(W * H // 260):
        x, y = RNG.integers(2, W - 2), RNG.integers(cliff_top, H - 3)
        if ground[y, x] and ground[y + 2, x]:
            base = px[y + 2, x].astype(int)
            px[y, x] = np.clip(base + 34, 0, 255)
            px[y + 1, x] = np.clip(base + 16, 0, 255)
            px[y + 2, x - 1] = np.clip(base - 26, 0, 255)
    rim = ground & ~np.roll(ground, 2, axis=0)
    px[rim] = (170, 226, 120)
    face = (xx > edge[:, None]) & (xx <= edge[:, None] + 10) & (yy >= cliff_top + 10)
    px[face] = (128, 90, 98)
    px[face & ((xx + yy // 2) % 4 == 0)] = (100, 70, 86)
    for _ in range(W // 6):
        x = RNG.integers(2, max(3, int(W * 0.38)))
        y = RNG.integers(cliff_top + 14, H - 2)
        if ground[y, x]:
            px[y, x] = [(255, 230, 120), (255, 150, 180), (255, 255, 255)][RNG.integers(0, 3)]

    def tree(tx, ty, size):
        px[ty - size:ty, tx - 1:tx + 2] = (120, 76, 52)
        for k, (dy, r, color) in enumerate([(size * 1.6, size * 1.1, (50, 120, 76)), (size * 1.9, size * 0.85, (70, 150, 84)), (size * 2.2, size * 0.5, (110, 186, 100))]):
            blob = ((xx - tx) ** 2 + ((yy - (ty - dy)) * 1.15) ** 2) <= r ** 2
            px[blob] = color
    # Trees, bushes and rocks from the game itself, so the title matches the world.
    image = Image.fromarray(px, "RGB").convert("RGBA")
    props = build_world.props()
    scale = max(1, round(H / 432 * 1.0)) if W >= H else 1
    placed = [("res_pine", 0.02, 26), ("res_oak", 0.13, 30), ("res_cherry", 0.27, 20), ("res_bush", 0.22, 36),
              ("res_rock", 0.33, 26), ("res_flowers", 0.09, 44), ("res_mushrooms", 0.31, 40)]
    for name, fx, dy in placed:
        sprite = props[name]
        x = int(W * fx)
        ground_y = cliff_top + dy * H / 432 + 8 * math.sin(x * 0.05) + (x / W) * 14
        if not ground[min(H - 1, int(ground_y)), min(W - 1, x + sprite.width // 2)]:
            continue
        image.alpha_composite(sprite, (x, int(ground_y) - sprite.height))
    px = np.array(image.convert("RGB"))

    # A soft dark vignette at the bottom so buttons read well.
    fade = np.clip((yy - H * 0.82) / (H * 0.18), 0, 1)
    dark = (fade > BAYER[yy % 4, xx % 4] * 1.6 + 0.2)
    px[dark] = (px[dark] * 0.7).astype(np.uint8)
    return Image.fromarray(px, "RGB")


def cloud(w, h, seed):
    rng = np.random.default_rng(seed)
    px = np.zeros((h, w, 4), np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]
    mask = np.zeros((h, w), bool)
    for _ in range(6):
        cx, cy = rng.integers(w // 5, w - w // 5), rng.integers(h // 2, h - h // 4)
        r = rng.integers(h // 4, h // 2)
        mask |= (xx - cx) ** 2 + ((yy - cy) * 1.4) ** 2 <= r ** 2
    mask &= yy < h - 2
    px[mask] = (255, 244, 236, 255)
    low = mask & ~np.roll(mask, -3, axis=0)
    px[low] = (238, 196, 206, 255)
    return Image.fromarray(px, "RGBA")


def main():
    image = logo()
    left, top, right, bottom = image.getbbox()
    image.crop((max(0, left - 2), max(0, top - 2), min(image.width, right + 2), min(image.height, bottom + 2))).save(os.path.join(OUT, "title_logo.png"))
    for old in ("title_bg_wide.png", "title_bg_tall.png"):
        if os.path.exists(os.path.join(OUT, old)):
            os.remove(os.path.join(OUT, old))
    landscape(768, 432).save(os.path.join(OUT, "title_bg_wide@2x.png"))
    landscape(432, 768).save(os.path.join(OUT, "title_bg_tall@2x.png"))
    cloud(48, 18, 3).save(os.path.join(OUT, "title_cloud.png"))
    # Preview for checking.
    preview = landscape(768, 432).convert("RGBA")
    l = logo().resize((logo().width * 2, logo().height * 2), Image.NEAREST)
    preview.alpha_composite(l, ((768 - l.width) // 2, 60))
    preview.save("/tmp/title_preview.png")
    tall = landscape(432, 768).convert("RGBA")
    l2 = l.resize((l.width, l.height))
    if l2.width > 210:
        l2 = l2.resize((l.width * 210 // l.width, l.height * 210 // l.width), Image.NEAREST)
    tall.alpha_composite(l2, ((432 - l2.width) // 2, 120))
    tall.save("/tmp/title_preview_tall.png")
    print("logo", l.size)


if __name__ == "__main__":
    main()
