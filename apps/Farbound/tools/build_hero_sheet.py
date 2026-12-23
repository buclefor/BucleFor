"""The hero from Rafa's own sprite sheet (tools/source/rafa_hero_sheet.png, 8 rows x 8 frames of 50 x 50).

His rows are: down, down-left, left, up-left, up, up-right, right, down-right, each used as drawn. Breathing, and strikes with
every tool and level, are built from his frames: an arm and the tool sweep round his standing frame.

Writes into Resources/:
  hero_walk.png    8 rows (game directions) x 12 columns: 4 breathing + 8 walking
  hero_attack.png  8 rows x 72 columns: (tool, level) x 8 strike frames
  hero_walk_mask.png, hero_attack_mask.png  which colour of the character creator each pixel follows (red channel)
python3 tools/build_hero_sheet.py --preview -> /tmp/hero_sheet_preview.png and .gif (white background)
"""
import colorsys
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "Resources")
SOURCE = os.path.join(HERE, "source", "rafa_hero_sheet.png")
FW, FH = 64, 64            # frame size in the game
FOOT = 4                   # empty rows under the soles
IDLE, WALK, STRIKE = 4, 8, 8
TOOLS = ("pickaxe", "axe", "sword")   # the order of Tool in World.swift
INK = (36, 18, 22)

# Game direction (0 down, clockwise to 7 down-left, 2 = right) -> (source row, mirrored). Every direction
# uses Rafa's own row for it, untouched.
ROWS = {0: (0, False), 1: (7, False), 2: (6, False), 3: (5, False), 4: (4, False), 5: (3, False), 6: (2, False), 7: (1, False)}

# Recolour groups for the creator (stored in the red channel of the mask sheets).
GROUPS = dict(none=0, hair=1, skin=2, tunic=3, cape=4, pants=5)


def load_sprites():
    """Cuts the sheet by connected blobs, so a cape crossing a cell line stays with its own frame."""
    nat = np.array(Image.open(SOURCE).convert("RGBA"))
    solid = nat[..., 3] > 0
    lab, n = ndimage.label(solid, np.ones((3, 3)))
    cent = ndimage.center_of_mass(solid, lab, range(1, n + 1))
    cells = {}
    for i, (cy, cx) in enumerate(cent):
        cells.setdefault((int(cy // 50), int(cx // 50)), []).append(i + 1)
    sprites = {}
    for (r, c), ids in cells.items():
        mask = np.isin(lab, ids)
        ys, xs = np.nonzero(mask)
        crop = nat[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy()
        crop[~mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]] = 0
        sprites[(r, c)] = crop
    return sprites


def head_center(sprite):
    """Horizontal middle of the head (the top 14 rows), the steady point the frames are lined up on."""
    m = sprite[..., 3] > 0
    top = np.nonzero(m.any(1))[0][0]
    return np.nonzero(m[top:top + 14])[1].mean()


def place(sprite, dx=0, dy=0):
    """Puts a sprite in a game frame: soles FOOT rows above the bottom, head in the middle."""
    out = np.zeros((FH, FW, 4), np.uint8)
    h, w = sprite.shape[:2]
    x0 = int(round(FW / 2 - head_center(sprite))) + dx
    y0 = FH - FOOT - h + dy
    ys, xs = np.nonzero(sprite[..., 3] > 0)
    keep = (ys + y0 >= 0) & (ys + y0 < FH) & (xs + x0 >= 0) & (xs + x0 < FW)
    out[ys[keep] + y0, xs[keep] + x0] = sprite[ys[keep], xs[keep]]
    return out


def hsv(rgb):
    r, g, b = (rgb[..., i].astype(float) / 255 for i in range(3))
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    d = mx - mn + 1e-9
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    s = np.where(mx > 0, d / (mx + 1e-9), 0)
    return h, s, mx


def classify(frame):
    """Which creator colour each pixel follows, from its hue and where it sits on the body."""
    a = frame[..., 3] > 0
    h, s, v = hsv(frame)
    groups = np.zeros(a.shape, np.uint8)
    if not a.any():
        return groups
    ys = np.nonzero(a.any(1))[0]
    top, bottom = ys[0], ys[-1]
    yy = np.arange(a.shape[0])[:, None] * np.ones((1, a.shape[1]))
    head = yy < top + (bottom - top) * 0.36
    outline = v < 0.2
    red = ((h < 8) | (h > 335)) & (s > 0.55) & ~outline
    teal = (h > 160) & (h < 200) & (s > 0.35) & ~outline
    blue = (h >= 200) & (h < 250) & (s > 0.25) & ~outline & ~head
    skin = (h > 18) & (h < 45) & (v > 0.82) & (s < 0.72) & (s > 0.25)
    hair = head & (h >= 5) & (h < 40) & ~skin & (s > 0.45) & ~outline
    groups[a & red] = GROUPS["cape"]
    groups[a & teal & ~head] = GROUPS["tunic"]
    groups[a & blue] = GROUPS["pants"]
    groups[a & hair] = GROUPS["hair"]
    groups[a & skin] = GROUPS["skin"]
    # Around the head, dark red strands are hair and hair-coloured specks on the scarf are scarf: each takes
    # whichever of the two is more common round it.
    hair_n = ndimage.uniform_filter((groups == GROUPS["hair"]).astype(float), 5)
    cape_n = ndimage.uniform_filter((groups == GROUPS["cape"]).astype(float), 5)
    either = head & ((groups == GROUPS["hair"]) | (groups == GROUPS["cape"]))
    groups[either & (hair_n > cape_n)] = GROUPS["hair"]
    groups[either & (cape_n >= hair_n)] = GROUPS["cape"]
    # Shades the hue rules missed, wholly inside a recoloured patch, follow the patch.
    for g in (GROUPS["hair"], GROUPS["cape"], GROUPS["tunic"], GROUPS["pants"]):
        share = ndimage.uniform_filter((groups == g).astype(float), 3)
        groups[a & (groups == 0) & ~outline & (share >= 0.66)] = g
    return groups


# MARK: - Strikes

def tool_icon(tool, level):
    return Image.open(os.path.join(OUT, f"tool_{tool}_{level}.png")).convert("RGBA")


def paste_tool(canvas, icon, hand, angle):
    """Turns a tool icon (drawn pointing up-right, grip at the lower left) to `angle` (radians, screen
    coordinates, 0 = right, pi/2 = down) and puts its grip in the hand."""
    grip = np.array([4.5, 15.5])
    centre = np.array([10.0, 10.0])
    turn = angle - (-math.pi / 4)
    img = icon.rotate(-math.degrees(turn), resample=Image.NEAREST, expand=True)
    c, s = math.cos(turn), math.sin(turn)
    g = grip - centre
    g = np.array([g[0] * c - g[1] * s, g[0] * s + g[1] * c]) + np.array(img.size) / 2
    x, y = int(round(hand[0] - g[0])), int(round(hand[1] - g[1]))
    layer = Image.new("RGBA", canvas.size)
    layer.alpha_composite(img, (x, y)) if 0 <= x and 0 <= y else layer.paste(img, (x, y), img)
    return layer


def draw_arm(layer, shoulder, hand, sleeve, skin):
    """A short arm: two sleeve pixels thick from the shoulder, ending in a 2 x 2 fist."""
    px = layer.load()
    n = int(max(abs(hand[0] - shoulder[0]), abs(hand[1] - shoulder[1]))) + 1
    for i in range(n + 1):
        t = i / n
        x = shoulder[0] + (hand[0] - shoulder[0]) * t
        y = shoulder[1] + (hand[1] - shoulder[1]) * t
        color = sleeve if t < 0.62 else skin
        for ox, oy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            X, Y = int(round(x)) + ox, int(round(y)) + oy
            if 0 <= X < layer.size[0] and 0 <= Y < layer.size[1]:
                px[X, Y] = (*color, 255)


def outline_over(base, layer):
    """Lays `layer` over `base` with an ink outline round the new pixels only."""
    b = np.array(base)
    l = np.array(layer)
    new = l[..., 3] > 0
    ring = ndimage.binary_dilation(new, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~new & (b[..., 3] == 0)
    b[ring] = (*INK, 255)
    b[new] = l[new]
    return Image.fromarray(b)


# Where the hand goes round the shoulder in each game direction, as screen angles in degrees
# (0 = right, 90 = down): raised at the first, the end of the cut at the second. The arc always passes on the
# tool's side of the body, never across the face.
ARCS = {0: (-80, 125), 1: (-110, 80), 2: (-120, 60), 3: (-150, 10), 4: (-20, -160), 5: (-30, 190), 6: (300, 120), 7: (290, 100)}
# Progress along the arc per frame: wind up a little past the start, hold, cut fast, follow through, ease back.
PATH = [0.08, -0.04, -0.08, -0.06, 0.45, 0.88, 1.0, 0.75]
LEAN = [0, -1, -1, -1, 1, 1, 1, 0]


def fist(layer, hand, skin):
    px = layer.load()
    for ox, oy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        X, Y = int(round(hand[0])) + ox - 1, int(round(hand[1])) + oy - 1
        if 0 <= X < layer.size[0] and 0 <= Y < layer.size[1]:
            px[X, Y] = (*skin, 255)


def fits(layer, margin=2):
    a = np.array(layer)[..., 3] > 0
    return not (a[:margin].any() or a[-margin:].any() or a[:, :margin].any() or a[:, -margin:].any())


def strike_frames(base, direction, tool, level):
    """Eight frames of one swing for one game direction. The body is Rafa's own standing frame, leaning
    into the cut; an arm and the tool sweep round the hero, behind him when he faces away."""
    a = base[..., 3] > 0
    ys, xs = np.nonzero(a)
    top, bottom = ys.min(), ys.max()
    ang = direction * math.pi / 4
    fwd = np.array([math.sin(ang), math.cos(ang) * 0.6])
    fwd = fwd / (np.linalg.norm(fwd) + 1e-9)
    skin, sleeve = (243, 184, 97), (248, 226, 146)
    icon = tool_icon(tool, level)
    behind = direction in (3, 4, 5)
    start, end = ARCS[direction]
    side = {0: 6, 4: -6}.get(direction, 0)      # facing the viewer or away, the tool hand is off to one side
    pivot = np.array([FW / 2 + fwd[0] * 2 + side, top + (bottom - top) * 0.52])
    frames = []
    for f in range(STRIKE):
        lean = LEAN[f]
        deg = start + (end - start) * PATH[f]
        out_dir = np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])
        dx = int(round(lean * fwd[0]))
        dy = int(round(lean * fwd[1] * 0.5))
        frame = Image.fromarray(np.roll(base, (dy, dx), (0, 1)))
        shoulder = pivot + np.array([dx, dy])
        # A swing that would leave the frame (into the ground, mostly) stops short, the way a tool stops
        # where it meets the ground: the angle is eased towards level until it fits with room for its outline.
        level_deg = 0.0 if math.cos(math.radians(deg)) >= 0 else 180.0
        for _ in range(24):
            out_dir = np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])
            hand = shoulder + out_dir * 8
            tool_layer = paste_tool(frame, icon, hand, math.radians(deg))
            if fits(tool_layer):
                break
            deg += 5.0 if (level_deg - deg) % 360 < 180 else -5.0
        arm = Image.new("RGBA", frame.size)
        draw_arm(arm, shoulder + out_dir * 2, hand, sleeve, skin)
        # Raised back over the shoulder, or facing away, the tool passes behind the body.
        if behind or float(np.dot(out_dir, fwd)) < -0.15:
            back = outline_over(Image.new("RGBA", frame.size), tool_layer)
            back = outline_over(back, arm)
            back.alpha_composite(frame)
            frame = back
        else:
            frame = outline_over(frame, tool_layer)
            frame = outline_over(frame, arm)
        frames.append(np.array(frame))
    return frames


# MARK: - Sheets

def breathe(frame, f):
    """Breathing: the shoulders and head sink one pixel on the middle two of four frames."""
    if f not in (1, 2):
        return frame
    a = frame[..., 3] > 0
    ys = np.nonzero(a.any(1))[0]
    cut = int(ys[0] + (ys[-1] - ys[0]) * 0.55)
    out = frame.copy()
    upper = frame[:cut].copy()
    out[:cut] = 0
    out[1:cut + 1][upper[..., 3] > 0] = upper[upper[..., 3] > 0]
    return out


def build():
    sprites = load_sprites()
    walk = np.zeros((FH * 8, FW * (IDLE + WALK), 4), np.uint8)
    attack = np.zeros((FH * 8, FW * STRIKE * 9, 4), np.uint8)
    for d in range(8):
        row, mirror = ROWS[d]
        def get(c):
            s = sprites[(row, c)]
            return s[:, ::-1].copy() if mirror else s
        walk_cols = [4, 5, 6, 7, 4, 5, 6, 7] if row == 0 else list(range(8))
        # Standing: the down row has its own standing frames; other rows use the frame with the feet closest.
        if row == 0:
            stand = place(get(0))
        else:
            widths = [np.ptp(np.nonzero(get(c)[-6:, :, 3].any(0))[0]) for c in range(8)]
            stand = place(get(int(np.argmin(widths))))
        for f in range(IDLE):
            walk[d * FH:(d + 1) * FH, f * FW:(f + 1) * FW] = breathe(stand, f)
        for f, c in enumerate(walk_cols):
            walk[d * FH:(d + 1) * FH, (IDLE + f) * FW:(IDLE + f + 1) * FW] = place(get(c))
        for t, tool in enumerate(TOOLS):
            for level in range(3):
                for f, frame in enumerate(strike_frames(stand, d, tool, level)):
                    col = (t * 3 + level) * STRIKE + f
                    attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW] = frame
    return walk, attack


def mask_of(sheet):
    m = np.zeros(sheet.shape, np.uint8)
    for y in range(0, sheet.shape[0], FH):
        for x in range(0, sheet.shape[1], FW):
            cell = sheet[y:y + FH, x:x + FW]
            m[y:y + FH, x:x + FW, 0] = classify(cell)
    m[..., 3] = 255
    return m


def main():
    walk, attack = build()
    if "--preview" in sys.argv:
        preview(walk, attack)
        return
    Image.fromarray(walk).save(os.path.join(OUT, "hero_walk.png"))
    Image.fromarray(attack).save(os.path.join(OUT, "hero_attack.png"))
    Image.fromarray(mask_of(walk)).save(os.path.join(OUT, "hero_walk_mask.png"))
    Image.fromarray(mask_of(attack)).save(os.path.join(OUT, "hero_attack_mask.png"))
    Image.fromarray(merchant(walk)).save(os.path.join(OUT, "merchant.png"))


# The merchant is the same traveller in other colours: grey hair, a plum tunic, a gold cape, brown trousers.
MERCHANT = {GROUPS["hair"]: (150, 150, 160), GROUPS["tunic"]: (80, 45, 120), GROUPS["cape"]: (160, 120, 30),
            GROUPS["pants"]: (80, 56, 40), GROUPS["skin"]: (215, 152, 102)}
ORIGINAL = {GROUPS["hair"]: (153, 62, 32), GROUPS["tunic"]: (32, 102, 102), GROUPS["cape"]: (132, 32, 37),
            GROUPS["pants"]: (40, 62, 82), GROUPS["skin"]: (244, 182, 99)}


def merchant(walk):
    """Four breathing frames facing the viewer, recoloured the way the game recolours the hero."""
    frames = walk[:FH, :IDLE * FW].copy()
    groups = mask_of(frames)[..., 0]
    out = frames.astype(float)
    for g, color in MERCHANT.items():
        m = (groups == g) & (frames[..., 3] > 0)
        out[m, :3] = np.clip(out[m, :3] * np.array(color) / np.array(ORIGINAL[g]), 0, 255)
    return out.astype(np.uint8)


def preview(walk, attack):
    z = 3
    frames = []
    for t in range(8):
        img = Image.new("RGBA", (FW * 8 * z, FH * 4 * z), (255, 255, 255, 255))
        for d in range(8):
            w = Image.fromarray(walk[d * FH:(d + 1) * FH, (IDLE + t) * FW:(IDLE + t + 1) * FW]).resize((FW * z, FH * z), Image.NEAREST)
            img.alpha_composite(w, (d * FW * z, 0))
            i = Image.fromarray(walk[d * FH:(d + 1) * FH, (t % IDLE) * FW:(t % IDLE + 1) * FW]).resize((FW * z, FH * z), Image.NEAREST)
            img.alpha_composite(i, (d * FW * z, FH * z))
            for k, tool in enumerate((0, 1, 2)[:2]):
                col = (tool * 3 + 2 * (k == 0)) * STRIKE + t
                a = Image.fromarray(attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW]).resize((FW * z, FH * z), Image.NEAREST)
                img.alpha_composite(a, (d * FW * z, (2 + k) * FH * z))
        frames.append(img.convert("RGB"))
    frames[0].save("/tmp/hero_sheet_preview.gif", save_all=True, append_images=frames[1:], duration=120, loop=0)
    strip = Image.new("RGBA", (FW * 8 * 2, FH * 8 * 2), (255, 255, 255, 255))
    for d in range(8):
        for f in range(8):
            col = 0 * STRIKE + f
            a = Image.fromarray(attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW]).resize((FW * 2, FH * 2), Image.NEAREST)
            strip.alpha_composite(a, (f * FW * 2, d * FH * 2))
    strip.save("/tmp/hero_sheet_preview.png")


if __name__ == "__main__":
    main()
