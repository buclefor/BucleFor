"""Brings the world, the enemies and the icons into the look of Rafa's hero sheet.

His hero is drawn with chunky pixels (one pixel = one point), saturated colour ramps that shift hue from
dark to light, and a dark warm outline. This pass:
  * turns @2x world props into 1x pictures of the same size in points (each 2 x 2 block becomes one pixel),
  * snaps every colour to one shared palette: the hero's own colours plus ramps made the same way for the
    colours he does not use (leaves, stone, water, sand, blossom, gems),
  * inks the silhouette with the hero's outline colour.

Run after build_world.py / build_creatures.py / build_art.py:
python3 tools/style_pass.py             -> rewrites the pictures in Resources/
python3 tools/style_pass.py --preview   -> /tmp/style_before_after.png (white background, nothing written)
"""
import colorsys
import glob
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.cluster.vq import kmeans2

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(os.path.dirname(HERE), "Resources")
HERO = os.path.join(HERE, "source", "rafa_hero_sheet.png")
INK = (36, 18, 22)

# World props drawn at double density: made chunky like the hero.
PROPS = ["res_*@2x.png"]
# Already one pixel per point: only colours and outline.
SPRITES = ["enemy_*.png", "stall.png", "forge.png", "campfire.png", "tool_*.png", "ui_bag.png", "ui_gear.png",
           "ui_heart.png", "ui_heart_empty.png", "ui_lock.png"]
# Full pictures (no see-through edge): chunky pixels and the palette, no outline.
SCENES = ["title_bg_wide@2x.png", "title_bg_tall@2x.png"]
# Icons keep their finer pixels (they are shown small in menus) and only take the palette.
ICONS = ["item_*@2x.png"]
# Sheets whose frames sit side by side: the outline must not run across two frames.
FRAMED = {"enemy_slime.png": 34, "enemy_beetle.png": 38, "enemy_bat.png": 38, "enemy_scorpion.png": 42,
          "enemy_golem.png": 38, "enemy_shroom.png": 32, "forge.png": 50, "campfire.png": 26}


def ramp(hue, sat, steps=6, light=(0.16, 0.92)):
    """A colour ramp in the hero's manner: dark tones lean toward purple, light ones toward yellow."""
    out = []
    for i in range(steps):
        t = i / (steps - 1)
        h = (hue + (-0.06 * (1 - t) + 0.04 * t)) % 1.0
        if 0.1 < hue < 0.2:                 # yellows stay yellow at the top
            h = hue + 0.02 * (t - 0.5)
        v = light[0] + (light[1] - light[0]) * t
        s = sat * (1.05 - 0.35 * t ** 2)
        r, g, b = colorsys.hsv_to_rgb(h, min(1, s), v)
        out.append((int(r * 255), int(g * 255), int(b * 255)))
    return out


def palette():
    hero = np.array(Image.open(HERO).convert("RGBA"))
    px = hero[hero[..., 3] > 0][:, :3].astype(float)
    centres, _ = kmeans2(px, 28, minit="++", seed=3)
    colors = [tuple(int(c) for c in centre) for centre in centres]
    extra = []
    extra += ramp(0.30, 0.70)                # leaves
    extra += ramp(0.38, 0.55)                # pine needles, moss
    extra += ramp(0.70, 0.16, light=(0.18, 0.88))   # stone (slightly violet grey)
    extra += ramp(0.08, 0.10, light=(0.22, 0.95))   # pale stone, snow shadow
    extra += ramp(0.57, 0.65)                # water, ice, diamond
    extra += ramp(0.10, 0.45, light=(0.35, 0.96))   # sand
    extra += ramp(0.93, 0.45, light=(0.40, 0.98))   # blossom pink
    extra += ramp(0.78, 0.55)                # purple (bat, shroom shade)
    extra += ramp(0.13, 0.85, light=(0.35, 1.0))    # gold, coins
    extra += ramp(0.05, 0.70)                # copper, rust
    extra += [(250, 250, 248), (255, 236, 200), INK]
    return np.array(colors + extra, float)


def to_lab(rgb):
    """A cheap perceptual space: weighted RGB, enough to pick the nearest palette colour."""
    rgb = np.asarray(rgb, float)
    return rgb * np.array([0.30, 0.59, 0.11]) ** 0.5


def snap(img, pal):
    a = np.array(img.convert("RGBA"))
    solid = a[..., 3] > 200
    px = a[solid][:, :3].astype(float)
    d = ((to_lab(px)[:, None, :] - to_lab(pal)[None, :, :]) ** 2).sum(2)
    a[solid, :3] = pal[d.argmin(1)].astype(np.uint8)
    return a


def reduce2x(img):
    """Each 2 x 2 block becomes one pixel: solid if most of it is, coloured by its darkest solid pixel when
    it holds an outline pixel, else by its average (so thin dark lines survive)."""
    a = np.array(img.convert("RGBA")).astype(int)
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    a = a[:h, :w]
    blocks = a.reshape(h // 2, 2, w // 2, 2, 4).transpose(0, 2, 1, 3, 4).reshape(h // 2, w // 2, 4, 4)
    alpha = blocks[..., 3] > 200          # see-through pixels (soft ground shadows) are kept apart
    count = alpha.sum(2)
    soft = blocks[..., 3].mean(2)
    lum = blocks[..., :3].sum(3) + (~alpha) * 9999
    darkest = np.take_along_axis(blocks, lum.argmin(2)[..., None, None].repeat(4, 3), 2)[:, :, 0]
    mean = (blocks[..., :3] * alpha[..., None]).sum(2) / np.maximum(count, 1)[..., None]
    is_ink = darkest[..., :3].sum(2) < 150
    out = np.zeros((h // 2, w // 2, 4), np.uint8)
    out[..., :3] = np.where(is_ink[..., None], darkest[..., :3], mean).astype(np.uint8)
    out[..., 3] = np.where(count >= 2, 255, 0)
    shadow = (count < 2) & (soft > 0)
    out[shadow, :3] = blocks[..., :3].mean(2)[shadow].astype(np.uint8)
    out[shadow, 3] = soft[shadow].astype(np.uint8)
    return out


def ink(a, frame_width=None):
    """The outermost solid pixels take the outline colour (inside each frame of a sheet); soft shadows are
    not part of the silhouette."""
    solid = a[..., 3] > 200
    edge = np.zeros_like(solid)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        shifted = np.zeros_like(solid)
        ys = slice(max(0, dy), solid.shape[0] + min(0, dy))
        yd = slice(max(0, -dy), solid.shape[0] + min(0, -dy))
        xs = slice(max(0, dx), solid.shape[1] + min(0, dx))
        xd = slice(max(0, -dx), solid.shape[1] + min(0, -dx))
        shifted[yd, xd] = solid[ys, xs]
        if dx and frame_width:
            # Neighbours across a frame line do not count: treat them as empty.
            cols = np.arange(solid.shape[1])
            cross = (cols % frame_width == 0) if dx == -1 else (cols % frame_width == frame_width - 1)
            shifted[:, cross] = False
        edge |= solid & ~shifted
    out = a.copy()
    out[edge, :3] = INK
    return out


def jobs():
    for pattern in PROPS:
        for path in sorted(glob.glob(os.path.join(RES, pattern))):
            yield path, path.replace("@2x.png", ".png"), "prop"
    for pattern in SCENES:
        for path in sorted(glob.glob(os.path.join(RES, pattern))):
            yield path, path.replace("@2x.png", ".png"), "scene"
    for pattern in SPRITES:
        for path in sorted(glob.glob(os.path.join(RES, pattern))):
            yield path, path, "sprite"
    for pattern in ICONS:
        for path in sorted(glob.glob(os.path.join(RES, pattern))):
            yield path, path, "icon"


def styled(path, kind, pal):
    img = Image.open(path).convert("RGBA")
    if kind in ("prop", "scene"):
        a = reduce2x(img)
        a = snap(Image.fromarray(a), pal)
        return ink(a) if kind == "prop" else a
    a = snap(img, pal)
    if kind == "sprite":
        a = ink(a, FRAMED.get(os.path.basename(path)))
    return a


def main():
    pal = palette()
    if "--preview" in sys.argv:
        pairs = []
        for src, _, kind in jobs():
            before = Image.open(src).convert("RGBA")
            after = Image.fromarray(styled(src, kind, pal))
            if kind == "prop":
                after = after.resize(before.size, Image.NEAREST)
            pairs.append((before, after))
        wide = [p for p in pairs if p[0].width > 120]
        small = [p for p in pairs if p[0].width <= 120]
        rows = []
        x = y = 0
        width = 1400
        out = Image.new("RGBA", (width, 2400), (255, 255, 255, 255))
        rowh = 0
        for before, after in small + wide:
            w = before.width * 2 + 6
            if x + w > width:
                x, y = 0, y + rowh + 10
                rowh = 0
            out.alpha_composite(before, (x, y))
            out.alpha_composite(after, (x + before.width + 2, y))
            x += w + 10
            rowh = max(rowh, before.height)
        out = out.crop((0, 0, width, y + rowh + 4))
        out.resize((out.width * 2, out.height * 2), Image.NEAREST).save("/tmp/style_before_after.png")
        return
    for src, dst, kind in list(jobs()):
        a = styled(src, kind, pal)
        Image.fromarray(a).save(dst)
        if dst != src:
            os.remove(src)
        print("styled", os.path.basename(dst))


if __name__ == "__main__":
    main()
