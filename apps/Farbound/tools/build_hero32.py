"""Rafa's adventurer (his front and back pictures, tools/source/rafa_hero_front.png and _back.png) drawn on
the 3D skeleton of rig_hero.py at 32-bit detail, so every one of the 8 directions, the walk, the breathing
and the strikes come from the same body and stay consistent: legs alternate, and the cape, backpack and
sheathed sword keep their place on the body (the sword always on his left hip).

Frames are 72 x 100 pixels, shown at 36 x 50 points. Writes into Resources/:
  hero_walk.png    8 rows (directions, clockwise from facing the viewer) x 20: 8 breathing + 12 walking
  hero_attack.png  8 rows x 72: (pickaxe, axe, sword) x 3 levels x 8 strike frames
  hero_walk_mask.png, hero_attack_mask.png  which creator colour each pixel follows (red channel)
python3 tools/build_hero32.py --preview -> /tmp/hero32_*.png / .gif on white
"""
import math
import os
import sys

sys.argv.append("--bits=32")
import numpy as np
from PIL import Image
from scipy import ndimage

import build_hero_rig as rig
from build_hero_rig import Layer, depth_of, layer_for, draw_tool_sprite, frame_poses
from rig_hero import View, box, v

# Big head and short legs like his pictures (about two and a half heads tall), at 32-bit detail.
rig.PROFILE = dict(scale=1.0, head=1.85, legs=0.62, w=72, h=100, ground=93)
rig.FW, rig.FH = 72, 100
FW, FH = rig.FW, rig.FH
FOOT = FH - rig.PROFILE["ground"]
OUT = rig.OUT
INK = (36, 18, 22)
IDLE, WALK, STRIKE = rig.IDLE, rig.WALK, rig.STRIKE
TOOLS = ["pickaxe", "axe", "sword"]

# Colours picked from his pictures.
SKIN = (248, 196, 140)
HAIR = (196, 86, 34)
TUNIC = (38, 140, 132)
CAPE = (210, 46, 40)
PANTS = (54, 86, 132)
BOOTS = (146, 84, 44)
LEATHER = (150, 92, 48)
BEDROLL = (52, 130, 120)
CREAM = (250, 222, 150)
GOLD = (246, 200, 50)

# Creator groups (Hero.swift LookSlot raw values).
G_NONE, G_HAIR, G_SKIN, G_TUNIC, G_CAPE, G_PANTS = 0, 1, 2, 3, 4, 5

# (slot, style, colour, group) for the rig's own wardrobe layers.
WARDROBE = [
    ("body", "base", SKIN, G_SKIN),
    ("bottom", "pants", PANTS, G_PANTS),
    ("shoes", "tallboots", BOOTS, G_NONE),
    ("top", "tunic", TUNIC, G_TUNIC),
    ("cape", "cape", CAPE, G_CAPE),
    ("cape", "scarf", CAPE, G_CAPE),
    ("hair", "spiky", HAIR, G_HAIR),
    ("face", "bright", HAIR, G_HAIR),
]


def tinted(img, color):
    out = img.copy()
    m = out[..., 3] > 0
    out[m, :3] = np.clip(out[m, :3].astype(float) * np.array(color) / 234, 0, 255).astype(np.uint8)
    return out


def gear_layers(view, j):
    """His own kit, not in the wardrobe: bracers, belt and buckle, chest strap, backpack with bedroll, and
    the sword in its sheath on his left hip. Each piece: (image, depth image, group)."""
    pelvis, chest, neck = j["pelvis"], j["chest"], j["neck"]
    out = []

    def piece(fn, d, group=G_NONE, bias=0.12):
        L = Layer(view, bias, j)
        L.at(d, lambda: fn(L))
        img, fx, z = L.render()
        img[fx[..., 3] > 0] = fx[fx[..., 3] > 0]
        out.append((img, z, group))

    # Bracers on both forearms (cream), over the sleeves.
    for side in ("r", "l"):
        el, ha = j["elbow_" + side], j["hand_" + side]
        d = (depth_of(view, el) + depth_of(view, ha)) / 2 + 0.2 + (1.5 if side == "r" and j.get("tool") else 0)

        def bracer(L, el=el, ha=ha):
            k = L.mat(CREAM, 4)
            L.capsule(k, el + (ha - el) * 0.25, el + (ha - el) * 0.8, 4.0, 3.6)
        piece(bracer, d)

    # Belt with a gold buckle in front.
    def belt(L):
        k = L.mat(LEATHER, 4)
        L.hull(k, box(pelvis, 5.4, 3.9, 2.6) + box(pelvis, 5.4, 3.9, 4.4))
        if view.f[1] > -0.2:
            x, y, _ = L.p(pelvis + v(0, 3.5, 4.2))
            pts = [(int(x) + dx, int(y) + dy) for dx in (-2, -1, 0, 1) for dy in (-1, 0, 1)]
            L.s.color(GOLD, pts)
            L.s.color((140, 90, 30), [(int(x) - 1, int(y)), (int(x), int(y))])
    piece(belt, depth_of(view, pelvis + v(0, 3, 4)) + 0.4, bias=0.1)

    # Strap from the right shoulder across the chest to the left hip.
    def strap(L):
        k = L.mat(LEATHER, 4)
        L.capsule(k, chest + v(4.6, 4.6, 3.4), pelvis + v(-4.6, 4.0, 3.6), 2.0, 2.0)
    if view.f[1] > -0.35:
        piece(strap, depth_of(view, chest + v(0, 0, 3.6)) + 0.5, bias=0.11)

    # Backpack and the bedroll on top of it.
    def pack(L):
        k = L.mat(LEATHER, 5)
        L.hull(k, box(chest + v(0, -0.5, -5.4), 5.4, 3.0, 0) + box(pelvis + v(0, 3.0, -5.0), 5.6, 3.2, 0))
        if view.f[1] < -0.3:
            flap = L.mat((178, 112, 58), 4)
            L.hull(flap, box(chest + v(0, -3.0, -8.6), 4.4, 0.3, 0) + box(chest + v(0, -7.6, -8.6), 4.4, 0.3, 0))
            x, y, _ = L.p(chest + v(0, -7.0, -8.8))
            L.s.color(GOLD, [(int(x), int(y)), (int(x) - 1, int(y))])
    piece(pack, depth_of(view, chest + v(0, -5, -8.5)), bias=0.06)

    def bedroll(L):
        k = L.mat(BEDROLL, 5)
        L.capsule(k, chest + v(-8.6, 3.0, -5.6), chest + v(8.6, 3.0, -5.6), 6.4, 6.4)
        band = L.mat(LEATHER, 3)
        for sx in (-3.4, 3.4):
            L.capsule(band, chest + v(sx, 0.0, -5.6), chest + v(sx, 6.0, -5.6), 1.3, 1.3)
    piece(bedroll, depth_of(view, chest + v(0, 3.0, -8.5)), bias=0.07)

    # The sheathed sword on the left hip, hilt up in front, tip down behind.
    hilt = pelvis + v(-5.6, 6.5, 2.2)
    tip = pelvis + v(-8.0, -15.0, -5.5)

    def sheath(L):
        k = L.mat((116, 72, 40), 4)
        L.capsule(k, hilt + (tip - hilt) * 0.12, tip, 2.6, 2.2)
        x, y, _ = L.p(tip)
        L.s.color(GOLD, [(int(x) + dx, int(y) + dy) for dx in (-1, 0, 1) for dy in (-1, 0)])
        guard = L.p(hilt + (tip - hilt) * 0.1)
        L.s.color(GOLD, [(int(guard[0]) + dx, int(guard[1])) for dx in (-2, -1, 0, 1, 2)])
        top = L.p(hilt)
        L.s.color((90, 56, 34), [(int(top[0]), int(top[1]) + dy) for dy in (0, 1, 2)])
        L.s.color(GOLD, [(int(top[0]), int(top[1]) - 1)])
    piece(sheath, depth_of(view, pelvis + v(-7, -4, -1)), bias=0.13)
    return out


def compose(view, j, tool=None, level=0):
    """Stacks every layer of one frame, nearest pixel wins; returns the picture and its creator groups."""
    h, w = FH, FW
    out = np.zeros((h, w, 4), np.uint8)
    zbuf = np.full((h, w), -1, np.int64)
    owner = np.full((h, w), -1, np.int64)
    group = np.zeros((h, w), np.uint8)
    entries = []
    for slot, style, color, g in WARDROBE:
        a, b, z = layer_for(slot, style, view, j, False)
        entries.append((tinted(a, color), z, g))
        entries.append((b, z, G_NONE))
    entries += gear_layers(view, j)
    for index, (img, z, g) in enumerate(entries):
        depth = z[..., 0].astype(np.int64) * 256 + z[..., 1]
        solid = img[..., 3] > 0
        win = solid & (depth >= zbuf)
        out[win] = img[win]
        out[win, 3] = 255
        zbuf[win] = depth[win]
        owner[win] = index // 1
        group[win] = g
    solid = out[..., 3] > 0
    line = np.zeros((h, w), bool)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        o = np.roll(owner, (dy, dx), (0, 1))
        zz = np.roll(zbuf, (dy, dx), (0, 1))
        line |= solid & (o >= 0) & (o != owner) & (zz > zbuf + 64)
    out[line, :3] = (out[line, :3] * 0.7).astype(np.uint8)
    if tool:
        img, front = draw_tool_sprite(view, j, tool, level)
        t = np.array(img)
        m = t[..., 3] > 0
        if front:
            out[m] = t[m]
            group[m] = G_NONE
        else:
            m &= ~solid
            out[m] = t[m]
            group[m] = G_NONE
    solid = out[..., 3] > 0
    ring = ndimage.binary_dilation(solid, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    out[ring] = (*INK, 255)
    group[ring] = G_NONE
    return out, group


def build():
    walk = np.zeros((FH * 8, FW * (IDLE + WALK), 4), np.uint8)
    walk_mask = np.zeros_like(walk)
    attack = np.zeros((FH * 8, FW * STRIKE * 9, 4), np.uint8)
    attack_mask = np.zeros_like(attack)
    walk_poses = frame_poses("walk")
    for d in range(8):
        view = View(d)
        for c, j in enumerate(walk_poses):
            j["tool"] = False
            img, g = compose(view, j)
            walk[d * FH:(d + 1) * FH, c * FW:(c + 1) * FW] = img
            walk_mask[d * FH:(d + 1) * FH, c * FW:(c + 1) * FW, 0] = g
        for t, tool in enumerate(TOOLS):
            from rig_hero import pose
            for level in range(3):
                for f in range(STRIKE):
                    j = pose("attack", f / STRIKE, tool)
                    j["tool"] = True
                    img, g = compose(view, j, tool, level)
                    col = (t * 3 + level) * STRIKE + f
                    attack[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW] = img
                    attack_mask[d * FH:(d + 1) * FH, col * FW:(col + 1) * FW, 0] = g
    walk_mask[..., 3] = 255
    attack_mask[..., 3] = 255
    return walk, walk_mask, attack, attack_mask


def preview_quick():
    """Front and back standing next to his pictures, and the 8 directions, on white."""
    z = 4
    j = frame_poses("walk")[0]
    j["tool"] = False
    row = [compose(View(d), j)[0] for d in range(8)]
    img = Image.new("RGBA", (FW * 8 * z, FH * z), (255, 255, 255, 255))
    for d, a in enumerate(row):
        img.alpha_composite(Image.fromarray(a).resize((FW * z, FH * z), Image.NEAREST), (d * FW * z, 0))
    img.convert("RGB").save("/tmp/hero32_dirs.png")


def main():
    if "--quick" in sys.argv:
        preview_quick()
        return
    walk, walk_mask, attack, attack_mask = build()
    if "--preview" in sys.argv:
        np.save("/tmp/hero32_walk.npy", walk)
        np.save("/tmp/hero32_attack.npy", attack)
        return
    Image.fromarray(walk).save(os.path.join(OUT, "hero_walk.png"))
    Image.fromarray(walk_mask).save(os.path.join(OUT, "hero_walk_mask.png"))
    Image.fromarray(attack).save(os.path.join(OUT, "hero_attack.png"))
    Image.fromarray(attack_mask).save(os.path.join(OUT, "hero_attack_mask.png"))


if __name__ == "__main__":
    main()
