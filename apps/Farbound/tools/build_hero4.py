"""The hero from Rafa's four-direction sheet (tools/source/rafa_hero4_sheet.png: rows down, right, up, left,
8 walking frames each, drawn at about 4 screen pixels per art pixel on a soft background with alpha).

Each figure is cut out by its own outline (the frames are not on an exact grid), reduced to its art pixels and
lined up by its feet and head. His four rows are used as drawn. The four diagonals are made from his front and
back rows turned a little round the body's vertical axis: the middle of the head and body moves towards the
way he faces while the outline stays where it is, so the face (or the back of the head) shows in three
quarters, with his own pixels, palette and step timing. The sword on his back stays over his right shoulder.

python3 tools/build_hero4.py --preview  -> /tmp/hero4_walk.png (white background) and /tmp/hero4.gif
python3 tools/build_hero4.py              -> Resources/hero_walk, hero_attack, their masks and merchant.png
python3 tools/build_hero4.py --page DIR -> the same, plus DIR/walk.png and DIR/attack.png for the test page
"""
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.cluster.vq import kmeans2

from build_hero_sheet import OUT, STRIKE, TOOLS, hsv, strike_frames

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "source", "rafa_hero4_sheet.png")
FW, FH, FOOT = 64, 64, 4
IDLE, WALK = 4, 8
SCALE = 4                       # screen pixels per art pixel in his sheet
CELL_W, CELL_H = 192, 256       # his sheet's spacing (only used to tell which figure is which)
# Game direction (0 down, clockwise, 2 right) -> his row, or (his row, turn in degrees) for a diagonal.
ROWS = {0: 0, 2: 1, 4: 2, 6: 3}
TURNS = {1: (0, 24), 7: (0, -24), 3: (2, -24), 5: (2, 24)}
NECK = {0: 26, 2: 24}           # rows above this are the head, turned a little more than the body
BODY_SHARE = 0.6


def cut_figures():
    """{(row, frame): RGBA art-pixel sprite}, cut by connected alpha, box-reduced, sharing one palette."""
    im = np.array(Image.open(SOURCE).convert("RGBA"))
    solid = im[..., 3] > 128
    lab, n = ndimage.label(solid, np.ones((3, 3)))
    figures = {}
    for i, sl in enumerate(ndimage.find_objects(lab)):
        if (lab[sl] == i + 1).sum() < 2000:
            continue
        cy, cx = (sl[0].start + sl[0].stop) / 2, (sl[1].start + sl[1].stop) / 2
        crop = im[sl].copy()
        crop[lab[sl] != i + 1] = 0
        figures[(int(cy // CELL_H), int(cx // CELL_W))] = reduce(crop)
    pixels = np.concatenate([f[f[..., 3] > 0][:, :3] for f in figures.values()]).astype(float)
    palette, _ = kmeans2(pixels, 48, minit="++", seed=1)
    for f in figures.values():
        on = f[..., 3] > 0
        p = f[on][:, :3].astype(float)
        f[on, :3] = palette[((p[:, None] - palette[None]) ** 2).sum(2).argmin(1)].astype(np.uint8)
    return figures


def reduce(crop):
    h, w = crop.shape[:2]
    H, W = -(-h // SCALE), -(-w // SCALE)
    pad = np.zeros((H * SCALE, W * SCALE, 4), np.uint8)
    pad[:h, :w] = crop
    f = pad.astype(float).reshape(H, SCALE, W, SCALE, 4).transpose(0, 2, 1, 3, 4).reshape(H, W, -1, 4)
    alpha = f[..., 3] / 255
    rgb = (f[..., :3] * alpha[..., None]).sum(2) / np.maximum(alpha.sum(2), 1e-6)[..., None]
    out = np.zeros((H, W, 4), np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255)
    out[..., 3] = np.where(alpha.mean(2) > 0.45, 255, 0)
    return out


def axes(sprite, neck):
    """Middle and half-width of the head and of the chest: the axis each part is turned round."""
    a = sprite[..., 3] > 0
    _, xs = np.nonzero(a[:neck])
    head = ((np.percentile(xs, 3) + np.percentile(xs, 97)) / 2, (np.percentile(xs, 97) - np.percentile(xs, 3)) / 2)
    _, xs = np.nonzero(a[neck:neck + 12])
    body = (np.median(xs), (np.percentile(xs, 85) - np.percentile(xs, 15)) / 2)
    return head, body


def turn_row(row, centre, radius, phi):
    """theta' = theta + phi * cos(theta) on a cylinder: the middle moves by phi, the edges stay put."""
    out = np.zeros_like(row)
    theta = np.linspace(-math.pi / 2, math.pi / 2, 2001)
    moved = theta + phi * np.cos(theta)
    for x in range(len(row)):
        u = (x + 0.5 - centre) / radius
        sx = centre + radius * math.sin(np.interp(math.asin(u), moved, theta)) if abs(u) < 1 else x + 0.5
        xi = int(math.floor(sx))
        if 0 <= xi < len(row):
            out[x] = row[xi]
    return out


def turn(sprite, frame0, neck, degrees, pad=4):
    sprite = np.pad(sprite, ((0, 0), (pad, pad), (0, 0)))
    (hc, hr), (bc, br) = axes(np.pad(frame0, ((0, 0), (pad, pad), (0, 0))), neck)
    phi = math.radians(degrees)
    out = np.zeros_like(sprite)
    for y in range(sprite.shape[0]):
        out[y] = turn_row(sprite[y], hc, hr, phi) if y < neck else turn_row(sprite[y], bc, br, phi * BODY_SHARE)
    return out


def trim(sprite):
    ys, xs = np.nonzero(sprite[..., 3] > 0)
    return sprite[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def head_middle(sprite):
    """Middle of the head between the ears (rows 10-22), steadier than the spiky top."""
    a = sprite[..., 3] > 0
    _, xs = np.nonzero(a[10:22])
    return (np.percentile(xs, 5) + np.percentile(xs, 95)) / 2


def place(sprite, dy=0):
    out = np.zeros((FH, FW, 4), np.uint8)
    h, w = sprite.shape[:2]
    x0 = int(round(FW / 2 - head_middle(sprite)))
    y0 = FH - FOOT - h + dy
    ys, xs = np.nonzero(sprite[..., 3] > 0)
    ok = (ys + y0 >= 0) & (ys + y0 < FH) & (xs + x0 >= 0) & (xs + x0 < FW)
    out[ys[ok] + y0, xs[ok] + x0] = sprite[ys[ok], xs[ok]]
    return out


def directions(figures):
    """{game direction: [8 walking sprites]}."""
    out = {d: [trim(figures[(row, f)]) for f in range(WALK)] for d, row in ROWS.items()}
    for d, (row, degrees) in TURNS.items():
        frame0 = figures[(row, 0)]
        out[d] = [trim(turn(figures[(row, f)], frame0, NECK[row], degrees)) for f in range(WALK)]
    return out


def standing_index(frames):
    """The frame whose feet are closest together, used for standing still."""
    return int(np.argmin([np.ptp(np.nonzero(f[-4:, :, 3].any(0))[0]) for f in frames]))


def breathe(frame, f):
    """Standing still: the body above the hips sinks a pixel on the out-breath."""
    if f in (0, 1):
        return frame
    out = frame.copy()
    ys = np.nonzero(frame[..., 3].any(1))[0]
    hips = ys[0] + int((ys[-1] - ys[0]) * 0.72)
    out[ys[0] + 1:hips + 1] = frame[ys[0]:hips]
    out[ys[0]] = 0
    return out


def build():
    figures = cut_figures()
    walk = np.zeros((FH * 8, FW * (IDLE + WALK), 4), np.uint8)
    for d, frames in directions(figures).items():
        stand = place(frames[standing_index(frames)])
        for f in range(IDLE):
            walk[d * FH:(d + 1) * FH, f * FW:(f + 1) * FW] = breathe(stand, f)
        for f, sprite in enumerate(frames):
            walk[d * FH:(d + 1) * FH, (IDLE + f) * FW:(IDLE + f + 1) * FW] = place(sprite)
    return walk


def check(sheet):
    for r in range(sheet.shape[0] // FH):
        for c in range(sheet.shape[1] // FW):
            a = sheet[r * FH:(r + 1) * FH, c * FW:(c + 1) * FW, 3] > 0
            assert not (a[0].any() or a[-1].any() or a[:, 0].any() or a[:, -1].any()), (r, c)


def preview(walk):
    z = 4
    order = [0, 1, 2, 3, 4, 5, 6, 7]
    frames = []
    for t in range(WALK):
        img = Image.new("RGBA", (FW * 8 * z, FH * z), (255, 255, 255, 255))
        for i, d in enumerate(order):
            a = walk[d * FH:(d + 1) * FH, (IDLE + t) * FW:(IDLE + t + 1) * FW]
            img.alpha_composite(Image.fromarray(a).resize((FW * z, FH * z), Image.NEAREST), (i * FW * z, 0))
        frames.append(img.convert("RGB"))
    frames[0].save("/tmp/hero4.gif", save_all=True, append_images=frames[1:], duration=110, loop=0)
    sheet = Image.new("RGBA", (walk.shape[1] * 3, walk.shape[0] * 3), (255, 255, 255, 255))
    sheet.alpha_composite(Image.fromarray(walk).resize((walk.shape[1] * 3, walk.shape[0] * 3), Image.NEAREST))
    sheet.convert("RGB").save("/tmp/hero4_walk.png")


def main():
    walk = build()
    check(walk)
    if "--page" in sys.argv:
        Image.fromarray(walk).save(os.path.join(sys.argv[sys.argv.index("--page") + 1], "walk.png"))
    if "--preview" in sys.argv:
        preview(walk)
    else:
        attack = write(walk)
        if "--page" in sys.argv:
            Image.fromarray(attack).save(os.path.join(sys.argv[sys.argv.index("--page") + 1], "attack.png"))




# MARK: - Creator colours, strikes and the game sheets

GROUPS = dict(none=0, hair=1, skin=2, tunic=3, cape=4, pants=5)


def classify(frame):
    """Which creator colour each pixel follows: brown hair on the head, light skin, red scarf and cape, the
    grey-blue armour above the hips (tunic) and below them (pants). Gloves, boots, belts and the sword stay."""
    a = frame[..., 3] > 0
    groups = np.zeros(a.shape, np.uint8)
    if not a.any():
        return groups
    h, s, v = hsv(frame)
    ys = np.nonzero(a.any(1))[0]
    top, bottom = ys[0], ys[-1]
    yy = np.arange(a.shape[0])[:, None] * np.ones((1, a.shape[1]))
    head = yy < top + (bottom - top) * 0.5
    hips = yy >= top + (bottom - top) * 0.74
    outline = v < 0.16
    rgb = frame[..., :3].astype(float)
    red = ((h < 14) | (h > 335)) & (s > 0.5) & (rgb[..., 0] > 100) & (rgb[..., 1] < 0.42 * rgb[..., 0])
    skin = (h > 8) & (h < 40) & (s > 0.12) & (s < 0.5) & (v > 0.68)
    grey = (s < 0.3) & ~outline & ~skin
    brown = (h >= 5) & (h < 45) & (s >= 0.3) & ~skin & ~red & ~outline
    groups[a & red] = GROUPS["cape"]
    groups[a & grey & ~head & ~hips] = GROUPS["tunic"]
    groups[a & grey & hips] = GROUPS["pants"]
    groups[a & brown & head] = GROUPS["hair"]
    groups[a & skin] = GROUPS["skin"]
    return groups


def mask_of(sheet):
    m = np.zeros(sheet.shape, np.uint8)
    for y in range(0, sheet.shape[0], FH):
        for x in range(0, sheet.shape[1], FW):
            m[y:y + FH, x:x + FW, 0] = classify(sheet[y:y + FH, x:x + FW])
    m[..., 3] = 255
    return m


# The colour each creator slot is drawn in on this hero (the first colour of each list in Hero.swift).
ORIGINAL = {GROUPS["hair"]: (98, 52, 41), GROUPS["skin"]: (228, 171, 142), GROUPS["tunic"]: (73, 72, 78),
            GROUPS["cape"]: (156, 50, 51), GROUPS["pants"]: (73, 72, 78)}
MERCHANT = {GROUPS["hair"]: (150, 150, 160), GROUPS["tunic"]: (88, 50, 110), GROUPS["cape"]: (170, 128, 40),
            GROUPS["pants"]: (92, 64, 44)}
GLOVE, ARMOUR = (104, 62, 46), (82, 82, 92)


def strikes(walk):
    """Pickaxe, axe and sword at three levels in every direction: his standing frame leans into the swing
    while a gloved, armoured arm sweeps the tool round him (behind him when he faces away)."""
    attack = np.zeros((FH * 8, FW * STRIKE * 9, 4), np.uint8)
    for d in range(8):
        stand = walk[d * FH:(d + 1) * FH, :FW]
        for t, tool in enumerate(TOOLS):
            for level in range(3):
                for f, frame in enumerate(strike_frames(stand, d, tool, level, skin=GLOVE, sleeve=ARMOUR)):
                    col = (t * 3 + level) * STRIKE + f
                    attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW] = frame
    return attack


def merchant(walk):
    """The merchant: this hero facing the viewer, breathing, in his own colours."""
    frames = walk[:FH, :IDLE * FW].copy()
    groups = mask_of(frames)[..., 0]
    out = frames.astype(float)
    for g, colour in MERCHANT.items():
        m = (groups == g) & (frames[..., 3] > 0)
        out[m, :3] = np.clip(out[m, :3] * np.array(colour) / np.array(ORIGINAL[g]), 0, 255)
    return out.astype(np.uint8)


def write(walk):
    attack = strikes(walk)
    check(attack)
    Image.fromarray(walk).save(os.path.join(OUT, "hero_walk.png"))
    Image.fromarray(attack).save(os.path.join(OUT, "hero_attack.png"))
    Image.fromarray(mask_of(walk)).save(os.path.join(OUT, "hero_walk_mask.png"))
    Image.fromarray(mask_of(attack)).save(os.path.join(OUT, "hero_attack_mask.png"))
    Image.fromarray(merchant(walk)).save(os.path.join(OUT, "merchant.png"))
    return attack


if __name__ == "__main__":
    main()
