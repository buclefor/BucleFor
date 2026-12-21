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
RADIUS = 200                      # circumradius of one hexagonal land tile
SPACING = math.sqrt(3) * RADIUS   # tiles touch edge to edge, no water between them
CLIFF = 14                        # height of the cliff face along open coasts
MAP_W, MAP_H = 1120, 1080         # the whole archipelago; world (0, 0) is the image centre

# Water that stays water inside the tiles: ponds, lakes and bays (world x, y, radius).
STATIC_WATER = [
    (-112, -92, 20),
    (384, 44, 38),
    (296, 356, 72),
    (-206, 322, 32), (-128, 368, 17),
    (-478, -20, 72),
    (-150, -322, 42),
    (268, -388, 72),
]
BIOME_CELL = 4                    # resolution of the exported biome map

# 0 = meadow, 1 = blossom, 2 = desert. The home tile is 0, then six around it counter-clockwise from east.
TILE_BIOME = [0, 0, 1, 1, 2, 2, 0]
BIOMES = [
    dict(top=(124, 214, 96), cliff=(196, 130, 86), tuft=(92, 176, 80), deco=[(255, 255, 255), (255, 214, 92), (255, 150, 186)]),
    dict(top=(228, 176, 192), cliff=(170, 112, 128), tuft=(204, 146, 166), deco=[(255, 250, 250), (246, 120, 160), (190, 120, 200)]),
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


WARP = 40          # how far biome borders wander from the tile edges, in pixels
BLEND = 80         # width of the patchy band where two biomes meet


def paint_world():
    """Paint every biome over the whole map, plus the data that blends them.

    The game decides which biome shows at each pixel only from the tiles that are unlocked
    (see LandRenderer.swift), so a biome border appears only once both of its tiles are bought.
    """
    rng = np.random.default_rng(42)
    yy, xx = np.mgrid[0:MAP_H, 0:MAP_W]
    wx = xx + 0.5 - MAP_W / 2
    wy = MAP_H / 2 - (yy + 0.5)

    tile = np.full((MAP_H, MAP_W), -1, np.int8)
    for index in range(7):
        cx, cy = tile_center(index)
        tile[inside_hex(wx - cx, wy - cy)] = index

    warp_x = np.clip(smooth_noise(tile.shape, 70, rng) * WARP, -127, 127)
    warp_y = np.clip(smooth_noise(tile.shape, 70, rng) * WARP, -127, 127)
    # Clumpy noise instead of a regular dither, so patches of one ground creep into the other.
    clumps = ndimage.gaussian_filter(rng.random(tile.shape), 2.2)
    clumps = (np.argsort(np.argsort(clumps.ravel())) / clumps.size).reshape(tile.shape)

    patches = smooth_noise(tile.shape, 26, rng)
    fine = smooth_noise(tile.shape, 10, rng)
    land = tile >= 0
    ys, xs = np.nonzero(land)
    tufts = rng.choice(len(ys), size=len(ys) // 150, replace=False)
    decos = rng.choice(len(ys), size=len(ys) // 500, replace=False)
    deco_pick = rng.integers(0, 3, size=len(decos))
    layers = []
    for spec in BIOMES:
        rgb = np.zeros((MAP_H, MAP_W, 3), np.uint8)
        rgb[:] = spec["top"]
        rgb[patches + fine * 0.35 > 0.85] = shade(spec["top"], 1.08)
        rgb[patches + fine * 0.35 < -0.95] = shade(spec["top"], 0.93)
        for i in tufts:
            x, y = xs[i], ys[i]
            for dx, dy in ((0, 0), (-1, -1), (1, -1)):
                if 0 <= x + dx < MAP_W and 0 <= y + dy < MAP_H:
                    rgb[y + dy, x + dx] = spec["tuft"]
        for k, i in enumerate(decos):
            x, y = xs[i], ys[i]
            color = spec["deco"][deco_pick[k]]
            rgb[y, x] = color
            if x + 1 < MAP_W:
                rgb[y, x + 1] = shade(color, 0.85)
        layers.append(rgb)

    # Ponds, lakes and bays with wobbly shores.
    water = np.zeros(tile.shape, bool)
    wobble = smooth_noise(tile.shape, 14, rng)
    for x, y, r in STATIC_WATER:
        water |= np.hypot(wx - x, wy - y) < r * (1 + 0.16 * wobble)
    return dict(tile=tile, warp_x=warp_x, warp_y=warp_y, clumps=clumps, layers=layers, water=water, wx=wx, wy=wy)


def compose(world, unlocked):
    """Pick the ground of each pixel from the unlocked tiles only (mirrors LandRenderer.swift)."""
    px, py = world["wx"] + np.round(world["warp_x"]), world["wy"] + np.round(world["warp_y"])
    distance = np.full((3,) + px.shape, 1e9)
    for index in unlocked:
        cx, cy = tile_center(index)
        b = TILE_BIOME[index]
        distance[b] = np.minimum(distance[b], np.hypot(px - cx, py - cy))
    order = np.argsort(distance, axis=0)
    first, second = order[0], order[1]
    d1 = np.take_along_axis(distance, order[0:1], 0)[0]
    d2 = np.take_along_axis(distance, order[1:2], 0)[0]
    t = np.clip((d2 - d1) / BLEND, 0, 1)
    clumps = np.round(world["clumps"] * 255) / 255
    biome = np.where(clumps < 0.5 * (1 - t) ** 1.3, second, first)
    rgb = np.zeros(px.shape + (3,), np.uint8)
    for b in range(3):
        rgb[biome == b] = world["layers"][b][biome == b]
    lip = biome != np.roll(biome, -1, axis=0)
    rgb[lip] = (rgb[lip] * 0.88).astype(np.uint8)
    return biome, rgb


def coast_preview(world, unlocked):
    """Mirror of the game's LandRenderer: soft, rounded coasts around whichever tiles are unlocked."""
    tile, water = world["tile"], world["water"]
    biome, rgb = compose(world, unlocked)
    union = np.isin(tile, list(unlocked)) & ~water
    rng = np.random.default_rng(9)
    radius = 20 + 8 * (smooth_noise(tile.shape, 20, rng) * 0.5 + 0.5).clip(0, 1)
    inner = ndimage.distance_transform_edt(union)
    core = inner > radius
    land = ndimage.distance_transform_edt(~core) <= radius
    out = np.zeros(tile.shape + (4,), np.uint8)
    yy = np.arange(tile.shape[0])[:, None]
    depth = np.zeros(tile.shape, np.int16)
    run = np.full(tile.shape[1], CLIFF + 1, np.int16)
    side = np.zeros(tile.shape, bool)
    for y in range(tile.shape[0]):
        run = np.where(land[y], 0, run + 1)
        side[y] = (~land[y]) & (run <= CLIFF) & (y > 0)
        depth[y] = run
    solid = land | side
    foam = (ndimage.distance_transform_edt(~solid) <= 6) & ~solid
    out[foam] = (255, 255, 255, 110)
    for b, spec in enumerate(BIOMES):
        here = side & (biome == b)
        out[here, :3] = spec["cliff"]
        out[here & (depth > CLIFF * 0.55), :3] = shade(spec["cliff"], 0.82)
        out[here & (depth <= 2), :3] = shade(spec["cliff"], 1.18)
    out[side, 3] = 255
    ring = ndimage.binary_dilation(solid, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    out[ring] = (*OUTLINE, 255)
    out[land, :3] = rgb[land]
    out[land, 3] = 255
    rim = land & ~np.roll(land, 2, axis=0)
    out[rim, :3] = np.clip(out[rim, :3].astype(int) * 1.12 + 10, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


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

FRAME = 40                 # character frames are 40x40 so tools fit in every direction
FEET_Y = 35.5
CHAR_OUTLINE = (34, 24, 38)

ADVENTURER = dict(
    skin=(236, 186, 148), hair=(110, 64, 40), hood=(52, 116, 98), tunic=(176, 78, 58),
    pants=(84, 66, 58), boot=(110, 70, 42), belt=(62, 40, 30), buckle=(240, 196, 96),
    sheath=(78, 50, 36), hilt=(220, 200, 150), eye=(36, 26, 30), cape=True, sheathed=True,
)
MERCHANT = dict(
    skin=(232, 180, 140), hair=(214, 214, 224), hood=(126, 82, 170), tunic=(222, 176, 82),
    pants=(90, 70, 80), boot=(96, 62, 44), belt=(110, 66, 40), buckle=(240, 230, 200),
    sheath=None, hilt=None, eye=(36, 26, 30), cape=False, sheathed=False,
)

TOOL_METALS = [(170, 180, 198), (246, 196, 72), (110, 214, 246)]   # level 1 iron, 2 gold, 3 crystal
WOOD = ((120, 78, 48), (166, 112, 70))


def thick_line(c, p0, p1, width, color):
    """Paint a straight stroke of the given width between two points."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = max(math.hypot(dx, dy), 0.001)
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    return c.poly([(p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny), (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny)], color)


def draw_tool(c, kind, level, grip, angle):
    """A tool held at `grip`, pointing along `angle` (image radians, 0 = right, pi/2 = down)."""
    # Things pointing toward or away from the camera look a little shorter.
    ux, uy = math.cos(angle), math.sin(angle)
    nx, ny = -uy, ux
    uy *= 0.8
    metal = TOOL_METALS[level]
    light, dark = shade(metal, 1.35), shade(metal, 0.72)

    def at(along, across=0.0):
        return (grip[0] + ux * along + nx * across, grip[1] + uy * along + ny * across)

    if kind == "sword":
        thick_line(c, at(-3), at(0), 2.2, (120, 76, 50))
        c.ball(*at(-3.6), 1.2, 1.2, (230, 190, 90), highlight=False)
        thick_line(c, at(0.5, -3.2), at(0.5, 3.2), 1.6, (210, 170, 80))
        c.poly([at(1, -1.2), at(11.5, -0.9), at(14, 0), at(11.5, 0.9), at(1, 1.2)], metal)
        thick_line(c, at(1.5, -0.4), at(12, -0.3), 0.9, light)
        return
    thick_line(c, at(-3), at(12), 1.9, WOOD[0])
    thick_line(c, at(-3, -0.4), at(12, -0.4), 0.8, WOOD[1])
    if kind == "pickaxe":
        # A curved double-ended head.
        c.poly([at(10.2, -6.5), at(12.6, -3.5), at(13.4, 0), at(12.6, 3.5), at(10.2, 6.5),
                at(11.4, 3), at(11.8, 0), at(11.4, -3)], metal)
        c.poly([at(12.2, -3.2), at(13.4, 0), at(12.2, 3.2), at(12.6, 0)], light)
        c.poly([at(10.2, -6.5), at(11.0, -5.2), at(10.6, 5.2), at(10.2, 6.5), at(10.8, 0)], dark)
        thick_line(c, at(10.6, -1.4), at(13.2, -1.4), 1.0, (120, 76, 50))
    elif kind == "axe":
        c.poly([at(8, 0.5), at(7, 5), at(10, 7.4), at(14, 6), at(13.6, 0.5)], metal)
        c.poly([at(10, 7.4), at(14, 6), at(13.6, 3.5), at(11, 5)], light)
        c.poly([at(8, 0.5), at(13.6, 0.5), at(13.6, -1.2), at(8, -1.2)], dark)


def tool_icon(kind, level):
    c = Canvas(20, 20)
    draw_tool(c, kind, level, (6, 14), -math.pi / 4)
    return c.outline(CHAR_OUTLINE)


def person_frame(direction, look, step=None, idle=0, attack=None):
    """One frame of a person facing direction*45 degrees (0 = towards the camera, 2 = right).

    `attack` is (tool, level, phase) with phase 0 = wind-up, 1 = mid swing, 2 = strike. The swing
    always ends pointing exactly where the hero faces, so a downward blow really goes down.
    """
    phi = direction * math.pi / 4
    fx, fz = math.sin(phi), math.cos(phi)          # facing: screen right, towards the viewer
    px, pz = math.cos(phi), -math.sin(phi)         # the person's own right-hand side
    c = Canvas(FRAME, FRAME)
    cx = FRAME / 2
    walking = step is not None
    swing = [2.6, 0, -2.6, 0][step] if walking else 0
    bob = ([0, -1, 0, -1][step] if walking else 0) + (0.5 if idle == 1 else 0)
    lean = (0, 0)
    if attack is not None and attack[2] == 2:
        lean = (fx * 1.2, fz * 0.6)
    bx, by = cx + lean[0], bob + lean[1]

    # Screen direction of the facing (y grows downward, toward the viewer).
    face_angle = math.atan2(fz * 0.75, fx)
    tool_angle = None
    grip = None
    if attack is not None:
        tool, level, phase = attack
        sign = -1 if fx > 0.2 or (abs(fx) <= 0.2 and fz > 0) else 1
        tool_angle = face_angle + sign * [2.5, 1.2, 0.0][phase]
        reach = [2.5, 4.5, 6.5][phase]
        grip = (bx + math.cos(face_angle) * reach * 0.8 + math.cos(tool_angle) * 1.5,
                20 + by + math.sin(face_angle) * reach * 0.45 + math.sin(tool_angle) * 1.2 - [3, 1.5, 0][phase])
        if abs(fx) < 0.3:
            # Straight up or down: swing with the right hand so the tool is not hidden by the body.
            grip = (grip[0] + px * 3.5, grip[1])

    parts = []
    for side in (-1, 1):
        s = swing * side
        hip = (bx + side * 2.2 * px, 27 + by)
        foot = (cx + side * 2.3 * px + s * fx, FEET_Y - 1.5 + (side * 2.3 * pz + s * fz) * 0.45 - (1 if walking and s < 0 else 0))
        depth = side * 2.3 * pz + s * fz
        parts.append((depth - 0.4, "leg", hip, foot))
        shoulder = (bx + side * 5.0 * px, 19.5 + by + side * pz * 0.6)
        if grip is not None:
            hand = grip
        else:
            hand = (shoulder[0] - s * fx * 0.6 + side * px * 0.4, shoulder[1] + 6 - abs(s) * 0.3)
        parts.append((side * 5.0 * pz + (2 if grip is not None and fz > -0.3 else 0), "arm", shoulder, hand))
    parts.append((0, "torso", (bx, 23 + by), None))
    if look["cape"]:
        parts.append((-fz * 3.5, "cape", (bx, 18.5 + by), None))
    if look["sheath"]:
        hip = (bx - 4.4 * px, 26.5 + by)
        parts.append((-4.4 * pz - 0.2, "sheath", hip, None))
    tool_behind = attack is not None and math.sin(tool_angle) < -0.2 and fz < 0.2
    if attack is not None:
        parts.append((-9 if tool_behind else 9, "tool", grip, None))
    parts.sort(key=lambda p: p[0])

    for _, kind, a, b in parts:
        if kind == "leg":
            thick_line(c, a, (b[0], b[1] - 1), 2.6, look["pants"])
            c.ball(b[0] + fx * 0.6, b[1], 2.0, 1.4, look["boot"], highlight=False)
        elif kind == "arm":
            thick_line(c, a, b, 2.3, look["tunic"])
            c.ball(b[0], b[1], 1.2, 1.2, look["skin"], highlight=False)
        elif kind == "torso":
            x, y = a
            body = c.ball(x, y, 4.8, 5.4, look["tunic"], light=1.15, dark=0.8)
            c.fill(body & (c.yy > y + 4.2), shade(look["tunic"], 0.7))
            c.fill(body & (np.abs(c.yy - (y + 3.0)) < 0.75), look["belt"])
            if fz > -0.2:
                bxk = int(round(x + fx * 3.2))
                c.dot(bxk, int(round(y + 3)), look["buckle"])
            # Shoulder mantle of the hood.
            mantle = c.ellipse_mask(x, y - 4.2, 5.6, 2.4)
            c.fill(mantle, look["hood"])
            c.fill(mantle & (c.yy > y - 3.4), shade(look["hood"], 0.8))
        elif kind == "cape":
            x, y = a
            spread = 1.0 - 0.35 * abs(fx)
            pts = [(x - 5 * spread, y), (x + 5 * spread, y), (x + 6.5 * spread - fx * 1.5, y + 12), (x - 6.5 * spread - fx * 1.5, y + 12)]
            c.poly(pts, shade(look["hood"], 0.85))
            c.poly([(x, y), (x + 5 * spread, y), (x + 6.5 * spread - fx * 1.5, y + 12), (x + 1 - fx * 1.5, y + 12)], shade(look["hood"], 0.72))
        elif kind == "sheath":
            x, y = a
            back = (x - fx * 4.5, y + 6.5 - fz * 1.5)
            thick_line(c, (x, y), back, 2.0, look["sheath"])
            c.dot(int(round(back[0])), int(round(back[1])), look["buckle"])
            if look["sheathed"] and not (attack is not None and attack[0] == "sword"):
                hilt = (x + fx * 2.5, y - 2.5 + fz * 0.5)
                thick_line(c, (x, y), hilt, 1.4, look["hilt"])
                thick_line(c, (x - 1.5 * px, y - 0.5), (x + 1.5 * px, y + 0.5), 1.0, (200, 160, 70))
        elif kind == "tool":
            draw_tool(c, attack[0], attack[1], a, tool_angle)

    # Head inside a hood: the face shows only where it looks toward its facing.
    hx, hy = bx, 12.5 + by
    rx, ry = 5.3, 5.1
    hood = c.ellipse_mask(hx - fx * 0.6, hy - 0.6, rx + 1.3, ry + 1.2)
    c.fill(hood, look["hood"])
    c.fill(hood & ((c.xx - hx) * 0.55 + (c.yy - hy) * 0.85 > 3.2), shade(look["hood"], 0.78))
    c.fill(hood & ((c.xx - hx) * 0.55 + (c.yy - hy) * 0.85 < -4.4), shade(look["hood"], 1.2))
    # The pointed tip of the hood hangs at the back.
    if fz < 0.8:
        tip = (hx - fx * 6.5, hy + 1.5 - fz * 1.5)
        c.poly([(hx - fx * 3, hy - 4), tip, (hx - fx * 3, hy + 2)], shade(look["hood"], 0.88))
    nx = (c.xx - hx) / rx
    ny = (c.yy - hy) / ry
    head = nx ** 2 + ny ** 2 <= 1
    nz = np.sqrt(np.clip(1 - nx ** 2 - ny ** 2, 0, 1))
    toward = nx * fx + nz * fz
    lateral = nx * px + nz * pz
    face = head & (toward > 0.3) & (ny > -0.5) & (np.abs(lateral) < 0.7)
    c.fill(face, look["skin"])
    c.fill(face & ((nx * 0.6 + ny * 0.8) > 0.45), shade(look["skin"], 0.86))
    c.fill(face & (ny < -0.22), look["hair"])
    c.outline(CHAR_OUTLINE)

    for offset in (-0.38, 0.38):
        a = phi + offset
        if math.cos(a) > 0.35:
            ex = int(round(hx - 0.5 + rx * 0.7 * math.sin(a)))
            ey = int(round(hy + 0.3))
            c.rect(ex, ey, ex + 1, ey + 2, look["eye"])
    if attack is not None and attack[2] == 2:
        # A faint swoosh along the path of the blow.
        tool, level, phase = attack
        sign = -1 if fx > 0.2 or (abs(fx) <= 0.2 and fz > 0) else 1
        for k in range(10):
            a = face_angle + sign * 1.3 * (1 - k / 10)
            r = 12.5
            x, y = grip[0] + math.cos(a) * r, grip[1] + math.sin(a) * r
            if 0 <= x < FRAME and 0 <= y < FRAME and c.px[int(y), int(x), 3] == 0:
                c.px[int(y), int(x)] = (255, 255, 255, 90 + k * 12)
    return c


def person_sheet(look):
    """8 rows (directions), columns: idle 0-1, walk 2-5."""
    result = Image.new("RGBA", (FRAME * 6, FRAME * 8))
    for direction in range(8):
        frames = [person_frame(direction, look, idle=0), person_frame(direction, look, idle=1)]
        frames += [person_frame(direction, look, step=s) for s in range(4)]
        result.paste(sheet(frames), (0, direction * FRAME))
    return result


def attack_sheet(tool, level):
    """8 rows (directions), 3 columns: wind-up, mid swing, strike."""
    result = Image.new("RGBA", (FRAME * 3, FRAME * 8))
    for direction in range(8):
        frames = [person_frame(direction, ADVENTURER, attack=(tool, level, phase)) for phase in range(3)]
        result.paste(sheet(frames), (0, direction * FRAME))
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
    # Slightly cross brows instead of blushing cheeks.
    c.dot(7, ey - 2, (40, 24, 48))
    c.dot(14, ey - 2, (40, 24, 48))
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
    art.alpha_composite(hero.image().resize((80, 80), Image.NEAREST), (26, 26))
    art.resize((1024, 1024), Image.NEAREST).convert("RGB").save(os.path.join(HERE, "..", "icon.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    world = paint_world()
    for b, layer in enumerate(world["layers"]):
        save(Image.fromarray(layer, "RGB"), f"ground_{b}.png")
    # Blend data per pixel: R, G = biome border wobble (+128), B = clump threshold, A = 255 where land may rise.
    blend = np.zeros((MAP_H, MAP_W, 4), np.uint8)
    blend[..., 0] = np.round(world["warp_x"]) + 128
    blend[..., 1] = np.round(world["warp_y"]) + 128
    blend[..., 2] = np.round(world["clumps"] * 255)
    blend[..., 3] = np.where((world["tile"] >= 0) & ~world["water"], 255, 0)
    save(Image.fromarray(blend, "RGBA"), "blend.png")
    save(ghost_tile(), "tile_ghost.png")
    save(person_sheet(ADVENTURER), "hero.png")
    for level in range(3):
        for tool in ("pickaxe", "axe", "sword"):
            save(tool_icon(tool, level).image(), f"tool_{tool}_{level}.png")
            save(attack_sheet(tool, level), f"hero_attack_{tool}_{level}.png")
    save(stall().image(), "stall.png")
    save(sheet([forge(s) for s in range(3)]), "forge.png")
    save(sheet([person_frame(0, MERCHANT, idle=i) for i in range(2)]), "merchant.png")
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
    app_icon(compose(world, range(7))[1], person_frame(1, ADVENTURER, attack=("sword", 0, 2)), slime_frame(SLIME_COLORS[1], 0), resources["tree"])

    # Previews for eyeballing: the whole land with everything unlocked, and the hero turning around.
    full = Image.new("RGBA", (MAP_W, MAP_H), (92, 194, 240, 255))
    full.alpha_composite(coast_preview(world, range(7)))
    full.save("/tmp/world_full.png")
    full.resize((MAP_W // 2, MAP_H // 2), Image.NEAREST).save("/tmp/world_preview.png")
    partial = Image.new("RGBA", (MAP_W, MAP_H), (92, 194, 240, 255))
    partial.alpha_composite(coast_preview(world, [0, 1, 2]))
    partial.resize((MAP_W // 2, MAP_H // 2), Image.NEAREST).save("/tmp/world_partial.png")
    turn = Image.new("RGBA", (FRAME * 8, FRAME * 2), (124, 214, 96, 255))
    for d in range(8):
        turn.alpha_composite(person_frame(d, ADVENTURER, idle=0).image(), (d * FRAME, 0))
        turn.alpha_composite(person_frame(d, ADVENTURER, attack=("pickaxe", 0, 2)).image(), (d * FRAME, FRAME))
    turn.resize((turn.width * 4, turn.height * 4), Image.NEAREST).save("/tmp/hero_turn.png")
    town = Image.new("RGBA", (220, 70), (124, 214, 96, 255))
    town.alpha_composite(stall().image(), (2, 2))
    town.alpha_composite(person_frame(0, MERCHANT).image(), (8, 2))
    town.alpha_composite(stall().image().crop((0, 28, 52, 46)), (2, 30))
    town.alpha_composite(forge(0).image(), (58, 4))
    x = 112
    for name in ("rock", "rock_small", "rock_sand", "rock_sand_small", "gold_ore"):
        img = resources[name].image()
        town.alpha_composite(img, (x, 40 - img.height // 2))
        x += img.width + 1
    for i, tool in enumerate(["pickaxe", "axe", "sword"]):
        for level in range(3):
            town.alpha_composite(tool_icon(tool, level).image(), (112 + (i * 3 + level) * 12, 2))
    town.alpha_composite(potion_icon().image(), (200, 50))
    town.resize((town.width * 5, town.height * 5), Image.NEAREST).save("/tmp/town.png")


if __name__ == "__main__":
    main()
