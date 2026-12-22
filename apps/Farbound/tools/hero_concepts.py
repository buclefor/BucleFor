"""Hero concept sprites drawn at their final resolution, in the clean cluster-shaded style of 16/32-bit RPGs.

Shapes are placed pixel by pixel (polygons, strokes and single pixels in sprite coordinates), never
scaled. Each material is shaded in a few clean bands of colour from a light in the upper left, with
hue-shifted ramps, dark inner lines where materials meet and a dark outline. Faces are placed by hand.

python3 tools/hero_concepts.py  ->  /tmp/hero_concepts.png (white background)
"""
import colorsys
import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


def ramp(color, steps, hue_shift=0.32, spread=1.0):
    """Shadow-to-light colours: shadows go cooler and more saturated, lights warmer and paler."""
    r, g, b = [v / 255 for v in color]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    out = []
    for k in range(steps):
        t = k / (steps - 1)
        shift = (t - 0.6) * hue_shift
        target = 0.12 if shift > 0 else 0.7
        dh = ((target - h + 0.5) % 1) - 0.5
        hh = (h + dh * abs(shift)) % 1
        vv = min(1, v * (0.45 + 0.8 * t * spread) + 0.08 * max(0, t - 0.75))
        ss = min(1, max(0, s * (1.25 - 0.55 * t) + 0.05))
        out.append(tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hh, ss, vv)))
    return out


class Sprite:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.mat = np.full((h, w), -1, np.int16)      # material index per pixel
        self.tone = np.zeros((h, w), np.int8)         # hand-placed tone offsets (-2..+2)
        self.fixed = {}                               # (x, y) -> exact colour (eyes, highlights)
        self.materials = []                           # (name, base colour, steps)
        self.index = {}

    def material(self, name, color, steps=4):
        self.index[name] = len(self.materials)
        self.materials.append((name, color, steps))

    def _mask_poly(self, pts):
        img = Image.new("L", (self.w, self.h), 0)
        ImageDraw.Draw(img).polygon(pts, fill=255, outline=255)
        return np.array(img) > 0

    def poly(self, name, pts):
        self.mat[self._mask_poly(pts)] = self.index[name]

    def line(self, name, pts, width=1):
        img = Image.new("L", (self.w, self.h), 0)
        ImageDraw.Draw(img).line(pts, fill=255, width=width)
        self.mat[np.array(img) > 0] = self.index[name]

    def ellipse(self, name, box):
        img = Image.new("L", (self.w, self.h), 0)
        ImageDraw.Draw(img).ellipse(box, fill=255)
        self.mat[np.array(img) > 0] = self.index[name]

    def px(self, name, points):
        for x, y in points:
            if 0 <= x < self.w and 0 <= y < self.h:
                self.mat[y, x] = self.index[name]

    def shade(self, offset, points):
        for x, y in points:
            if 0 <= x < self.w and 0 <= y < self.h:
                self.tone[y, x] += offset

    def shade_poly(self, offset, pts):
        mask = self._mask_poly(pts)
        self.tone[mask] += offset

    def color(self, rgb, points):
        for x, y in points:
            self.fixed[(x, y)] = rgb

    def render(self, light=(-0.62, -0.78), outline=(20, 14, 26)):
        h, w = self.h, self.w
        solid = self.mat >= 0
        out = np.zeros((h, w, 4), np.uint8)
        yy, xx = np.mgrid[0:h, 0:w]
        for index, (name, base, steps) in enumerate(self.materials):
            region = self.mat == index
            if not region.any():
                continue
            # Roundness from the distance to the shape's edge, lit from the upper left, cut into clean bands.
            dist = ndimage.distance_transform_edt(np.pad(region, 1))[1:-1, 1:-1]
            height = np.sqrt(np.minimum(dist, 4.0))
            height = ndimage.gaussian_filter(height, 1.0)
            gy, gx = np.gradient(height)
            lit = -(gx * light[0] + gy * light[1])
            lit = (lit - np.percentile(lit[region], 8)) / (np.ptp(lit[region]) + 1e-6)
            # A broad top-left to bottom-right fall-off across the whole figure.
            broad = ((w * 0.45 - xx) / w * 0.6 + (h * 0.3 - yy) / h * 0.5)
            value = np.clip(0.5 * lit + 0.35 + broad, 0, 1)
            band = np.clip((value * steps).astype(int) + self.tone, 0, steps - 1)
            # Where it touches another material, the edge pixel drops a band, like an inked line.
            other = solid & ~region
            touch = ndimage.binary_dilation(other, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & region
            band[touch & (yy > 0)] = np.maximum(band[touch & (yy > 0)] - 1, 0)
            colors = ramp(base, steps)
            for k in range(steps):
                out[region & (band == k)] = (*colors[k], 255)
        for (x, y), rgb in self.fixed.items():
            out[y, x] = (*rgb, 255)
        ring = ndimage.binary_dilation(solid, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
        out[ring] = (*outline, 255)
        return Image.fromarray(out, "RGBA")


# MARK: - 16-bit adventurer, Mana-like proportions (about 3 heads tall), 28 x 36

MANA_COLORS = dict(hair=(232, 160, 70), skin=(248, 196, 150), tunic=(70, 140, 210), vest=(196, 70, 60),
                   pants=(238, 226, 196), boots=(150, 86, 50), scarf=(236, 210, 90), hat=(90, 140, 70))


def mana_hero(hair="spiky", colors=None, lashes=False):
    c = dict(MANA_COLORS, **(colors or {}))
    s = Sprite(28, 38)
    s.material("hair", c["hair"], 4)
    s.material("skin", c["skin"], 4)
    s.material("tunic", c["tunic"], 4)
    s.material("vest", c["vest"], 4)
    s.material("pants", c["pants"], 4)
    s.material("boots", c["boots"], 4)
    s.material("hat", c["hat"], 4)
    s.material("belt", (110, 70, 44), 3)
    s.material("scarf", c["scarf"], 4)
    s.material("steel", (196, 206, 226), 4)
    s.material("wood", (140, 92, 56), 3)

    # Sword hanging from the right hand (viewer's left), behind the leg.
    s.line("steel", [(5, 22), (3, 33)], 2)
    s.px("wood", [(6, 20), (6, 21), (5, 21)])
    s.px("belt", [(4, 22), (7, 21)])
    # Legs in a relaxed stance, weight on the left leg.
    s.poly("pants", [(10, 26), (14, 26), (14, 31), (12, 32), (10, 32)])
    s.poly("pants", [(15, 26), (19, 26), (20, 31), (17, 32), (16, 31)])
    s.poly("boots", [(9, 31), (13, 31), (13, 35), (14, 36), (8, 36), (9, 34)])
    s.poly("boots", [(16, 31), (20, 31), (20, 34), (22, 36), (16, 36)])
    s.shade(1, [(10, 31), (16, 31), (11, 31), (17, 31)])
    # Tunic and open vest.
    s.poly("tunic", [(9, 17), (19, 17), (20, 26), (8, 26)])
    s.poly("vest", [(9, 17), (12, 17), (12, 26), (8, 26)])
    s.poly("vest", [(16, 17), (19, 17), (20, 26), (16, 26)])
    s.line("belt", [(8, 24), (20, 24)], 1)
    s.px("scarf", [(14, 24)])
    # Arms: right arm down holding the sword, left hand on the hip.
    s.poly("tunic", [(7, 17), (9, 17), (9, 21), (7, 21)])
    s.poly("skin", [(6, 21), (8, 21), (8, 23), (6, 23)])
    s.poly("tunic", [(19, 17), (21, 18), (22, 21), (20, 21)])
    s.poly("skin", [(20, 21), (22, 21), (21, 23), (19, 23)])
    # Scarf around the neck, a tail blowing behind.
    s.poly("scarf", [(10, 15), (18, 15), (18, 17), (10, 17)])
    s.poly("scarf", [(17, 15), (22, 14), (24, 16), (21, 18), (18, 17)])
    s.shade(-1, [(20, 17), (21, 17), (22, 16)])
    # Head: big, three quarters toward the viewer's right.
    s.ellipse("skin", (8, 4, 20, 16))
    mana_hair(s, hair)
    # Face: two eyes, a hint of nose and mouth.
    dark = (40, 24, 40)
    s.color(dark, [(12, 10), (12, 11), (17, 10), (17, 11)])
    s.color((255, 255, 255), [(12, 10), (17, 10)])
    s.color((60, 110, 190), [(12, 11), (17, 11)])
    s.color((40, 24, 40), [(11, 9), (12, 9), (17, 9), (18, 9)])
    if lashes:
        s.color(dark, [(10, 10), (19, 10)])
    s.color((214, 138, 112), [(15, 13)])
    s.color((176, 86, 86), [(14, 14), (15, 14)])
    s.shade(-1, [(9, 13), (10, 14), (19, 13), (18, 14), (11, 15), (17, 15)])
    return s


# MARK: - 32-bit wanderer, heroic proportions (about 6 heads tall), 44 x 72

WANDERER_COLORS = dict(hair=(70, 52, 60), skin=(234, 184, 146), coat=(52, 74, 140), lining=(150, 36, 54),
                       scarf=(186, 40, 56), pants=(96, 76, 72), boots=(122, 74, 46))


def wanderer(hair="swept", beard=False, colors=None, lashes=False):
    c = dict(WANDERER_COLORS, **(colors or {}))
    s = Sprite(46, 84)
    s.material("hair", c["hair"], 5)
    s.material("skin", c["skin"], 5)
    s.material("coat", c["coat"], 5)
    s.material("lining", c["lining"], 4)
    s.material("shirt", (230, 226, 214), 4)
    s.material("pants", c["pants"], 5)
    s.material("boots", c["boots"], 5)
    s.material("belt", (88, 56, 40), 4)
    s.material("gold", (236, 186, 74), 4)
    s.material("scarf", c["scarf"], 5)
    s.material("steel", (186, 200, 220), 5)
    s.material("grip", (110, 70, 44), 3)
    s.material("sleeve", c["coat"], 5)
    s.material("cuff", (150, 96, 60), 4)

    # Long coat tail behind, flowing to the right.
    s.poly("coat", [(17, 26), (30, 26), (36, 44), (42, 68), (37, 66), (33, 71), (29, 58), (19, 56)])
    s.shade_poly(-1, [(30, 30), (36, 44), (42, 68), (37, 66), (33, 71), (31, 56)])
    s.poly("lining", [(32, 48), (37, 50), (41, 66), (37, 64), (33, 68)])
    # Sword held low in the right hand (viewer's left), blade pointing down and out.
    s.line("steel", [(9, 45), (3, 76)], 2)
    s.line("steel", [(10, 45), (5, 72)], 1)
    s.line("gold", [(6, 43), (13, 45)], 1)
    s.line("grip", [(10, 39), (9, 43)], 2)
    s.px("gold", [(11, 38)])
    # Legs: long and tapering, weight on the back leg.
    s.poly("pants", [(17, 50), (23, 50), (22, 58), (20, 64), (19, 70), (15, 70), (16, 63), (16, 56)])
    s.poly("pants", [(24, 50), (29, 50), (29, 57), (30, 63), (32, 69), (28, 70), (26, 63), (25, 57)])
    s.shade_poly(-1, [(21, 51), (23, 50), (22, 58), (20, 64), (19, 68)])
    s.shade_poly(-1, [(28, 52), (29, 50), (29, 57), (30, 63), (31, 68)])
    s.shade(-1, [(18, 63), (19, 63), (27, 62), (28, 62)])
    # Tall boots with folded cuffs.
    s.poly("boots", [(15, 68), (19, 68), (19, 77), (21, 79), (21, 81), (12, 81), (13, 79), (15, 77)])
    s.poly("boots", [(27, 67), (31, 67), (31, 76), (34, 78), (36, 80), (36, 81), (27, 81), (27, 76)])
    s.poly("cuff", [(14, 66), (20, 66), (20, 68), (14, 68)])
    s.poly("cuff", [(26, 65), (32, 65), (32, 67), (26, 67)])
    s.shade(-1, [(18, 70), (18, 71), (18, 72), (30, 69), (30, 70), (30, 71)])
    s.shade(-2, [(19, 80), (20, 80), (21, 80), (33, 80), (34, 80), (35, 80)])
    # Coat body over a white shirt, open at the front.
    s.poly("coat", [(16, 25), (30, 25), (32, 36), (31, 50), (28, 56), (19, 56), (15, 50), (14, 36)])
    s.poly("shirt", [(21, 25), (26, 25), (25, 36), (23, 38), (21, 36)])
    s.poly("lining", [(19, 25), (21, 25), (21, 38), (19, 50), (18, 49)])
    s.poly("lining", [(26, 25), (28, 25), (29, 49), (27, 50), (25, 38)])
    s.shade_poly(-1, [(28, 28), (30, 26), (32, 36), (31, 50), (29, 49)])
    s.shade_poly(-1, [(16, 44), (18, 46), (19, 56), (15, 50)])
    s.shade(1, [(23, 27), (23, 28), (23, 29), (24, 27)])
    # Belt with a buckle and a pouch.
    s.poly("belt", [(15, 40), (31, 40), (31, 42), (15, 42)])
    s.poly("gold", [(22, 40), (24, 40), (24, 42), (22, 42)])
    s.poly("belt", [(28, 42), (31, 42), (31, 46), (28, 46)])
    s.px("gold", [(29, 43)])
    # Arms: right arm reaching down to the sword, left arm bent with the hand on the hip.
    s.poly("sleeve", [(13, 26), (17, 26), (16, 32), (14, 37), (10, 37), (11, 31)])
    s.poly("skin", [(9, 37), (12, 37), (13, 40), (12, 42), (9, 41)])
    s.shade(-1, [(9, 40), (10, 41), (11, 41)])
    s.poly("sleeve", [(30, 25), (34, 26), (36, 31), (35, 36), (32, 36), (33, 32), (31, 29)])
    s.poly("cuff", [(32, 35), (36, 34), (36, 36), (32, 37)])
    s.poly("skin", [(30, 37), (34, 37), (33, 40), (30, 40)])
    s.shade_poly(-1, [(33, 29), (36, 31), (35, 35), (33, 33)])
    # Shoulder guard on the sword arm.
    s.poly("steel", [(12, 24), (17, 24), (18, 27), (13, 29), (11, 27)])
    s.px("gold", [(14, 25), (15, 25)])
    # Scarf wrapped at the neck, ends blowing to the right.
    s.poly("scarf", [(18, 21), (27, 21), (28, 24), (24, 26), (19, 25)])
    s.poly("scarf", [(26, 22), (32, 20), (37, 22), (36, 24), (31, 24), (28, 25)])
    s.poly("scarf", [(33, 23), (39, 26), (38, 28), (34, 26)])
    s.shade_poly(-1, [(27, 23), (32, 22), (37, 23), (36, 24), (31, 24)])
    s.shade(1, [(19, 21), (20, 21), (21, 21), (22, 21)])
    # Neck.
    s.poly("skin", [(21, 18), (25, 18), (25, 21), (21, 21)])
    s.shade(-1, [(21, 20), (22, 20), (23, 20), (24, 20)])
    # Head, three quarters to the viewer's right; hair swept back with a long lock.
    s.poly("skin", [(19, 8), (27, 8), (28, 13), (27, 17), (24, 19), (21, 18), (19, 15), (18, 12)])
    wanderer_hair(s, hair)
    if beard:
        s.poly("hair", [(19, 13), (20, 16), (22, 18), (24, 19), (27, 17), (28, 14), (27, 15), (25, 17), (23, 17), (21, 16)])
        s.shade(1, [(22, 17), (23, 18), (24, 18)])
    # Face: the near eye bigger, the far one narrower, brows, nose shadow, mouth.
    ink = (34, 22, 36)
    s.color(ink, [(20, 11), (21, 11), (24, 11), (25, 11), (26, 11)])
    s.color(ink, [(21, 12), (25, 12), (26, 12)])
    s.color((250, 250, 255), [(24, 12)])
    s.color((70, 110, 170), [(25, 13), (21, 13)])
    s.color((196, 128, 100), [(27, 14), (27, 15)])
    if not beard:
        s.color((166, 82, 80), [(24, 16), (25, 16)])
    else:
        s.color((70, 40, 40), [(24, 16), (25, 16)])
    if lashes:
        s.color(ink, [(27, 11), (20, 12)])
    s.shade(-1, [(19, 13), (19, 14), (20, 15), (21, 16), (22, 17), (23, 18), (27, 16), (26, 17)])
    s.shade(1, [(22, 9), (23, 9), (24, 9), (25, 9), (23, 10), (24, 10)])
    return s


def wanderer_hair(s, style):
    if style == "swept":
        s.poly("hair", [(17, 7), (19, 3), (22, 1), (27, 2), (30, 5), (30, 9), (28, 9), (27, 7), (24, 8), (21, 7), (20, 9), (19, 12), (18, 15), (17, 13)])
        s.poly("hair", [(17, 9), (18, 15), (17, 21), (15, 18), (16, 12)])
        s.px("hair", [(28, 10), (29, 11), (31, 6)])
        s.shade_poly(1, [(19, 3), (22, 2), (26, 3), (24, 4), (21, 4)])
        s.shade(-1, [(17, 14), (17, 15), (17, 16), (16, 17), (18, 9), (18, 10)])
    elif style == "short":
        s.poly("hair", [(18, 9), (18, 5), (20, 2), (24, 1), (28, 2), (30, 5), (29, 8), (27, 7), (25, 8), (23, 6), (21, 8), (19, 11)])
        s.px("hair", [(19, 12), (19, 13), (28, 8)])
        s.shade_poly(1, [(20, 3), (24, 2), (27, 3), (24, 4)])
        s.shade(-1, [(19, 10), (19, 11), (20, 8)])
    elif style == "spiky":
        s.poly("hair", [(18, 9), (18, 5), (20, 2), (24, 1), (28, 2), (30, 5), (29, 8), (27, 7), (25, 8), (23, 6), (21, 8), (19, 11)])
        s.poly("hair", [(19, 4), (16, 1), (21, 2)])
        s.poly("hair", [(22, 2), (22, 0), (25, 1)])
        s.poly("hair", [(26, 2), (30, 0), (29, 3)])
        s.poly("hair", [(29, 4), (33, 4), (30, 7)])
        s.px("hair", [(19, 12), (19, 13)])
        s.shade_poly(1, [(20, 2), (24, 1), (27, 2), (24, 3)])
    elif style == "buzz":
        s.poly("hair", [(19, 9), (19, 5), (21, 3), (25, 2), (28, 3), (29, 6), (28, 8), (26, 7), (23, 7), (21, 8)])
        s.shade_poly(1, [(21, 4), (25, 3), (27, 4), (24, 5)])
    elif style == "ponytail":
        s.poly("hair", [(18, 10), (18, 5), (20, 2), (24, 1), (28, 2), (30, 5), (30, 9), (28, 8), (26, 6), (23, 7), (21, 7), (19, 11)])
        s.poly("hair", [(18, 6), (14, 8), (11, 14), (11, 22), (13, 26), (14, 20), (16, 14), (18, 10)])
        s.px("gold", [(16, 8), (17, 8), (16, 9)])
        s.px("hair", [(19, 12), (19, 13), (19, 14)])
        s.shade_poly(1, [(20, 2), (24, 1), (27, 2), (24, 3)])
        s.shade(-1, [(12, 20), (12, 21), (13, 22), (13, 23), (14, 16), (15, 14)])
    elif style == "curly":
        for x, y, r in [(19, 6, 3), (22, 3, 3), (26, 3, 3), (29, 6, 3), (18, 10, 2), (29, 9, 2), (24, 2, 2)]:
            s.ellipse("hair", (x - r, y - r, x + r, y + r))
        s.shade(1, [(21, 2), (22, 2), (25, 2), (26, 2), (18, 5), (28, 5)])
        s.shade(-1, [(18, 12), (30, 10), (20, 8), (27, 8)])


def mana_hair(s, style):
    if style == "spiky":
        s.poly("hair", [(7, 6), (9, 2), (13, 0), (18, 1), (21, 3), (22, 7), (21, 9), (19, 7), (17, 8), (15, 6), (13, 8), (11, 7), (9, 10), (8, 13), (6, 11)])
        s.px("hair", [(7, 12), (7, 13), (20, 9), (21, 10)])
        s.shade(-1, [(9, 9), (8, 10), (8, 11)])
        s.px("hair", [(12, 0), (15, 0), (19, 1), (22, 4), (6, 7), (5, 9)])
        s.shade(1, [(12, 2), (13, 2), (14, 2), (13, 3), (15, 3), (16, 2)])
    elif style == "short":
        s.poly("hair", [(8, 7), (9, 4), (12, 2), (17, 2), (20, 4), (21, 7), (20, 8), (18, 7), (15, 7), (12, 7), (10, 8), (9, 10), (8, 10)])
        s.px("hair", [(8, 11), (20, 9)])
        s.shade(1, [(12, 3), (13, 3), (14, 3), (15, 3)])
    elif style == "bob":
        s.poly("hair", [(7, 7), (9, 3), (13, 1), (18, 2), (21, 4), (22, 8), (22, 14), (20, 15), (20, 9), (18, 7), (14, 7), (11, 8), (9, 9), (8, 15), (6, 15), (6, 10)])
        s.shade(1, [(11, 2), (12, 2), (13, 2), (14, 3), (12, 3)])
        s.shade(-1, [(7, 13), (7, 14), (21, 13), (21, 14)])
    elif style == "hat":
        s.poly("hair", [(7, 8), (9, 6), (20, 6), (22, 8), (21, 10), (19, 8), (16, 8), (13, 9), (10, 8), (8, 11)])
        s.poly("hat", [(9, 6), (10, 1), (14, -1), (19, 0), (21, 3), (20, 6)])
        s.poly("hat", [(5, 6), (23, 6), (24, 7), (4, 7)])
        s.px("scarf", [(11, 4), (12, 4), (13, 4), (14, 4), (15, 4), (16, 4), (17, 4), (18, 4), (19, 4)])
        s.poly("hat", [(18, 1), (24, -1), (22, 2)])
    elif style == "ponytail":
        s.poly("hair", [(7, 7), (9, 3), (13, 1), (18, 2), (21, 4), (22, 8), (20, 8), (18, 6), (15, 7), (12, 7), (10, 8), (9, 10), (8, 12), (7, 11)])
        s.poly("hair", [(7, 6), (4, 8), (2, 13), (3, 17), (5, 14), (7, 10)])
        s.px("scarf", [(7, 6), (6, 7)])
        s.shade(1, [(11, 2), (12, 2), (13, 2)])


VARIANTS_16 = [
    ("Spiky", dict(hair="spiky")),
    ("Short", dict(hair="short", colors=dict(hair=(80, 52, 40), tunic=(90, 150, 90), vest=(120, 80, 50), scarf=(220, 80, 60)))),
    ("Bob", dict(hair="bob", lashes=True, colors=dict(hair=(60, 40, 60), tunic=(230, 120, 160), vest=(240, 230, 210), pants=(90, 90, 140), scarf=(120, 200, 220)))),
    ("Ranger hat", dict(hair="hat", colors=dict(hair=(200, 120, 60), tunic=(200, 170, 110), vest=(90, 130, 70), scarf=(200, 60, 50)))),
    ("Ponytail", dict(hair="ponytail", lashes=True, colors=dict(hair=(230, 210, 140), skin=(222, 168, 126), tunic=(70, 70, 120), vest=(160, 40, 60), scarf=(240, 200, 80)))),
]

VARIANTS_32 = [
    ("Swept", dict(hair="swept")),
    ("Short", dict(hair="short", colors=dict(hair=(150, 92, 52), coat=(60, 110, 70), lining=(190, 150, 80), scarf=(200, 180, 90)))),
    ("Spiky", dict(hair="spiky", colors=dict(hair=(236, 200, 110), coat=(150, 40, 50), lining=(40, 40, 60), scarf=(230, 230, 236), pants=(60, 56, 70)))),
    ("Buzz + beard", dict(hair="buzz", beard=True, colors=dict(hair=(60, 44, 40), skin=(170, 112, 78), coat=(90, 80, 70), lining=(60, 110, 140), scarf=(60, 110, 140)))),
    ("Ponytail", dict(hair="ponytail", lashes=True, colors=dict(hair=(186, 70, 46), coat=(40, 40, 52), lining=(200, 160, 70), scarf=(90, 50, 120), pants=(70, 60, 80)))),
    ("Curly", dict(hair="curly", colors=dict(hair=(40, 30, 34), skin=(130, 86, 60), coat=(220, 214, 196), lining=(70, 120, 180), scarf=(70, 120, 180), pants=(70, 80, 110)))),
]


def variants_sheet():
    pad = 24
    zoom16, zoom32 = 6, 4
    s16 = [(n, mana_hero(**kw).render()) for n, kw in VARIANTS_16]
    s32 = [(n, wanderer(**kw).render()) for n, kw in VARIANTS_32]
    row1 = sum(i.width * zoom16 + pad for _, i in s16) + pad
    row2 = sum(i.width * zoom32 + pad for _, i in s32) + pad
    width = max(row1, row2)
    h1 = 38 * zoom16
    h2 = 84 * zoom32
    out = Image.new("RGBA", (width, h1 + h2 + 140), (255, 255, 255, 255))
    draw = ImageDraw.Draw(out)
    draw.text((pad, 8), "16-BIT  ADVENTURER  (28 x 38 px)", fill=(30, 30, 40))
    x = pad
    for name, img in s16:
        out.alpha_composite(img.resize((img.width * zoom16, img.height * zoom16), Image.NEAREST), (x, 40))
        draw.text((x, 44 + h1), name, fill=(110, 110, 130))
        x += img.width * zoom16 + pad
    y = 80 + h1
    draw.text((pad, y), "32-BIT  WANDERER  (46 x 84 px)", fill=(30, 30, 40))
    x = pad
    for name, img in s32:
        out.alpha_composite(img.resize((img.width * zoom32, img.height * zoom32), Image.NEAREST), (x, y + 24))
        draw.text((x, y + 28 + h2), name, fill=(110, 110, 130))
        x += img.width * zoom32 + pad
    return out


def present(sprites, zoom=8):
    """White background, the sprite at game size and zoomed side by side."""
    pad = 30
    tiles = []
    for name, note, sprite in sprites:
        img = sprite.render()
        tiles.append((name, note, img))
    width = sum(img.width * zoom + img.width * 3 + pad * 3 for _, _, img in tiles) + pad
    height = max(img.height * zoom for _, _, img in tiles) + 90
    out = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    draw = ImageDraw.Draw(out)
    x = pad
    for name, note, img in tiles:
        draw.text((x, 12), name, fill=(30, 30, 40))
        draw.text((x, 28), note, fill=(110, 110, 130))
        big = img.resize((img.width * zoom, img.height * zoom), Image.NEAREST)
        out.alpha_composite(big, (x, 60))
        small = img.resize((img.width * 3, img.height * 3), Image.NEAREST)
        out.alpha_composite(small, (x + big.width + pad, 60 + big.height - small.height))
        x += big.width + small.width + pad * 3
    return out


if __name__ == "__main__" and False:
    present([
        ("16-BIT  ADVENTURER", "28 x 38 px", mana_hero()),
        ("32-BIT  WANDERER", "46 x 84 px", wanderer()),
    ]).save("/tmp/hero_concepts.png")


if __name__ == "__main__":
    variants_sheet().save("/tmp/hero_variants.png")
