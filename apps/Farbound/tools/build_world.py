"""World props (trees, plants, rocks, ores, item icons) in the same cluster-shaded style as the 32-bit hero.

Everything is drawn at twice the old pixel density and saved as name@2x.png, so the game keeps the
same sizes in points while showing twice the detail. Shapes are built from clumps, each its own
material, so every clump gets its own light, inner line and outline, the way 32-bit RPG trees and
rocks are painted. Every sprite keeps at least two empty pixels round its edge.

python3 tools/build_world.py            -> Resources/*@2x.png
python3 tools/build_world.py --preview  -> /tmp/world_preview.png (white background)
"""
import math
import os
import sys

import numpy as np
from PIL import Image

from hero_concepts import Sprite

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "Resources")


class Painter:
    """A Sprite with numbered materials, so each clump is lit and outlined on its own."""

    def __init__(self, w, h, seed):
        self.s = Sprite(w, h)
        self.rng = np.random.default_rng(seed)
        self.n = 0

    def mat(self, color, steps=5):
        self.n += 1
        key = f"m{self.n}"
        self.s.material(key, tuple(int(c) for c in color), steps)
        return key

    def clump(self, color, cx, cy, rx, ry, jag=1.2, steps=5, leafy=True):
        """A rounded clump with a ragged edge (leaves) or a lumpy one (stone)."""
        k = self.mat(color, steps)
        pts = []
        n = max(10, int((rx + ry) * 1.6))
        phase = self.rng.uniform(0, 6.28)
        for i in range(n):
            a = i / n * 2 * math.pi
            wob = 1 + (0.13 * math.sin(a * 3 + phase) if not leafy else 0)
            r = wob + (self.rng.uniform(-jag, jag) / max(rx, 1) if leafy and i % 2 else 0)
            pts.append((cx + math.cos(a) * rx * r, cy + math.sin(a) * ry * r))
        self.s.poly(k, pts)
        return k

    def poly(self, color, pts, steps=5):
        k = self.mat(color, steps)
        self.s.poly(k, pts)
        return k

    def texture(self, key, density, offset, region=None):
        """Scattered tone pixels inside one material: leaf glints, grain or pits."""
        idx = self.s.index[key]
        ys, xs = np.nonzero(self.s.mat == idx)
        for x, y in zip(xs, ys):
            if self.rng.random() < density:
                self.s.tone[y, x] += offset

    def strokes(self, key, count, length, offset, angle=(-0.6, 0.6)):
        """Short dark or light strokes inside a material (bark lines, wood grain, cracks)."""
        idx = self.s.index[key]
        ys, xs = np.nonzero(self.s.mat == idx)
        if not len(xs):
            return
        for _ in range(count):
            i = self.rng.integers(len(xs))
            x, y = float(xs[i]), float(ys[i])
            a = self.rng.uniform(*angle) + math.pi / 2
            for t in range(length):
                px, py = int(round(x + math.cos(a) * t * 0.5)), int(round(y + math.sin(a) * t))
                if 0 <= px < self.s.w and 0 <= py < self.s.h and self.s.mat[py, px] == idx:
                    self.s.tone[py, px] += offset

    def render(self):
        return self.s.render()


def ground_shadow(p, cx, cy, rx, ry):
    """A soft dark ellipse under the prop, drawn later as see-through pixels."""
    p.shadow = (cx, cy, rx, ry)


def finish(p):
    img = p.render()
    if getattr(p, "shadow", None):
        cx, cy, rx, ry = p.shadow
        a = np.array(img)
        yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
        inside = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
        empty = a[..., 3] == 0
        a[inside & empty] = (30, 40, 40, 70)
        img = Image.fromarray(a)
    return img


# MARK: - Trees

def trunk(p, cx, base, top, w_base, w_top, color=(120, 80, 54), lean=0.0):
    pts = [(cx - w_base / 2 - 3, base), (cx - w_base / 2, base - 3), (cx - w_top / 2 + lean, top),
           (cx + w_top / 2 + lean, top), (cx + w_base / 2, base - 3), (cx + w_base / 2 + 3, base),
           (cx + 1, base - 1), (cx - 1, base - 1)]
    k = p.poly(color, pts)
    p.strokes(k, 14, 7, -1, angle=(-0.15, 0.15))
    p.texture(k, 0.06, 1)
    return k


def oak(seed=1, leaf=(84, 150, 62), blossom=None):
    W, H = 88, 108
    p = Painter(W, H, seed)
    ground_shadow(p, 44, 101, 26, 5)
    trunk(p, 44, 103, 52, 14, 9)
    # Two branches into the crown.
    p.poly((120, 80, 54), [(42, 64), (30, 50), (33, 48), (45, 60)])
    p.poly((120, 80, 54), [(46, 62), (60, 48), (62, 51), (48, 66)])
    # Crown: back clumps darker, front clumps lighter; each its own light.
    dark = tuple(int(c * 0.8) for c in leaf)
    clumps = [(dark, 26, 44, 17, 14), (dark, 62, 44, 17, 14), (dark, 44, 26, 18, 15),
              (leaf, 22, 56, 14, 11), (leaf, 66, 56, 14, 11), (leaf, 44, 58, 18, 12),
              (leaf, 32, 30, 15, 13), (leaf, 58, 30, 15, 13), (leaf, 44, 14, 13, 10)]
    for color, x, y, rx, ry in clumps:
        k = p.clump(color, x, y, rx, ry, jag=2.2)
        p.texture(k, 0.08, 1)
        p.texture(k, 0.05, -1)
        if blossom:
            dots = p.rng.integers(0, 2 * rx, 9), p.rng.integers(0, 2 * ry, 9)
            for dx, dy in zip(*dots):
                x0, y0 = int(x - rx + dx), int(y - ry + dy)
                if p.s.mat[y0, x0] == p.s.index[k]:
                    p.s.color(blossom, [(x0, y0)])
                    p.s.color(tuple(min(255, c + 30) for c in blossom), [(x0, y0 - 1)] if p.s.mat[y0 - 1, x0] == p.s.index[k] else [])
    return finish(p)


def cherry(seed=2):
    return oak(seed, leaf=(232, 150, 182), blossom=(255, 236, 244))


def pine(seed=3, needles=(52, 120, 84), snow=False):
    W, H = 80, 116
    p = Painter(W, H, seed)
    ground_shadow(p, 40, 109, 22, 5)
    trunk(p, 40, 111, 80, 10, 7, color=(110, 72, 52))
    # Tiers from the bottom up, each a ragged triangle wider at the bottom.
    tiers = [(92, 34, 22), (74, 29, 20), (57, 24, 18), (41, 18, 16), (27, 12, 14)]
    for i, (bottom, half, height) in enumerate(tiers):
        color = tuple(int(c * (0.86 + 0.04 * i)) for c in needles)
        pts = [(40, bottom - height - 6)]
        teeth = 7
        for t in range(teeth + 1):
            x = 40 + half - 2 * half * t / teeth
            y = bottom + (3 if t % 2 == 0 else -1) + p.rng.uniform(-1, 1)
            pts.append((x, y))
        k = p.poly(color, [(40 + half * 0.15, bottom - height - 4)] + pts[1:] + [(40 - half * 0.15, bottom - height - 4)] + [pts[0]])
        p.strokes(k, 16, 4, 1, angle=(0.5, 0.9))
        p.texture(k, 0.05, -1)
        if snow:
            s = p.mat((236, 244, 250), 4)
            for t in range(teeth):
                x0 = 40 + half - 2 * half * (t + 0.5) / teeth
                p.s.ellipse(s, (x0 - 3, bottom - 5, x0 + 3, bottom - 1))
            p.s.poly(s, [(40, bottom - height - 7), (40 + half * 0.35, bottom - height + 2), (40 - half * 0.35, bottom - height + 2)])
    return finish(p)


def snow_pine(seed=4):
    return pine(seed, needles=(56, 104, 96), snow=True)


def palm(seed=5):
    W, H = 92, 112
    p = Painter(W, H, seed)
    ground_shadow(p, 46, 105, 22, 5)
    # A curved, ringed trunk.
    k = p.mat((170, 122, 80))
    pts_l, pts_r = [], []
    for i in range(11):
        t = i / 10
        x = 46 + math.sin(t * 1.6) * 10
        y = 106 - t * 66
        w = 6 - t * 2.4
        pts_l.append((x - w, y))
        pts_r.append((x + w, y))
    p.s.poly(k, pts_l + pts_r[::-1])
    for i in range(1, 11):
        t = i / 10
        x = 46 + math.sin(t * 1.6) * 10
        y = int(106 - t * 66)
        for dx in range(-6, 7):
            xx = int(x + dx)
            if 0 <= xx < W and p.s.mat[y, xx] == p.s.index[k]:
                p.s.tone[y, xx] -= 1
    top = (46 + math.sin(1.6) * 10, 40)
    # Coconuts.
    for dx in (-4, 2, 6):
        p.clump((110, 70, 44), top[0] + dx, top[1] + 5, 3.4, 3.4, leafy=False)
    # Fronds: long curved leaves with notched edges, each its own material.
    for i, angle in enumerate([-2.9, -2.3, -1.7, -1.2, -0.5, 0.1, 0.7, -1.45]):
        color = (72, 150, 70) if i % 2 else (88, 170, 76)
        kk = p.mat(color)
        length = 34 if i < 7 else 22
        upper, lower = [], []
        for s in range(13):
            t = s / 12
            x = top[0] + math.cos(angle) * length * t
            y = top[1] + math.sin(angle) * length * t + (t ** 2) * 18 * (1 if abs(angle + 1.5) > 0.5 else 0.3)
            width = 5.5 * math.sin(math.pi * min(t * 1.2, 1)) * (0.7 if s % 2 else 1.0)
            nx, ny = -math.sin(angle), math.cos(angle)
            upper.append((x + nx * width, y + ny * width))
            lower.append((x - nx * width * 0.6, y - ny * width * 0.6))
        p.s.poly(kk, upper + lower[::-1])
        p.strokes(kk, 4, 6, 1)
    return finish(p)


# MARK: - Plants

def bush(seed=6, leaf=(78, 146, 64), berries=(214, 52, 66)):
    W, H = 48, 40
    p = Painter(W, H, seed)
    ground_shadow(p, 24, 35, 18, 4)
    for color, x, y, rx, ry in [(tuple(int(c * .82) for c in leaf), 16, 20, 11, 10), (tuple(int(c * .82) for c in leaf), 32, 20, 11, 10),
                                (leaf, 24, 14, 11, 9), (leaf, 13, 27, 10, 7), (leaf, 35, 27, 10, 7), (leaf, 24, 27, 11, 8)]:
        k = p.clump(color, x, y, rx, ry, jag=1.8)
        p.texture(k, 0.07, 1)
    if berries:
        for x, y in [(15, 22), (27, 13), (33, 25), (21, 29), (38, 19), (10, 28)]:
            p.s.color(berries, [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)])
            p.s.color((255, 200, 200), [(x, y)])
            p.s.color(tuple(int(c * 0.6) for c in berries), [(x + 1, y + 1)])
    return finish(p)


def cactus(seed=7):
    W, H = 48, 72
    p = Painter(W, H, seed)
    ground_shadow(p, 24, 67, 14, 4)
    green = (96, 160, 86)
    body = p.poly(green, [(17, 68), (16, 18), (18, 10), (24, 7), (30, 10), (32, 18), (31, 68)])
    arm1 = p.poly(tuple(int(c * .9) for c in green), [(17, 44), (8, 42), (6, 38), (6, 22), (8, 19), (12, 19), (13, 22), (13, 36), (17, 37)])
    arm2 = p.poly(tuple(int(c * .9) for c in green), [(31, 36), (38, 34), (39, 30), (39, 16), (41, 13), (44, 14), (45, 18), (45, 34), (42, 40), (31, 42)])
    for k in (body, arm1, arm2):
        idx = p.s.index[k]
        ys, xs = np.nonzero(p.s.mat == idx)
        for x, y in zip(xs, ys):
            if x % 4 == 0:
                p.s.tone[y, x] -= 1          # ribs
            if x % 4 == 2 and y % 5 == 0:
                p.s.color((246, 236, 200), [(x, y)])    # spines
    flower = p.mat((236, 96, 130), 4)
    p.s.ellipse(flower, (21, 3, 28, 9))
    return finish(p)


def flowers(seed=8):
    W, H = 44, 32
    p = Painter(W, H, seed)
    stem = p.mat((70, 136, 60), 4)
    heads = [(9, 12, (236, 90, 110)), (21, 7, (250, 210, 80)), (33, 13, (150, 120, 230)), (15, 20, (250, 246, 240)), (29, 21, (236, 120, 70))]
    for x, y, _ in heads:
        p.s.line(stem, [(x, y), (x + (1 if x < 22 else -1), 29)], width=2)
    leaves = p.mat((84, 156, 66), 4)
    for x in (8, 18, 27, 36):
        p.s.ellipse(leaves, (x - 4, 24, x + 4, 29))
    for x, y, color in heads:
        k = p.mat(color, 4)
        for dx, dy in [(-3, 0), (3, 0), (0, -3), (0, 3)]:
            p.s.ellipse(k, (x + dx - 2.4, y + dy - 2.4, x + dx + 2.4, y + dy + 2.4))
        p.s.color((250, 220, 90) if color[0] != 250 or color[1] != 210 else (200, 120, 40), [(x, y), (x - 1, y), (x, y - 1), (x - 1, y - 1)])
    return finish(p)


def mushrooms(seed=9):
    W, H = 44, 40
    p = Painter(W, H, seed)
    ground_shadow(p, 22, 35, 16, 3)
    for x, y, r, cap in [(14, 22, 9, (206, 60, 56)), (31, 25, 7, (220, 120, 60)), (24, 30, 4.5, (206, 60, 56))]:
        stalk = p.mat((238, 226, 204), 4)
        p.s.poly(stalk, [(x - r * 0.35, y), (x + r * 0.35, y), (x + r * 0.45, y + r * 1.25), (x - r * 0.45, y + r * 1.25)])
        k = p.mat(cap, 5)
        p.s.poly(k, [(x - r, y + 1)] + [(x + math.cos(a) * r, y - math.sin(a) * r * 0.85) for a in np.linspace(math.pi, 0, 14)] + [(x + r, y + 1)])
        for dx, dy in [(-r * 0.45, -r * 0.35), (r * 0.35, -r * 0.5), (r * 0.6, -r * 0.05), (-r * 0.05, -r * 0.65)]:
            xx, yy = int(x + dx), int(y + dy)
            p.s.color((252, 244, 230), [(xx, yy), (xx + 1, yy), (xx, yy + 1)] if r > 6 else [(xx, yy)])
    return finish(p)


# MARK: - Rocks and ores

def boulder(p, cx, base, w, h, color, pieces=4):
    """A rock made of a few faceted chunks: a big one, smaller ones leaning on it."""
    keys = []
    rng = p.rng
    for i in range(pieces):
        f = 1.0 if i == 0 else rng.uniform(0.45, 0.7)
        x = cx + (0 if i == 0 else rng.uniform(-w * 0.32, w * 0.32))
        bw, bh = w * f * 0.5, h * f * 0.5
        y = base - bh
        tint = tuple(int(c * (1.0 if i == 0 else rng.uniform(0.88, 1.06))) for c in color)
        n = 7
        pts = []
        for j in range(n):
            a = j / n * 2 * math.pi + rng.uniform(-0.2, 0.2)
            r = rng.uniform(0.85, 1.05)
            yy = y + math.sin(a) * bh * r
            pts.append((x + math.cos(a) * bw * r, min(yy, base)))
        k = p.poly(tint, pts)
        p.texture(k, 0.05, -1)
        p.strokes(k, 2, 5, -1)
        keys.append(k)
    return keys


def rock(seed=10, color=(150, 146, 156), size=(60, 48), cap=None):
    W, H = size
    p = Painter(W, H, seed)
    ground_shadow(p, W / 2, H - 5, W * 0.4, 4)
    keys = boulder(p, W / 2, H - 4, W - 10, H - 10, color, pieces=4 if W > 40 else 3)
    if cap:
        top = p.mat(cap, 4)
        main = p.s.mat == p.s.index[keys[0]]
        ys, xs = np.nonzero(main)
        y0 = ys.min()
        for x, y in zip(xs, ys):
            if y < y0 + 4 + (x % 3 == 0) and (p.s.mat[y, x] == p.s.index[keys[0]]):
                p.s.mat[y, x] = p.s.index[top]
    return finish(p)


ORES = dict(
    coal=dict(rock=(120, 112, 116)),
    copper=dict(rock=(150, 136, 124)),
    bronze=dict(rock=(156, 140, 112)),
    iron=dict(rock=(142, 140, 150)),
    gold=dict(rock=(126, 118, 128)),
    diamond=dict(rock=(110, 116, 140)),
)


def crystal(p, x, base, w, h, color, tilt=0.0, steps=5):
    """A six-sided crystal: a column with a pointed tip, the lit face and the dark face split."""
    k_light = p.mat(color, steps)
    k_dark = p.mat(tuple(int(c * 0.78) for c in color), steps)
    tip = (x + tilt * h, base - h)
    left = [(x - w / 2, base), (x - w / 2 + tilt * h * 0.75, base - h * 0.75), tip, (x + tilt * h * 0.75, base - h * 0.75), (x, base)]
    right = [(x, base), (x + tilt * h * 0.75, base - h * 0.75), tip, (x + w / 2 + tilt * h * 0.75, base - h * 0.75), (x + w / 2, base)]
    p.s.poly(k_light, left)
    p.s.poly(k_dark, right)
    # A glint up the lit edge.
    for t in np.linspace(0.15, 0.7, 6):
        gx, gy = int(round(x - w / 4 + tilt * h * t)), int(round(base - h * t))
        p.s.color(tuple(min(255, c + 90) for c in color), [(gx, gy)])
    return k_light, k_dark


def ore(name, seed=20):
    W, H = 60, 48
    p = Painter(W, H, seed)
    ground_shadow(p, W / 2, H - 5, W * 0.4, 4)
    spec = ORES[name]
    keys = boulder(p, W / 2, H - 4, W - 12, H - 16, spec["rock"], pieces=3)
    rng = p.rng
    main = p.s.mat == p.s.index[keys[0]]
    ys, xs = np.nonzero(main)
    if name == "coal":
        # Glossy black seams of coal breaking out of the rock in blocky lumps.
        for cx, cy, r in [(24, 30, 6), (36, 26, 5), (30, 36, 4), (40, 34, 4), (18, 37, 3.5)]:
            k = p.clump((44, 40, 50), cx, cy, r, r * 0.8, leafy=False, steps=4)
            p.s.color((150, 150, 170), [(int(cx - r * 0.4), int(cy - r * 0.4))])
            p.s.color((96, 96, 116), [(int(cx - r * 0.4) + 1, int(cy - r * 0.4))])
    elif name == "copper":
        # Orange copper nuggets with blue-green verdigris crust.
        for cx, cy, r in [(22, 28, 5), (34, 24, 6), (40, 34, 4.5), (27, 37, 4)]:
            p.clump((214, 120, 64), cx, cy, r, r * 0.85, leafy=False)
            p.s.color((120, 200, 170), [(int(cx + r * 0.3), int(cy + r * 0.2)), (int(cx + r * 0.3) + 1, int(cy + r * 0.2))])
            p.s.color((255, 196, 140), [(int(cx - r * 0.4), int(cy - r * 0.4))])
    elif name == "bronze":
        # Tin-bronze: dull golden-brown plates in layers.
        for cx, cy, w, h in [(20, 30, 12, 5), (34, 25, 14, 5), (28, 36, 14, 4)]:
            k = p.poly((186, 146, 80), [(cx - w / 2, cy), (cx - w / 2 + 2, cy - h), (cx + w / 2, cy - h + 1), (cx + w / 2 - 2, cy + 1)])
            p.strokes(k, 3, 3, 1, angle=(1.4, 1.6))
    elif name == "iron":
        # Rust-red iron veins running through grey stone.
        k = p.mat((150, 74, 56), 4)
        for path in [[(14, 30), (22, 27), (28, 31), (38, 25), (46, 29)], [(20, 38), (28, 34), (36, 38), (42, 35)]]:
            p.s.line(k, path, width=3)
        for x, y in [(22, 27), (38, 25), (28, 34)]:
            p.s.color((210, 200, 210), [(x, y - 1)])
    elif name == "gold":
        # Bright gold nuggets and flakes, with strong shine.
        for cx, cy, r in [(26, 28, 5.5), (37, 32, 4.5), (20, 36, 3.5), (32, 22, 3.5)]:
            p.clump((246, 196, 64), cx, cy, r, r * 0.8, leafy=False)
            p.s.color((255, 252, 220), [(int(cx - r * 0.4), int(cy - r * 0.4)), (int(cx - r * 0.4) + 1, int(cy - r * 0.4))])
        for x, y in [(15, 30), (44, 27), (40, 39)]:
            p.s.color((255, 236, 140), [(x, y)])
    elif name == "diamond":
        # Pale blue crystals growing out of the rock.
        for x, base, w, h, tilt in [(30, 34, 8, 22, 0.0), (21, 36, 6, 15, -0.25), (39, 36, 6, 16, 0.25), (26, 40, 4, 9, -0.4), (36, 41, 4, 8, 0.4)]:
            crystal(p, x, base, w, h, (130, 220, 250))
    return finish(p)


# MARK: - Item icons (24 x 24)

def icon(draw, seed=30):
    p = Painter(24, 24, seed)
    draw(p)
    return finish(p)


def icon_ore(name):
    def draw(p):
        if name == "diamond":
            crystal(p, 12, 20, 10, 16, (130, 220, 250))
        elif name == "coal":
            p.clump((50, 46, 56), 12, 13, 8, 7, leafy=False, steps=4)
            p.s.color((160, 160, 180), [(9, 9), (10, 9)])
        elif name == "iron":
            k = p.poly((160, 160, 172), [(4, 16), (8, 8), (20, 8), (16, 16)])
            p.s.color((230, 230, 240), [(9, 9), (10, 9), (11, 9)])
        else:
            color = dict(copper=(214, 120, 64), bronze=(186, 146, 80), gold=(246, 196, 64))[name]
            p.poly(color, [(4, 16), (8, 8), (20, 8), (16, 16)])
            p.poly(tuple(int(c * 0.8) for c in color), [(4, 16), (16, 16), (16, 19), (4, 19)])
            p.s.color(tuple(min(255, c + 70) for c in color), [(9, 9), (10, 9), (11, 9)])
    return icon(draw)


def icon_stone():
    def draw(p):
        boulder(p, 12, 20, 18, 16, (150, 146, 156), pieces=2)
    return icon(draw, 31)


def icon_wood():
    def draw(p):
        for y, x in [(15, 3), (9, 5)]:
            k = p.poly((150, 98, 58), [(x, y), (x + 13, y - 2), (x + 14, y + 4), (x + 1, y + 6)])
            p.strokes(k, 3, 3, -1, angle=(1.3, 1.6))
            end = p.mat((222, 182, 120), 4)
            p.s.ellipse(end, (x + 11, y - 2, x + 16, y + 5))
    return icon(draw, 32)


def icon_berry():
    def draw(p):
        leaf = p.mat((80, 150, 64), 4)
        p.s.poly(leaf, [(12, 6), (17, 3), (15, 8)])
        for x, y in [(8, 11), (15, 12), (11, 16)]:
            p.clump((210, 50, 70), x, y, 4, 4, leafy=False)
            p.s.color((255, 200, 210), [(x - 1, y - 2)])
    return icon(draw, 33)


def icon_fruit():
    def draw(p):
        p.clump((236, 110, 70), 12, 14, 7, 7, leafy=False)
        stem = p.mat((110, 70, 40), 3)
        p.s.line(stem, [(12, 7), (13, 4)], width=1)
        leaf = p.mat((84, 156, 66), 4)
        p.s.poly(leaf, [(13, 6), (18, 4), (16, 8)])
        p.s.color((255, 220, 180), [(9, 11), (10, 11)])
    return icon(draw, 34)


def icon_flower():
    def draw(p):
        stem = p.mat((70, 136, 60), 4)
        p.s.line(stem, [(12, 12), (12, 21)], width=2)
        k = p.mat((236, 100, 140), 4)
        for dx, dy in [(-4, 0), (4, 0), (0, -4), (0, 4)]:
            p.s.ellipse(k, (12 + dx - 3, 10 + dy - 3, 12 + dx + 3, 10 + dy + 3))
        p.s.color((250, 220, 90), [(11, 9), (12, 9), (11, 10), (12, 10)])
    return icon(draw, 35)


def icon_mushroom():
    def draw(p):
        stalk = p.mat((238, 226, 204), 4)
        p.s.poly(stalk, [(10, 12), (14, 12), (15, 20), (9, 20)])
        k = p.mat((206, 60, 56), 5)
        p.s.poly(k, [(3, 13)] + [(12 + math.cos(a) * 9, 13 - math.sin(a) * 8) for a in np.linspace(math.pi, 0, 12)] + [(21, 13)])
        p.s.color((252, 244, 230), [(8, 8), (9, 8), (15, 7), (16, 10)])
    return icon(draw, 36)


def icon_goo():
    def draw(p):
        p.clump((120, 210, 120), 12, 15, 8, 6, leafy=False)
        p.s.color((230, 255, 230), [(9, 12), (10, 12), (9, 13)])
    return icon(draw, 37)


def icon_coin():
    def draw(p):
        k = p.mat((246, 196, 64), 5)
        p.s.ellipse(k, (4, 4, 20, 20))
        inner = p.mat((220, 160, 50), 4)
        p.s.ellipse(inner, (8, 8, 16, 16))
        p.s.color((255, 250, 210), [(7, 7), (8, 6), (6, 8)])
    return icon(draw, 38)


def icon_potion():
    def draw(p):
        glass = p.mat((200, 220, 240), 4)
        p.s.ellipse(glass, (4, 8, 20, 22))
        p.s.poly(glass, [(9, 4), (15, 4), (15, 10), (9, 10)])
        liquid = p.mat((220, 50, 80), 5)
        p.s.ellipse(liquid, (6, 12, 18, 21))
        cork = p.mat((170, 110, 60), 3)
        p.s.poly(cork, [(9, 2), (15, 2), (15, 5), (9, 5)])
        p.s.color((255, 255, 255), [(8, 13), (8, 14), (9, 12)])
    return icon(draw, 39)


ICONS = dict(coal=lambda: icon_ore("coal"), copper=lambda: icon_ore("copper"), bronze=lambda: icon_ore("bronze"),
             iron=lambda: icon_ore("iron"), gold=lambda: icon_ore("gold"), diamond=lambda: icon_ore("diamond"),
             stone=icon_stone, wood=icon_wood, berry=icon_berry, fruit=icon_fruit, flower=icon_flower,
             mushroom=icon_mushroom, goo=icon_goo, coin=icon_coin, potion=icon_potion)


def props():
    out = {
        "res_oak": oak(), "res_cherry": cherry(), "res_pine": pine(), "res_snow_pine": snow_pine(), "res_palm": palm(),
        "res_bush": bush(), "res_cactus": cactus(), "res_flowers": flowers(), "res_mushrooms": mushrooms(),
        "res_rock": rock(10), "res_rock_small": rock(11, size=(36, 28)),
        "res_rock_sand": rock(12, color=(206, 170, 120)), "res_rock_sand_small": rock(13, color=(206, 170, 120), size=(36, 28)),
        "res_rock_snow": rock(14, color=(150, 156, 176), cap=(240, 246, 252)),
        "res_rock_snow_small": rock(15, color=(150, 156, 176), size=(36, 28), cap=(240, 246, 252)),
    }
    for name in ORES:
        out["res_ore_" + name] = ore(name)
    for name, fn in ICONS.items():
        out["item_" + name] = fn()
    return out


def preview(images, zoom=3):
    items = list(images.items())
    cols = 8
    cw, ch = 96, 120
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cw * zoom, rows * ch * zoom), (255, 255, 255, 255))
    for i, (_, img) in enumerate(items):
        big = img.resize((img.width * zoom, img.height * zoom), Image.NEAREST)
        x = (i % cols) * cw * zoom + (cw * zoom - big.width) // 2
        y = (i // cols) * ch * zoom + (ch * zoom - big.height)
        sheet.alpha_composite(big, (x, y))
    sheet.save("/tmp/world_preview.png")


def main():
    images = props()
    if "--preview" in sys.argv:
        preview(images)
        return
    for name, img in images.items():
        old = os.path.join(RES, name + ".png")
        if os.path.exists(old):
            os.remove(old)
        img.save(os.path.join(RES, name + "@2x.png"))


if __name__ == "__main__":
    main()
