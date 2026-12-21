#!/usr/bin/env python3
"""Paint every sprite of Hex Isles as chunky, colourful pixel art.

All art is drawn at 1 art pixel = 1 image pixel; the game scales it up with
nearest-neighbour filtering. Every sprite gets the same dark plum outline and
top-left lighting so the whole world reads as one cute sticker-like style.

Usage: python3 build_art.py   (writes PNG files into ../Resources and the app icon)
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "Resources")
OUTLINE = (52, 30, 64)
RNG = np.random.default_rng(7)

# Island geometry shared with the game (see Islands.swift).
RADIUS = 108          # circumradius of the walkable hexagon top
GAP = 30              # water between two neighbouring islands
CLIFF = 14            # height of the cliff face under the top


def shade(color, factor):
    """Lighten (factor > 1) or darken (factor < 1) a colour."""
    if factor >= 1:
        return tuple(int(c + (255 - c) * (factor - 1)) for c in color)
    return tuple(int(c * factor) for c in color)


class Canvas:
    def __init__(self, width, height):
        self.w, self.h = width, height
        self.px = np.zeros((height, width, 4), np.uint8)
        self.yy, self.xx = np.mgrid[0:height, 0:width] + 0.5

    def fill(self, mask, color, alpha=255):
        self.px[mask] = (*color, alpha)

    def ellipse_mask(self, cx, cy, rx, ry):
        return ((self.xx - cx) / rx) ** 2 + ((self.yy - cy) / ry) ** 2 <= 1

    def ball(self, cx, cy, rx, ry, color, light=1.28, dark=0.78, highlight=True):
        """A shaded blob: base colour, a dark crescent bottom-right and a light spot top-left."""
        body = self.ellipse_mask(cx, cy, rx, ry)
        self.fill(body, color)
        lit = self.ellipse_mask(cx - rx * 0.16, cy - ry * 0.2, rx * 0.95, ry * 0.92)
        self.fill(body & ~lit, shade(color, dark))
        if highlight:
            spot = self.ellipse_mask(cx - rx * 0.35, cy - ry * 0.4, max(rx * 0.32, 0.8), max(ry * 0.26, 0.6))
            self.fill(body & spot, shade(color, light))
        return body

    def polygon_mask(self, points):
        image = Image.new("L", (self.w, self.h), 0)
        ImageDraw.Draw(image).polygon(points, fill=255)
        return np.array(image) > 0

    def poly(self, points, color):
        mask = self.polygon_mask(points)
        self.fill(mask, color)
        return mask

    def rect(self, x0, y0, x1, y1, color):
        self.px[y0:y1, x0:x1] = (*color, 255)

    def dot(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y, x] = (*color, 255)

    def outline(self, color=OUTLINE):
        solid = self.px[..., 3] > 0
        ring = ndimage.binary_dilation(solid, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
        self.px[ring] = (*color, 255)
        return self

    def image(self):
        return Image.fromarray(self.px, "RGBA")


def save(image, name):
    image.save(os.path.join(OUT, name))


def sheet(frames):
    width = sum(f.w for f in frames)
    result = Image.new("RGBA", (width, frames[0].h))
    x = 0
    for frame in frames:
        result.paste(frame.image(), (x, 0))
        x += frame.w
    return result


# MARK: - Islands

BIOMES = [
    # name, top, cliff, cliff dark, decorations
    dict(name="meadow", top=(124, 214, 96), cliff=(196, 130, 86), deco=[(255, 255, 255), (255, 214, 92), (255, 150, 186)]),
    dict(name="blossom", top=(250, 186, 214), cliff=(190, 118, 150), deco=[(255, 255, 255), (255, 120, 170), (210, 120, 220)]),
    dict(name="desert", top=(248, 214, 132), cliff=(222, 150, 90), deco=[(232, 170, 96), (255, 238, 180), (200, 150, 100)]),
    dict(name="snow", top=(236, 246, 255), cliff=(140, 170, 220), deco=[(200, 226, 250), (255, 255, 255), (170, 210, 250)]),
    dict(name="autumn", top=(240, 182, 90), cliff=(170, 104, 70), deco=[(230, 110, 60), (255, 220, 120), (200, 80, 60)]),
    dict(name="crystal", top=(190, 164, 244), cliff=(118, 92, 186), deco=[(120, 236, 250), (255, 255, 255), (240, 150, 250)]),
    dict(name="tropical", top=(96, 222, 160), cliff=(232, 196, 130), deco=[(255, 240, 120), (255, 120, 120), (255, 255, 255)]),
]


def hexagon(cx, cy, radius):
    """Pointy-top hexagon vertices in image coordinates."""
    return [(cx + radius * math.cos(math.radians(90 + 60 * k)), cy - radius * math.sin(math.radians(90 + 60 * k))) for k in range(6)]


def disk(r):
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r + 0.5


def island(biome, seed):
    rng = np.random.default_rng(seed)
    pad = 12
    width = int(math.sqrt(3) * RADIUS) + pad * 2
    height = 2 * RADIUS + CLIFF + pad * 2
    cx, cy = width / 2, pad + RADIUS
    c = Canvas(width, height)
    top = c.polygon_mask(hexagon(cx, cy, RADIUS))
    # Round the corners so the islands look soft and cute.
    top = ndimage.binary_opening(top, structure=disk(9))
    side = np.zeros_like(top)
    for dy in range(1, CLIFF + 1):
        side |= np.roll(top, dy, axis=0)
    side &= ~top

    # Foam ring on the water around the island.
    foam = ndimage.binary_dilation(top | side, structure=disk(5)) & ~(top | side)
    c.px[foam] = (255, 255, 255, 120)

    cliff = biome["cliff"]
    depth = np.zeros(top.shape)
    for dy in range(1, CLIFF + 1):
        depth[np.roll(top, dy, axis=0) & side & (depth == 0)] = dy
    c.fill(side, cliff)
    c.fill(side & (depth > CLIFF * 0.55), shade(cliff, 0.82))
    c.fill(side & (depth <= 2), shade(cliff, 1.18))
    # Little stones in the cliff.
    ys, xs = np.nonzero(side & (depth > 4) & (depth < CLIFF - 2))
    for i in rng.choice(len(ys), size=len(ys) // 40, replace=False):
        c.dot(xs[i], ys[i], shade(cliff, 0.7))
        c.dot(xs[i] + 1, ys[i], shade(cliff, 1.12))

    base = biome["top"]
    c.fill(top, base)
    # Soft lighter rim along the top half of the edge, darker band along the bottom edge.
    inner = ndimage.binary_erosion(top, structure=disk(3))
    rim = top & ~inner
    c.fill(rim & (c.yy < cy - RADIUS * 0.5), shade(base, 1.22))
    c.fill(rim & (c.yy > cy + RADIUS * 0.5), shade(base, 0.88))
    # Patchy two-tone texture made of soft blobs.
    noise = ndimage.gaussian_filter(rng.random(top.shape), 6)
    noise = (noise - noise.mean()) / noise.std()
    c.fill(inner & (noise > 0.9), shade(base, 1.08))
    c.fill(inner & (noise < -1.0), shade(base, 0.94))
    # Grass tufts and tiny decorations.
    ys, xs = np.nonzero(ndimage.binary_erosion(top, structure=disk(8)))
    for i in rng.choice(len(ys), size=70, replace=False):
        x, y = xs[i], ys[i]
        tone = shade(base, 0.8)
        c.dot(x, y, tone)
        c.dot(x - 1, y - 1, tone)
        c.dot(x + 1, y - 1, tone)
    for i in rng.choice(len(ys), size=26, replace=False):
        x, y = xs[i], ys[i]
        color = biome["deco"][rng.integers(len(biome["deco"]))]
        c.dot(x, y, color)
        c.dot(x + 1, y, shade(color, 0.85))
    solid = top | side
    ring = ndimage.binary_dilation(solid, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    c.px[ring] = (*OUTLINE, 255)
    return c, (cx, cy)


def bridge(angle_degrees):
    """A wooden plank bridge pointing along a world angle (y up), pre-rotated without smoothing."""
    length = GAP + 22
    half_width = 8
    size = int(math.hypot(length, half_width * 2)) + 6
    c = Canvas(size, size)
    theta = math.radians(-angle_degrees)   # image y points down
    ux, uy = math.cos(theta), math.sin(theta)
    vx, vy = -uy, ux
    dx, dy = c.xx - size / 2, c.yy - size / 2
    u = dx * ux + dy * uy
    v = dx * vx + dy * vy
    deck = (np.abs(u) <= length / 2) & (np.abs(v) <= half_width)
    wood = (214, 150, 96)
    plank = np.floor((u + length / 2) / 5).astype(int)
    c.fill(deck, wood)
    c.fill(deck & (plank % 2 == 1), shade(wood, 0.9))
    c.fill(deck & (((u + length / 2) % 5) < 1), shade(wood, 0.7))
    rails = deck & (np.abs(v) >= half_width - 1.6)
    c.fill(rails, (150, 96, 64))
    c.outline()
    # Soft shadow on the water.
    shadow = np.roll(deck, 4, axis=0) & (c.px[..., 3] == 0)
    c.px[shadow] = (30, 60, 110, 70)
    return c


# MARK: - Characters

SKIN = (255, 222, 196)
TUNIC = (72, 196, 186)


def player_frame(step, idle_phase=None):
    c = Canvas(24, 24)
    bob = 0
    feet = [(9, 21), (14, 21)]
    if idle_phase is not None:
        bob = idle_phase
    else:
        bob = [0, -1, 0, -1][step]
        offsets = [(-1, 1), (0, 0), (1, -1), (0, 0)][step]
        feet = [(9 + offsets[0], 21 - (1 if step == 0 else 0)), (14 + offsets[1], 21 - (1 if step == 2 else 0))]
    for fx, fy in feet:
        c.ball(fx, fy + bob * 0, 2.2, 1.6, (96, 72, 110), highlight=False)
    c.ball(12, 17 + bob, 4.6, 3.6, TUNIC)
    c.rect(10, 15 + bob, 15, 16 + bob, shade(TUNIC, 1.25))
    head_y = 10 + bob + (1 if idle_phase == 1 else 0)
    c.ball(12, head_y, 7.2, 6.6, SKIN, light=1.12)
    # Leaf sprout on top of the head.
    c.poly([(12, head_y - 6), (13, head_y - 10), (17, head_y - 11), (15, head_y - 7)], (110, 210, 90))
    c.dot(14, head_y - 9, (170, 240, 130))
    c.outline()
    # Face looking to the right: big shiny eyes and blush.
    for ex in (13, 17):
        c.rect(ex, head_y - 1, ex + 1, head_y + 2, (40, 24, 48))
        c.dot(ex, head_y - 1, (255, 255, 255))
    c.dot(11, head_y + 2, (255, 150, 160))
    c.dot(12, head_y + 2, (255, 170, 178))
    c.dot(19, head_y + 2, (255, 150, 160))
    c.dot(15, head_y + 2, (120, 50, 60))
    return c


def pickaxe():
    c = Canvas(16, 16)
    for i in range(10):
        c.dot(3 + i, 13 - i, (150, 98, 60))
        c.dot(4 + i, 13 - i, (186, 126, 80))
    c.poly([(6, 3), (10, 1), (15, 3), (15, 5), (11, 3.5), (8, 5)], (176, 196, 214))
    c.dot(11, 2, (240, 248, 255))
    c.outline()
    return c


SLIME_COLORS = [(120, 220, 110), (255, 140, 190), (255, 170, 80), (110, 180, 255), (240, 120, 90), (180, 120, 255), (60, 220, 210)]


def slime_frame(color, step):
    c = Canvas(22, 18)
    rx, ry, lift = [(8, 6, 0), (9, 5, 0), (7, 7, 2), (8, 6, 1)][step]
    cy = 16 - ry - lift
    body = c.ball(11, cy, rx, ry, color, light=1.35)
    c.px[(c.yy > 16 - lift) & body] = 0
    c.outline()
    shine = c.ellipse_mask(11 - rx * 0.45, cy - ry * 0.45, 1.6, 1.1)
    c.fill(shine & body, (255, 255, 255))
    ey = int(cy)
    for ex in (8, 13):
        c.rect(ex, ey - 1, ex + 1, ey + 1, (40, 24, 48))
    c.dot(10, ey + 1, (40, 24, 48))
    c.dot(11, ey + 1, (40, 24, 48))
    c.dot(6, ey + 1, shade(color, 0.7))
    c.dot(15, ey + 1, shade(color, 0.7))
    return c


# MARK: - Resources


def tree(leaf, blossom=None):
    c = Canvas(28, 34)
    c.rect(12, 20, 17, 31, (150, 96, 64))
    c.rect(12, 20, 14, 31, (180, 120, 80))
    c.ball(14, 31, 4, 1.6, (130, 82, 56), highlight=False)
    for x, y, r in [(9, 16, 6.5), (19, 16, 6.5), (14, 11, 8.5), (14, 18, 7)]:
        c.ball(x, y, r, r * 0.92, leaf, light=1.18)
    if blossom:
        for x, y in [(9, 13), (17, 8), (20, 15), (12, 19), (15, 14)]:
            c.dot(x, y, blossom)
            c.dot(x + 1, y, shade(blossom, 1.2))
    return c.outline()


def pine():
    c = Canvas(26, 36)
    c.rect(11, 27, 15, 33, (140, 92, 64))
    green = (70, 170, 120)
    for top, bottom, half in [(4, 14, 6), (10, 21, 8), (16, 29, 10)]:
        c.poly([(13, top), (13 + half, bottom), (13 - half, bottom)], green)
        c.poly([(13, top), (13 + half, bottom), (13, bottom)], shade(green, 0.85))
        c.poly([(13, top), (13 + half * 0.45, top + (bottom - top) * 0.45), (13 - half * 0.45, top + (bottom - top) * 0.45)], (250, 252, 255))
    return c.outline()


def palm():
    c = Canvas(30, 36)
    for i in range(20):
        x = 14 + int(3 * math.sin(i / 7))
        c.rect(x, 33 - i, x + 4, 34 - i, (196, 140, 86) if i % 3 else (160, 108, 70))
    green = (80, 200, 110)
    for angle in (-160, -120, -60, -20, -90):
        a = math.radians(angle)
        pts = [(16, 13), (16 + 13 * math.cos(a) - 2, 13 + 8 * math.sin(a) + 6), (16 + 13 * math.cos(a), 13 + 8 * math.sin(a) + 9)]
        c.poly(pts, green)
    c.ball(16, 13, 4, 3, green)
    c.ball(14, 15, 1.6, 1.6, (150, 100, 60), highlight=False)
    c.ball(18, 15, 1.6, 1.6, (150, 100, 60), highlight=False)
    return c.outline()


def cactus():
    c = Canvas(22, 30)
    green = (90, 190, 110)
    c.ball(11, 16, 4.2, 12, green, light=1.2)
    c.ball(5, 14, 2.4, 4.5, green)
    c.ball(17, 11, 2.4, 4.5, green)
    c.rect(6, 17, 9, 19, green)
    c.rect(14, 14, 16, 16, green)
    for y in (8, 14, 20):
        c.dot(10, y, shade(green, 0.7))
        c.dot(12, y + 3, shade(green, 0.7))
    c.ball(11, 4.5, 2.6, 2, (255, 120, 170))
    return c.outline()


def rock(color, speck=None):
    c = Canvas(24, 20)
    c.ball(12, 12, 9.5, 7, color, light=1.2, dark=0.74)
    c.ball(8, 9, 4.5, 3.5, shade(color, 1.08), dark=0.85)
    c.dot(15, 9, shade(color, 0.75))
    c.dot(16, 10, shade(color, 0.75))
    if speck:
        for x, y in [(7, 13), (14, 12), (17, 15), (10, 9)]:
            c.rect(x, y, x + 2, y + 2, speck)
            c.dot(x, y, (255, 255, 230))
    return c.outline()


def crystal():
    c = Canvas(22, 28)
    for x, h, w, color in [(6, 12, 3, (170, 120, 255)), (15, 14, 3, (120, 220, 255)), (11, 22, 4, (210, 150, 255))]:
        c.poly([(x - w, 25), (x - w, 25 - h + w), (x, 25 - h), (x + w, 25 - h + w), (x + w, 25)], color)
        c.poly([(x, 25 - h), (x + w, 25 - h + w), (x + w, 25), (x, 25)], shade(color, 0.82))
        c.dot(x - 1, 25 - h + w + 1, (255, 255, 255))
    return c.outline()


def bush(berry):
    c = Canvas(24, 20)
    leaf = (86, 186, 96)
    for x, y, r in [(7, 12, 5.5), (17, 12, 5.5), (12, 9, 6.5)]:
        c.ball(x, y, r, r * 0.86, leaf)
    for x, y in [(8, 9), (14, 7), (17, 12), (11, 13), (5, 13)]:
        c.rect(x, y, x + 2, y + 2, berry)
        c.dot(x, y, (255, 220, 230))
    return c.outline()


def flowers():
    c = Canvas(22, 16)
    for x, y, color in [(5, 7, (255, 130, 180)), (12, 4, (255, 220, 90)), (17, 9, (180, 140, 255)), (10, 11, (255, 255, 255))]:
        c.rect(x, y + 2, x + 1, y + 6, (90, 180, 90))
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            c.dot(x + dx, y + dy, color)
        c.dot(x, y, (255, 200, 80))
    return c.outline()


def mushroom():
    c = Canvas(22, 20)
    for x, y, r in [(7, 11, 4.5), (15, 9, 5.5)]:
        c.rect(int(x) - 1, int(y), int(x) + 2, int(y) + 7, (250, 236, 220))
        body = c.ball(x, y, r, r * 0.7, (240, 80, 90))
        c.px[(c.yy > y + 1) & body] = (250, 236, 220, 255)
        c.dot(int(x) - 2, int(y) - 1, (255, 255, 255))
        c.dot(int(x) + 1, int(y) - 2, (255, 255, 255))
    return c.outline()


def ice():
    c = Canvas(24, 22)
    color = (170, 220, 255)
    c.poly([(4, 18), (5, 8), (11, 3), (19, 6), (21, 17)], color)
    c.poly([(11, 3), (19, 6), (21, 17), (12, 18)], shade(color, 0.85))
    c.poly([(6, 9), (10, 5), (11, 10)], (240, 250, 255))
    return c.outline()


def shell():
    c = Canvas(18, 14)
    color = (255, 190, 170)
    c.ball(9, 8, 6, 4.5, color)
    for x in (6, 9, 12):
        c.rect(x, 5, x + 1, 12, shade(color, 0.82))
    c.rect(7, 11, 11, 13, shade(color, 0.9))
    return c.outline()


# MARK: - Items (12x12 icons used both as drops and in the menu)


def item_icon(kind):
    c = Canvas(12, 12)
    if kind == "wood":
        c.ball(6, 6, 5, 3.4, (190, 126, 80))
        c.ball(9, 6, 2, 3, (240, 200, 150), highlight=False)
        c.dot(9, 6, (190, 126, 80))
    elif kind == "stone":
        c.ball(6, 7, 5, 3.8, (170, 172, 190))
    elif kind == "coin":
        c.ball(6, 6, 4.6, 4.6, (255, 206, 60), light=1.4)
        c.rect(5, 4, 7, 8, (230, 160, 40))
    elif kind == "berry":
        for x, y in [(4, 7), (8, 7), (6, 4)]:
            c.ball(x, y, 2.6, 2.6, (240, 60, 100), light=1.5)
        c.dot(6, 1, (90, 180, 90))
    elif kind == "gold":
        c.poly([(1, 9), (3, 4), (7, 2), (11, 6), (10, 10)], (255, 200, 60))
        c.poly([(7, 2), (11, 6), (10, 10), (6, 10)], (230, 160, 40))
        c.dot(4, 5, (255, 250, 200))
    elif kind == "flower":
        for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
            c.ball(6 + dx, 6 + dy, 2, 2, (255, 140, 190), highlight=False)
        c.ball(6, 6, 1.5, 1.5, (255, 220, 90), highlight=False)
    elif kind == "goo":
        c.ball(6, 7, 4.5, 3.6, (120, 230, 120), light=1.4)
        c.poly([(4, 4), (6, 1), (8, 4)], (120, 230, 120))
    elif kind == "crystal":
        c.poly([(3, 10), (3, 4), (6, 1), (9, 4), (9, 10)], (190, 140, 255))
        c.poly([(6, 1), (9, 4), (9, 10), (6, 10)], (150, 110, 220))
        c.dot(4, 5, (255, 255, 255))
    elif kind == "ice":
        c.poly([(2, 4), (6, 2), (10, 4), (10, 9), (6, 11), (2, 9)], (180, 226, 255))
        c.poly([(6, 6), (10, 4), (10, 9), (6, 11)], (140, 200, 245))
        c.dot(4, 4, (255, 255, 255))
    elif kind == "shell":
        c.ball(6, 6, 4.6, 3.6, (255, 190, 170))
        c.rect(4, 4, 5, 9, (220, 150, 140))
        c.rect(7, 4, 8, 9, (220, 150, 140))
    elif kind == "mushroom":
        c.rect(5, 6, 8, 11, (250, 236, 220))
        body = c.ball(6.5, 5, 5, 3.6, (240, 80, 90))
        c.px[(c.yy > 6) & body & (c.xx < 5)] = 0
        c.px[(c.yy > 6) & body & (c.xx > 8)] = 0
        c.dot(4, 4, (255, 255, 255))
        c.dot(8, 3, (255, 255, 255))
    elif kind == "fruit":
        c.ball(6, 7, 4, 4, (255, 110, 160), light=1.4)
        c.poly([(5, 3), (6, 0), (8, 2)], (90, 190, 110))
    return c.outline()


ITEMS = ["coin", "wood", "stone", "berry", "flower", "gold", "goo", "fruit", "ice", "mushroom", "crystal", "shell"]


def heart(full):
    c = Canvas(11, 10)
    color = (255, 86, 120) if full else (120, 96, 140)
    c.ball(3.5, 3.5, 2.6, 2.6, color, light=1.4)
    c.ball(7.5, 3.5, 2.6, 2.6, color, light=1.4)
    c.poly([(1, 4), (10, 4), (5.5, 9)], color)
    if full:
        c.dot(3, 2, (255, 220, 230))
    return c.outline()


def bag():
    c = Canvas(14, 14)
    color = (230, 160, 100)
    c.ball(7, 9, 5.6, 4.4, color)
    c.rect(4, 3, 10, 6, color)
    c.rect(5, 2, 9, 3, shade(color, 0.8))
    c.rect(6, 7, 8, 9, (255, 220, 120))
    return c.outline()


def lock():
    c = Canvas(14, 16)
    c.rect(3, 7, 11, 14, (255, 206, 80))
    c.rect(3, 12, 11, 14, (230, 160, 40))
    ring = c.ellipse_mask(7, 6, 4, 4.5) & ~c.ellipse_mask(7, 6, 2.2, 2.7) & (c.yy < 8)
    c.fill(ring, (190, 196, 214))
    c.rect(6, 9, 8, 12, (120, 70, 50))
    return c.outline()


def app_icon(sprites):
    size = 1024
    art = Image.new("RGBA", (128, 128), (96, 196, 240, 255))
    draw = ImageDraw.Draw(art)
    for i in range(0, 128, 16):
        draw.line([(0, i + 6), (128, i + 2)], fill=(120, 210, 246, 255))
    land, (cx, cy) = sprites["island"]
    small = land.image().resize((int(land.w * 0.55), int(land.h * 0.55)), Image.NEAREST)
    art.alpha_composite(small, (64 - small.width // 2, 70 - small.height // 2))
    art.alpha_composite(sprites["tree"].image(), (26, 36))
    art.alpha_composite(sprites["slime"].image(), (82, 70))
    hero = sprites["hero"].image().resize((48, 48), Image.NEAREST)
    art.alpha_composite(hero, (40, 44))
    art.resize((size, size), Image.NEAREST).convert("RGB").save(os.path.join(HERE, "..", "icon.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    first_island = None
    for index, biome in enumerate(BIOMES):
        canvas, center = island(biome, seed=100 + index)
        save(canvas.image(), f"island_{index}.png")
        first_island = first_island or (canvas, center)
    for angle in (0, 60, 120):
        save(bridge(angle).image(), f"bridge_{angle}.png")

    hero = [player_frame(0, idle_phase=0), player_frame(0, idle_phase=1)] + [player_frame(s) for s in range(4)]
    save(sheet(hero), "hero.png")
    save(pickaxe().image(), "pickaxe.png")
    rows = Image.new("RGBA", (22 * 4, 18 * len(SLIME_COLORS)))
    for row, color in enumerate(SLIME_COLORS):
        rows.paste(sheet([slime_frame(color, s) for s in range(4)]), (0, row * 18))
    save(rows, "slimes.png")

    resources = {
        "tree": tree((110, 206, 90)),
        "tree_pink": tree((255, 160, 200), blossom=(255, 255, 255)),
        "tree_orange": tree((250, 150, 70), blossom=(255, 220, 110)),
        "pine": pine(),
        "palm": palm(),
        "cactus": cactus(),
        "rock": rock((176, 178, 196)),
        "rock_sand": rock((226, 176, 120)),
        "gold_ore": rock((160, 150, 170), speck=(255, 204, 60)),
        "crystal": crystal(),
        "bush": bush((240, 60, 100)),
        "flowers": flowers(),
        "mushrooms": mushroom(),
        "ice": ice(),
        "shell": shell(),
    }
    for name, canvas in resources.items():
        save(canvas.image(), f"res_{name}.png")
    for name in ITEMS:
        save(item_icon(name).image(), f"item_{name}.png")
    save(heart(True).image(), "ui_heart.png")
    save(heart(False).image(), "ui_heart_empty.png")
    save(bag().image(), "ui_bag.png")
    save(lock().image(), "ui_lock.png")
    shadow = Canvas(16, 6)
    shadow.px[shadow.ellipse_mask(8, 3, 7.6, 2.6)] = (40, 30, 80, 70)
    save(shadow.image(), "shadow.png")

    app_icon({"island": first_island, "tree": resources["tree"], "slime": slime_frame(SLIME_COLORS[1], 0), "hero": hero[0]})

    # Contact sheet for eyeballing the style.
    preview = Image.new("RGBA", (640, 360), (86, 190, 236, 255))
    x = 4
    for i in range(3):
        img = Image.open(os.path.join(OUT, f"island_{i}.png"))
        preview.alpha_composite(img, (x, 4))
        x += img.width + 4
    x = 4
    for name in list(resources) + ["pickaxe"]:
        img = (resources[name].image() if name in resources else pickaxe().image())
        preview.alpha_composite(img, (x, 250))
        x += img.width + 2
    preview.alpha_composite(sheet(hero), (4, 300))
    preview.alpha_composite(rows.crop((0, 0, 88, 54)), (160, 290))
    x = 260
    for name in ITEMS:
        preview.alpha_composite(item_icon(name).image(), (x, 300))
        x += 14
    preview.alpha_composite(heart(True).image(), (260, 320))
    preview.alpha_composite(bag().image(), (276, 320))
    preview.alpha_composite(lock().image(), (294, 320))
    preview.alpha_composite(bridge(60).image(), (330, 300))
    preview.resize((1280, 720), Image.NEAREST).save("/tmp/hex_preview.png")


if __name__ == "__main__":
    main()
