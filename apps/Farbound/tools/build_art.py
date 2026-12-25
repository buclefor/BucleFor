#!/usr/bin/env python3
"""Paint every sprite of Farbound as chunky, colourful pixel art.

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
        self.ids = np.zeros((height, width), np.int8)   # which body part painted each pixel
        self.part = 0
        self.yy, self.xx = np.mgrid[0:height, 0:width] + 0.5

    def fill(self, mask, color, alpha=255):
        self.px[mask] = (*color, alpha)
        self.ids[mask] = self.part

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
        self.ids[y0:y1, x0:x1] = self.part

    def dot(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y, x] = (*color, 255)
            self.ids[y, x] = self.part

    def outline(self, color=OUTLINE):
        solid = self.px[..., 3] > 0
        ring = ndimage.binary_dilation(solid, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
        self.px[ring] = (*color, 255)
        self.ids[ring] = 0
        return self

    def image(self):
        return Image.fromarray(self.px, "RGBA")


def save(image, name):
    image.save(os.path.join(OUT, name))


def padded_sheet(frames, pad):
    """Frames side by side, each with `pad` empty pixels all round so nothing touches its cell's edge."""
    w, h = frames[0].w + pad * 2, frames[0].h + pad * 2
    result = Image.new("RGBA", (w * len(frames), h))
    for i, frame in enumerate(frames):
        result.paste(frame.image(), (i * w + pad, pad))
    return result


def sheet(frames):
    width = sum(f.w for f in frames)
    result = Image.new("RGBA", (width, frames[0].h))
    x = 0
    for frame in frames:
        result.paste(frame.image(), (x, 0))
        x += frame.w
    return result



# MARK: - World terrain

# Geometry shared with the game (see World.swift). The layout of the land is generated in the
# game from each save's seed; here we only paint ground textures that tile seamlessly.
RADIUS = 200                      # circumradius of one hexagonal land tile
TEXTURE = 512                     # ground and blend textures repeat every 512 pixels

# Order matches the Biome enum in World.swift.
BIOMES = [
    dict(name="meadow", top=(124, 214, 96), tuft=(92, 176, 80), deco=[(255, 255, 255), (255, 214, 92), (255, 150, 186)]),
    dict(name="forest", top=(78, 164, 92), tuft=(56, 132, 76), deco=[(170, 120, 80), (230, 230, 200), (120, 190, 110)]),
    dict(name="blossom", top=(228, 176, 192), tuft=(204, 146, 166), deco=[(255, 250, 250), (246, 120, 160), (190, 120, 200)]),
    dict(name="desert", top=(248, 214, 132), tuft=(226, 186, 106), deco=[(232, 170, 96), (255, 238, 180), (200, 150, 100)]),
    dict(name="snow", top=(234, 242, 252), tuft=(204, 220, 240), deco=[(170, 210, 250), (255, 255, 255), (190, 196, 220)]),
]


def wrap_noise(sigma, rng, size=TEXTURE):
    """Smooth noise that tiles seamlessly, normalised to zero mean and unit spread."""
    field = ndimage.gaussian_filter(rng.random((size, size)), sigma, mode="wrap")
    return (field - field.mean()) / field.std()


def ground_texture(spec, rng):
    """A seamless patch of one biome's ground: soft patches, grass tufts and little flowers or pebbles."""
    rgb = np.zeros((TEXTURE, TEXTURE, 3), np.uint8)
    rgb[:] = spec["top"]
    patches = wrap_noise(26, rng) + wrap_noise(10, rng) * 0.35
    rgb[patches > 0.85] = shade(spec["top"], 1.08)
    rgb[patches < -0.95] = shade(spec["top"], 0.93)
    count = TEXTURE * TEXTURE
    for _ in range(count // 150):
        x, y = rng.integers(0, TEXTURE, 2)
        for dx, dy in ((0, 0), (-1, -1), (1, -1)):
            rgb[(y + dy) % TEXTURE, (x + dx) % TEXTURE] = spec["tuft"]
    for _ in range(count // 500):
        x, y = rng.integers(0, TEXTURE, 2)
        color = spec["deco"][rng.integers(0, 3)]
        rgb[y, x] = color
        rgb[y, (x + 1) % TEXTURE] = shade(color, 0.85)
    return Image.fromarray(rgb, "RGB")


def blend_texture(rng):
    """Seamless data for biome borders: R, G = border wobble (+128), B = clumpy threshold, A unused."""
    px = np.zeros((TEXTURE, TEXTURE, 4), np.uint8)
    px[..., 0] = np.clip(np.round(wrap_noise(70, rng) * 40), -127, 127) + 128
    px[..., 1] = np.clip(np.round(wrap_noise(70, rng) * 40), -127, 127) + 128
    # Clumps instead of a regular dither, so patches of one ground creep into the other.
    clumps = ndimage.gaussian_filter(rng.random((TEXTURE, TEXTURE)), 2.2, mode="wrap")
    px[..., 2] = np.round(np.argsort(np.argsort(clumps.ravel())).reshape(clumps.shape) / clumps.size * 255)
    px[..., 3] = 255
    return Image.fromarray(px, "RGBA")


def inside_hex(dx, dy, radius=RADIUS):
    ax, ay = np.abs(dx), np.abs(dy)
    return (ax <= radius * math.sqrt(3) / 2) & (ay + ax / math.sqrt(3) <= radius)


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

FRAME = 48                 # character frames are 48x48 so tools fit in every direction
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


def draw_tool(c, kind, level, grip, angle, scale=1.2):
    """A tool held at `grip`, pointing along `angle` (image radians, 0 = right, pi/2 = down)."""
    # Things pointing toward or away from the camera look a little shorter.
    ux, uy = math.cos(angle), math.sin(angle)
    nx, ny = -uy, ux
    uy *= 0.8
    metal = TOOL_METALS[level]
    light, dark = shade(metal, 1.35), shade(metal, 0.72)

    def at(along, across=0.0):
        along, across = along * scale, across * scale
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
    draw_tool(c, kind, level, (6, 14), -math.pi / 4, scale=1.0)
    return c.outline(CHAR_OUTLINE)


# Layers of a customisable character. Tinted layers are painted in light grey and coloured in the game.
LAYERS = ["fixed", "skin", "hair", "hood", "tunic", "pants", "boots"]
GREY = (234, 234, 234)
TEMPLATE = dict(
    skin=GREY, hair=GREY, hood=GREY, tunic=GREY, pants=GREY, boot=GREY,
    belt=(62, 40, 30), buckle=(240, 196, 96), sheath=(78, 50, 36), hilt=(220, 200, 150), eye=(36, 26, 30),
    cape=True, sheathed=True,
)


def person_frame(direction, look, step=None, idle=0, attack=None, female=False, include_tool=True):
    """One frame of a person facing direction*45 degrees (0 = towards the camera, 2 = right).

    `step` is 0-7 through a walk cycle, `idle` 0-3 through a breath. `attack` is (tool, level, phase)
    with 6 phases: two of wind-up, a fast smear, the strike, follow-through and recovery. The strike
    always points exactly where the person faces, so a downward blow really goes down.
    Every pixel remembers which body part painted it (canvas.ids), so the frame can be split into
    layers that the game tints with the player's chosen colours.
    """
    K = FRAME / 40.0
    phi = direction * math.pi / 4
    fx, fz = math.sin(phi), math.cos(phi)          # facing: screen right, towards the viewer
    px, pz = math.cos(phi), -math.sin(phi)         # the person's own right-hand side
    c = Canvas(FRAME, FRAME)
    cx = FRAME / 2
    walking = step is not None
    theta = (step or 0) * 2 * math.pi / 8
    stride = math.sin(theta) * 3.4 if walking else 0
    bob = -0.9 * abs(math.sin(theta)) + 0.5 if walking else [0, 0.35, 0.7, 0.35][idle % 4]
    lean_x, lean_y = (fx * 0.5, 0) if walking else (0, 0)
    phase = attack[2] if attack is not None else None
    if attack is not None:
        lean = [-0.4, -0.8, 0.6, 1.5, 1.2, 0.5][phase]
        lean_x, lean_y = fx * lean * 1.1, fz * lean * 0.5
        bob = [0.6, 1.0, 0.2, 0.4, 0.6, 0.3][phase]
    bx, by = cx + lean_x, bob + lean_y
    shoulders = 5.3 if female else 6.1

    face_angle = math.atan2(fz * 0.75, fx)
    tool_angle = None
    grip = None
    if attack is not None:
        tool, level, _ = attack
        sign = -1 if fx > 0.2 or (abs(fx) <= 0.2 and fz > 0) else 1
        tool_angle = face_angle + sign * [2.4, 2.8, 1.4, 0.0, -0.45, -0.2][phase]
        reach = [3, 2, 5, 7.5, 7, 4.5][phase] * K
        lift = [3.6, 4.4, 2, 0, 0, 1][phase] * K
        grip = (bx + math.cos(face_angle) * reach * 0.8 + math.cos(tool_angle) * 1.8,
                24 * K + by + math.sin(face_angle) * reach * 0.45 + math.sin(tool_angle) * 1.4 - lift)
        if abs(fx) < 0.3:
            # Straight up or down: swing with the right hand so the tool is not hidden by the body.
            grip = (grip[0] + px * 4.2, grip[1])
    c.grip, c.tool_angle = grip, tool_angle

    parts = []
    feet_y = FRAME - 4.5
    for side in (-1, 1):
        s = stride * side
        lift = max(0.0, math.cos(theta) * side) * 1.8 if walking else 0
        hip = (bx + side * 2.6 * px, 32.4 + by)
        foot = (cx + side * 2.7 * px + s * fx, feet_y - 1.8 + (side * 2.7 * pz + s * fz) * 0.45 - lift)
        depth = side * 2.7 * pz + s * fz
        parts.append((depth - 0.4, "leg", hip, foot))
        shoulder = (bx + side * shoulders * px, 23.4 + by + side * pz * 0.7)
        if grip is not None and (side == 1 or abs(fx) > 0.3):
            hand = grip
        else:
            arm_swing = -s * 0.75
            hand = (shoulder[0] + arm_swing * fx + side * px * 0.5, shoulder[1] + 7.2 - abs(arm_swing) * 0.25 + arm_swing * fz * 0.3)
        parts.append((side * 6.0 * pz + (2 if grip is not None and fz > -0.3 else 0), "arm", shoulder, hand))
    parts.append((0, "torso", (bx, 27.6 + by), None))
    if look["cape"]:
        parts.append((-fz * 4.2, "cape", (bx, 22.2 + by), None))
    if look["sheath"]:
        parts.append((-5.3 * pz - 0.2, "sheath", (bx - 5.3 * px, 31.8 + by), None))
    if look["sheath"]:
        parts.append((5.4 * pz - 0.1, "pouch", (bx + 5.4 * px, 31.5 + by), None))
    tool_behind = attack is not None and math.sin(tool_angle) < -0.2 and fz < 0.2
    if attack is not None and include_tool:
        parts.append((-9 if tool_behind else 9, "tool", grip, None))
    parts.sort(key=lambda p: p[0])

    for _, kind, a, b in parts:
        if kind == "leg":
            c.part = 5
            thick_line(c, a, (b[0], b[1] - 1.5), 3.2, look["pants"])
            thick_line(c, (a[0] + 0.9 * px, a[1]), (b[0] + 0.9 * px, b[1] - 2), 0.9, shade(look["pants"], 0.8))
            c.part = 6
            boot = c.ball(b[0] + fx * 0.8, b[1], 2.5, 1.8, look["boot"], highlight=False)
            c.fill(boot & (c.yy > b[1] + 0.8), shade(look["boot"], 0.62))
            c.rect(int(round(b[0] - 1.5)), int(round(b[1] - 2.6)), int(round(b[0] + 1.5)), int(round(b[1] - 1.6)), shade(look["boot"], 1.15))
        elif kind == "arm":
            c.part = 4
            thick_line(c, a, b, 2.9, look["tunic"])
            thick_line(c, (a[0], a[1] + 0.8), (b[0], b[1] + 0.6), 1.0, shade(look["tunic"], 0.82))
            c.part = 1
            c.ball(b[0], b[1], 1.5, 1.5, look["skin"], highlight=False)
        elif kind == "torso":
            x, y = a
            c.part = 4
            if female:
                c.poly([(x - 5, y + 2.5), (x + 5, y + 2.5), (x + 6.8, y + 9), (x - 6.8, y + 9)], shade(look["tunic"], 0.86))
                c.poly([(x + 1, y + 2.5), (x + 5, y + 2.5), (x + 6.8, y + 9), (x + 2, y + 9)], shade(look["tunic"], 0.74))
            body = c.ball(x, y, 5.3 if female else 5.8, 6.5, look["tunic"], light=1.15, dark=0.8)
            c.fill(body & (c.yy > y + 5.0), shade(look["tunic"], 0.66))
            # Cloth folds and a lighter trim along the hem.
            if fz > -0.2:
                c.fill(body & (np.abs(c.xx - (x + fx * 2.2)) < 0.5) & (c.yy > y - 2) & (c.yy < y + 3), shade(look["tunic"], 0.78))
            c.fill(body & (c.yy > y + 5.0) & (c.yy < y + 6.0), shade(look["tunic"], 1.18))
            c.part = 0
            c.fill(body & (np.abs(c.yy - (y + 3.6)) < 0.9), look["belt"])
            if fz > -0.2:
                bxk = int(round(x + fx * 3.8))
                c.rect(bxk, int(round(y + 3)), bxk + 2, int(round(y + 4.5)), look["buckle"])
            c.part = 3
            mantle = c.ellipse_mask(x, y - 5, shoulders + 0.9, 2.9)
            c.fill(mantle, look["hood"])
            c.fill(mantle & (c.yy > y - 4.0), shade(look["hood"], 0.8))
            c.fill(mantle & (c.yy < y - 6.6), shade(look["hood"], 1.2))
        elif kind == "cape":
            x, y = a
            c.part = 3
            spread = 1.0 - 0.35 * abs(fx)
            sway = (math.sin(theta) * 0.8 if walking else 0) - fx * 1.8
            low = y + 14.5
            pts = [(x - 6 * spread, y), (x + 6 * spread, y), (x + 7.8 * spread + sway, low), (x - 7.8 * spread + sway, low)]
            c.poly(pts, shade(look["hood"], 0.85))
            c.poly([(x, y), (x + 6 * spread, y), (x + 7.8 * spread + sway, low), (x + 1.2 + sway, low)], shade(look["hood"], 0.72))
            for k in (-3.4, 3.0):
                thick_line(c, (x + k * spread * 0.6, y + 3), (x + k * spread + sway, low - 0.5), 0.8, shade(look["hood"], 0.64))
        elif kind == "sheath":
            x, y = a
            c.part = 0
            back = (x - fx * 5.4, y + 7.8 - fz * 1.8)
            thick_line(c, (x, y), back, 2.4, look["sheath"])
            thick_line(c, (x, y), back, 0.8, shade(look["sheath"], 1.3))
            c.dot(int(round(back[0])), int(round(back[1])), look["buckle"])
            if look["sheathed"] and attack is None:
                hilt = (x + fx * 3, y - 3 + fz * 0.6)
                thick_line(c, (x, y), hilt, 1.6, look["hilt"])
                thick_line(c, (x - 1.8 * px, y - 0.6), (x + 1.8 * px, y + 0.6), 1.2, (200, 160, 70))
        elif kind == "pouch":
            x, y = a
            c.part = 0
            c.ball(x, y + 1.2, 1.9, 1.7, (128, 88, 56), highlight=False)
            c.dot(int(round(x)), int(round(y + 0.4)), look["buckle"])
        elif kind == "tool":
            c.part = 0
            draw_tool(c, attack[0], attack[1], a, tool_angle)

    # Head inside a hood: the face shows only where it looks toward its facing.
    hx, hy = bx, 15 + by * 0.8
    rx, ry = 6.4, 6.1
    if female and fz < 0.9:
        c.part = 2
        braid_x = hx - fx * 4.2
        for k in range(6):
            c.ball(braid_x - fx * 0.5 * k + (math.sin(theta + k) * 0.3 if walking else 0), hy + 3.5 + k * 2.0, 1.6, 1.25, look["hair"], highlight=False)
    c.part = 3
    hood = c.ellipse_mask(hx - fx * 0.7, hy - 0.7, rx + 1.6, ry + 1.4)
    c.fill(hood, look["hood"])
    c.fill(hood & ((c.xx - hx) * 0.55 + (c.yy - hy) * 0.85 > 3.8), shade(look["hood"], 0.78))
    c.fill(hood & ((c.xx - hx) * 0.55 + (c.yy - hy) * 0.85 < -5.4), shade(look["hood"], 1.22))
    if fz < 0.8:
        tip = (hx - fx * 7.8, hy + 1.8 - fz * 1.8)
        c.poly([(hx - fx * 3.6, hy - 4.8), tip, (hx - fx * 3.6, hy + 2.4)], shade(look["hood"], 0.88))
    nx = (c.xx - hx) / rx
    ny = (c.yy - hy) / ry
    head = nx ** 2 + ny ** 2 <= 1
    nz = np.sqrt(np.clip(1 - nx ** 2 - ny ** 2, 0, 1))
    toward = nx * fx + nz * fz
    lateral = nx * px + nz * pz
    face = head & (toward > 0.3) & (ny > -0.5) & (np.abs(lateral) < 0.7)
    # A soft shadow of the hood around the face.
    c.fill(head & (toward > 0.2) & (ny > -0.6) & (np.abs(lateral) < 0.8) & ~face, shade(look["hood"], 0.6))
    c.part = 1
    c.fill(face, look["skin"])
    c.fill(face & ((nx * 0.6 + ny * 0.8) > 0.45), shade(look["skin"], 0.86))
    c.part = 2
    fringe = face & (ny < -0.2)
    c.fill(fringe, look["hair"])
    c.fill(fringe & (((c.xx + c.yy).astype(int) % 3) == 0), shade(look["hair"], 0.78))
    if female:
        c.fill(face & (np.abs(lateral) > 0.48) & (ny < 0.6), look["hair"])
    c.outline(CHAR_OUTLINE)

    c.part = 0
    blink = idle == 3
    for offset in (-0.38, 0.38):
        a = phi + offset
        if math.cos(a) > 0.35:
            ex = int(round(hx - 0.5 + rx * 0.7 * math.sin(a)))
            ey = int(round(hy + 0.4))
            if blink:
                c.rect(ex, ey + 1, ex + 1, ey + 2, look["eye"])
            else:
                c.rect(ex, ey, ex + 1, ey + 2, look["eye"])
                c.dot(ex, ey, (240, 240, 255))
                c.dot(ex, ey + 1, look["eye"])
            if female:
                c.dot(ex + (1 if math.sin(a) > 0 else -1), ey - (0 if not blink else -1), look["eye"])
    if attack is not None and phase in (2, 3):
        # A faint smear along the path of the blow.
        tool, level, _ = attack
        sign = -1 if fx > 0.2 or (abs(fx) <= 0.2 and fz > 0) else 1
        r = 14.5 * K
        for k in range(14):
            a = face_angle + sign * (1.6 if phase == 3 else 2.6) * (1 - k / 14)
            x, y = grip[0] + math.cos(a) * r, grip[1] + math.sin(a) * r * 0.8
            if 0 <= x < FRAME and 0 <= y < FRAME and c.px[int(y), int(x), 3] == 0:
                c.px[int(y), int(x)] = (255, 255, 255, 70 + k * 10)
    return c


def layered_sheet(frames_for):
    """Split frames into one sheet per layer. `frames_for(direction)` returns that row's frames."""
    rows = [frames_for(d) for d in range(8)]
    columns = len(rows[0])
    sheets = {name: np.zeros((FRAME * 8, FRAME * columns, 4), np.uint8) for name in LAYERS}
    for r, frames in enumerate(rows):
        for col, frame in enumerate(frames):
            for index, name in enumerate(LAYERS):
                mask = (frame.ids == index) & (frame.px[..., 3] > 0)
                block = sheets[name][r * FRAME:(r + 1) * FRAME, col * FRAME:(col + 1) * FRAME]
                block[mask] = frame.px[mask]
    return {name: Image.fromarray(px, "RGBA") for name, px in sheets.items()}


TOOLS = ["pickaxe", "axe", "sword"]
ATTACK_FRAMES = 6


def character_sheets(female):
    """Walk sheet (8 rows: idle 0-3, walk 4-11) and attack atlas (8 rows; 6 swing frames for each tool and level)."""
    walk = layered_sheet(lambda d: [person_frame(d, TEMPLATE, idle=i, female=female) for i in range(4)]
                         + [person_frame(d, TEMPLATE, step=s, female=female) for s in range(8)])
    attack = layered_sheet(lambda d: [person_frame(d, TEMPLATE, attack=(t, l, p), female=female)
                                      for t in TOOLS for l in range(3) for p in range(ATTACK_FRAMES)])
    return walk, attack


def slash_sheet():
    """A bright crescent beam that sweeps in front of the hero when the sword strikes."""
    result = Image.new("RGBA", (FRAME * 2 * 3, FRAME * 2 * 8))
    size = FRAME * 2
    for d in range(8):
        phi = d * math.pi / 4
        fx, fz = math.sin(phi), math.cos(phi)
        face = math.atan2(fz * 0.75, fx)
        for p in range(3):
            c = Canvas(size, size)
            cx, cy = size / 2, size / 2 - 2
            ang = np.arctan2(c.yy - cy, c.xx - cx)
            dist = np.hypot(c.xx - cx, (c.yy - cy) / 0.8)
            delta = np.angle(np.exp(1j * (ang - face)))
            spread = [0.6, 1.1, 1.3][p]
            radius = [17, 22, 26][p]
            width = [4, 6, 3.5][p]
            band = (np.abs(delta) < spread) & (np.abs(dist - radius) < width * (1 - np.abs(delta) / spread) + 0.6)
            core = band & (np.abs(dist - radius) < width * 0.45 * (1 - np.abs(delta) / spread) + 0.3)
            alpha = [210, 230, 150][p]
            c.px[band] = (120, 230, 255, alpha)
            c.px[core] = (255, 255, 255, min(255, alpha + 25))
            result.paste(c.image(), (p * size, d * size))
    return result


def rock(color, big=True, speck=None, seed=0, cap=False):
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
    if cap:
        snow = c.polygon_mask(top_poly) & body & (c.yy < ridge_y - ry * 0.05)
        c.fill(snow, (244, 248, 255))
        c.fill(snow & (c.xx > cx + rx * 0.2), (210, 224, 246))
    if speck:
        for _ in range(7 if big else 2):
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



# MARK: - Enemies (side view facing right; the game mirrors them when they walk left)

ENEMY_FRAMES = 6


def slime6(step, color=(130, 224, 120)):
    c = Canvas(26, 22)
    t = step / ENEMY_FRAMES * 2 * math.pi
    squash = math.sin(t)
    rx, ry = 9 + squash * 1.4, 7 - squash * 1.2
    lift = max(0.0, -math.sin(t)) * 3
    cy = 20 - ry - lift
    body = c.ball(13, cy, rx, ry, color, light=1.35)
    c.fill(body & (c.yy > cy + ry * 0.45), shade(color, 0.72))
    c.px[(c.yy > 20 - lift) & body] = 0
    c.outline(CHAR_OUTLINE)
    shine = c.ellipse_mask(13 - rx * 0.45, cy - ry * 0.45, 1.9, 1.3)
    c.fill(shine & body, (255, 255, 255))
    ey = int(cy)
    for ex in (14, 18):
        c.rect(ex, ey - 1, ex + 1, ey + 2, (40, 24, 48))
    c.dot(13, ey - 2, (40, 24, 48))
    c.dot(19, ey - 2, (40, 24, 48))
    return c


def beetle(step):
    c = Canvas(30, 20)
    shell = (90, 120, 200)
    t = step / ENEMY_FRAMES * 2 * math.pi
    for i, x in enumerate((9, 14, 19)):
        swing = math.sin(t + i * 2.1) * 2
        thick_line(c, (x, 13), (x + swing, 18), 1.4, (40, 36, 52))
    body = c.ball(14, 11, 9, 6, shell, light=1.4)
    c.fill(body & (np.abs(c.xx - 13) < 0.6), shade(shell, 0.6))
    c.fill(body & (c.yy > 13.5), shade(shell, 0.7))
    c.ball(23, 12, 3.6, 3.2, (60, 56, 76), highlight=False)
    thick_line(c, (25, 10), (28, 7 + math.sin(t) * 0.6), 1.0, (60, 56, 76))
    c.outline(CHAR_OUTLINE)
    c.dot(24, 11, (255, 230, 120))
    for k in range(3):
        c.dot(9 + k * 3, 8, shade(shell, 1.6))
    return c


def bat(step):
    c = Canvas(30, 24)
    fur = (120, 80, 150)
    t = step / ENEMY_FRAMES * 2 * math.pi
    flap = math.sin(t)
    y = 12 - flap * 1.5
    for side in (-1, 1):
        tip_y = y - 7 * flap
        wing = [(15, y), (15 + side * 13, tip_y), (15 + side * 11, y + 4), (15 + side * 7, y + 2), (15 + side * 4, y + 5)]
        c.poly(wing, shade(fur, 0.8))
        thick_line(c, (15, y), (15 + side * 13, tip_y), 1.0, shade(fur, 0.6))
    c.ball(15, y + 1, 4.6, 4.4, fur, light=1.3)
    c.poly([(12, y - 3), (13, y - 7), (14.5, y - 3)], fur)
    c.poly([(15.5, y - 3), (17, y - 7), (18, y - 3)], fur)
    c.outline(CHAR_OUTLINE)
    c.dot(14, int(y), (255, 90, 90))
    c.dot(17, int(y), (255, 90, 90))
    c.dot(15, int(y) + 3, (255, 255, 255))
    return c


def scorpion(step):
    c = Canvas(34, 24)
    shell = (210, 120, 60)
    t = step / ENEMY_FRAMES * 2 * math.pi
    for i, x in enumerate((10, 14, 18, 22)):
        swing = math.sin(t + i * 1.6) * 1.8
        thick_line(c, (x, 17), (x + swing - 1, 22), 1.2, shade(shell, 0.55))
    # The tail curls over the back and sways.
    sway = math.sin(t) * 1.2
    seg = [(9, 16), (5, 13), (4 + sway * 0.5, 8), (7 + sway, 4), (12 + sway, 3)]
    for k, (x, y) in enumerate(seg):
        c.ball(x, y, 2.6 - k * 0.25, 2.3 - k * 0.2, shell, light=1.3, highlight=False)
    c.poly([(12 + sway, 1), (16 + sway, 3.5), (12.5 + sway, 5)], (60, 40, 40))
    c.ball(17, 16, 7.5, 3.8, shell, light=1.3)
    c.fill(c.ellipse_mask(17, 16, 7.5, 3.8) & (c.yy > 17.5), shade(shell, 0.7))
    for side in (-1, 1):
        claw = (28 + math.sin(t + side) * 0.8, 15 + side * 2.5)
        thick_line(c, (23, 16), claw, 1.6, shell)
        c.ball(claw[0] + 1, claw[1], 2.2, 1.6, shade(shell, 1.1), highlight=False)
    c.outline(CHAR_OUTLINE)
    c.dot(24, 14, (30, 20, 20))
    c.dot(22, 14, (30, 20, 20))
    return c


def golem(step):
    c = Canvas(30, 32)
    stone = (150, 160, 190)
    t = step / ENEMY_FRAMES * 2 * math.pi
    stomp = math.sin(t)
    for side, phase in ((-1, 0), (1, math.pi)):
        lift = max(0.0, math.sin(t + phase)) * 2.5
        c.rect(int(15 + side * 5 - 2.5), int(23 - lift), int(15 + side * 5 + 2.5), int(30 - lift), shade(stone, 0.78))
    y = 15 - abs(stomp) * 0.8
    body = c.ball(15, y, 9, 8.5, stone, light=1.2)
    c.fill(body & (c.yy > y + 4), shade(stone, 0.75))
    for k, (x, yy) in enumerate([(9, y - 3), (19, y + 2), (13, y + 5)]):
        c.dot(int(x), int(yy), shade(stone, 0.55))
        c.dot(int(x) + 1, int(yy), shade(stone, 0.55))
    # Ice crystals on the back.
    c.poly([(8, y - 6), (10, y - 13), (12, y - 6)], (170, 230, 255))
    c.poly([(12, y - 7), (14.5, y - 15), (17, y - 7)], (200, 240, 255))
    for side in (-1, 1):
        arm_y = y + 2 + side * stomp * 1.5
        c.ball(15 + side * 10, arm_y, 3.2, 4.6, shade(stone, 0.9))
    c.outline(CHAR_OUTLINE)
    c.rect(18, int(y) - 2, 20, int(y) - 1, (120, 230, 255))
    c.rect(22, int(y) - 2, 24, int(y) - 1, (120, 230, 255))
    return c


def shroom(step):
    c = Canvas(24, 26)
    cap = (220, 70, 90)
    t = step / ENEMY_FRAMES * 2 * math.pi
    hop = max(0.0, math.sin(t)) * 3
    for side, ph in ((-1, 0), (1, math.pi)):
        fy = 24 - max(0.0, math.sin(t + ph)) * 1.5
        thick_line(c, (12 + side * 2.5, 18 - hop), (12 + side * 3, fy), 1.8, (240, 220, 200))
    c.ball(12, 16 - hop, 4.5, 4.5, (250, 236, 220), highlight=False)
    body = c.ball(12, 10 - hop, 9, 6, cap, light=1.3)
    c.fill(body & (c.yy > 12 - hop), shade(cap, 0.7))
    c.outline(CHAR_OUTLINE)
    for x, y in ((8, 7), (13, 5), (16, 9)):
        c.rect(x, int(y - hop), x + 2, int(y - hop) + 2, (255, 250, 240))
    c.dot(13, int(16 - hop), (40, 24, 48))
    c.dot(16, int(16 - hop), (40, 24, 48))
    return c


ENEMY_ART = dict(slime=slime6, beetle=beetle, bat=bat, scorpion=scorpion, golem=golem, shroom=shroom)


def backpack():
    """The adventurer's leather backpack, used for the items button."""
    c = Canvas(16, 18)
    leather = (170, 110, 64)
    c.ball(8, 10.5, 6.6, 6.6, leather, light=1.2)
    c.rect(2, 9, 15, 16, leather)
    c.rect(2, 13, 15, 16, shade(leather, 0.78))
    c.poly([(3, 6), (13, 6), (14, 10), (2, 10)], shade(leather, 1.15))
    c.rect(7, 8, 10, 12, (240, 196, 96))
    c.rect(8, 9, 9, 11, (150, 100, 40))
    c.rect(5, 2, 11, 4, shade(leather, 0.7))
    c.rect(3, 11, 5, 16, shade(leather, 0.62))
    c.rect(12, 11, 14, 16, shade(leather, 0.62))
    return c.outline(CHAR_OUTLINE)


def gear():
    c = Canvas(16, 16)
    metal = (200, 204, 220)
    mask = c.ellipse_mask(8, 8, 5.5, 5.5)
    ang = np.arctan2(c.yy - 8, c.xx - 8)
    teeth = c.ellipse_mask(8, 8, 7.4, 7.4) & (np.cos(ang * 8) > 0.3)
    c.fill(mask | teeth, metal)
    c.fill((mask | teeth) & (c.xx + c.yy > 17), shade(metal, 0.75))
    c.px[c.ellipse_mask(8, 8, 2.2, 2.2)] = 0
    return c.outline(CHAR_OUTLINE)


# MARK: - Resources


TRUNK = (150, 96, 64)


def trunk(c, x, top, bottom, width, color=TRUNK):
    c.rect(int(x - width / 2), top, int(x + width / 2), bottom, color)
    c.rect(int(x - width / 2), top, int(x - width / 2) + 2, bottom, shade(color, 1.2))
    c.rect(int(x + width / 2) - 1, top, int(x + width / 2), bottom, shade(color, 0.8))
    c.ball(x, bottom, width * 0.75, 1.8, shade(color, 0.85), highlight=False)


def oak(leaf=(104, 196, 86), blossom=None, seed=0):
    """A big leafy tree: a thick trunk under a cloud of round leaf clumps."""
    rng = np.random.default_rng(seed)
    c = Canvas(44, 54)
    trunk(c, 22, 30, 51, 7)
    c.poly([(18, 46), (14, 51), (19, 50)], shade(TRUNK, 0.85))
    c.poly([(26, 46), (30, 51), (25, 50)], shade(TRUNK, 0.85))
    clumps = [(12, 26, 9), (32, 26, 9), (22, 30, 9), (16, 16, 10), (29, 15, 10), (22, 9, 9)]
    for x, y, r in clumps:
        c.ball(x + rng.uniform(-1, 1), y, r, r * 0.9, leaf, light=1.16, dark=0.8)
    for _ in range(14):
        x, y = rng.uniform(8, 36), rng.uniform(6, 32)
        if c.px[int(y), int(x), 3]:
            c.dot(int(x), int(y), shade(leaf, 1.25))
    if blossom:
        for _ in range(26):
            x, y = rng.uniform(6, 38), rng.uniform(4, 34)
            if c.px[int(y), int(x), 3]:
                c.dot(int(x), int(y), blossom)
                c.dot(int(x) + 1, int(y), shade(blossom, 0.9))
    return c.outline()


def pine(leaf=(52, 132, 84), snow=False, seed=0):
    """A tall pine of stacked, drooping tiers; snowy ones get white caps."""
    c = Canvas(40, 58)
    trunk(c, 20, 44, 55, 5, (130, 84, 58))
    tiers = [(44, 17), (35, 14.5), (26, 12), (17, 9)]
    for i, (base, half) in enumerate(tiers):
        top = base - 15
        c.poly([(20, top), (20 + half, base), (20 + half * 0.4, base - 2), (20, base + 1), (20 - half * 0.4, base - 2), (20 - half, base)], leaf)
        c.poly([(20, top), (20 + half, base), (20 + half * 0.4, base - 2), (20, base + 1)], shade(leaf, 0.78))
        c.poly([(20, top + 2), (20 - half * 0.6, base - 3), (20 - half * 0.3, base - 4)], shade(leaf, 1.2))
        if snow:
            c.poly([(20, top), (20 + half * 0.55, top + 8), (20 + half * 0.2, top + 7), (20, top + 9), (20 - half * 0.25, top + 7), (20 - half * 0.55, top + 8)], (246, 250, 255))
            c.poly([(20, top), (20 + half * 0.55, top + 8), (20 + half * 0.2, top + 7), (20, top + 9)], (206, 222, 246))
    return c.outline()


def palm(seed=0):
    """A desert palm: a bending ringed trunk and drooping fronds with coconuts."""
    c = Canvas(46, 56)
    for k in range(13):
        t = k / 12
        x = 22 + math.sin(t * 2.2) * 6 - 2
        y = 53 - t * 34
        c.ball(x, y, 3.2, 2.2, (180, 128, 80) if k % 2 else (156, 108, 68), highlight=False)
    top = (25.5, 18)
    frond = (78, 172, 92)
    for angle in (-2.9, -2.2, -1.5, -0.8, -0.2, 0.5):
        pts = []
        for k in range(9):
            t = k / 8
            r = t * 17
            droop = t * t * 9
            pts.append((top[0] + math.cos(angle) * r, top[1] + math.sin(angle) * r * 0.55 + droop))
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            thick_line(c, (x0, y0), (x1, y1), 3.4, frond)
            thick_line(c, (x0, y0 - 0.8), (x1, y1 - 0.8), 1.2, shade(frond, 1.22))
    for dx in (-2, 1.5):
        c.ball(top[0] + dx, top[1] + 3, 2, 2, (130, 86, 50), highlight=False)
    return c.outline()


def cactus():
    c = Canvas(24, 36)
    green = (90, 190, 110)
    c.ball(12, 20, 4.6, 14, green, light=1.2)
    c.ball(5, 18, 2.6, 5, green)
    c.ball(19, 14, 2.6, 5, green)
    c.rect(6, 21, 9, 23, green)
    c.rect(15, 17, 17, 19, green)
    for y in (10, 17, 24):
        c.dot(11, y, shade(green, 0.7))
        c.dot(13, y + 3, shade(green, 0.7))
    c.ball(12, 6, 2.6, 2, (255, 120, 170))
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


ORE_ITEM_COLORS = {
    "coal": (58, 54, 66), "copper": (226, 124, 70), "bronze": (190, 140, 70),
    "iron": (206, 190, 182), "gold": (255, 200, 60), "diamond": (110, 230, 250),
}
# Coloured specks in the rock of each ore vein (see ResourceKind in World.swift).
ORE_SPECKS = {
    "coal": (40, 36, 46), "copper": (236, 132, 72), "bronze": (204, 156, 82),
    "iron": (232, 206, 192), "gold": (255, 204, 60), "diamond": (110, 236, 255),
}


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
    elif kind in ORE_ITEM_COLORS:
        color = ORE_ITEM_COLORS[kind]
        if kind == "diamond":
            c.poly([(2, 4), (4, 2), (8, 2), (10, 4), (6, 10)], color)
            c.poly([(6, 4), (10, 4), (6, 10)], shade(color, 0.78))
            c.poly([(2, 4), (4, 2), (6, 4)], shade(color, 1.4))
        else:
            c.poly([(1, 8), (3, 4), (7, 2), (11, 5), (10, 10), (4, 10)], color)
            c.poly([(7, 2), (11, 5), (10, 10), (6, 10)], shade(color, 0.75))
            c.dot(4, 5, shade(color, 1.5))
            c.dot(5, 4, shade(color, 1.3))
    elif kind == "fruit":
        c.ball(6, 7, 4, 4, (255, 110, 160), light=1.4)
        c.poly([(5, 3), (6, 0), (8, 2)], (90, 190, 110))
    return c.outline()


ITEMS = ["coin", "wood", "stone", "berry", "flower", "goo", "fruit", "mushroom", "potion",
         "coal", "copper", "bronze", "iron", "gold", "diamond"]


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



def app_icon():
    """Icon: the adventurer striking with a glowing sword on a rounded hex of meadow, with a tree and a diamond vein."""
    size = 128
    c = Canvas(size, size)
    yy, xx = c.yy, c.xx
    sky = np.zeros((size, size, 4), np.uint8)
    t = (yy / size)[..., None]
    sky[..., :3] = ((1 - t) * np.array([120, 210, 250]) + t * np.array([60, 150, 230])).astype(np.uint8)
    sky[..., 3] = 255
    art = Image.fromarray(sky, "RGBA")
    # A rounded hexagon of land with a cliff and foam.
    land = Canvas(size, size)
    hexa = inside_hex(xx - 64, (yy - 60) * 1.25, 62)
    hexa = ndimage.binary_opening(hexa, structure=disk(8))
    cliff = np.roll(hexa, 10, axis=0) & ~hexa
    for k in range(1, 11):
        cliff |= np.roll(hexa, k, axis=0) & ~hexa
    foam = ndimage.binary_dilation(hexa | cliff, structure=disk(4)) & ~(hexa | cliff)
    land.px[foam] = (255, 255, 255, 150)
    land.px[cliff] = (*shade((196, 130, 86), 1.0), 255)
    land.px[cliff & np.roll(cliff, -4, axis=0) & ~np.roll(cliff, -7, axis=0)] = (*shade((196, 130, 86), 0.82), 255)
    ground = np.array(ground_texture(BIOMES[0], np.random.default_rng(3)))[:size, :size]
    land.px[hexa, :3] = ground[hexa]
    land.px[hexa, 3] = 255
    ring = ndimage.binary_dilation(hexa | cliff, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~(hexa | cliff)
    land.px[ring] = (*OUTLINE, 255)
    art.alpha_composite(land.image())
    art.alpha_composite(oak(seed=4).image(), (8, 4))
    art.alpha_composite(rock((150, 146, 170), big=True, speck=ORE_SPECKS["diamond"], seed=8).image(), (78, 80))
    hero = person_frame(2, ADVENTURER, attack=("sword", 2, 3)).image().resize((80, 80), Image.NEAREST)
    slash = slash_sheet().crop((1 * 80, 2 * 80, 2 * 80, 3 * 80)).resize((120, 120), Image.NEAREST)
    art.alpha_composite(hero, (22, 30))
    glow = Image.new("RGBA", art.size)
    glow.alpha_composite(slash, (14, 12))
    art = Image.alpha_composite(art, glow)
    art.resize((1024, 1024), Image.NEAREST).convert("RGB").save(os.path.join(HERE, "..", "icon.png"))
    art.resize((512, 512), Image.NEAREST).save("/tmp/icon_preview.png")


def disk(r):
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r + 0.5


def main():
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        # Drop art from older versions that the game no longer uses.
        if name.startswith(("hero", "ground_", "blend")) and name.endswith(".png"):
            os.remove(os.path.join(OUT, name))
    rng = np.random.default_rng(42)
    for b, spec in enumerate(BIOMES):
        save(ground_texture(spec, rng), f"ground_{b}.png")
    save(blend_texture(rng), "blend.png")
    save(ghost_tile(), "tile_ghost.png")

    # The player's character in tintable layers, for both body types.
    for female in (False, True):
        walk, attack = character_sheets(female)
        tag = "f" if female else "m"
        for layer in LAYERS:
            save(walk[layer], f"hero_{tag}_walk_{layer}.png")
            save(attack[layer], f"hero_{tag}_attack_{layer}.png")
    for level in range(3):
        for tool in TOOLS:
            save(tool_icon(tool, level).image(), f"tool_{tool}_{level}.png")
    save(slash_sheet(), "slash.png")
    save(stall().image(), "stall.png")
    save(sheet([forge(s) for s in range(3)]), "forge.png")
    save(sheet([person_frame(0, MERCHANT, idle=i) for i in range(4)]), "merchant.png")
    save(sheet([campfire(s) for s in range(3)]), "campfire.png")
    rows = Image.new("RGBA", (22 * 4, 18 * len(SLIME_COLORS)))
    for row, color in enumerate(SLIME_COLORS):
        rows.paste(sheet([slime_frame(color, s) for s in range(4)]), (0, row * 18))
    save(rows, "slimes.png")

    grey, sand, frost = (176, 178, 196), (226, 176, 120), (168, 178, 204)
    resources = {
        "oak": oak(seed=1),
        "pine": pine(seed=2),
        "cherry": oak((255, 164, 204), blossom=(255, 255, 255), seed=3),
        "palm": palm(),
        "snow_pine": pine((60, 120, 100), snow=True),
        "cactus": cactus(),
        "rock": rock(grey, big=True, seed=1),
        "rock_small": rock(grey, big=False, seed=2),
        "rock_sand": rock(sand, big=True, seed=3),
        "rock_sand_small": rock(sand, big=False, seed=4),
        "rock_snow": rock(frost, big=True, seed=6, cap=True),
        "rock_snow_small": rock(frost, big=False, seed=7, cap=True),
        "bush": bush((240, 60, 100)),
        "flowers": flowers(),
        "mushrooms": mushroom(),
    }
    for k, (ore, speck) in enumerate(ORE_SPECKS.items()):
        resources[f"ore_{ore}"] = rock((150, 146, 170) if ore != "coal" else (170, 168, 182), big=True, speck=speck, seed=10 + k)
    for name, canvas in resources.items():
        save(canvas.image(), f"res_{name}.png")
    for name in ITEMS:
        save((potion_icon() if name == "potion" else item_icon(name)).image(), f"item_{name}.png")
    save(heart(True).image(), "ui_heart.png")
    save(heart(False).image(), "ui_heart_empty.png")
    save(backpack().image(), "ui_bag.png")
    save(gear().image(), "ui_gear.png")
    for name, art in ENEMY_ART.items():
        save(padded_sheet([art(s) for s in range(ENEMY_FRAMES)], 4), f"enemy_{name}.png")
    save(lock().image(), "ui_lock.png")
    shadow = Canvas(16, 6)
    shadow.px[shadow.ellipse_mask(8, 3, 7.6, 2.6)] = (40, 30, 80, 70)
    save(shadow.image(), "shadow.png")
    app_icon()

    # Previews for eyeballing.
    turn = Image.new("RGBA", (FRAME * 8, FRAME * 7), (124, 214, 96, 255))
    for d in range(8):
        turn.alpha_composite(person_frame(d, ADVENTURER, idle=0).image(), (d * FRAME, 0))
        turn.alpha_composite(person_frame(d, ADVENTURER, attack=("pickaxe", 0, 3)).image(), (d * FRAME, FRAME))
        turn.alpha_composite(person_frame(d, dict(ADVENTURER, hair=(196, 84, 44)), idle=0, female=True).image(), (d * FRAME, 2 * FRAME))
        turn.alpha_composite(person_frame(d, dict(ADVENTURER, hair=(196, 84, 44)), attack=("sword", 1, 3), female=True).image(), (d * FRAME, 3 * FRAME))
        turn.alpha_composite(person_frame(2, ADVENTURER, step=d).image(), (d * FRAME, 4 * FRAME))
        turn.alpha_composite(person_frame(1, ADVENTURER, step=d).image(), (d * FRAME, 5 * FRAME))
    for p in range(6):
        turn.alpha_composite(person_frame(1, ADVENTURER, attack=("axe", 1, p)).image(), (p * FRAME, 6 * FRAME))
    turn.resize((turn.width * 4, turn.height * 4), Image.NEAREST).save("/tmp/hero_turn.png")
    strip = Image.new("RGBA", (420, 134), (124, 214, 96, 255))
    x = 2
    for name in ("oak", "pine", "cherry", "palm", "snow_pine", "cactus"):
        img = resources[name].image()
        strip.alpha_composite(img, (x, 60 - img.height))
        x += img.width + 2
    x = 2
    for name in ("rock_snow", "rock_snow_small", "ore_coal", "ore_copper", "ore_bronze", "ore_iron", "ore_gold", "ore_diamond"):
        img = resources[name].image()
        strip.alpha_composite(img, (x, 64))
        x += img.width + 2
    for i, name in enumerate(ITEMS):
        strip.alpha_composite((potion_icon() if name == "potion" else item_icon(name)).image(), (2 + i * 14, 100))
    strip.alpha_composite(slash_sheet().crop((0, 0, 240, 80)), (180, 40))
    x = 2
    for name, art in ENEMY_ART.items():
        img = art(1).image()
        strip.alpha_composite(img, (240 + x, 100 - img.height + 28 if False else 96))
        x += img.width + 2
    strip.alpha_composite(backpack().image(), (2, 114))
    strip.alpha_composite(gear().image(), (20, 114))
    strip.resize((strip.width * 3, strip.height * 3), Image.NEAREST).save("/tmp/things.png")


if __name__ == "__main__":
    main()
