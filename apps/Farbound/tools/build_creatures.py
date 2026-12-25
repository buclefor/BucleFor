"""Enemies and the merchant in the 16-bit cluster-shaded style of the hero, with 12-frame animations.

Enemies face right and keep 4 empty pixels round every frame (the game flips them to face left).
The merchant is the hero's own skeleton and wardrobe in a fixed look, breathing, facing the viewer.

python3 tools/build_creatures.py            -> Resources/enemy_*.png, Resources/merchant.png
python3 tools/build_creatures.py --preview  -> /tmp/creatures_preview.png (white background)
"""
import math
import os
import sys

import numpy as np
from PIL import Image

from hero_concepts import Sprite

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Resources")
FRAMES = 12
PAD = 4
INK = (34, 22, 36)


class PaddedSprite(Sprite):
    """A Sprite with PAD empty pixels on every side, so the outline round a shape that reaches the edge of
    the drawing area is never clipped. Coordinates stay those of the inner area."""

    def __init__(self, w, h):
        super().__init__(w + 2 * PAD, h + 2 * PAD)

    @staticmethod
    def _shift(pts):
        return [(x + PAD, y + PAD) for x, y in pts]

    def poly(self, name, pts):
        super().poly(name, self._shift(pts))

    def line(self, name, pts, width=1):
        super().line(name, self._shift(pts), width)

    def ellipse(self, name, box):
        x0, y0, x1, y1 = box
        super().ellipse(name, (x0 + PAD, y0 + PAD, x1 + PAD, y1 + PAD))

    def px(self, name, points):
        super().px(name, self._shift(points))

    def shade(self, offset, points):
        super().shade(offset, self._shift(points))

    def color(self, rgb, points):
        super().color(rgb, self._shift(points))


class Painter:
    def __init__(self, w, h):
        self.s = PaddedSprite(w, h)
        self.n = 0

    def mat(self, color, steps=5):
        self.n += 1
        key = f"m{self.n}"
        self.s.material(key, tuple(int(c) for c in color), steps)
        return key

    def ellipse(self, color, cx, cy, rx, ry, steps=5):
        k = self.mat(color, steps)
        self.s.ellipse(k, (cx - rx, cy - ry, cx + rx, cy + ry))
        return k

    def poly(self, color, pts, steps=5):
        k = self.mat(color, steps)
        self.s.poly(k, pts)
        return k

    def line(self, color, pts, width=1, steps=3):
        k = self.mat(color, steps)
        self.s.line(k, pts, width)
        return k

    def px(self, color, pts):
        self.s.color(color, [(int(round(x)), int(round(y))) for x, y in pts])

    def eye(self, x, y, size=1):
        x, y = int(round(x)), int(round(y))
        self.s.color(INK, [(x, y), (x, y + 1)] + ([(x + 1, y), (x + 1, y + 1)] if size > 1 else []))
        if size > 1:
            self.s.color((255, 255, 255), [(x, y)])

    def render(self):
        return self.s.render()


def frame_size(name):
    return dict(slime=(26, 22), beetle=(30, 20), bat=(30, 24), scorpion=(34, 24), golem=(30, 32), shroom=(24, 26))[name]


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * t)


# MARK: - Enemies (drawn in the inner frame; the sheet adds the margin)

def slime(f):
    """A hop: squash to gather, stretch up into the air, round at the top, squash on landing, wobble."""
    w, h = frame_size("slime")
    p = Painter(w, h)
    t = f / FRAMES
    keys = [(0.0, 0.0, 1.0), (0.12, 0.0, 0.72), (0.25, 3.0, 1.25), (0.42, 6.0, 1.05), (0.58, 5.0, 0.98),
            (0.72, 1.5, 1.15), (0.82, 0.0, 0.7), (0.92, 0.0, 1.1), (1.0, 0.0, 1.0)]
    for (t0, l0, s0), (t1, l1, s1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            u = ease((t - t0) / (t1 - t0))
            lift, stretch = l0 + (l1 - l0) * u, s0 + (s1 - s0) * u
            break
    ry = 6.2 * stretch
    rx = 8.6 / math.sqrt(stretch)
    base = h - 2 - lift
    cx, cy = 13, base - ry
    body = p.mat((120, 214, 110), 5)
    p.s.ellipse(body, (cx - rx, cy - ry, cx + rx, base + ry * 0.15))
    p.s.mat[int(base) + 1 + PAD:, :][p.s.mat[int(base) + 1 + PAD:, :] == p.s.index[body]] = -1
    core = p.ellipse((80, 170, 90), cx + 1, cy + ry * 0.35, rx * 0.45, ry * 0.4, 4)
    # Shine and eyes.
    p.px((255, 255, 255), [(cx - rx * 0.5, cy - ry * 0.5), (cx - rx * 0.5 + 1, cy - ry * 0.5), (cx - rx * 0.5, cy - ry * 0.5 + 1)])
    p.px((220, 255, 220), [(cx - rx * 0.2, cy - ry * 0.75)])
    for ex in (cx + 1.5, cx + 5):
        p.eye(ex, cy - 1)
    return p.render()


def beetle(f):
    w, h = frame_size("beetle")
    p = Painter(w, h)
    t = f / FRAMES * 2 * math.pi
    bob = 0.5 * math.sin(2 * t)
    # Far legs, then the shell, then near legs: a tripod gait.
    for side, shade in ((-1, 0.7), (1, 1.0)):
        for i, x in enumerate((9, 14, 19)):
            phase = t + (i % 2) * math.pi + (0 if side > 0 else math.pi)
            swing = math.sin(phase) * 2.2
            lift = max(0, math.cos(phase)) * 1.2
            color = tuple(int(c * shade) for c in (54, 46, 66))
            p.line(color, [(x, 12 + bob), (x + swing - 1, 15 - lift), (x + swing + 0.5, 18 - lift)], width=1)
        if side < 0:
            shell = p.mat((70, 110, 200), 5)
            p.s.ellipse(shell, (5, 5 + bob, 23, 16 + bob))
            seam = [(14, y) for y in range(int(6 + bob), int(15 + bob))]
            p.s.shade(-2, seam)
            for x, y in [(9, 9), (18, 8), (11, 13), (20, 12)]:
                p.s.shade(1, [(x, int(y + bob))])
            head = p.ellipse((66, 60, 92), 24.5, 11 + bob, 3.6, 3.2, 4)
            p.line((44, 40, 60), [(26, 9 + bob), (28.5, 5 + bob + 0.6 * math.sin(t * 2))], 1)
            p.line((44, 40, 60), [(25, 9 + bob), (26, 4.5 + bob + 0.6 * math.cos(t * 2))], 1)
            p.px((255, 240, 160), [(26, 10 + bob)])
            p.px((150, 200, 255), [(9, 7 + bob), (10, 7 + bob)])
    return p.render()


def bat(f):
    w, h = frame_size("bat")
    p = Painter(w, h)
    t = f / FRAMES * 2 * math.pi
    flap = math.sin(t)
    cx, cy = 15, 12 + flap * 1.2
    wing = (110, 70, 140)
    for side in (-1, 1):
        tip_y = cy - 8 * flap
        mid_y = cy - 4 * flap - 1
        pts = [(cx + side * 2, cy - 2), (cx + side * 7, mid_y - 2), (cx + side * 13, tip_y), (cx + side * 11, tip_y + 3),
               (cx + side * 9, mid_y + 2.5), (cx + side * 6, mid_y + 4), (cx + side * 4, cy + 3), (cx + side * 2, cy + 3)]
        k = p.poly(wing if side > 0 else tuple(int(c * 0.82) for c in wing), pts)
        p.s.shade(-1, [(int(cx + side * 7), int(mid_y + 1)), (int(cx + side * 9), int(mid_y + 1))])
    body = p.ellipse((84, 60, 104), cx, cy + 0.5, 4.2, 4.8)
    for side in (-1, 1):
        p.poly((84, 60, 104), [(cx + side * 1.5, cy - 4), (cx + side * 3.8, cy - 8), (cx + side * 3.5, cy - 3.5)], 4)
    p.px((255, 210, 80), [(cx + 1, cy - 1), (cx + 3, cy - 1)])
    p.px((255, 255, 255), [(cx + 1, cy + 2.5), (cx + 3, cy + 2.5)])
    return p.render()


def scorpion(f):
    w, h = frame_size("scorpion")
    p = Painter(w, h)
    t = f / FRAMES * 2 * math.pi
    sand = (214, 150, 80)
    dark = tuple(int(c * 0.7) for c in sand)
    for side, shade in ((-1, 0.75), (1, 1.0)):
        for i, x in enumerate((12, 16, 20, 24)):
            phase = t + i * 1.6 + (0 if side > 0 else math.pi)
            swing = math.sin(phase) * 1.6
            color = tuple(int(c * shade) for c in (120, 80, 50))
            p.line(color, [(x, 16), (x + swing - 1.5, 19), (x + swing - 2, 22)], 1)
        if side < 0:
            # Tail: segments curling up and over, swaying.
            sway = math.sin(t) * 0.25
            x, y, a = 11.0, 15.0, math.pi * 0.95
            for i in range(5):
                a += 0.45 + sway * 0.3
                x, y = x + math.cos(a) * 3.2, y - abs(math.sin(a)) * 3.0 - 0.6
                p.ellipse(sand if i % 2 else dark, x, y, 2.3 - i * 0.15, 2.0, 4)
            sting = p.poly((80, 40, 50), [(x, y - 1), (x + 3.5, y + 0.5 + sway * 3), (x + 0.5, y + 2)], 4)
            body = p.mat(sand, 5)
            p.s.ellipse(body, (10, 11, 27, 19))
            for sx in (15, 19, 23):
                p.s.shade(-1, [(sx, yy) for yy in range(12, 18)])
            # Pincers opening and closing.
            snap = 0.5 + 0.5 * math.sin(t * 2)
            p.line(dark, [(26, 15), (29, 13)], 2)
            p.poly(sand, [(28, 11), (33, 10 - snap), (32, 12), (29, 13)], 4)
            p.poly(dark, [(28, 14), (33, 15 + snap), (31, 13)], 4)
            p.eye(25, 13)
    return p.render()


def golem(f):
    w, h = frame_size("golem")
    p = Painter(w, h)
    t = f / FRAMES * 2 * math.pi
    stone = (140, 134, 150)
    bob = abs(math.sin(t)) * 1.2
    for side, shade in ((-1, 0.78), (1, 1.0)):
        step = math.sin(t + (0 if side > 0 else math.pi))
        color = tuple(int(c * shade) for c in stone)
        x = 15 + step * 3
        lift = max(0, math.cos(t + (0 if side > 0 else math.pi))) * 1.5
        p.poly(color, [(x - 3, 23 - bob), (x + 3, 23 - bob), (x + 3.5, 30 - lift), (x - 3.5, 30 - lift)])
        if side < 0:
            arm_x = 15 - step * 2.5
            p.ellipse(color, arm_x - 6, 17 - bob, 3.2, 5.2)
    torso = p.mat(stone, 5)
    p.s.poly(torso, [(8, 22 - bob), (7, 12 - bob), (11, 7 - bob), (20, 7 - bob), (23, 12 - bob), (22, 22 - bob)])
    for x, y in [(11, 11), (17, 15), (13, 19), (20, 10)]:
        p.s.shade(-1, [(x, int(y - bob)), (x + 1, int(y - bob))])
    moss = p.mat((96, 150, 80), 4)
    p.s.ellipse(moss, (10, 5.5 - bob, 18, 9 - bob))
    head = p.ellipse(tuple(int(c * 1.05) for c in stone), 19, 9.5 - bob, 4.2, 3.6)
    glow = (120, 230, 255)
    p.px(glow, [(20, 9 - bob), (22, 9 - bob)])
    p.px((220, 250, 255), [(20, 8 - bob)])
    step = math.sin(t)
    p.ellipse(stone, 15 + step * 2.5 + 6, 17 - bob, 3.4, 5.4)
    return p.render()


def shroom(f):
    w, h = frame_size("shroom")
    p = Painter(w, h)
    t = f / FRAMES * 2 * math.pi
    waddle = math.sin(t)
    hop = abs(math.sin(t)) * 1.5
    for side, shade in ((-1, 0.8), (1, 1.0)):
        x = 12 + side * 2.5 + waddle * side * 1.2
        lift = max(0, math.sin(t * (1 if side > 0 else -1))) * 1.5
        p.ellipse(tuple(int(c * shade) for c in (230, 214, 190)), x, 23 - lift, 2.4, 1.6, 4)
    stalk = p.poly((238, 226, 204), [(8.5, 21 - hop), (15.5, 21 - hop), (15, 12 - hop), (9, 12 - hop)])
    p.eye(13, 15 - hop)
    p.eye(10.5, 15 - hop)
    tilt = waddle * 0.8
    cap = p.mat((200, 64, 70), 5)
    pts = [(1.5, 12 - hop + tilt)] + [(12 + math.cos(a) * 10.5, 11.5 - hop - math.sin(a) * 9 + tilt * math.cos(a)) for a in np.linspace(math.pi, 0, 16)] + [(22.5, 12 - hop - tilt)]
    p.s.poly(cap, pts)
    for x, y in [(7, 6), (14, 4), (18, 8), (10, 9)]:
        p.px((252, 244, 230), [(x, y - hop), (x + 1, y - hop)])
    return p.render()


ENEMIES = dict(slime=slime, beetle=beetle, bat=bat, scorpion=scorpion, golem=golem, shroom=shroom)


def enemy_sheet(name):
    w, h = frame_size(name)
    sheet = Image.new("RGBA", ((w + 2 * PAD) * FRAMES, h + 2 * PAD))
    for f in range(FRAMES):
        frame = ENEMIES[name](f)
        alpha = np.array(frame)[..., 3] > 0
        assert not (alpha[0].any() or alpha[-1].any() or alpha[:, 0].any() or alpha[:, -1].any()), f"{name} frame {f} is cut"
        sheet.paste(frame, (f * (w + 2 * PAD), 0))
    return sheet


# MARK: - Merchant

MERCHANT_LOOK = dict(skin=(222, 168, 126), face=("moustache", (120, 80, 60)), hair=("short", (120, 80, 60)),
                     head=("hat", (150, 100, 60)), top=("vest", (60, 120, 110)), bottom=("pants", (90, 70, 60)),
                     shoes=("boots", (110, 70, 42)), cape=("scarf", (226, 170, 60)))


def merchant_sheet():
    """Eight breathing frames of the merchant facing the viewer, stacked like the hero."""
    import build_hero_rig as rig
    from rig_hero import View
    poses = rig.frame_poses("walk")[:8]
    sheet = Image.new("RGBA", (rig.FW * len(poses), rig.FH))
    for f, j in enumerate(poses):
        j["tool"] = False
        sheet.alpha_composite(rig.compose(View(0), j, MERCHANT_LOOK, False), (f * rig.FW, 0))
    return sheet


def preview():
    zoom = 4
    rows = [enemy_sheet(n) for n in ENEMIES] + [merchant_sheet()]
    width = max(r.width for r in rows)
    height = sum(r.height + 6 for r in rows)
    out = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    y = 0
    for r in rows:
        out.alpha_composite(r, (0, y))
        y += r.height + 6
    out.resize((width * zoom, height * zoom), Image.NEAREST).save("/tmp/creatures_preview.png")


def main():
    if "--preview" in sys.argv:
        preview()
        return
    for name in ENEMIES:
        enemy_sheet(name).save(os.path.join(OUT, f"enemy_{name}.png"))
    # The merchant now comes from tools/build_hero_sheet.py (the hero's own sprites in other colours).


if __name__ == "__main__":
    main()
