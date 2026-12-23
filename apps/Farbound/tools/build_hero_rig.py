"""The 32-bit hero for the game: the skeleton of rig_hero.py, dressed in every wardrobe style, as paper-doll layers.

Each slot style (hair, top, shoes...) is painted on its own in light grey, so the game can tint it with
the player's colours, plus an "_fx" image for pixels that keep their colour (eyes, buckles, metal).
Because pieces of different layers pass in front of each other as the hero turns and walks, every
layer also has a "_z" image with the depth of each pixel (16 bits in red and green); the game stacks
the layers pixel by pixel, nearest wins, then draws inner lines and the outline.

Frames are 72 x 100 pixels (36 x 50 points in the game). Sheets have 8 rows (directions, clockwise
from facing the viewer):
  walk:   8 idle (breathing) + 12 walking frames
  attack: 8 frames of one strike; the tool is drawn on its own, in hero_tool_back / hero_tool_front
          (3 tools x 3 levels x 8 frames), behind or in front of the body.

python3 tools/build_hero_rig.py            -> Resources/hero_*.png
python3 tools/build_hero_rig.py --preview  -> /tmp/hero_rig_preview.png (white background)
"""
import glob
import math
import os
import sys

import numpy as np
from PIL import Image

from hero_concepts import Sprite
from rig_hero import CELL_H as RIG_H, CELL_W as RIG_W, GROUND as RIG_GROUND
from rig_hero import HEAD_R, HAIR_STYLES, SPIKES, View, box, convex_hull, pose, v

# Two looks for the same skeleton. "16": about three heads tall like the 16-bit concepts, drawn at the
# world's pixel size; "32": the tall 32-bit hero at twice the detail.
PROFILES = {
    16: dict(scale=0.5, head=1.6, legs=0.8, w=44, h=60, ground=55),
    32: dict(scale=1.0, head=1.0, legs=1.0, w=RIG_W, h=RIG_H, ground=RIG_GROUND),
}
BITS = 32 if "--bits=32" in sys.argv else 16
PROFILE = PROFILES[BITS]
FW, FH = PROFILE["w"], PROFILE["h"]

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Resources")
GREY = (234, 234, 234)
INK = (34, 22, 36)
TOOLS = ["pickaxe", "axe", "sword"]
IDLE, WALK, STRIKE = 8, 12, 8

# Wardrobe, in the order of LookSlot.styles in Hero.swift.
STYLES = dict(
    face=["classic", "bright", "narrow", "sleepy", "freckles", "beard", "moustache", "scar", "blush"],
    hair=["short", "messy", "long", "ponytail", "braid", "bun", "spiky", "bob", "bald"],
    head=["none", "hood", "hat", "bandana", "cap", "circlet"],
    top=["tunic", "tshirt", "tank", "vest", "sweater", "bikini", "armor", "bare", "coat"],
    bottom=["pants", "shorts", "skirt", "longskirt", "trunks", "bikini"],
    shoes=["boots", "tallboots", "shoes", "sandals", "barefoot"],
    cape=["none", "cape", "scarf"],
)
# Small depth nudges so clothes sit on the skin they cover, and hats over hair.
BIAS = dict(body=0.0, bottom=0.05, shoes=0.07, top=0.09, cape=0.11, face=0.03, hair=0.04, head=0.13)


def shorten(point):
    """Shorter legs for the small, big-headed profile: everything below the hips is squeezed toward the ground."""
    legs = PROFILE["legs"]
    if legs == 1:
        return point
    hip = 40.0
    up = point[1] * legs if point[1] < hip else point[1] - hip * (1 - legs)
    return v(point[0], up, point[2])


class Layer:
    """One slot style for one frame: a Sprite plus the depth of every painted pixel."""

    def __init__(self, view, bias, j=None):
        self.view = view
        self.head_point = j["head"] if j is not None else None
        self.head_mode = False
        self.s = Sprite(FW, FH)
        self.depth = np.full((FH, FW), -1e9)
        self.bias = bias
        self.n = 0

    def mat(self, color=GREY, steps=5, dark=False):
        self.n += 1
        key = f"m{self.n}"
        if dark:
            color = tuple(int(c * 0.86) for c in color)
        self.s.material(key, color, steps)
        return key

    def p(self, point):
        """Character space to frame pixels; points of the head grow round the head when the profile wants a big head."""
        if self.head_mode and PROFILE["head"] != 1:
            hs = PROFILE["head"]
            point = self.head_point + (point - self.head_point) * hs + v(0, HEAD_R * (hs - 1) * 0.85, 0)
        x, y, d = self.view.project(shorten(point))
        k = PROFILE["scale"]
        return FW / 2 + (x - RIG_W / 2) * k, PROFILE["ground"] + (y - RIG_GROUND) * k, d

    def head_center(self):
        mode = self.head_mode
        self.head_mode = True
        point = self.p(self.head_point)
        self.head_mode = mode
        return point

    def u(self, r):
        """A length in pixels at this scale."""
        return r * PROFILE["scale"] * (PROFILE["head"] if self.head_mode else 1)

    def at(self, d, fn, head=False):
        """Runs a drawing function and gives every pixel it paints the depth d (head: drawn in head space)."""
        before = self.s.mat.copy()
        fixed_before = set(self.s.fixed)
        self.head_mode = head
        fn()
        self.head_mode = False
        changed = self.s.mat != before
        self.depth[changed] = d + self.bias
        for xy in set(self.s.fixed) - fixed_before:
            x, y = xy
            if 0 <= x < FW and 0 <= y < FH:
                self.depth[y, x] = max(self.depth[y, x], d + self.bias + 0.01)

    # Shapes.
    def capsule(self, key, a, b, wa, wb):
        wa, wb = self.u(wa), self.u(wb)
        ax, ay, _ = self.p(a)
        bx, by, _ = self.p(b)
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy) or 1e-6
        nx, ny = -dy / length, dx / length
        self.s.poly(key, [(ax + nx * wa / 2, ay + ny * wa / 2), (bx + nx * wb / 2, by + ny * wb / 2),
                          (bx - nx * wb / 2, by - ny * wb / 2), (ax - nx * wa / 2, ay - ny * wa / 2)])
        self.s.ellipse(key, (ax - wa / 2, ay - wa / 2, ax + wa / 2, ay + wa / 2))
        self.s.ellipse(key, (bx - wb / 2, by - wb / 2, bx + wb / 2, by + wb / 2))

    def hull(self, key, points):
        pts = np.array([self.p(q)[:2] for q in points])
        self.s.poly(key, [tuple(q) for q in convex_hull(pts)])

    def blob(self, key, center, r, squash=1.0):
        r = self.u(r)
        x, y, _ = self.p(center)
        self.s.ellipse(key, (x - r, y - r * squash, x + r, y + r * squash))

    def poly3(self, key, points):
        self.s.poly(key, [self.p(q)[:2] for q in points])

    def render(self):
        """Grey (tinted) image, fixed-colour image and depth image; no outline (the game adds it)."""
        fixed = dict(self.s.fixed)
        self.s.fixed = {}
        img = np.array(self.s.render())
        solid = self.s.mat >= 0
        img[~solid] = 0
        fx = np.zeros_like(img)
        for (x, y), rgb in fixed.items():
            if 0 <= x < FW and 0 <= y < FH:
                fx[y, x] = (*rgb, 255)
                img[y, x] = 0
        painted = (img[..., 3] > 0) | (fx[..., 3] > 0)
        z = np.zeros((FH, FW, 4), np.uint8)
        value = np.clip(np.round((self.depth + 64) * 256), 0, 65535).astype(np.int64)
        z[..., 0] = value >> 8
        z[..., 1] = value & 255
        z[..., 3] = np.where(painted, 255, 0)
        return img, fx, z


def depth_of(view, point):
    return view.project(point)[2]


# MARK: - Body (skin)

def draw_body(L, j, female, show_feet=True):
    view = L.view
    for side in ("r", "l"):
        hip, knee, ankle, toe = j["hip_" + side], j["knee_" + side], j["ankle_" + side], j["toe_" + side]
        d = (depth_of(view, hip) + depth_of(view, knee) + depth_of(view, ankle)) / 3 - 2.5
        far = d < -2.5

        def leg(hip=hip, knee=knee, ankle=ankle, toe=toe, far=far):
            k = L.mat(dark=far)
            L.capsule(k, hip, knee, 6.0 if female else 5.6, 4.4)
            L.capsule(k, knee, ankle, 4.4, 3.2)
            L.capsule(k, ankle + v(0, -1.2, -0.4), toe, 3.6, 2.8)
        L.at(d, leg)
    pelvis, chest, neck, head = j["pelvis"], j["chest"], j["neck"], j["head"]

    def torso():
        k = L.mat()
        hips = box(pelvis, 5.6 if female else 4.9, 3.5, -1.5)
        waist = box(pelvis, 4.2 if female else 4.6, 3.1, 5.5)
        ribs = box(chest, 5.0 if female else 5.8, 3.4, 0)
        shoulders = box(chest, 6.0 if female else 6.8, 3.0, 5.0)
        L.hull(k, hips + waist)
        L.hull(k, waist + ribs + shoulders)
        if female and view.f[1] > -0.3:
            for sx in (-1, 1):
                L.blob(k, chest + v(sx * 2.3, -0.5, 3.4), 2.3, 0.9)
    L.at(depth_of(view, chest), torso)
    for side, sign in (("r", 1), ("l", -1)):
        sh, el, ha = j["shoulder_" + side], j["elbow_" + side], j["hand_" + side]
        d = (depth_of(view, sh) + depth_of(view, el) + depth_of(view, ha)) / 3
        far = depth_of(view, sh) < -1 and d < 0.5

        def arm(sh=sh, el=el, ha=ha, far=far):
            k = L.mat(dark=far)
            L.capsule(k, sh, el, 3.8, 3.4)
            L.capsule(k, el, ha, 3.4, 3.0)
            L.blob(k, ha, 2.2)
        L.at(d + (1.5 if side == "r" and j.get("tool") else 0), arm)

    def neck_fn():
        k = L.mat()
        L.capsule(k, neck + v(0, -2, 0), neck + v(0, 2.5, 0), 3.8 if female else 4.2, 3.6)
    L.at(depth_of(view, neck) - 0.5, neck_fn)

    def head_fn():
        k = L.mat()
        hx, hy, hd = L.head_center()
        R = L.u(HEAD_R)
        L.s.ellipse(k, (hx - R * 0.86, hy - R, hx + R * 0.86, hy + R * 1.04))
        jaw = L.p(head + v(0, -6.6, 2.2))
        jw = L.u(3.4 if female else 3.8)
        L.s.ellipse(k, (jaw[0] - jw, jaw[1] - L.u(2.6), jaw[0] + jw, jaw[1] + L.u(1.4)))
        for sx in (-1, 1):
            ear = L.p(head + v(sx * HEAD_R * 0.84, -0.4, -0.6))
            if ear[2] > hd - 3:
                e = L.mat()
                L.s.ellipse(e, (ear[0] - L.u(1.2), ear[1] - L.u(1.8), ear[0] + L.u(1.2), ear[1] + L.u(1.6)))
        # The nose as a shadow on the skin.
        nose = L.p(head + v(0, -2.6, HEAD_R + 0.6))
        if nose[2] > hd + 1 and view.f[1] > -0.3:
            nx, ny = int(round(nose[0] - 0.5)), int(round(nose[1] - 0.5))
            side = 1 if view.f[0] >= 0 else -1
            pts = [(nx + side, ny), (nx + side, ny + 1)] if abs(view.f[0]) > 0.3 else [(nx, ny + 1)]
            L.s.shade(-2, pts)
    L.at(depth_of(view, head) + 0.8, head_fn, head=True)


# MARK: - Face

def inside_face(L, hx, x, margin):
    """Keeps a face pixel inside the head's outline, so in profile eyes and mouth never float past the cheek."""
    half = L.u(HEAD_R) * 0.86 - margin
    return hx + max(-half, min(half, x - hx))


def draw_face(L, j, style, female):
    view = L.view
    head = j["head"]
    toward = view.f[1]
    if toward < -0.3:
        return
    hx, hy, hd = L.head_center()
    d = depth_of(view, head) + 0.8
    brow = L.mat(steps=3)
    eye_y = {"bright": 0.0, "narrow": -0.4, "sleepy": -0.2}.get(style, -0.4)

    def features():
        for sx in (-1, 1):
            eye = head + v(sx * 2.9, eye_y, HEAD_R * 0.86)
            ex, ey, ed = L.p(eye)
            ex = inside_face(L, hx, ex, 1.6)
            if ed < hd + 1.0:
                continue
            x, y = int(round(ex - 0.5)), int(round(ey - 0.5))
            outer = 1 if (sx > 0) == (view.r[0] > 0) else -1
            wide = toward > 0.6
            # Brows take the hair colour.
            brow_y = y - (3 if style == "bright" else 2)
            pts = [(x - 1, brow_y), (x, brow_y), (x + 1, brow_y)] if wide else [(x, brow_y), (x + 1, brow_y)]
            if style == "sleepy":
                pts = [(px, py + 1) for px, py in pts]
            L.s.px(brow, pts)
            if style == "sleepy":
                L.s.color(INK, [(x, y + 1), (x + 1, y + 1)] if wide else [(x, y + 1)])
            elif style == "narrow":
                L.s.color(INK, [(x, y), (x + 1, y)] if wide else [(x, y)])
                L.s.color((70, 110, 170), [(x, y + 1)])
            else:
                tall = 3 if style == "bright" else 2
                L.s.color(INK, [(x, y + k) for k in range(tall)])
                L.s.color((70, 110, 170), [(x, y + tall - 1)])
                L.s.color((250, 250, 255), [(x + (0 if toward > 0.8 else outer), y)])
                if wide:
                    L.s.color(INK, [(x + 1, y + k) for k in range(tall - 1)])
                if female:
                    L.s.color(INK, [(x + outer * (1 if wide else 1) + (1 if outer > 0 and wide else 0), y - 1)])
            if style == "freckles":
                L.s.color((190, 110, 80), [(x - 1, y + 3), (x + 1, y + 4)])
            if style == "blush":
                L.s.color((236, 130, 130), [(x, y + 3), (x + 1, y + 3)] if wide else [(x, y + 3)])
            if style == "scar" and sx > 0:
                L.s.color((180, 90, 90), [(x + 1, y - 3), (x + 1, y - 1), (x, y + 2), (x + 1, y + 3)])
        mouth = L.p(head + v(0, -5.0, HEAD_R * 0.86))
        mouth = (inside_face(L, hx, mouth[0], 1.8), mouth[1], mouth[2])
        if mouth[2] > hd + 1:
            mx, my = int(round(mouth[0] - 0.5)), int(round(mouth[1] - 0.5))
            L.s.color((150, 70, 70) if female else (120, 66, 62), [(mx, my), (mx + 1, my)] if toward > 0.6 else [(mx, my)])
        if style in ("beard", "moustache"):
            k = L.mat()
            if style == "beard":
                for b in [(0, -5.6, 4.6, 3.6), (-3.4, -4.2, 3.6, 2.6), (3.4, -4.2, 3.6, 2.6), (0, -7.6, 3.4, 3.0)]:
                    if L.p(head + v(*b[:3]))[2] > hd - 2:
                        L.blob(k, head + v(*b[:3]), b[3])
                # Keep the mouth showing as a dark gap.
                if mouth[2] > hd + 1:
                    L.s.color((70, 40, 40), [(mx, my)])
            else:
                for b in [(-1.6, -4.0, 4.9, 1.6), (1.6, -4.0, 4.9, 1.6)]:
                    L.blob(k, head + v(*b[:3]), b[3], 0.7)
    L.at(d + 0.2, features, head=True)


# MARK: - Hair

HAIR_EXTRA = {
    "messy": [(-3, 7.5, 1.5, 2.6), (3.5, 7.0, 2.0, 2.4), (0, 8.0, -2.5, 2.8), (-5.5, 4.5, -2.5, 2.4), (5.5, 4.5, -2.5, 2.4)],
    "long": [(0, -2.0, -5.0, 6.0), (0, -7.0, -5.0, 5.4), (0, -12.0, -4.6, 4.6), (-5.0, -4.0, -2.0, 3.0), (5.0, -4.0, -2.0, 3.0),
             (-5.4, -8.5, -2.4, 2.6), (5.4, -8.5, -2.4, 2.6)],
    "braid": [(0, 1.5, -5.6, 3.0), (0, -1.8, -7.4, 2.4), (0, -4.8, -7.8, 2.4), (0, -7.8, -7.6, 2.2), (0, -10.6, -7.2, 2.0)],
    "bun": [(0, 6.5, -5.0, 3.6)],
    "bob": [(-5.0, -2.5, -1.5, 3.4), (5.0, -2.5, -1.5, 3.4), (0, -2.0, -4.6, 5.6), (-5.4, 0.5, 0.5, 3.0), (5.4, 0.5, 0.5, 3.0)],
}


def hair_blobs(style):
    base = HAIR_STYLES["short"]
    if style == "spiky":
        return HAIR_STYLES["spiky"]
    if style == "ponytail":
        return HAIR_STYLES["ponytail"]
    if style == "bald":
        return []
    return base + HAIR_EXTRA.get(style, [])


def draw_hair(L, j, style):
    view = L.view
    head = j["head"]
    hx, hy, hd = L.head_center()
    s = L.s
    blobs = hair_blobs(style)
    if not blobs:
        return
    d_head = depth_of(view, head) + 0.8
    back = [b for b in blobs if L.p(head + v(*b[:3]))[2] < hd - 1.0]
    front = [b for b in blobs if b not in back]

    def back_fn():
        k = L.mat(dark=True)
        for b in back:
            L.blob(k, head + v(*b[:3]), b[3])
    L.at(d_head - 6, back_fn, head=True)

    def front_fn():
        k = L.mat()
        before = s.mat.copy()
        for b in front:
            L.blob(k, head + v(*b[:3]), b[3])
        if style == "spiky":
            for a, b in SPIKES:
                pa, pb = L.p(head + v(*a)), L.p(head + v(*b))
                dx, dy = pb[0] - pa[0], pb[1] - pa[1]
                n = math.hypot(dx, dy) or 1
                nx, ny = -dy / n * L.u(2.4), dx / n * L.u(2.4)
                s.poly(k, [(pa[0] + nx, pa[1] + ny), (pb[0], pb[1]), (pa[0] - nx, pa[1] - ny)])
        # Cut at the hairline so the face shows: just above the brows on the face side, down to the nape behind.
        if view.f[1] > -0.5:
            ys, xs = np.mgrid[0:s.h, 0:s.w]
            u = (xs + 0.5 - hx) * view.f[0] / L.u(HEAD_R)
            hairline = hy - L.u(3.2) + np.clip(-u, 0, None) * L.u(9.0) * (1 - max(view.f[1], 0))
            if style in ("bob", "long"):
                # Side locks frame the face down to the jaw.
                side = np.abs(xs + 0.5 - hx) > L.u(HEAD_R) * (0.62 if view.f[1] > 0.6 else 0.3)
                hairline = np.where(side & (u < 0.55), hy + L.u(6.0), hairline)
            below = (ys + 0.5 > hairline) & (s.mat != before)
            s.mat[below] = before[below]
        if style == "ponytail" or style == "braid":
            tie = head + v(0, 1.5, -6.0)
            if L.p(tie)[2] > hd - 7:
                s.color((236, 186, 74), [(int(L.p(tie)[0]), int(L.p(tie)[1]))])
    L.at(d_head + 0.3, front_fn, head=True)


# MARK: - Headwear

def draw_head_wear(L, j, style):
    view = L.view
    head = j["head"]
    hx, hy, hd = L.head_center()
    d = depth_of(view, head) + 0.8
    if style == "none":
        return
    if style == "hood":
        def back():
            k = L.mat(dark=True)
            L.blob(k, head + v(0, 1.0, -2.0), HEAD_R + 2.2 / PROFILE["head"], 1.08)
            L.hull(k, box(j["neck"], 6.6, 4.6, -2.0) + [head + v(0, 4, -3)])
        L.at(d - 7, back, head=True)

        def rim():
            k = L.mat()
            s = L.s
            before = s.mat.copy()
            L.blob(k, head + v(0, 2.0, 0.6), HEAD_R + 1.8 / PROFILE["head"], 1.05)
            # Open in front for the face.
            if view.f[1] > -0.3:
                fx, fy, _ = L.p(head + v(0, -1.2, HEAD_R * 0.7))
                ys, xs = np.mgrid[0:s.h, 0:s.w]
                face = ((xs + 0.5 - fx) / L.u(HEAD_R * 0.92)) ** 2 + ((ys + 0.5 - fy) / L.u(HEAD_R * 1.2)) ** 2 < 1
                face &= ys + 0.5 > hy - L.u(4)
                cut = face & (s.mat != before)
                s.mat[cut] = before[cut]
            # The cowl over the shoulders.
            L.hull(k, box(j["neck"], 6.4, 4.4, -2.6) + box(j["neck"], 4.6, 3.6, 1.0))
        L.at(d + 0.6, rim, head=True)
    elif style == "hat":
        def hat():
            k = L.mat()
            bx, by, _ = L.p(head + v(0, 4.2, 0))
            u = L.u
            L.s.ellipse(k, (bx - u(13), by - u(3.2), bx + u(13), by + u(3.2)))
            c = L.mat()
            L.s.poly(c, [(bx - u(7), by - u(1)), (bx - u(6), by - u(10)), (bx - u(1), by - u(12)), (bx + u(6), by - u(10)), (bx + u(7), by - u(1))])
            band = [(x, int(by - u(3))) for x in range(int(bx - u(6)), int(bx + u(7)))]
            L.s.color((150, 40, 50), band)
        L.at(d + 1.0, hat, head=True)
    elif style == "bandana":
        def band():
            k = L.mat()
            L.hull(k, box(head + v(0, 4.0, 0), HEAD_R * 0.9, HEAD_R * 0.9, 0) + box(head + v(0, 6.4, -0.8), HEAD_R * 0.8, HEAD_R * 0.8, 0))
            knot = head + v(0, 4.5, -HEAD_R)
            L.capsule(k, knot, knot + v(-1.5, -5.5, -2.5), 2.4, 1.6)
            L.capsule(k, knot, knot + v(1.5, -6.5, -1.5), 2.4, 1.6)
        L.at(d + 0.9, band, head=True)
    elif style == "cap":
        def cap():
            k = L.mat()
            L.blob(k, head + v(0, 4.5, -0.6), HEAD_R + 0.4, 0.62)
            visor = L.mat(dark=True)
            front = head + v(0, 3.6, HEAD_R + 3.2)
            L.capsule(visor, head + v(0, 3.6, HEAD_R * 0.6), front, 6.0, 5.0)
        L.at(d + 1.0, cap, head=True)
    elif style == "circlet":
        def circlet():
            pts = []
            for a in np.linspace(0, 2 * math.pi, 40):
                point = head + v(math.cos(a) * HEAD_R * 0.92, 3.4, math.sin(a) * HEAD_R * 0.92)
                x, y, z = L.p(point)
                if z > hd - 2:
                    pts.append((int(round(x)), int(round(y))))
            L.s.color((236, 190, 80), pts)
            gem = L.p(head + v(0, 3.4, HEAD_R))
            gem = (inside_face(L, hx, gem[0], 1.0), gem[1], gem[2])
            if gem[2] > hd:
                L.s.color((90, 200, 240), [(int(gem[0]), int(gem[1]))])
        L.at(d + 1.2, circlet, head=True)


# MARK: - Tops

def sleeves(L, j, length, width=4.6, cuff=None):
    """length: 0 none, 1 short (upper arm), 2 long (to the wrist)."""
    view = L.view
    if length == 0:
        return
    for side in ("r", "l"):
        sh, el, ha = j["shoulder_" + side], j["elbow_" + side], j["hand_" + side]
        d = (depth_of(view, sh) + depth_of(view, el) + depth_of(view, ha)) / 3
        far = depth_of(view, sh) < -1 and d < 0.5

        def arm(sh=sh, el=el, ha=ha, far=far):
            k = L.mat(dark=far)
            if length == 1:
                L.capsule(k, sh, sh + (el - sh) * 0.62, width + 0.6, width)
            else:
                L.capsule(k, sh, el, width + 0.4, width)
                L.capsule(k, el, el + (ha - el) * 0.78, width, width - 0.2)
                if cuff:
                    c = L.mat(dark=far)
                    L.capsule(c, el + (ha - el) * 0.72, el + (ha - el) * 0.84, width + 0.8, width + 0.8)
        L.at(d + (1.5 if side == "r" and j.get("tool") else 0), arm)


def torso_shell(L, j, female, top, bottom, grow=0.6):
    """The torso from `top` (0 = shoulders) to `bottom` (height above the hip joint)."""
    pelvis, chest = j["pelvis"], j["chest"]
    pts = box(pelvis, (5.8 if female else 5.1) + grow, 3.7 + grow, bottom) + box(pelvis, (4.5 if female else 4.9) + grow, 3.4 + grow, 5.5)
    pts += box(chest, (5.3 if female else 6.0) + grow, 3.7 + grow, 0) + box(chest, (6.2 if female else 7.0) + grow * 0.6, 3.2 + grow, 5.0 - top)
    return pts


def draw_top(L, j, style, female, wind, sway):
    view = L.view
    pelvis, chest, neck = j["pelvis"], j["chest"], j["neck"]
    d = depth_of(view, chest)
    facing = view.f[1]
    if style == "bare":
        return

    def bust(k):
        if female and facing > -0.3:
            for sx in (-1, 1):
                L.blob(k, chest + v(sx * 2.3, -0.5, 3.8), 2.6, 0.9)

    if style in ("tunic", "tshirt", "sweater", "armor"):
        def shell():
            k = L.mat()
            bottom = {"tunic": -9.0, "tshirt": 2.0, "sweater": 0.5, "armor": 1.0}[style]
            L.hull(k, torso_shell(L, j, female, 0, bottom, 0.9 if style == "sweater" else 0.6))
            bust(k)
            if style == "tunic":
                # Belt with a buckle over the waist.
                b = L.mat(steps=4, color=(150, 150, 150))
                L.hull(b, box(pelvis, (5.0 if female else 5.4), 3.9, 3.0) + box(pelvis, (5.0 if female else 5.4), 3.9, 4.6))
                if facing > 0.2:
                    x, y, _ = L.p(pelvis + v(0, 3.8, 4.0))
                    L.s.color((236, 186, 74), [(int(x), int(y)), (int(x) - 1, int(y)), (int(x), int(y) + 1), (int(x) - 1, int(y) + 1)])
            if style == "sweater":
                c = L.mat(dark=True)
                L.hull(c, box(neck, 3.8, 3.4, -2.6) + box(neck, 3.2, 3.0, -0.5))
            if style == "armor":
                plate = L.mat()
                L.hull(plate, box(chest, 5.0, 3.9, 4.0) + box(chest, 4.4, 3.9, -3.0))
                for side, sign in (("r", 1), ("l", -1)):
                    L.blob(plate, j["shoulder_" + side] + v(sign * 0.6, 1.0, 0), 3.8, 0.85)
                if facing > 0.2:
                    x, y, _ = L.p(chest + v(0, 1.0, 4.0))
                    L.s.color((255, 255, 255), [(int(x) - 2, int(y) - 2), (int(x) - 1, int(y) - 2)])
        L.at(d + 0.2, shell)
        sleeves(L, j, {"tunic": 2, "tshirt": 1, "sweater": 2, "armor": 1}[style], width=4.8 if style == "sweater" else 4.4,
                cuff=style in ("tunic", "sweater"))
    elif style == "tank":
        def tank():
            k = L.mat()
            pts = torso_shell(L, j, female, 2.2, 1.5, 0.5)
            L.hull(k, pts)
            bust(k)
        L.at(d + 0.2, tank)
    elif style == "vest":
        def vest():
            k = L.mat()
            L.hull(k, torso_shell(L, j, female, 0.5, 0.0, 0.8))
            if facing > -0.2:
                # Open at the front, showing the chest.
                skin_gap = [chest + v(-1.2, 5.0, 4.4), chest + v(1.2, 5.0, 4.4), chest + v(0.8, -6.0, 4.4), chest + v(-0.8, -6.0, 4.4)]
                s = L.s
                gap = s._mask_poly([L.p(q)[:2] for q in skin_gap])
                s.mat[gap & (s.mat == s.index[k])] = -1
        L.at(d + 0.25, vest)
    elif style == "bikini":
        def bikini():
            k = L.mat()
            if facing > -0.3:
                for sx in (-1, 1):
                    L.blob(k, chest + v(sx * 2.3, -0.6, 3.9 if female else 3.5), 2.4 if female else 1.8, 0.85)
            L.hull(k, box(chest, 5.2 if female else 5.8, 3.6, -0.8) + box(chest, 5.2 if female else 5.8, 3.6, 0.2))
        L.at(d + 0.2, bikini)
    elif style == "coat":
        # The long coat of the concept: open front, lining, tails blowing back, a steel shoulder guard.
        def tail():
            k = L.mat(dark=True)
            back = -4.5 - wind * 2.5
            hem = [pelvis + v(sx * 7.2, -21, back - 0.5 + sway * 0.4) for sx in (-1, 1)]
            L.hull(k, box(pelvis, 5.4, 3.8, 4.0) + hem)
        L.at(depth_of(view, pelvis + v(0, -10, -6)) - 3, tail)

        def body():
            k = L.mat()
            L.hull(k, box(pelvis, 5.6, 3.9, -12) + torso_shell(L, j, female, 0, 0, 0.7))
            bust(k)
            if facing > -0.2:
                for sx in (-1, 1):
                    lining = L.mat(dark=True)
                    pts = [chest + v(sx * 1.4, 4.8, 4.2), chest + v(sx * 2.8, 4.8, 4.0), pelvis + v(sx * 3.4, -12, 4.0),
                           pelvis + v(sx * 1.6, -12, 4.2), chest + v(sx * 0.8, -6, 4.4)]
                    L.poly3(lining, pts)
            b = L.mat(steps=4, color=(150, 150, 150))
            L.hull(b, box(pelvis, 5.5, 4.0, 3.2) + box(pelvis, 5.5, 4.0, 4.9))
            if facing > 0.2:
                x, y, _ = L.p(pelvis + v(0, 4.1, 4.1))
                L.s.color((236, 186, 74), [(int(x), int(y)), (int(x) - 1, int(y)), (int(x), int(y) + 1), (int(x) - 1, int(y) + 1)])
            g = L.mat(steps=5, color=(200, 210, 226))
            L.blob(g, j["shoulder_r"] + v(0.6, 1.2, 0), 3.4, 0.8)
        L.at(d + 0.2, body)
        sleeves(L, j, 2, width=4.6, cuff=True)


# MARK: - Bottoms

def draw_bottom(L, j, style, female):
    view = L.view
    pelvis = j["pelvis"]
    d_hips = depth_of(view, pelvis)

    def hips(height, grow=0.6):
        k = L.mat()
        L.hull(k, box(pelvis, (5.8 if female else 5.1) + grow, 3.7 + grow, -2.5) + box(pelvis, (4.5 if female else 4.9) + grow, 3.4 + grow, height))
        return k

    def legs(cover):
        """cover: share of the leg from the hip covered (0.3 shorts, 1 to the ankle)."""
        for side in ("r", "l"):
            hip, knee, ankle = j["hip_" + side], j["knee_" + side], j["ankle_" + side]
            d = (depth_of(view, hip) + depth_of(view, knee) + depth_of(view, ankle)) / 3 - 2.5
            far = d < -2.5

            def leg(hip=hip, knee=knee, ankle=ankle, far=far):
                k = L.mat(dark=far)
                if cover <= 0.5:
                    L.capsule(k, hip, hip + (knee - hip) * (cover * 2), 6.6 if female else 6.2, 5.6)
                else:
                    L.capsule(k, hip, knee, 6.6 if female else 6.2, 5.0)
                    L.capsule(k, knee, knee + (ankle - knee) * min(1, (cover - 0.5) * 2), 5.0, 4.4)
            L.at(d, leg)

    if style == "pants":
        L.at(d_hips, lambda: hips(4.0))
        legs(1.0)
    elif style in ("shorts", "trunks"):
        L.at(d_hips, lambda: hips(4.0 if style == "shorts" else 2.5))
        legs(0.42 if style == "shorts" else 0.22)
    elif style == "bikini":
        L.at(d_hips, lambda: hips(0.8, 0.3))
    elif style in ("skirt", "longskirt"):
        drop = 18.0 if style == "skirt" else 34.0

        def skirt():
            k = L.mat()
            hem_y = -drop
            spread = 1.0 + 0.012 * drop
            legs_x = [j["knee_r"][2], j["knee_l"][2]]
            front = max(legs_x) * 0.5
            back = min(legs_x) * 0.5
            hem = [pelvis + v(sx * 7.0 * spread, hem_y, sz) for sx in (-1, 1) for sz in (back - 3.0, front + 3.4)]
            L.hull(k, box(pelvis, (5.6 if female else 5.1), 3.8, 4.0) + hem)
            if style == "longskirt":
                L.hull(k, box(pelvis, (5.6 if female else 5.1), 3.8, 4.0) + [pelvis + v(0, hem_y, back - 3.5), pelvis + v(0, hem_y, front + 4)])
        L.at(d_hips + 0.6, skirt)


# MARK: - Shoes

def draw_shoes(L, j, style):
    view = L.view
    if style == "barefoot":
        return
    for side in ("r", "l"):
        hip, knee, ankle, toe = j["hip_" + side], j["knee_" + side], j["ankle_" + side], j["toe_" + side]
        d = (depth_of(view, hip) + depth_of(view, knee) + depth_of(view, ankle)) / 3 - 2.5
        far = d < -2.5

        def shoe(knee=knee, ankle=ankle, toe=toe, far=far):
            k = L.mat(dark=far)
            if style == "sandals":
                L.capsule(k, ankle + v(0, -2.4, -0.8), toe + v(0, -0.6, 0.4), 2.2, 2.0)
                for t in (0.35, 0.75):
                    a = ankle + v(0, -1.2, -0.4)
                    q = a + (toe - a) * t
                    x, y, _ = L.p(q)
                    L.s.px(k, [(int(x) - 1, int(y)), (int(x), int(y)), (int(x) + 1, int(y))])
                return
            L.capsule(k, ankle + v(0, -1.4, -0.6), toe, 4.6 if style != "shoes" else 4.2, 3.6)
            if style == "boots":
                L.capsule(k, knee + (ankle - knee) * 0.55, ankle, 5.0, 4.6)
            elif style == "tallboots":
                L.capsule(k, knee + (ankle - knee) * 0.12, ankle, 5.4, 4.6)
                c = L.mat(dark=far)
                top = knee + (ankle - knee) * 0.12
                L.capsule(c, top + v(0, 0.9, 0), top - v(0, 0.9, 0), 6.4, 6.4)
            else:
                L.capsule(k, ankle + v(0, 0.6, -0.4), ankle - v(0, 1.0, 0), 4.2, 4.2)
        L.at(d + 0.2, shoe)


# MARK: - Cape and scarf

def draw_cape(L, j, style, wind, sway):
    view = L.view
    neck, pelvis = j["neck"], j["pelvis"]
    if style == "none":
        return
    if style == "cape":
        def cape():
            k = L.mat(dark=True)
            back = -4.0 - wind * 3.0
            top = [neck + v(sx * 6.0, -1.5, -3.2) for sx in (-1, 1)]
            hem = [pelvis + v(sx * 8.6, -26, back - 2.0 + sway * 0.5) for sx in (-1, 1)]
            mid = [pelvis + v(sx * 7.6, -8, back * 0.7) for sx in (-1, 1)]
            L.hull(k, top + mid + hem)
        L.at(depth_of(view, pelvis + v(0, -6, -7)) - 3.2, cape)

        def clasp():
            k = L.mat()
            L.hull(k, box(neck, 5.2, 4.0, -2.4) + box(neck, 4.0, 3.4, 0.0))
            if view.f[1] > 0.2:
                x, y, _ = L.p(neck + v(0, -1.6, 4.0))
                L.s.color((236, 186, 74), [(int(x), int(y)), (int(x) - 1, int(y))])
        L.at(depth_of(view, neck) + 0.6, clasp)
    elif style == "scarf":
        def tails():
            k = L.mat(dark=True)
            root = neck + v(-1.5, -0.5, -2.5)
            end1 = root + v(-3.5 - wind * 2, -4.5 + wind, -5.5 - wind * 3 + sway)
            end2 = root + v(-1.0 - wind, -7.0, -4.5 - wind * 2.5 + sway * 0.7)
            L.capsule(k, root, end1, 3.6, 2.4)
            L.capsule(k, root, end2, 3.2, 2.0)
        L.at(depth_of(view, neck + v(0, 0, -6)) - 1, tails)

        def wrap():
            k = L.mat()
            L.hull(k, box(neck, 4.6, 4.2, -2.6) + box(neck, 4.0, 3.6, 0.6))
        L.at(depth_of(view, neck) + 0.5, wrap)


# MARK: - Tools

def draw_tool_sprite(view, j, tool, level):
    """The tool on its own Sprite, with its own outline; returns (image, is in front of the body)."""
    from rig_hero import COLORS, Painter, draw_tool

    class ScaledPainter(Painter):
        def p(self, point):
            x, y, d = view.project(shorten(point))
            k = PROFILE["scale"]
            return FW / 2 + (x - RIG_W / 2) * k, PROFILE["ground"] + (y - RIG_GROUND) * k, d

        def capsule(self, key, a, b, wa, wb):
            Painter.capsule(self, key, a, b, wa * PROFILE["scale"], wb * PROFILE["scale"])

    P = ScaledPainter(0, dict(COLORS))
    P.view = view
    P.s = Sprite(FW, FH)
    ha = j["hand_r"]
    draw_tool(P, tool, level, ha, j["tool_dir"])
    front = depth_of(view, ha + j["tool_dir"] * 8) > depth_of(view, j["chest"])
    return P.s.render(), front


# MARK: - Frames and sheets

def frame_poses(kind):
    if kind == "walk":
        return [pose("idle", i / IDLE) for i in range(IDLE)] + [pose("walk", i / WALK) for i in range(WALK)]
    return [pose("attack", i / STRIKE, "sword") for i in range(STRIKE)]


def layer_for(slot, style, view, j, female):
    L = Layer(view, BIAS[slot], j)
    wind, sway = j["wind"], j["sway"]
    if slot == "body":
        draw_body(L, j, female)
    elif slot == "face":
        draw_face(L, j, style, female)
    elif slot == "hair":
        draw_hair(L, j, style)
    elif slot == "head":
        draw_head_wear(L, j, style)
    elif slot == "top":
        draw_top(L, j, style, female, wind, sway)
    elif slot == "bottom":
        draw_bottom(L, j, style, female)
    elif slot == "shoes":
        draw_shoes(L, j, style)
    elif slot == "cape":
        draw_cape(L, j, style, wind, sway)
    return L.render()


def all_layers():
    yield "body", "base"
    for slot, styles in STYLES.items():
        for style in styles:
            yield slot, style


def build_sheets():
    for old in glob.glob(os.path.join(OUT, "hero_*.png")):
        os.remove(old)
    for kind in ("walk", "attack"):
        poses = frame_poses(kind)
        for j in poses:
            j["tool"] = kind == "attack"
        cols = len(poses)
        for female in (False, True):
            prefix = f"hero_{'f' if female else 'm'}_{kind}_"
            for slot, style in all_layers():
                tint = np.zeros((FH * 8, FW * cols, 4), np.uint8)
                fx = np.zeros_like(tint)
                z = np.zeros_like(tint)
                for d in range(8):
                    view = View(d)
                    for c, j in enumerate(poses):
                        a, b, zz = layer_for(slot, style, view, j, female)
                        ys, xs = d * FH, c * FW
                        tint[ys:ys + FH, xs:xs + FW] = a
                        fx[ys:ys + FH, xs:xs + FW] = b
                        z[ys:ys + FH, xs:xs + FW] = zz
                if not (tint[..., 3].any() or fx[..., 3].any()):
                    continue
                name = prefix + f"{slot}_{style}"
                if tint[..., 3].any():
                    Image.fromarray(tint).save(os.path.join(OUT, name + ".png"))
                if fx[..., 3].any():
                    Image.fromarray(fx).save(os.path.join(OUT, name + "_fx.png"))
                Image.fromarray(z).save(os.path.join(OUT, name + "_z.png"))
    # The tools, drawn once for both bodies: 3 tools x 3 levels x 8 frames per direction.
    poses = frame_poses("attack")
    back = np.zeros((FH * 8, FW * STRIKE * 9, 4), np.uint8)
    front = np.zeros_like(back)
    for d in range(8):
        view = View(d)
        for t, tool in enumerate(TOOLS):
            for level in range(3):
                for f, j in enumerate(poses):
                    img, in_front = draw_tool_sprite(view, j, tool, level)
                    col = (t * 3 + level) * STRIKE + f
                    target = front if in_front else back
                    target[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW] = np.array(img)
    Image.fromarray(back).save(os.path.join(OUT, "hero_tool_back.png"))
    Image.fromarray(front).save(os.path.join(OUT, "hero_tool_front.png"))


# MARK: - Preview (the same stacking the game does)

def compose(view, j, look, female):
    """Stacks the layers of one look like HeroArt.sheet does in Swift; look maps slot -> (style, colour)."""
    h, w = FH, FW
    out = np.zeros((h, w, 4), np.uint8)
    zbuf = np.full((h, w), -1, np.int64)
    owner = np.full((h, w), -1, np.int64)
    entries = [("body", "base", look["skin"])] + [(slot, look[slot][0], look[slot][1]) for slot in STYLES]
    for index, (slot, style, color) in enumerate(entries):
        a, b, z = layer_for(slot, style, view, j, female)
        depth = z[..., 0].astype(np.int64) * 256 + z[..., 1]
        for img, tinted in ((a, True), (b, False)):
            solid = img[..., 3] > 0
            win = solid & (depth >= zbuf)
            rgb = img[..., :3].astype(float)
            if tinted:
                rgb = np.clip(rgb * np.array(color) / 234, 0, 255)
            out[win, :3] = rgb[win].astype(np.uint8)
            out[win, 3] = 255
            zbuf[win] = depth[win]
            owner[win] = index
    solid = out[..., 3] > 0
    # Inner lines where a layer meets one in front of it.
    line = np.zeros((h, w), bool)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        o = np.roll(owner, (dy, dx), (0, 1))
        zz = np.roll(zbuf, (dy, dx), (0, 1))
        line |= solid & (o >= 0) & (o != owner) & (zz > zbuf + 64)
    out[line, :3] = (out[line, :3] * 0.72).astype(np.uint8)
    ring = np.zeros((h, w), bool)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        ring |= np.roll(solid, (dy, dx), (0, 1))
    ring &= ~solid
    out[ring] = (*INK, 255)
    return Image.fromarray(out)


LOOKS = [
    (False, dict(skin=(240, 196, 160), face=("classic", None), hair=("short", (44, 34, 38)), head=("none", None), top=("coat", (52, 86, 160)),
                 bottom=("pants", (128, 86, 52)), shoes=("tallboots", (110, 70, 42)), cape=("scarf", (176, 40, 56)))),
    (True, dict(skin=(255, 222, 196), face=("bright", None), hair=("ponytail", (232, 196, 110)), head=("circlet", None), top=("tunic", (52, 116, 98)),
                bottom=("skirt", (222, 202, 160)), shoes=("boots", (162, 122, 82)), cape=("cape", (150, 40, 60)))),
    (False, dict(skin=(196, 136, 96), face=("beard", None), hair=("messy", (110, 64, 40)), head=("bandana", (176, 78, 58)), top=("vest", (128, 86, 52)),
                 bottom=("shorts", (52, 86, 160)), shoes=("sandals", (110, 70, 42)), cape=("none", None))),
    (True, dict(skin=(222, 168, 126), face=("blush", None), hair=("long", (196, 84, 44)), head=("hood", (92, 150, 82)), top=("sweater", (226, 170, 60)),
                bottom=("longskirt", (110, 66, 150)), shoes=("shoes", (46, 40, 44)), cape=("none", None))),
    (True, dict(skin=(160, 104, 70), face=("classic", None), hair=("bob", (44, 34, 38)), head=("none", None), top=("bikini", (60, 160, 180)),
                bottom=("bikini", (60, 160, 180)), shoes=("barefoot", None), cape=("none", None))),
    (False, dict(skin=(255, 222, 196), face=("scar", None), hair=("spiky", (222, 222, 230)), head=("none", None), top=("armor", (96, 98, 112)),
                 bottom=("pants", (44, 44, 56)), shoes=("tallboots", (46, 40, 44)), cape=("cape", (150, 40, 60)))),
]


def preview():
    zoom = 3
    sheet = Image.new("RGBA", (FW * 8 * zoom, FH * len(LOOKS) * zoom), (255, 255, 255, 255))
    for row, (female, look) in enumerate(LOOKS):
        for d in range(8):
            j = pose("walk", (d * 0.125) % 1)
            mapped = {k: (val[0], val[1] or (200, 200, 200)) for k, val in look.items() if k != "skin"}
            mapped["skin"] = look["skin"]
            mapped["face"] = (look["face"][0], look["hair"][1])
            img = compose(View(d), j, mapped, female)
            sheet.alpha_composite(img.resize((FW * zoom, FH * zoom), Image.NEAREST), (d * FW * zoom, row * FH * zoom))
    sheet.save("/tmp/hero_rig_preview.png")


if __name__ == "__main__":
    if "--preview" in sys.argv:
        preview()
    else:
        build_sheets()
