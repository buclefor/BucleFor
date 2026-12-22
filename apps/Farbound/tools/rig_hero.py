"""The 32-bit hero on a skeleton, so it can be posed and animated in eight directions.

Every piece (legs, boots, coat, arms, scarf, head, hair, tools) hangs from joints in 3D. A pose sets
the joints; the pieces are projected to the screen, sorted by depth and painted at final resolution
in the clean cluster-shaded style of hero_concepts.py (banded light, inner lines, dark outline).
Hair is a cluster of 3D blobs, so every hairstyle works from every side.

python3 tools/rig_hero.py  ->  /tmp/rig_turn.png, /tmp/rig_walk.png, /tmp/rig_attack.png (white background)
"""
import math

import numpy as np
from PIL import Image, ImageDraw

from hero_concepts import Sprite

CELL_W, CELL_H = 72, 100          # frame cell, with room for tools and the coat in every pose
GROUND = 92                       # screen row of the ground under the feet

# Rest skeleton (pixels; up from the ground).
ANKLE, KNEE, HIP, WAIST, CHEST, SHOULDER, NECK, HEAD = 4.5, 23.0, 40.0, 46.0, 54.0, 59.5, 62.0, 70.0
HIP_W, SHOULDER_W = 3.4, 7.2
THIGH = HIP - KNEE
SHIN = KNEE - ANKLE
UPPER_ARM, FOREARM = 9.5, 9.0
HEAD_R = 8.0

COLORS = dict(hair=(70, 52, 60), skin=(234, 184, 146), coat=(52, 74, 140), lining=(150, 36, 54),
              shirt=(230, 226, 214), pants=(96, 76, 72), boots=(122, 74, 46), cuff=(150, 96, 60),
              belt=(88, 56, 40), gold=(236, 186, 74), scarf=(186, 40, 56), steel=(186, 200, 220), grip=(110, 70, 44))

INK = (34, 22, 36)


def v(*a):
    return np.array(a, float)


class View:
    """Turns character space (R right, U up, F forward) into screen pixels for one facing direction."""

    def __init__(self, direction):
        a = direction * math.pi / 4            # 0 = facing the viewer, 2 = facing screen right
        self.a = a
        self.f = v(math.sin(a), math.cos(a))   # forward: (screen x, toward viewer)
        self.r = v(-math.cos(a), math.sin(a))  # the character's right hand side

    def project(self, p, origin=(CELL_W / 2, GROUND)):
        """p = (right, up, forward) -> (screen x, screen y, depth toward the viewer)."""
        sx = p[0] * self.r[0] + p[2] * self.f[0]
        depth = p[0] * self.r[1] + p[2] * self.f[1]
        sy = -p[1] + depth * 0.28
        return origin[0] + sx, origin[1] + sy, depth


def ik(root, target, l1, l2, bend):
    """Two-bone IK in 3D: the middle joint, bending toward `bend`."""
    d = target - root
    dist = np.linalg.norm(d)
    dist = min(max(dist, abs(l1 - l2) + 1e-3), l1 + l2 - 1e-3)
    d_n = d / (np.linalg.norm(d) + 1e-9)
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = math.sqrt(max(l1 * l1 - a * a, 0))
    b = bend - d_n * np.dot(bend, d_n)
    b = b / (np.linalg.norm(b) + 1e-9)
    return root + d_n * a + b * h


# MARK: - Pose

def pose(kind="idle", t=0.0, tool="sword"):
    """Joint positions in character space for an animation at phase t in 0..1."""
    j = {}
    bob = 0.0
    lean = 0.0
    breathe = 0.0
    swing = 0.0
    if kind == "idle":
        breathe = 0.5 * (1 - math.cos(2 * math.pi * t)) / 2
    if kind == "walk":
        bob = 0.9 * abs(math.sin(2 * math.pi * t)) - 0.4
        lean = 1.0
    j["pelvis"] = v(0, HIP + bob, lean * 0.3)
    j["chest"] = v(0, CHEST + bob + breathe * 0.6, lean)
    j["neck"] = v(0, NECK + bob + breathe * 0.7, lean * 1.2)
    j["head"] = v(0, HEAD + bob + breathe * 0.7, lean * 1.4)
    # Legs.
    for side, sign in (("r", 1), ("l", -1)):
        hip = j["pelvis"] + v(sign * HIP_W, -1.0, 0)
        if kind == "walk":
            phase = (t + (0.5 if side == "l" else 0)) % 1
            stride = 7.5
            if phase < 0.5:                       # foot on the ground, sliding back
                u = phase / 0.5
                fz = stride * (1 - 2 * u)
                fy = ANKLE
            else:                                 # swinging forward, lifted
                u = (phase - 0.5) / 0.5
                fz = -stride + 2 * stride * (0.5 - 0.5 * math.cos(math.pi * u))
                fy = ANKLE + 4.2 * math.sin(math.pi * u)
            foot = v(sign * 3.6, fy, fz)
        elif kind == "attack":
            spread = 6.5 if side == "r" else -3.5
            foot = v(sign * 4.2, ANKLE, spread * 0.6 if side == "r" else -2.5)
        else:
            foot = v(sign * (3.4 if side == "r" else 4.4), ANKLE, 0.8 if side == "r" else -0.6)
        knee = ik(hip, foot, THIGH, SHIN, v(0, 0, 1))
        j["hip_" + side], j["knee_" + side], j["ankle_" + side] = hip, knee, foot
        j["toe_" + side] = foot + v(0, -2.0, 4.2)
    # Arms.
    for side, sign in (("r", 1), ("l", -1)):
        shoulder = j["chest"] + v(sign * SHOULDER_W, SHOULDER - CHEST, -0.5)
        if kind == "walk":
            phase = (t + (0.0 if side == "r" else 0.5)) % 1
            sw = math.cos(2 * math.pi * phase)
            hand = shoulder + v(sign * 1.6, -UPPER_ARM - FOREARM + 2.5 + abs(sw) * 1.2, sw * 6.5)
        elif kind == "attack" and side == "r":
            hand = attack_hand(shoulder, t, tool)
        elif kind == "attack":
            hand = shoulder + v(sign * 2.8, -14.5, 3.5)
        else:
            hand = shoulder + v(sign * (1.8 + breathe * 0.2), -UPPER_ARM - FOREARM + 1.8, 0.8 if side == "r" else 0.2)
        elbow = ik(shoulder, hand, UPPER_ARM, FOREARM, v(sign * 0.6, 0, -1))
        j["shoulder_" + side], j["elbow_" + side], j["hand_" + side] = shoulder, elbow, hand
    # The tool points from the right hand.
    if kind == "attack":
        angle = attack_angle(t)
        j["tool_dir"] = v(0, math.sin(angle), math.cos(angle))
    else:
        j["tool_dir"] = v(0.15, -1, 0.35)
    # Secondary motion for cloth.
    if kind == "walk":
        j["sway"] = math.sin(2 * math.pi * t) * 1.6
        j["wind"] = 1.0 + 0.4 * math.sin(4 * math.pi * t)
    elif kind == "attack":
        j["sway"] = -2.0 * math.sin(math.pi * t)
        j["wind"] = 1.2
    else:
        j["sway"] = math.sin(2 * math.pi * t) * 0.5
        j["wind"] = 0.6 + 0.2 * math.sin(2 * math.pi * t)
    return j


# The strike, in 8 keys: wind up over the shoulder, a fast swing down in front, follow through, recover.
ATTACK_KEYS = [
    (0.00, (4.0, -10.0, 4.0), 1.3),
    (0.14, (3.0, 4.0, -2.0), 2.3),
    (0.28, (2.5, 9.0, -3.0), 2.6),
    (0.40, (2.0, 7.0, 5.0), 1.6),
    (0.52, (1.0, -4.0, 11.0), 0.2),
    (0.64, (0.5, -9.0, 10.0), -0.5),
    (0.80, (2.0, -11.0, 7.0), -0.2),
    (1.00, (4.0, -10.0, 4.0), 1.3),
]


def _key(t):
    for (t0, p0, a0), (t1, p1, a1) in zip(ATTACK_KEYS, ATTACK_KEYS[1:]):
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0)
            u = u * u * (3 - 2 * u)
            p = tuple(p0[i] + (p1[i] - p0[i]) * u for i in range(3))
            return p, a0 + (a1 - a0) * u
    return ATTACK_KEYS[-1][1], ATTACK_KEYS[-1][2]


def attack_hand(shoulder, t, tool):
    p, _ = _key(t)
    return shoulder + v(*p)


def attack_angle(t):
    """Angle of the tool in the up/forward plane (pi/2 = straight up, 0 = straight forward)."""
    return _key(t)[1]


# MARK: - Drawing

class Painter:
    def __init__(self, direction, colors):
        self.view = View(direction)
        self.colors = colors
        self.s = Sprite(CELL_W, CELL_H)
        self.items = []                 # (depth, function)
        self.count = {}

    def mat(self, name, base, steps=5, offset=0):
        """A fresh material for one piece, so neighbouring pieces get an inner line between them."""
        n = self.count.get(name, 0)
        self.count[name] = n + 1
        key = f"{name}{n}"
        color = self.colors.get(base, base) if isinstance(base, str) else base
        if offset:
            color = tuple(int(c * (0.86 if offset < 0 else 1.1)) for c in color)
        self.s.material(key, color, steps)
        return key

    def p(self, point):
        return self.view.project(point)

    def add(self, depth, fn):
        self.items.append((depth, len(self.items), fn))

    def capsule(self, key, a, b, wa, wb):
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
        hull = convex_hull(pts)
        self.s.poly(key, [tuple(q) for q in hull])

    def blob(self, key, center, r, squash=1.0):
        x, y, _ = self.p(center)
        self.s.ellipse(key, (x - r, y - r * squash, x + r, y + r * squash))

    def finish(self):
        for _, _, fn in sorted(self.items, key=lambda i: (i[0], i[1])):
            fn()
        return self.s


def convex_hull(points):
    pts = sorted(map(tuple, points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def box(center, half_r, half_f, up=0.0):
    """Four corners of a horizontal slice of the body."""
    c = center + v(0, up, 0)
    return [c + v(sx * half_r, 0, sz * half_f) for sx in (-1, 1) for sz in (-1, 1)]


def draw_hero(direction, j, colors=None, hair="short", tool=None, tool_level=0, beard=False):
    colors = dict(COLORS, **(colors or {}))
    P = Painter(direction, colors)
    view = P.view
    depth_of = lambda point: P.p(point)[2]
    facing_viewer = view.f[1]

    # Legs and boots.
    for side in ("r", "l"):
        hip, knee, ankle, toe = j["hip_" + side], j["knee_" + side], j["ankle_" + side], j["toe_" + side]
        d = (depth_of(hip) + depth_of(knee) + depth_of(ankle)) / 3
        far = d < 0

        def legs(hip=hip, knee=knee, ankle=ankle, toe=toe, far=far):
            k = P.mat("pants", "pants", 5, -1 if far else 0)
            P.capsule(k, hip, knee, 6.2, 5.2)
            P.capsule(k, knee, knee + (ankle - knee) * 0.4, 5.2, 4.8)
            b = P.mat("boots", "boots", 5, -1 if far else 0)
            P.capsule(b, knee + (ankle - knee) * 0.32, ankle, 5.2, 4.8)
            P.capsule(b, ankle + v(0, -1.6, -0.6), toe, 4.6, 3.6)
            c = P.mat("cuff", "cuff", 4, -1 if far else 0)
            top = knee + (ankle - knee) * 0.3
            P.capsule(c, top + v(0, 0.8, 0), top - v(0, 0.8, 0), 6.2, 6.2)
        P.add(d - 2.5, legs)

    pelvis, chest, neck, head = j["pelvis"], j["chest"], j["neck"], j["head"]
    sway, wind = j["sway"], j["wind"]

    # Coat tail behind the legs: hangs from the waist and blows back.
    def tail():
        k = P.mat("lining", "lining", 4)
        back = -4.5 - wind * 2.5
        hem = [pelvis + v(sx * 6.5, -20, back + sway * 0.4) for sx in (-1, 1)]
        top = box(pelvis, 5.2, 3.6, 4.0)
        P.hull(k, top + hem + [pelvis + v(0, -22, back - 1.5)])
        c = P.mat("coat", "coat", 5, -1)
        outer = [pelvis + v(sx * 7.2, -21, back - 0.5 + sway * 0.4) for sx in (-1, 1)]
        P.hull(c, box(pelvis, 5.4, 3.8, 4.0) + outer)
    P.add(depth_of(pelvis + v(0, -10, -6)) - 3, tail)

    # Coat body and skirt over the hips, open at the front over a white shirt.
    def body():
        c = P.mat("coat", "coat", 5)
        P.hull(c, box(pelvis, 5.4, 3.8, -12) + box(pelvis, 5.0, 3.6, 0) + box(chest, 6.0, 3.8, 0) +
               box(chest, SHOULDER_W - 0.4, 3.4, SHOULDER - CHEST - 0.5))
        if facing_viewer > -0.2:
            s = P.mat("shirt", "shirt", 4)
            front = 3.9
            pts = [chest + v(-1.8, 4.8, front), chest + v(1.8, 4.8, front), chest + v(1.2, -6, front + 0.2),
                   chest + v(0, -7.5, front + 0.2), chest + v(-1.2, -6, front + 0.2)]
            P.s.poly(s, [P.p(q)[:2] for q in pts])
            for sx in (-1, 1):
                l = P.mat("lining", "lining", 4)
                pts = [chest + v(sx * 1.8, 4.8, front), chest + v(sx * 3.0, 4.8, front - 0.2),
                       pelvis + v(sx * 3.2, -12, front), pelvis + v(sx * 1.8, -12, front + 0.2), chest + v(sx * 1.2, -6, front + 0.2)]
                P.s.poly(l, [P.p(q)[:2] for q in pts])
        b = P.mat("belt", "belt", 4)
        P.hull(b, box(pelvis, 5.3, 3.8, 5.0) + box(pelvis, 5.3, 3.8, 3.2))
        if facing_viewer > 0.2:
            g = P.mat("gold", "gold", 4)
            x, y, _ = P.p(pelvis + v(0, 4.1, 3.9))
            P.s.poly(g, [(x - 1.2, y - 1.0), (x + 1.2, y - 1.0), (x + 1.2, y + 1.0), (x - 1.2, y + 1.0)])
        # A pouch on the left hip.
        p = P.mat("belt", "belt", 4)
        P.blob(p, pelvis + v(-5.0, 1.5, 1.0), 2.0, 1.2)
    P.add(depth_of(chest), body)

    # Arms.
    for side in ("r", "l"):
        sh, el, ha = j["shoulder_" + side], j["elbow_" + side], j["hand_" + side]
        d = (depth_of(sh) + depth_of(el) + depth_of(ha)) / 3
        far = depth_of(sh) < -1 and d < 0.5

        def arm(sh=sh, el=el, ha=ha, far=far, side=side):
            k = P.mat("coat", "coat", 5, -1 if far else 0)
            P.capsule(k, sh, el, 5.0, 4.4)
            P.capsule(k, el, el + (ha - el) * 0.8, 4.4, 4.2)
            c = P.mat("cuff", "cuff", 4, -1 if far else 0)
            cuff = el + (ha - el) * 0.78
            P.capsule(c, cuff, el + (ha - el) * 0.9, 4.8, 4.8)
            h = P.mat("skin", "skin", 5, -1 if far else 0)
            P.blob(h, ha, 2.2, 1.0)
            if side == "r":
                g = P.mat("steel", "steel", 5)
                P.blob(g, sh + v(0.6, 1.2, 0), 3.4, 0.8)
        P.add(d + (1.5 if side == "r" and tool else 0), arm)

    # The tool in the right hand.
    if tool:
        ha = j["hand_r"]
        direction3 = j["tool_dir"]

        def tool_fn():
            draw_tool(P, tool, tool_level, ha, direction3)
        tool_depth = depth_of(ha + direction3 * 8)
        P.add(tool_depth + (0.5 if tool_depth > depth_of(chest) else -6), tool_fn)

    # Neck, scarf, head and hair.
    def neck_fn():
        k = P.mat("skin", "skin", 5)
        P.capsule(k, neck + v(0, -2, 0), neck + v(0, 2.5, 0), 4.2, 4.0)
    P.add(depth_of(neck) - 0.5, neck_fn)

    def scarf_back():
        k = P.mat("scarf", "scarf", 5, -1)
        root = neck + v(-1.5, -0.5, -2.5)
        end1 = root + v(-3.5 - wind * 2, -4.5 + wind, -5.5 - wind * 3 + sway)
        end2 = root + v(-1.0 - wind, -7.0, -4.5 - wind * 2.5 + sway * 0.7)
        P.capsule(k, root, end1, 3.6, 2.4)
        P.capsule(k, root, end2, 3.2, 2.0)
    P.add(depth_of(neck + v(0, 0, -6)) - 1, scarf_back)

    def scarf_wrap():
        k = P.mat("scarf", "scarf", 5)
        P.hull(k, box(neck, 4.6, 4.2, -2.6) + box(neck, 4.0, 3.6, 0.6))
    P.add(depth_of(neck) + 0.5, scarf_wrap)

    def head_fn():
        draw_head(P, head, hair, beard, colors)
    P.add(depth_of(head) + 0.8, head_fn)
    return P.finish()


def draw_tool(P, tool, level, hand, direction):
    metal = [(186, 200, 220), (246, 196, 72), (110, 214, 246)][level]
    d = direction / (np.linalg.norm(direction) + 1e-9)
    if tool == "sword":
        g = P.mat("grip", "grip", 3)
        P.capsule(g, hand - d * 3.0, hand + d * 1.0, 1.8, 1.8)
        q = P.mat("gold", "gold", 4)
        side = np.cross(d, v(0, 0, 1)) if abs(d[2]) < 0.9 else v(1, 0, 0)
        side = side / (np.linalg.norm(side) + 1e-9)
        P.capsule(q, hand + d * 1.4 - side * 3.0, hand + d * 1.4 + side * 3.0, 1.6, 1.6)
        b = P.mat("blade", metal, 5)
        P.capsule(b, hand + d * 2.0, hand + d * 19.0, 2.6, 1.2)
    else:
        w = P.mat("wood", (140, 92, 56), 3)
        P.capsule(w, hand - d * 4, hand + d * 13, 1.8, 1.8)
        m = P.mat("head", metal, 5)
        top = hand + d * 12.5
        perp = np.cross(d, v(1, 0, 0))
        perp = perp / (np.linalg.norm(perp) + 1e-9)
        if tool == "pickaxe":
            P.capsule(m, top - perp * 6.5 - d * 1.5, top, 1.6, 2.6)
            P.capsule(m, top, top + perp * 6.5 - d * 1.5, 2.6, 1.6)
        else:
            P.capsule(m, top + perp * 0.5, top + perp * 5.0 - d * 2.0, 3.0, 5.5)


# MARK: - Head

HAIR_STYLES = {
    # head-local blobs: (right, up, forward, radius)
    "short": [(0, 3.2, -1.4, 7.0), (0, 6.4, 2.4, 4.2), (-4.6, 2.6, -2.6, 3.4), (4.6, 2.6, -2.6, 3.4), (0, 0.5, -4.2, 6.0)],
    "spiky": [(0, 3.2, -1.4, 7.0), (0, 6.4, 2.4, 4.2), (-4.6, 2.6, -2.6, 3.4), (4.6, 2.6, -2.6, 3.4), (0, 0.5, -4.2, 6.0)],
    "buzz": [(0, 2.4, -1.0, 7.2), (0, 0.0, -3.6, 6.2)],
    "swept": [(0, 3.4, -1.8, 7.2), (0, 6.6, 1.8, 4.2), (-4.4, 1.6, -2.8, 3.8), (4.4, 1.6, -2.8, 3.8), (0, -1.0, -5.0, 6.0),
              (0, -5.5, -5.5, 4.4), (0, -9.5, -5.0, 3.4)],
    "ponytail": [(0, 3.2, -1.4, 7.0), (0, 6.4, 2.4, 4.2), (-4.6, 2.6, -2.6, 3.4), (4.6, 2.6, -2.6, 3.4), (0, 1.5, -5.6, 3.2),
                 (0, -1.5, -8.0, 2.8), (0, -5.0, -8.6, 2.6), (0, -8.5, -8.2, 2.2)],
    "curly": [(x, y, z, 3.2) for (x, y, z) in [(0, 7, 0), (-4, 6, 1), (4, 6, 1), (-6, 3, -1), (6, 3, -1), (0, 6, -4), (-4, 4, -5),
                                                 (4, 4, -5), (0, 2, -7), (-6, 0, -4), (6, 0, -4), (0, 7, 3.5), (-3, 6, 4), (3, 6, 4)]],
}
SPIKES = [((0, 8.5, 0.5), (0, 13, 2.0)), ((-3.5, 7.8, 1.2), (-7, 11.5, 3.5)), ((3.5, 7.8, 1.2), (7, 11.5, 3.5)),
          ((0, 7.0, -3.5), (0, 11.0, -6.5)), ((-5, 5.5, -1), (-10, 7.5, -1.5)), ((5, 5.5, -1), (10, 7.5, -1.5))]


def draw_head(P, head, hair, beard, colors):
    view = P.view
    s = P.s
    hx, hy, hd = P.p(head)

    def local(x, y, z):
        return head + v(x, y, z)

    blobs = HAIR_STYLES.get(hair, HAIR_STYLES["short"])
    back = [b for b in blobs if P.p(local(*b[:3]))[2] < hd - 1.0]
    front = [b for b in blobs if b not in back]
    k = P.mat("hair", "hair", 5, -1)
    for b in back:
        P.blob(k, local(*b[:3]), b[3])
    skin = P.mat("skin", "skin", 5)
    s.ellipse(skin, (hx - HEAD_R * 0.86, hy - HEAD_R, hx + HEAD_R * 0.86, hy + HEAD_R * 1.04))
    # Jaw a little narrower toward the chin.
    jaw = P.p(local(0, -6.6, 2.2))
    s.ellipse(skin, (jaw[0] - 3.8, jaw[1] - 2.6, jaw[0] + 3.8, jaw[1] + 1.4))
    # Ears at the sides.
    for sx in (-1, 1):
        ear = P.p(local(sx * HEAD_R * 0.84, -0.4, -0.6))
        if abs(view.r[0]) < 0.97 or True:
            e = P.mat("ear", "skin", 4)
            if ear[2] > hd - 3:
                s.ellipse(e, (ear[0] - 1.2, ear[1] - 1.8, ear[0] + 1.2, ear[1] + 1.6))
    if beard:
        bk = P.mat("hair", "hair", 5)
        for b in [(0, -5.4, 4.6, 3.6), (-3.4, -4.2, 3.6, 2.6), (3.4, -4.2, 3.6, 2.6), (0, -7.4, 3.4, 3.0)]:
            if P.p(local(*b[:3]))[2] > hd - 2:
                P.blob(bk, local(*b[:3]), b[3])

    face_features(P, head, beard)

    # Hair in front of the head is cut at the hairline, so the face always shows: just above the brows
    # on the face side, sloping down to the nape behind.
    kf = P.mat("hair", "hair", 5)
    before = s.mat.copy()
    for b in front:
        P.blob(kf, local(*b[:3]), b[3])
    if view.f[1] > -0.5:
        ys, xs = np.mgrid[0:s.h, 0:s.w]
        u = (xs + 0.5 - hx) * view.f[0] / HEAD_R
        hairline = hy - 3.2 + np.clip(-u, 0, None) * 9.0 * (1 - max(view.f[1], 0))
        below = (ys + 0.5 > hairline) & (s.mat != before)
        s.mat[below] = before[below]
    if hair == "spiky":
        for a, b in SPIKES:
            pa, pb = P.p(local(*a)), P.p(local(*b))
            dx, dy = pb[0] - pa[0], pb[1] - pa[1]
            n = math.hypot(dx, dy) or 1
            nx, ny = -dy / n * 2.4, dx / n * 2.4
            s.poly(kf, [(pa[0] + nx, pa[1] + ny), (pb[0], pb[1]), (pa[0] - nx, pa[1] - ny)])
    if hair == "ponytail":
        g = P.mat("gold", "gold", 4)
        tie = local(0, 1.5, -6.0)
        if P.p(tie)[2] > hd - 7:
            P.blob(g, tie, 1.3)


def face_features(P, head, beard):
    """Eyes, brows, nose and mouth placed on the front of the head, only where they face the viewer."""
    view = P.view
    s = P.s
    toward = view.f[1]                       # 1 facing the viewer, -1 facing away
    if toward < -0.3:
        return
    hx, hy, hd = P.p(head)
    for sx in (-1, 1):
        eye = head + v(sx * 2.9, -0.4, HEAD_R * 0.86)
        ex, ey, ed = P.p(eye)
        if ed < hd + 1.0:
            continue
        x, y = int(round(ex - 0.5)), int(round(ey - 0.5))
        # Brow, then a dark eye with a white catchlight toward the outside.
        s.color(INK, [(x - 1, y - 2), (x, y - 2), (x + 1, y - 2)] if toward > 0.6 else [(x, y - 2), (x + 1, y - 2)])
        s.color(INK, [(x, y), (x, y + 1)])
        s.color((70, 110, 170), [(x, y + 1)])
        s.color((250, 250, 255), [(x + (1 if view.f[0] >= 0 else -1) * (0 if toward > 0.8 else 1), y)])
        if toward > 0.8:
            s.color(INK, [(x + 1, y)])
    nose = P.p(head + v(0, -2.6, HEAD_R + 0.6))
    if nose[2] > hd + 1:
        nx, ny = int(round(nose[0] - 0.5)), int(round(nose[1] - 0.5))
        side = 1 if view.f[0] >= 0 else -1
        s.color((196, 128, 100), [(nx + side, ny), (nx + side, ny + 1)] if abs(view.f[0]) > 0.3 else [(nx, ny + 1)])
    mouth = P.p(head + v(0, -5.0, HEAD_R * 0.86))
    if mouth[2] > hd + 1:
        mx, my = int(round(mouth[0] - 0.5)), int(round(mouth[1] - 0.5))
        color = (70, 40, 40) if beard else (166, 82, 80)
        s.color(color, [(mx, my), (mx + 1, my)] if toward > 0.6 else [(mx, my)])


# MARK: - Sheets for review

def render(direction, kind="idle", t=0.0, tool=None, **look):
    j = pose(kind, t, tool or "sword")
    return draw_hero(direction, j, tool=tool if kind == "attack" else None, **look).render()


def review():
    zoom = 3
    white = (255, 255, 255, 255)
    looks = [dict(hair="short"), dict(hair="spiky", colors=dict(hair=(236, 200, 110), coat=(150, 40, 50), lining=(40, 40, 60), scarf=(230, 230, 236)))]
    # Turnaround.
    turn = Image.new("RGBA", (CELL_W * 8 * zoom, CELL_H * 2 * zoom), white)
    for row, look in enumerate(looks):
        for d in range(8):
            img = render(d, "idle", 0, **look).resize((CELL_W * zoom, CELL_H * zoom), Image.NEAREST)
            turn.alpha_composite(img, (d * CELL_W * zoom, row * CELL_H * zoom))
    turn.save("/tmp/rig_turn.png")
    # Walk cycle (10 frames) in two directions.
    frames = 10
    walk = Image.new("RGBA", (CELL_W * frames * zoom, CELL_H * 2 * zoom), white)
    for row, d in enumerate((1, 2)):
        for f in range(frames):
            img = render(d, "walk", f / frames, **looks[0]).resize((CELL_W * zoom, CELL_H * zoom), Image.NEAREST)
            walk.alpha_composite(img, (f * CELL_W * zoom, row * CELL_H * zoom))
    walk.save("/tmp/rig_walk.png")
    # Sword strike (8 frames).
    frames = 8
    attack = Image.new("RGBA", (CELL_W * frames * zoom, CELL_H * 2 * zoom), white)
    for row, d in enumerate((2, 1)):
        for f in range(frames):
            img = render(d, "attack", f / frames, tool="sword", **looks[0]).resize((CELL_W * zoom, CELL_H * zoom), Image.NEAREST)
            attack.alpha_composite(img, (f * CELL_W * zoom, row * CELL_H * zoom))
    attack.save("/tmp/rig_attack.png")


if __name__ == "__main__":
    review()
