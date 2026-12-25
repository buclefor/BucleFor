"""The hero from Rafa's own pixel art, animated by hand-written rules instead of the generated walk.

Sources (tools/source/): rafa_hero_front.png and rafa_hero_back.png (his front and back pictures, reduced
to their real pixels, 44 pixels tall) and, for the side and diagonal views, one standing frame each from
his first sheet (rafa_hero_sheet.png). Everything above the hips stays exactly as he drew it, so the cape,
the backpack and the sheathed sword never jump between frames. Only the legs move: seen from the front or
the back the feet lift in turn; seen from the side or a diagonal the legs swing past each other.

Writes the same files as build_hero_sheet.py (hero_walk / hero_attack / their masks / merchant), 64 x 64
frames, so the game code does not change. --preview writes /tmp/hero_drawn_*.png and .gif on white.
"""
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import build_hero_sheet as sheet
from build_hero_sheet import FW, FH, IDLE, STRIKE, TOOLS, hsv, place, breathe, strike_frames, mask_of, merchant

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sheet.OUT
WALK = 8
INK = (36, 18, 22)

# Game direction -> where its standing picture comes from: ("front"/"back") or (row, column) of the old sheet.
SOURCES = {0: "front", 1: "mirror", 2: (7, 1), 3: (5, 0), 4: "back", 5: (3, 0), 6: (2, 0), 7: (1, 0)}
# How the legs move in each direction: "step" (feet lift in turn) or a swing with the walking side (+1 right).
STYLE = {0: ("step", 0), 4: ("step", 0), 1: ("swing", 1), 2: ("swing", 1), 3: ("swing", 1),
         5: ("swing", -1), 6: ("swing", -1), 7: ("swing", -1)}
SWING = {1: 3.0, 2: 4.0, 3: 3.0, 5: 3.0, 6: 4.0, 7: 3.0}


def load(name):
    return np.array(Image.open(os.path.join(HERE, "source", f"rafa_hero_{name}.png")).convert("RGBA"))


def standing():
    old = sheet.load_sprites()
    out = {}
    for d, src in SOURCES.items():
        if src == "mirror":
            out[d] = down_right(old[(1, 0)], load("front"))
        else:
            out[d] = load(src) if isinstance(src, str) else old[src]
    return out


def down_right(down_left, front):
    """Down-right is down-left turned round, with the sword moved back to his left hip (the viewer's right):
    the scabbard is lifted off and the one from the front picture hung at the other hip."""
    img = down_left[:, ::-1].copy()
    img[29:37, 3:12] = 0
    h, s, v = hsv(front)
    ys, xs = np.mgrid[0:front.shape[0], 0:front.shape[1]]
    (ax, ay), (bx, by) = (21.0, 28.0), (25.0, 40.0)
    t = np.clip(((xs - ax) * (bx - ax) + (ys - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
    dist = np.hypot(xs - (ax + t * (bx - ax)), ys - (ay + t * (by - ay)))
    sword = (front[..., 3] > 0) & (dist < 1.6) & (ys >= 28) & ~is_cape(front) & ~((h > 160) & (h < 200) & (s > 0.35))
    sy, sx = np.nonzero(sword)
    ny, nx = sy + 2, sx + 7
    ok = (ny < img.shape[0]) & (nx < img.shape[1])
    img[ny[ok], nx[ok]] = front[sy[ok], sx[ok]]
    return img


def leg_mask(sprite):
    """Pixels of the trousers and boots below the tunic's hem (not the cape, the sword or the tunic)."""
    a = sprite[..., 3] > 0
    h, s, v = hsv(sprite)
    teal = (h > 160) & (h < 200) & (s > 0.35) & (v > 0.25)
    rows = np.nonzero((teal & a).any(1))[0]
    ys = np.nonzero(a.any(1))[0]
    bottom = ys[-1]
    hem = rows[-1] + 1 if len(rows) else int(bottom - 9)
    hem = max(hem, bottom - 11)
    red = ((h < 8) | (h > 330)) & (s > 0.55) & (v > 0.3)
    gold = (h > 40) & (h < 70) & (s > 0.5) & (v > 0.6)
    yy = np.arange(a.shape[0])[:, None]
    legs = a & (yy >= hem) & ~red & ~gold & ~teal
    # The sheath sits among the legs on some views: a thin diagonal of browns ending in gold. Keep only what
    # is joined to the boots at the bottom.
    lab, n = ndimage.label(legs, np.ones((3, 3)))
    keep = np.zeros_like(legs)
    for i in range(1, n + 1):
        part = lab == i
        if part[bottom - 3:].any():
            keep |= part
    return keep, hem, bottom


def split(legs, bottom):
    """Which leg pixels belong to the left-hand leg on screen: cut at the gap between the boots."""
    cols = legs[bottom - 3:bottom + 1].any(0)
    xs = np.nonzero(cols)[0]
    if len(xs) == 0:
        return np.zeros_like(legs)
    gaps = [x for x in range(xs[0], xs[-1]) if not cols[x]]
    cut = (gaps[len(gaps) // 2] if gaps else (xs[0] + xs[-1]) / 2)
    xx = np.arange(legs.shape[1])[None, :]
    return legs & (xx < cut)


def outline(img, around):
    """An ink pixel round the moved legs where they now meet empty space."""
    solid = img[..., 3] > 0
    ring = ndimage.binary_dilation(around, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    img[ring] = (*INK, 255)
    return img


# Hand-picked boxes (rows y0..y1, columns x0..x1 of the standing picture) round each forearm and fist that
# swings while walking, the near arm first.
ARMS = {0: [(23, 32, 2, 8), (23, 32, 22, 28)], 4: [(22, 32, 0, 5), (22, 31, 21, 26)],
        2: [(20, 30, 12, 19), (25, 29, 28, 33)], 6: [(21, 30, 7, 16)],
        1: [(25, 31, 31, 40), (20, 29, 13, 18)], 7: [(25, 31, 2, 11), (20, 29, 24, 29)],
        3: [(24, 31, 27, 34)], 5: [(23, 32, 0, 8)]}
# Which way the stride points on screen (x, y) for each direction, and how long it is.
STRIDE = {1: (0.8, 0.45), 2: (1.0, 0.0), 3: (0.8, -0.4), 5: (-0.8, -0.4), 6: (-1.0, 0.0), 7: (-0.8, 0.45)}
STEP = {1: 4.0, 2: 5.0, 3: 4.0, 5: 4.0, 6: 5.0, 7: 4.0}
PAD = 6
# Trousers (the creator's pants colour in the middle) and boots, dark to light.
PANTS = [(26, 38, 56, 255), (40, 62, 82, 255), (66, 98, 124, 255)]
BOOTS = [(62, 32, 22, 255), (106, 58, 34, 255), (146, 86, 48, 255)]
# Row where the trousers come out from under the tunic on each side and diagonal picture.
HEMS = {1: 34, 2: 31, 3: 33, 5: 34, 6: 33, 7: 34}
# The sheathed sword on his left hip, as a line (hilt, tip) on each standing picture, kept out of the legs.
SWORDS = {1: ((28, 30), (32, 42)), 2: ((17, 30), (5, 37)), 3: ((13, 33), (4, 40)), 5: ((14, 31), (19, 40)),
          6: ((18, 32), (30, 39)), 7: ((30, 29), (37, 34))}


def near_line(shape, a, b, width):
    ys, xs = np.mgrid[0:shape[0], 0:shape[1]]
    (ax, ay), (bx, by) = a, b
    t = np.clip(((xs - ax) * (bx - ax) + (ys - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
    return np.hypot(xs - (ax + t * (bx - ax)), ys - (ay + t * (by - ay))) < width


def clear_legs(sprite, d, legs, hem):
    """The standing picture without its legs: the sword, the cape and the hands stay, crumbs go."""
    base = sprite.copy()
    keep = near_line(sprite.shape, *SWORDS[d], 1.8) | is_cape(sprite)
    for y0, y1, x0, x1 in ARMS[d]:
        keep[y0:y1 + 1, x0:x1 + 1] = True
    below = np.arange(sprite.shape[0])[:, None] >= hem
    base[below & ~keep] = 0
    solid = base[..., 3] > 0
    lab, n = ndimage.label(solid, np.ones((3, 3)))
    sizes = ndimage.sum(solid, lab, range(1, n + 1))
    for i, size in enumerate(sizes):
        part = lab == i + 1
        if size < 8 and np.nonzero(part)[0].min() >= hem - 2:
            base[part] = 0
    return base


def ramp(colours, n):
    """n colours from dark to light out of a set of pixels (ink and glints left out)."""
    c = colours.reshape(-1, 4)[:, :3].astype(float)
    lum = c @ [0.3, 0.55, 0.15]
    c = c[(lum > 35) & (lum < 200)]
    lum = c @ [0.3, 0.55, 0.15]
    order = np.argsort(lum)
    return [tuple(int(v) for v in c[order[int(q * (len(order) - 1))]]) + (255,) for q in np.linspace(0.3, 0.95, n)]


def palettes(sprite, legs, bottom):
    ys, xs = np.nonzero(legs)
    boot = legs & (np.arange(legs.shape[0])[:, None] >= bottom - 3)
    pants = legs & ~boot
    return ramp(sprite[pants] if pants.any() else sprite[legs], 3), ramp(sprite[boot], 3)


def is_cape(px):
    h, s, v = hsv(px)
    return (((h < 8) | (h > 330)) & (s > 0.55) & (v > 0.3)) & (px[..., 3] > 0)


def flutter(img, d, phase, side):
    """Stretches the loose end of the cape behind him, more at the hem, in a wave that runs down it."""
    out = img.copy()
    cape = is_cape(img)
    h, s, v = hsv(img)
    solid = img[..., 3] > 0
    rows = [y for y in range(img.shape[0]) if cape[y].sum() >= 3]
    if not rows:
        return out
    top, low = rows[0], rows[-1]
    amp = 2.0 if d in (2, 6) else 1.4
    for y in rows:
        xs = np.nonzero(solid[y])[0]
        line = list(range(xs[0], xs[-1] + 1)) if side > 0 else list(range(xs[-1], xs[0] - 1, -1))
        # From the trailing end inwards, the cape runs until the first pixel that is neither cape nor ink.
        seg = []
        for x in line:
            if not solid[y, x]:
                if seg:
                    break
                continue
            if cape[y, x] or v[y, x] < 0.3:
                seg.append(x)
            else:
                break
        if len(seg) < 3 or sum(cape[y, x] for x in seg) < 0.5 * len(seg):
            continue
        t = (y - top) / max(1, low - top)
        dx = int(round(amp * t * (0.55 + 0.45 * math.sin(2 * phase - y * 0.45))))
        if dx <= 0:
            continue
        anchor, n = seg[-1], len(seg)
        row = img[y].copy()
        for x in seg:
            out[y, x] = 0
        for k in range(n + dx):
            src = seg[-1 - int(k * n / (n + dx))]
            x = anchor - side * k
            if 0 <= x < img.shape[1]:
                out[y, x] = row[src]
    return out


def swing_arms(img, d, phase):
    """Moves each forearm along the stride, near arm and far arm in turn; the gap it leaves is filled from its
    neighbours."""
    boxes = ARMS.get(d, [])
    if not boxes:
        return img
    solid = img[..., 3] > 0
    if d in (0, 4):
        dirs = [(0.0, 1.0), (0.0, 1.0)]
        amp = 1.0
    else:
        sx, sy = STRIDE[d]
        dirs = [(sx, sy * 0.5), (sx, sy * 0.5)]
        amp = 1.6 if d in (2, 6) else 1.2
    out = img.copy()
    layers = []
    for i, (y0, y1, x0, x1) in enumerate(boxes):
        part = np.zeros_like(solid)
        part[y0:y1 + 1, x0:x1 + 1] = solid[y0:y1 + 1, x0:x1 + 1]
        sign = 1 if i == 0 else -1
        k = amp * math.sin(phase) * sign * (-1)
        dx, dy = int(round(dirs[i][0] * k)), int(round(dirs[i][1] * k * (-1 if d == 4 else 1)))
        layers.append((part, dx, dy))
        out[part] = 0
    rest = out[..., 3] > 0
    if rest.any():
        idx = ndimage.distance_transform_edt(~rest, return_distances=False, return_indices=True)
        for part, _, _ in layers:
            inner = part & ndimage.binary_erosion(solid, iterations=1)
            out[inner] = out[idx[0][inner], idx[1][inner]]
    for part, dx, dy in layers:
        ys, xs = np.nonzero(part)
        ny, nx = ys + dy, xs + dx
        ok = (ny >= 0) & (ny < img.shape[0]) & (nx >= 0) & (nx < img.shape[1])
        out[ny[ok], nx[ok]] = img[ys[ok], xs[ok]]
    return out


def draw_leg(canvas, hip, foot, toe, pants, boots, far):
    """One leg from the hip down: a four-pixel trouser leg lit from the front, then a boot whose toe points
    the way he walks."""
    (hx, hy), (fx, fy) = hip, foot
    dark = 1 if far else 0
    for y in range(hy, fy + 1):
        t = (y - hy) / max(1, fy - hy)
        cx = int(round(hx + (fx - hx) * t))
        boot = y >= fy - 2
        cols = [-1, 0, 1, 2]
        if boot and y >= fy - 1:
            cols.append(3)
        for c in cols:
            x = cx + c if toe >= 0 else cx + 1 - c
            if boot:
                shade = 2 if y == fy - 2 else (0 if c == -1 or y == fy else 1)
                colour = boots[max(0, shade - dark)]
            else:
                shade = 0 if c == -1 else (2 if c == 2 else 1)
                colour = pants[max(0, shade - dark)]
            if 0 <= y < canvas.shape[0] and 0 <= x < canvas.shape[1]:
                canvas[y, x] = colour


def walk_frame(sprite, d, f, stand=False):
    """One frame of the walk drawn on a padded canvas the same for every frame of a direction."""
    h, w = sprite.shape[:2]
    legs, hem, bottom = leg_mask(sprite)
    phase = 2 * math.pi * f / WALK
    canvas = np.zeros((h + 2 * PAD, w + 2 * PAD, 4), np.uint8)
    if d in (0, 4):
        body = old_step(sprite, d, f)
        body = swing_arms(body, d, phase)
        canvas[PAD:PAD + h, PAD:PAD + w] = body
        return canvas
    side = 1 if d in (1, 2, 3) else -1
    hem = HEMS[d]
    below = (np.arange(h)[:, None] >= hem) & (sprite[..., 3] > 0) & ~is_cape(sprite)
    legs = below & ~near_line(sprite.shape, *SWORDS[d], 1.8)
    pants, boots = PANTS, BOOTS
    base = clear_legs(sprite, d, legs, hem)
    base = flutter(base, d, phase, side)
    base = swing_arms(base, d, phase)
    # The body rises a pixel while the legs pass each other.
    bob = 0 if stand else (-1 if abs(math.sin(phase)) < 0.5 else 0)
    ys, xs = np.nonzero(legs)
    mid = (xs.min() + xs.max()) / 2 + PAD
    sx, sy = STRIDE[d]
    spread = 1.0 if d in (2, 6) else 2.0
    layer = np.zeros_like(canvas)
    hipy = hem + PAD + bob
    footy = bottom + PAD
    order = []
    for leg in (0, 1):
        sign = 1 if leg == 0 else -1
        k = 0.0 if stand else STEP[d] * math.sin(phase) * sign
        lift = 0 if stand else (1 if math.cos(phase) * sign > 0.35 else 0)
        hipx = mid + (spread if leg == 0 else -spread) * (1 if d in (1, 7) else (-1 if d in (3, 5) else 0)) * side
        foot = (hipx + sx * k, footy + sy * k - lift)
        # The leg nearer the viewer is drawn last; on a diagonal that is the lower foot.
        depth = foot[1] + (0.5 if leg == 0 else 0)
        order.append((depth, leg, (int(round(hipx)), hipy), (int(round(foot[0])), int(round(foot[1])))))
    for depth, leg, hip, foot in sorted(order):
        far = depth != max(o[0] for o in order)
        draw_leg(layer, hip, foot, side, pants, boots, far)
    drawn = layer[..., 3] > 0
    ring = ndimage.binary_dilation(drawn, np.ones((3, 3))) & ~drawn
    canvas[ring] = (*INK, 255)
    canvas[drawn] = layer[drawn]
    over = np.zeros_like(canvas)
    over[PAD + bob:PAD + bob + h, PAD:PAD + w] = base
    top = over[..., 3] > 0
    canvas[top] = over[top]
    return canvas


def old_step(sprite, d, f):
    legs, hem, bottom = leg_mask(sprite)
    left = split(legs, bottom)
    right = legs & ~left
    base = sprite.copy()
    base[legs] = 0
    out = np.zeros_like(sprite)
    phase = 2 * math.pi * f / WALK
    for part, sign in ((left, 1), (right, -1)):
        ys, xs = np.nonzero(part)
        lift = int(round(max(0.0, math.sin(phase) * sign) * 2))
        ny = ys - lift
        keep = (ny >= hem) & (ny >= 0)
        out[ny[keep], xs[keep]] = sprite[ys[keep], xs[keep]]
    over = base[..., 3] > 0
    out[over] = base[over]
    return out


def place_walk(frame, sprite):
    """Puts a padded walk frame where its standing picture would go, so nothing jumps between frames."""
    out = np.zeros((FH, FW, 4), np.uint8)
    h, w = sprite.shape[:2]
    x0 = int(round(FW / 2 - sheet.head_center(sprite))) - PAD
    y0 = FH - sheet.FOOT - h - PAD
    ys, xs = np.nonzero(frame[..., 3] > 0)
    ok = (ys + y0 >= 0) & (ys + y0 < FH) & (xs + x0 >= 0) & (xs + x0 < FW)
    out[ys[ok] + y0, xs[ok] + x0] = frame[ys[ok], xs[ok]]
    return out


def build():
    stand = standing()
    walk = np.zeros((FH * 8, FW * (IDLE + WALK), 4), np.uint8)
    attack = np.zeros((FH * 8, FW * STRIKE * 9, 4), np.uint8)
    for d in range(8):
        sprite = stand[d]
        placed = place(sprite) if d in (0, 4) else place_walk(walk_frame(sprite, d, 0, stand=True), sprite)
        for f in range(IDLE):
            walk[d * FH:(d + 1) * FH, f * FW:(f + 1) * FW] = breathe(placed, f)
        for f in range(WALK):
            walk[d * FH:(d + 1) * FH, (IDLE + f) * FW:(IDLE + f + 1) * FW] = place_walk(walk_frame(sprite, d, f), sprite)
        for t, tool in enumerate(TOOLS):
            for level in range(3):
                for f, frame in enumerate(strike_frames(placed, d, tool, level)):
                    col = (t * 3 + level) * STRIKE + f
                    attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW] = frame
    return walk, attack


def preview(walk, attack):
    z = 4
    names = ["abajo", "abajo-dcha", "derecha", "arriba-dcha", "arriba", "arriba-izq", "izquierda", "abajo-izq"]
    frames = []
    for t in range(WALK):
        img = Image.new("RGBA", (FW * 8 * z, FH * 2 * z), (255, 255, 255, 255))
        for d in range(8):
            a = Image.fromarray(walk[d * FH:(d + 1) * FH, (IDLE + t) * FW:(IDLE + t + 1) * FW]).resize((FW * z, FH * z), Image.NEAREST)
            img.alpha_composite(a, (d * FW * z, 0))
            col = (2 * 3 + 2) * STRIKE + t
            b = Image.fromarray(attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW]).resize((FW * z, FH * z), Image.NEAREST)
            img.alpha_composite(b, (d * FW * z, FH * z))
        frames.append(img.convert("RGB"))
    frames[0].save("/tmp/hero_drawn.gif", save_all=True, append_images=frames[1:], duration=120, loop=0)
    strip = Image.new("RGBA", (FW * 12 * 3, FH * 8 * 3), (255, 255, 255, 255))
    for d in range(8):
        for c in range(12):
            a = Image.fromarray(walk[d * FH:(d + 1) * FH, c * FW:(c + 1) * FW]).resize((FW * 3, FH * 3), Image.NEAREST)
            strip.alpha_composite(a, (c * FW * 3, d * FH * 3))
    strip.save("/tmp/hero_drawn_walk.png")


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


if __name__ == "__main__":
    main()
