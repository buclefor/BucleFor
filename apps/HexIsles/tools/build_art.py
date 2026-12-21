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



# MARK: - World terrain

# Geometry shared with the game (see World.swift).
RADIUS = 280                      # circumradius of one hexagonal land tile
SPACING = math.sqrt(3) * RADIUS   # tiles touch edge to edge, no water between them
CLIFF = 16                        # height of the cliff face along open coasts
MAP_W, MAP_H = 1560, 1500         # the whole archipelago; world (0, 0) is the image centre
BIOME_CELL = 4                    # resolution of the exported biome map

# 0 = meadow, 1 = blossom, 2 = desert. The home tile is 0, then six around it counter-clockwise from east.
TILE_BIOME = [0, 0, 1, 1, 2, 2, 0]
BIOMES = [
    dict(top=(124, 214, 96), cliff=(196, 130, 86), tuft=(92, 176, 80), deco=[(255, 255, 255), (255, 214, 92), (255, 150, 186)]),
    dict(top=(250, 186, 214), cliff=(190, 118, 150), tuft=(226, 150, 186), deco=[(255, 255, 255), (255, 120, 170), (210, 120, 220)]),
    dict(top=(248, 214, 132), cliff=(222, 150, 90), tuft=(226, 186, 106), deco=[(232, 170, 96), (255, 238, 180), (200, 150, 100)]),
]


def tile_center(index):
    if index == 0:
        return 0.0, 0.0
    angle = math.radians(60 * (index - 1))
    return math.cos(angle) * SPACING, math.sin(angle) * SPACING


def inside_hex(dx, dy, radius=RADIUS):
    ax, ay = np.abs(dx), np.abs(dy)
    return (ax <= radius * math.sqrt(3) / 2) & (ay + ax / math.sqrt(3) <= radius)


def smooth_noise(shape, sigma, rng):
    """Cheap smooth noise: blur random values at quarter size, then scale back up."""
    small = ndimage.gaussian_filter(rng.random((shape[0] // 4 + 1, shape[1] // 4 + 1)), sigma / 4)
    small = (small - small.mean()) / small.std()
    return ndimage.zoom(small, 4, order=1)[: shape[0], : shape[1]]


def disk(r):
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r + 0.5


def paint_world():
    """Paint the whole land once so neighbouring tiles always line up seamlessly."""
    rng = np.random.default_rng(42)
    yy, xx = np.mgrid[0:MAP_H, 0:MAP_W]
    wx = xx + 0.5 - MAP_W / 2
    wy = MAP_H / 2 - (yy + 0.5)

    tile = np.full((MAP_H, MAP_W), -1, np.int8)
    for index in range(7):
        cx, cy = tile_center(index)
        tile[inside_hex(wx - cx, wy - cy)] = index

    # Biomes follow the tiles but with wobbly, organic borders.
    warp_x = smooth_noise(tile.shape, 90, rng) * 55
    warp_y = smooth_noise(tile.shape, 90, rng) * 55
    px, py = wx + warp_x, wy + warp_y
    distance = np.full((3, MAP_H, MAP_W), np.inf)
    for index in range(7):
        cx, cy = tile_center(index)
        b = TILE_BIOME[index]
        distance[b] = np.minimum(distance[b], np.hypot(px - cx, py - cy))
    order = np.argsort(distance, axis=0)
    first, second = order[0], order[1]
    margin = np.take_along_axis(distance, order[1:2], 0)[0] - np.take_along_axis(distance, order[0:1], 0)[0]
    # A dithered band where one biome melts into the next.
    t = np.clip(margin / 110, 0, 1)
    # Clumpy noise instead of a regular dither, so patches of one ground creep into the other.
    clumps = ndimage.gaussian_filter(rng.random(tile.shape), 2.2)
    clumps = (np.argsort(np.argsort(clumps.ravel())) / clumps.size).reshape(tile.shape)
    biome = np.where(clumps < 0.5 * (1 - t) ** 1.3, second, first)

    rgb = np.zeros((MAP_H, MAP_W, 3), np.uint8)
    patches = smooth_noise(tile.shape, 26, rng)
    fine = smooth_noise(tile.shape, 10, rng)
    for b, spec in enumerate(BIOMES):
        here = biome == b
        rgb[here] = spec["top"]
        rgb[here & (patches + fine * 0.35 > 0.85)] = shade(spec["top"], 1.08)
        rgb[here & (patches + fine * 0.35 < -0.95)] = shade(spec["top"], 0.93)

    # A soft darker lip where one ground meets another gives the patches a little depth.
    lip = biome != np.roll(biome, -1, axis=0)
    for b, spec in enumerate(BIOMES):
        rgb[lip & (biome == b)] = shade(spec["top"], 0.88)

    land = tile >= 0
    ys, xs = np.nonzero(land)
    for i in rng.choice(len(ys), size=len(ys) // 150, replace=False):
        x, y = xs[i], ys[i]
        tone = BIOMES[biome[y, x]]["tuft"]
        for dx, dy in ((0, 0), (-1, -1), (1, -1)):
            if 0 <= x + dx < MAP_W and 0 <= y + dy < MAP_H:
                rgb[y + dy, x + dx] = tone
    for i in rng.choice(len(ys), size=len(ys) // 500, replace=False):
        x, y = xs[i], ys[i]
        deco = BIOMES[biome[y, x]]["deco"]
        color = deco[rng.integers(len(deco))]
        rgb[y, x] = color
        if x + 1 < MAP_W:
            rgb[y, x + 1] = shade(color, 0.85)
    return tile, biome, rgb


def tile_images(index, tile, biome, rgb):
    """The land top of one tile, plus its cliff, outline and foam for whichever coasts stay open."""
    cx, cy = tile_center(index)
    ix, iy = MAP_W / 2 + cx, MAP_H / 2 - cy
    half_w = int(math.ceil(RADIUS * math.sqrt(3) / 2)) + 10
    x0, x1 = int(ix) - half_w, int(ix) + half_w
    y0, y1 = int(iy) - RADIUS - 10, int(iy) + RADIUS + CLIFF + 12
    own = tile[y0:y1, x0:x1] == index
    colors = rgb[y0:y1, x0:x1]
    biomes = biome[y0:y1, x0:x1]

    top = np.zeros(own.shape + (4,), np.uint8)
    top[own, :3] = colors[own]
    top[own, 3] = 255

    edge = np.zeros(own.shape + (4,), np.uint8)
    side = np.zeros_like(own)
    depth = np.zeros(own.shape, np.int16)
    for dy in range(1, CLIFF + 1):
        shifted = np.roll(own, dy, axis=0) & ~own & (depth == 0)
        depth[shifted] = dy
        side |= shifted
    solid = own | side
    foam = ndimage.binary_dilation(solid, structure=disk(6)) & ~solid
    edge[foam] = (255, 255, 255, 110)
    for b, spec in enumerate(BIOMES):
        here = side & (biomes == b)
        edge[here, :3] = spec["cliff"]
        edge[here & (depth > CLIFF * 0.55), :3] = shade(spec["cliff"], 0.82)
        edge[here & (depth <= 2), :3] = shade(spec["cliff"], 1.18)
    edge[side, 3] = 255
    rng = np.random.default_rng(index)
    ys, xs = np.nonzero(side & (depth > 4) & (depth < CLIFF - 2))
    for i in rng.choice(len(ys), size=len(ys) // 40, replace=False):
        edge[ys[i], xs[i], :3] = shade(tuple(int(v) for v in edge[ys[i], xs[i], :3]), 0.7)
    ring = ndimage.binary_dilation(solid, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    edge[ring] = (*OUTLINE, 255)
    # The tile's own top is drawn separately, so leave it out of the edge image.
    edge[own] = 0
    # Top-left corner in world coordinates, so every tile lands on exact pixels.
    corner = (x0 - MAP_W // 2, MAP_H // 2 - y0)
    return Image.fromarray(top, "RGBA"), Image.fromarray(edge, "RGBA"), corner


def ghost_tile():
    """A dashed outline that marks where a locked tile of land will rise."""
    half_w = int(math.ceil(RADIUS * math.sqrt(3) / 2)) + 4
    width, height = half_w * 2, RADIUS * 2 + 8
    yy, xx = np.mgrid[0:height, 0:width] + 0.5
    dx, dy = xx - width / 2, yy - height / 2
    inner = inside_hex(dx, dy, RADIUS - 3)
    outer = inside_hex(dx, dy, RADIUS)
    line = outer & ~inner
    dash = ((np.arctan2(dy, dx) * RADIUS / 9).astype(int) % 2) == 0
    px = np.zeros((height, width, 4), np.uint8)
    px[inner] = (255, 255, 255, 22)
    px[line & dash] = (255, 255, 255, 150)
    return Image.fromarray(px, "RGBA")


# MARK: - Characters

# The hero of the earlier 16-bit demo: brown hair, red scarf, blue tunic, gold belt, brown boots.
HAIR = (139, 74, 43)
SKIN = (244, 194, 154)
SCARF = (205, 70, 92)
TUNIC = (64, 104, 214)
BELT = (255, 205, 117)
BOOT = (101, 62, 30)
HERO_SIZE = 28


HERO_LOOK = dict(hair=HAIR, skin=SKIN, scarf=SCARF, tunic=TUNIC, belt=BELT, boot=BOOT)
MERCHANT_LOOK = dict(hair=(226, 226, 236), skin=(240, 190, 150), scarf=(255, 196, 70), tunic=(150, 92, 206), belt=(120, 70, 40), boot=(80, 52, 40))


def hero_frame(direction, step=None, idle=0, look=HERO_LOOK):
    """One frame of the hero facing direction*45 degrees (0 = towards the camera, 2 = right).

    The body is built from simple 3D parts so all eight directions stay consistent.
    """
    phi = direction * math.pi / 4
    fx, fz = math.sin(phi), math.cos(phi)       # facing: screen right, towards viewer
    px, pz = math.cos(phi), -math.sin(phi)      # the hero's own right-hand side
    c = Canvas(HERO_SIZE, HERO_SIZE)
    walking = step is not None
    swing = [3, 0, -3, 0][step] if walking else 0
    bob = ([0, -1, 0, -1][step] if walking else 0) + (1 if idle == 1 else 0) * 0
    breathe = 1 if (not walking and idle == 1) else 0
    cx = HERO_SIZE / 2

    parts = []
    for side in (-1, 1):
        s = swing * side
        dx = side * 2.4 * px + s * fx
        dz = side * 2.4 * pz + s * fz
        lift = 1 if walking and s < 0 else 0
        parts.append((dz - 0.5, "foot", cx + dx, 24.5 + dz * 0.4 - lift))
        ax = side * 4.9 * px - s * fx * 0.5
        az = side * 4.9 * pz - s * fz * 0.5
        parts.append((az, "arm", cx + ax, 20 + bob + az * 0.25))
    parts.append((0, "torso", cx, 19 + bob))
    if fz < 0.75:
        parts.append((-3, "tail", cx - fx * 3.6, 18 + bob))
    parts.sort(key=lambda p: p[0])

    for _, kind, x, y in parts:
        if kind == "foot":
            c.ball(x, y, 2.3, 1.7, look["boot"], highlight=False)
        elif kind == "arm":
            c.ball(x, y, 1.5, 2.1, look["tunic"], highlight=False)
            c.dot(int(x), int(y + 2), look["skin"])
        elif kind == "tail":
            c.rect(int(round(x)) - 1, int(y), int(round(x)) + 1, int(y) + 4, shade(look["scarf"], 0.85))
        elif kind == "torso":
            body = c.ball(x, y, 5.0, 4.3, look["tunic"])
            c.fill(body & (np.abs(c.yy - (y + 1.6)) < 0.6), look["belt"])
            scarf = c.ellipse_mask(x, y - 3.2, 4.4, 1.6)
            c.fill(scarf, look["scarf"])
            c.fill(scarf & (c.yy < y - 3.6), shade(look["scarf"], 1.2))

    # Head: every pixel is skin or hair depending on whether it faces the same way as the face.
    hx, hy = cx, 10.5 + bob + breathe * 0.4
    rx, ry = 7.6, 7.0
    nx = (c.xx - hx) / rx
    ny = (c.yy - hy) / ry
    head = nx ** 2 + ny ** 2 <= 1
    nz = np.sqrt(np.clip(1 - nx ** 2 - ny ** 2, 0, 1))
    toward = nx * fx + nz * fz
    lateral = nx * px + nz * pz
    face = head & (toward > 0.15) & (ny > -0.32) & (np.abs(lateral) < 0.8)
    hair = head & ~face
    c.fill(head, look["skin"])
    c.fill(face & ((nx * 0.6 + ny * 0.8) > 0.55), shade(look["skin"], 0.88))
    c.fill(hair, look["hair"])
    c.fill(hair & ((nx * 0.6 + ny * 0.8) > 0.45), shade(look["hair"], 0.8))
    c.fill(hair & ((nx * 0.6 + ny * 0.8) < -0.6), shade(look["hair"], 1.25))
    # A cheeky tuft of hair on top.
    c.poly([(hx - 1, hy - 6), (hx + 1 - fx * 2, hy - 10), (hx + 2, hy - 6)], look["hair"])
    c.outline()

    for offset in (-0.42, 0.42):
        a = phi + offset
        if math.cos(a) > 0.35:
            ex = int(round(hx - 0.5 + rx * 0.72 * math.sin(a)))
            ey = int(round(hy))
            c.rect(ex, ey, ex + 1, ey + 3, (30, 20, 40))
            c.dot(ex, ey, (255, 255, 255))
    for offset in (-1.0, 1.0):
        a = phi + offset
        if math.cos(a) > 0.15:
            c.dot(int(round(hx - 0.5 + rx * 0.82 * math.sin(a))), int(round(hy + 3)), (255, 140, 150))
    if fz > 0.3:
        c.dot(int(round(hx - 0.5 + rx * 0.45 * fx)), int(round(hy + 4)), (150, 60, 60))
    return c


def hero_sheet():
    """8 rows (directions), columns: idle 0-1, walk 2-5."""
    rows = []
    for direction in range(8):
        frames = [hero_frame(direction, idle=0), hero_frame(direction, idle=1)] + [hero_frame(direction, step=s) for s in range(4)]
        rows.append(sheet(frames))
    result = Image.new("RGBA", (rows[0].width, HERO_SIZE * 8))
    for i, row in enumerate(rows):
        result.paste(row, (0, i * HERO_SIZE))
    return result


def rock(color, big=True, speck=None, seed=0):
    """A chunky faceted boulder with a flat base: a lit top face, a shaded front and a crack or two."""
    rng = np.random.default_rng(seed)
    w, h = (30, 24) if big else (18, 14)
    c = Canvas(w, h)
    cx, base = w / 2, h - 2
    rx, ry = (w / 2 - 2.5), (h - 4) * (0.95 if big else 0.9)
    points = []
    for i in range(9):
        a = math.pi + i * math.pi / 8                 # left, over the top, to the right
        jitter = rng.uniform(0.78, 1.08)
        points.append((cx + math.cos(a) * rx * jitter, base + math.sin(a) * ry * jitter))
    points += [(cx + rx * 0.95, base), (cx - rx * 0.95, base)]
    body = c.poly(points, shade(color, 0.86))
    # The upper face catches the light.
    top = [(x, y) for x, y in points[:9]]
    ridge_y = base - ry * rng.uniform(0.38, 0.5)
    top_poly = top + [(cx + rx * 0.7, ridge_y + 1), (cx + rx * 0.1, ridge_y + rng.uniform(1, 3)), (cx - rx * 0.6, ridge_y)]
    face = c.polygon_mask(top_poly) & body
    c.fill(face, color)
    c.fill(face & (c.xx < cx - rx * 0.25) & (c.yy < ridge_y - ry * 0.25), shade(color, 1.18))
    # A dark right-hand facet and a crack.
    right = c.polygon_mask([(cx + rx * 0.25, ridge_y + 2), (cx + rx * 1.1, ridge_y - 2), (cx + rx * 1.1, base + 1), (cx + rx * 0.4, base + 1)]) & body
    c.fill(right, shade(color, 0.72))
    x, y = cx - rx * 0.1, ridge_y - ry * 0.15
    for _ in range(4 if big else 2):
        c.dot(int(x), int(y), shade(color, 0.62))
        x += rng.choice([-1, 0, 1])
        y += 1
    if speck:
        for _ in range(5 if big else 2):
            sx, sy = rng.uniform(cx - rx * 0.7, cx + rx * 0.6), rng.uniform(base - ry * 0.8, base - 2)
            if body[int(sy), int(sx)]:
                c.rect(int(sx), int(sy), int(sx) + 2, int(sy) + 2, speck)
                c.dot(int(sx), int(sy), (255, 255, 230))
    return c.outline()


TOOL_METALS = [(176, 186, 204), (255, 200, 70), (120, 220, 250)]   # level 1 iron, 2 gold, 3 crystal
HANDLE = ((150, 98, 60), (186, 126, 80))


def tool_handle(c, length=10):
    for i in range(length):
        c.dot(3 + i, 13 - i, HANDLE[0])
        c.dot(4 + i, 13 - i, HANDLE[1])


def pickaxe(level=0):
    c = Canvas(16, 16)
    tool_handle(c)
    metal = TOOL_METALS[level]
    c.poly([(6, 3), (10, 1), (15, 3), (15, 5), (11, 3.5), (8, 5)], metal)
    c.dot(11, 2, shade(metal, 1.4))
    return c.outline()


def axe(level=0):
    c = Canvas(16, 16)
    tool_handle(c)
    metal = TOOL_METALS[level]
    c.poly([(9, 2), (12, 0), (15, 4), (13, 8), (10, 6)], metal)
    c.poly([(13, 1), (15, 4), (13, 8)], shade(metal, 1.3))
    return c.outline()


def sword(level=0):
    c = Canvas(16, 16)
    metal = TOOL_METALS[level]
    for i in range(8):
        c.dot(6 + i, 9 - i, metal)
        c.dot(7 + i, 9 - i, shade(metal, 1.3))
        c.dot(6 + i, 10 - i, shade(metal, 0.8))
    c.poly([(3, 9), (7, 13), (8, 12), (4, 8)], (120, 80, 60))
    c.rect(2, 12, 5, 15, HANDLE[0])
    c.dot(3, 13, HANDLE[1])
    return c.outline()


def potion_icon():
    c = Canvas(12, 12)
    c.ball(6, 7.5, 4.2, 3.8, (255, 90, 140), light=1.4)
    c.rect(5, 1, 7, 4, (210, 230, 245))
    c.rect(4, 0, 8, 1, (170, 120, 80))
    c.dot(4, 6, (255, 220, 235))
    return c.outline()


def stall():
    """The merchant's market stall: a counter under a pink and white striped awning."""
    c = Canvas(52, 46)
    wood = (196, 132, 84)
    c.rect(5, 14, 8, 42, shade(wood, 0.8))
    c.rect(44, 14, 47, 42, shade(wood, 0.8))
    c.rect(3, 30, 49, 42, wood)
    c.rect(3, 30, 49, 32, shade(wood, 1.2))
    c.rect(3, 40, 49, 42, shade(wood, 0.75))
    for x in range(6, 48, 8):
        c.rect(x, 33, x + 1, 39, shade(wood, 0.85))
    for i, x in enumerate(range(2, 50, 6)):
        color = (255, 120, 160) if i % 2 == 0 else (255, 250, 245)
        c.poly([(x, 6), (x + 6, 6), (x + 6, 15), (x + 3, 18), (x, 15)], color)
    c.rect(2, 4, 50, 7, (230, 90, 130))
    # Goods on the counter.
    c.ball(13, 28, 2.6, 2.6, (255, 90, 140), light=1.5)
    c.rect(12, 24, 14, 26, (210, 230, 245))
    c.ball(20, 28, 2.6, 2.6, (120, 200, 255), light=1.5)
    c.rect(19, 24, 21, 26, (210, 230, 245))
    c.ball(34, 28, 3, 2.2, (255, 206, 60), light=1.4)
    c.ball(39, 27, 3, 2.2, (255, 206, 60), light=1.4)
    return c.outline()


def forge(step):
    """A small stone furnace with a glowing mouth and an anvil in front."""
    c = Canvas(50, 44)
    stone = (150, 150, 170)
    c.rect(6, 8, 30, 38, stone)
    c.rect(10, 2, 18, 10, shade(stone, 0.85))
    for y in range(10, 38, 6):
        for x in range(6 + (y // 6 % 2) * 4, 30, 8):
            c.rect(x, y, x + 1, y + 1, shade(stone, 0.75))
    c.rect(6, 8, 30, 10, shade(stone, 1.2))
    glow = [(255, 140, 60), (255, 170, 70), (255, 120, 50)][step]
    c.ball(18, 28, 7, 6, glow, light=1.4, highlight=False)
    c.rect(11, 28, 26, 36, (60, 30, 30))
    c.ball(18, 31, 5, 3, (255, 200, 90), highlight=False)
    # Anvil.
    iron = (96, 100, 124)
    c.poly([(30, 26), (47, 26), (47, 29), (43, 31), (34, 31), (28, 28)], iron)
    c.rect(36, 31, 42, 36, shade(iron, 0.85))
    c.rect(33, 36, 45, 39, iron)
    c.rect(31, 26, 46, 27, shade(iron, 1.4))
    return c.outline()


def campfire(step):
    """A cosy campfire: crossed logs, a stone ring and a flickering flame."""
    c = Canvas(26, 30)
    for x in (4, 8, 13, 18, 22):
        c.ball(x, 25, 2.6, 2, (170, 172, 190), highlight=False)
    c.poly([(5, 22), (7, 20), (21, 25), (19, 27)], (150, 96, 64))
    c.poly([(21, 22), (19, 20), (5, 25), (7, 27)], (176, 116, 76))
    sway = [0, 1, -1][step]
    tall = [0, 2, 1][step]
    c.ball(13 + sway * 0.5, 17 - tall * 0.5, 5.4, 6.5 + tall * 0.5, (255, 120, 60), light=1.3, highlight=False)
    c.ball(13 + sway, 18 - tall * 0.4, 3.6, 4.4 + tall * 0.3, (255, 190, 70), highlight=False)
    c.ball(13 + sway, 20, 1.8, 2.3, (255, 246, 190), highlight=False)
    c.poly([(13 + sway * 2, 6 - tall), (10, 14), (16, 14)], (255, 120, 60))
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


ITEMS = ["coin", "wood", "stone", "berry", "flower", "gold", "goo", "fruit", "mushroom", "potion"]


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



def app_icon(world_rgb, hero, slime, tree):
    """Icon: a corner of the meadow with the hero, a tree and a slime."""
    art = Image.fromarray(world_rgb[MAP_H // 2 - 64: MAP_H // 2 + 64, MAP_W // 2 - 64: MAP_W // 2 + 64].copy(), "RGB").convert("RGBA")
    art.alpha_composite(tree.image(), (16, 26))
    art.alpha_composite(slime.image(), (86, 74))
    art.alpha_composite(hero.image().resize((56, 56), Image.NEAREST), (38, 40))
    art.resize((1024, 1024), Image.NEAREST).convert("RGB").save(os.path.join(HERE, "..", "icon.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    tile, biome, rgb = paint_world()
    anchors = []
    for index in range(7):
        top, edge, anchor = tile_images(index, tile, biome, rgb)
        save(top, f"tile_{index}_top.png")
        save(edge, f"tile_{index}_edge.png")
        anchors.append(anchor)
    print("tile corners", anchors, "size", top.size)
    save(ghost_tile(), "tile_ghost.png")
    cells = biome[BIOME_CELL // 2::BIOME_CELL, BIOME_CELL // 2::BIOME_CELL].astype(np.uint8)
    with open(os.path.join(OUT, "biome_map.bin"), "wb") as f:
        f.write(np.array([cells.shape[1], cells.shape[0]], "<u2").tobytes())
        f.write(cells.tobytes())

    save(hero_sheet(), "hero.png")
    for level in range(3):
        save(pickaxe(level).image(), f"tool_pickaxe_{level}.png")
        save(axe(level).image(), f"tool_axe_{level}.png")
        save(sword(level).image(), f"tool_sword_{level}.png")
    save(stall().image(), "stall.png")
    save(sheet([forge(s) for s in range(3)]), "forge.png")
    save(sheet([hero_frame(0, idle=i, look=MERCHANT_LOOK) for i in range(2)]), "merchant.png")
    save(sheet([campfire(s) for s in range(3)]), "campfire.png")
    rows = Image.new("RGBA", (22 * 4, 18 * len(SLIME_COLORS)))
    for row, color in enumerate(SLIME_COLORS):
        rows.paste(sheet([slime_frame(color, s) for s in range(4)]), (0, row * 18))
    save(rows, "slimes.png")

    resources = {
        "tree": tree((110, 206, 90)),
        "tree_pink": tree((255, 160, 200), blossom=(255, 255, 255)),
        "cactus": cactus(),
        "rock": rock((176, 178, 196), big=True, seed=1),
        "rock_small": rock((176, 178, 196), big=False, seed=2),
        "rock_sand": rock((226, 176, 120), big=True, seed=3),
        "rock_sand_small": rock((226, 176, 120), big=False, seed=4),
        "gold_ore": rock((160, 150, 170), big=True, speck=(255, 204, 60), seed=5),
        "bush": bush((240, 60, 100)),
        "flowers": flowers(),
        "mushrooms": mushroom(),
    }
    for name, canvas in resources.items():
        save(canvas.image(), f"res_{name}.png")
    for name in ITEMS:
        save((potion_icon() if name == "potion" else item_icon(name)).image(), f"item_{name}.png")
    save(heart(True).image(), "ui_heart.png")
    save(heart(False).image(), "ui_heart_empty.png")
    save(bag().image(), "ui_bag.png")
    save(lock().image(), "ui_lock.png")
    shadow = Canvas(16, 6)
    shadow.px[shadow.ellipse_mask(8, 3, 7.6, 2.6)] = (40, 30, 80, 70)
    save(shadow.image(), "shadow.png")
    app_icon(rgb, hero_frame(1, idle=0), slime_frame(SLIME_COLORS[1], 0), resources["tree"])

    # Previews for eyeballing: the whole land with everything unlocked, and the hero turning around.
    world = Image.new("RGBA", (MAP_W, MAP_H), (92, 194, 240, 255))
    for index in range(7):
        _, edge, corner = tile_images(index, tile, biome, rgb)
        world.alpha_composite(edge, (corner[0] + MAP_W // 2, MAP_H // 2 - corner[1]))
    for index in range(7):
        top, _, corner = tile_images(index, tile, biome, rgb)
        world.alpha_composite(top, (corner[0] + MAP_W // 2, MAP_H // 2 - corner[1]))
    world.save("/tmp/world_full.png")
    world.resize((MAP_W // 2, MAP_H // 2), Image.NEAREST).save("/tmp/world_preview.png")
    turn = Image.new("RGBA", (HERO_SIZE * 8 + 4, HERO_SIZE * 2 + 4), (124, 214, 96, 255))
    for d in range(8):
        turn.alpha_composite(hero_frame(d, idle=0).image(), (2 + d * HERO_SIZE, 2))
        turn.alpha_composite(hero_frame(d, step=0).image(), (2 + d * HERO_SIZE, 2 + HERO_SIZE))
    turn.resize((turn.width * 5, turn.height * 5), Image.NEAREST).save("/tmp/hero_turn.png")
    town = Image.new("RGBA", (220, 70), (124, 214, 96, 255))
    town.alpha_composite(stall().image(), (2, 2))
    town.alpha_composite(hero_frame(0, look=MERCHANT_LOOK).image(), (14, 10))
    town.alpha_composite(stall().image().crop((0, 28, 52, 46)), (2, 30))
    town.alpha_composite(forge(0).image(), (58, 4))
    x = 112
    for name in ("rock", "rock_small", "rock_sand", "rock_sand_small", "gold_ore"):
        img = resources[name].image()
        town.alpha_composite(img, (x, 40 - img.height // 2))
        x += img.width + 1
    for i, tool in enumerate([pickaxe, axe, sword]):
        for level in range(3):
            town.alpha_composite(tool(level).image(), (112 + (i * 3 + level) * 11, 2))
    town.alpha_composite(potion_icon().image(), (200, 50))
    town.resize((town.width * 5, town.height * 5), Image.NEAREST).save("/tmp/town.png")


if __name__ == "__main__":
    main()
