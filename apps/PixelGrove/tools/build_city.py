#!/usr/bin/env python3
"""Paint an open city district (wide avenues, sidewalks, apartment blocks, a plaza)
as detailed pixel art in a classic top-down RPG view.

Output (in Resources/):
  city_base_<row>_<col>.png  ground and buildings, drawn under characters
  city_top_<row>_<col>.png   tree canopies and lamp heads, drawn over characters
  city_collision.bin         8 px cells; bit 0 blocked, bit 1 street, bit 2 under a canopy.
                             Header: uint16 columns, uint16 rows. Row 0 is the top of the map.
  city_info.json             map size, cell size and the hero's start point
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

OUT = Path(sys.argv[1])
W, H = 4096, 3072
CHUNK, CELL = 1024, 8
FLOOR = 46
rng = np.random.default_rng(11)

YY, XX = np.mgrid[0:H, 0:W]
BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + 0.5) / 16 - 0.5
DITHER = BAYER[YY % 4, XX % 4].astype(np.float32)


def rgb(value):
    return np.array([(value >> 16) & 255, (value >> 8) & 255, value & 255], dtype=np.float32)


def noise(scale, seed, shape=(H, W)):
    small = np.random.default_rng(seed).random((shape[0] // scale + 3, shape[1] // scale + 3)).astype(np.float32)
    return np.clip(ndimage.zoom(small, scale, order=3)[:shape[0], :shape[1]], 0, 1)


def bands(value, palette, strength=0.6):
    index = np.clip(np.floor(value * len(palette) + DITHER[:value.shape[0], :value.shape[1]] * strength), 0, len(palette) - 1).astype(int)
    return np.stack([rgb(c) for c in palette])[index]


image = np.zeros((H, W, 3), dtype=np.float32)
top = np.zeros((H, W, 4), dtype=np.float32)
blocked = np.zeros((H, W), dtype=bool)
street = np.zeros((H, W), dtype=bool)
canopy = np.zeros((H, W), dtype=bool)

# ------------------------------------------------------------------ street plan
ROAD, WALK = 230, 64  # roadway width and sidewalk width, in pixels
AVENUES_Y = [760, 2240]
STREETS_X = [820, 2048, 3276]
road = np.zeros((H, W), dtype=bool)
for y in AVENUES_Y:
    road[y - ROAD // 2:y + ROAD // 2, :] = True
for x in STREETS_X:
    road[:, x - ROAD // 2:x + ROAD // 2] = True
sidewalk = ndimage.binary_dilation(road, structure=np.ones((3, 3)), iterations=WALK) & ~road
grain = noise(2, 1)
broad = noise(48, 2)

asphalt = bands(np.clip(broad * 0.45 + grain * 0.55, 0, 1), [0x3A3D44, 0x42454D, 0x4A4E56, 0x535760], 0.9)
asphalt[(noise(2, 3) > 0.9) & (noise(30, 4) > 0.65)] = rgb(0x2E3036)
tiles = bands(grain * 0.6 + broad * 0.4, [0x9E9A94, 0xADA9A2, 0xBBB7AF], 0.6)
tiles[(XX % 24 == 0) | (YY % 24 == 0)] *= 0.84
tiles[((XX % 24 == 1) | (YY % 24 == 1))] *= 1.06
image[:] = tiles
image[road] = asphalt[road]
street |= road | sidewalk

# Curbs: a lit top edge on the sidewalk side, a dark drop to the road.
curb = sidewalk & ndimage.binary_dilation(road, iterations=5)
image[curb] = rgb(0xC9C5BC)
image[curb & ~ndimage.binary_dilation(road, iterations=2)] = rgb(0xDAD6CD)
image[road & ndimage.binary_dilation(sidewalk, iterations=3)] = rgb(0x2C2E33)

intersections = np.zeros((H, W), dtype=bool)
for y in AVENUES_Y:
    for x in STREETS_X:
        intersections[y - ROAD // 2 - WALK:y + ROAD // 2 + WALK, x - ROAD // 2 - WALK:x + ROAD // 2 + WALK] = True

# Lane markings and zebra crossings.
for y in AVENUES_Y:
    dash = (XX // 40) % 2 == 0
    for offset in (-1, 0, 1):
        line = (YY == y + offset) & dash & road & ~intersections
        image[line] = rgb(0xE8E4DA)
    for lane in (y - ROAD // 4, y + ROAD // 4):
        image[(np.abs(YY - lane) <= 1) & ((XX // 30) % 3 == 0) & road & ~intersections] = rgb(0xCFCBC2)
for x in STREETS_X:
    dash = (YY // 40) % 2 == 0
    image[(np.abs(XX - x) <= 1) & dash & road & ~intersections] = rgb(0xE8E4DA)
for y in AVENUES_Y:
    for x in STREETS_X:
        for cx in (x - ROAD // 2 - 34, x + ROAD // 2 + 4):  # crossings over the avenue
            zone = (XX >= cx) & (XX < cx + 30) & (np.abs(YY - y) < ROAD // 2 - 6) & ((YY // 12) % 2 == 0)
            image[zone] = rgb(0xE6E2D8)
        for cy in (y - ROAD // 2 - 34, y + ROAD // 2 + 4):  # crossings over the street
            zone = (YY >= cy) & (YY < cy + 30) & (np.abs(XX - x) < ROAD // 2 - 6) & ((XX // 12) % 2 == 0)
            image[zone] = rgb(0xE6E2D8)
image[:] = np.where((road & (noise(60, 5) > 0.78) & (grain > 0.5))[..., None], image * 0.94, image)
for _ in range(60):  # manhole covers
    x, y = int(rng.integers(40, W - 40)), int(rng.integers(40, H - 40))
    if road[y - 10:y + 10, x - 10:x + 10].all():
        disk = (XX[y - 8:y + 9, x - 8:x + 9] - x) ** 2 + (YY[y - 8:y + 9, x - 8:x + 9] - y) ** 2
        patch = image[y - 8:y + 9, x - 8:x + 9]
        patch[disk <= 64] = rgb(0x2B2D31)
        patch[disk <= 49] = rgb(0x4B4E54)
        patch[(disk <= 49) & ((XX[y - 8:y + 9, x - 8:x + 9] + YY[y - 8:y + 9, x - 8:x + 9]) % 4 == 0)] = rgb(0x3A3C41)

# ------------------------------------------------------------------ the plaza
plaza_box = (STREETS_X[0] + ROAD // 2 + WALK, AVENUES_Y[0] + ROAD // 2 + WALK, STREETS_X[1] - ROAD // 2 - WALK, AVENUES_Y[1] - ROAD // 2 - WALK)
px0, py0, px1, py1 = plaza_box
plaza = (XX >= px0) & (XX < px1) & (YY >= py0) & (YY < py1)
stone = bands(grain * 0.5 + broad * 0.5, [0xB9AE9C, 0xC7BCA9, 0xD3C9B7], 0.6)
stone[((XX - px0) % 32 == 0) | ((YY - py0) % 32 == 0)] *= 0.86
image[plaza] = stone[plaza]
street |= plaza
pcx, pcy = (px0 + px1) // 2, (py0 + py1) // 2
lawn_mask = np.zeros((H, W), dtype=bool)
for gx, gy in ((px0 + 60, py0 + 60), (pcx + 70, py0 + 60), (px0 + 60, pcy + 70), (pcx + 70, pcy + 70)):
    gw, gh = (px1 - px0) // 2 - 130, (py1 - py0) // 2 - 130
    lawn_mask[gy:gy + gh, gx:gx + gw] = True
grass = bands(np.clip(noise(5, 6) * 0.6 + grain * 0.4, 0, 1), [0x2E5A26, 0x3A6E2F, 0x4A8239, 0x5B9744], 0.9)
grass[(rng.random((H, W)) < 0.025)] = rgb(0x7DB25A)
image[lawn_mask] = grass[lawn_mask]
lawn_edge = ndimage.binary_dilation(lawn_mask, iterations=4) & ~lawn_mask
image[lawn_edge] = rgb(0xE2DACB)

# Fountain in the middle of the plaza.
dist = np.hypot(XX - pcx, (YY - pcy) * 1.25)
image[dist < 92] = rgb(0xD9D2C4)
image[dist < 84] = rgb(0x8F8879)
water = dist < 78
ripple = (np.sin(dist * 0.35) > 0.6)
image[water] = rgb(0x3D7FB0)
image[water & ripple] = rgb(0x5A9BC8)
image[water & (dist < 30)] = rgb(0x6FB0D8)
image[(dist < 14)] = rgb(0xD9D2C4)
image[(dist < 8)] = rgb(0xEDE8DE)
blocked |= dist < 92

# ------------------------------------------------------------------ buildings
WALLS = [(0xE8E2D6, None), (0xD9CDB5, None), (0xB65A3C, "brick"), (0xC8C2B8, None), (0x9AA3A8, None), (0xEFE9DC, None), (0xA0502F, "brick")]
AWNINGS = [0x2F6B4F, 0xA8322E, 0x2E4A7A, 0xD49A2A, 0x5A3A6A]


def draw_roof(x0, x1, roof_y0, roof_y1, seed):
    """Flat roof with a parapet and rooftop clutter: machinery, solar panels or a terrace with plants."""
    r = np.random.default_rng(seed + 50)
    w, roof_h = x1 - x0, roof_y1 - roof_y0
    if w < 20 or roof_h < 20:
        return
    tone = [0x7C7A76, 0x8A8884, 0x989692] if r.random() < 0.6 else [0x8A7F72, 0x9A8F82, 0xA89D90]
    gravel = bands(np.random.default_rng(seed + 2).random((roof_h, w)).astype(np.float32), tone, 0.0)
    gravel[:6] = rgb(0xD8D4CC)
    gravel[:, :6] = rgb(0xD0CCC4)
    gravel[:, -6:] = rgb(0xB8B4AC)
    gravel[-4:] = rgb(0xC4C0B8)
    gravel[6:9, 6:-6] *= 0.7
    gravel[:, 6:9] *= 0.8
    kind = r.random()
    if kind < 0.3 and w > 120 and roof_h > 90:  # terrace: wooden deck and potted plants
        dx0, dy0, dx1, dy1 = 16, 16, min(w - 16, 16 + int(w * 0.6)), min(roof_h - 12, 16 + int(roof_h * 0.6))
        deck = gravel[dy0:dy1, dx0:dx1]
        deck[:] = rgb(0x9A6E48)
        deck[::6] = rgb(0x7A5434)
        for _ in range(int(r.integers(4, 9))):
            py, px = int(r.integers(dy0 + 4, dy1 - 8)), int(r.integers(dx0 + 4, dx1 - 8))
            gravel[py:py + 8, px:px + 8] = rgb(0x8E4A2A)
            leaf = gravel[py - 6:py + 4, px - 3:px + 11]
            yy, xx = np.mgrid[0:leaf.shape[0], 0:leaf.shape[1]]
            blob = (yy - 5) ** 2 / 25 + (xx - 7) ** 2 / 49 < 1
            leaf[blob] = np.where((xx[blob, None] + yy[blob, None]) % 3 == 0, rgb(0x5A9A44), rgb(0x2E6A2E))
    elif kind < 0.55 and w > 100 and roof_h > 70:  # solar panels
        for py in range(18, roof_h - 30, 26):
            for px in range(18, w - 40, 44):
                panel = gravel[py:py + 20, px:px + 38]
                panel[:] = rgb(0x1E2E50)
                panel[:, ::6] = rgb(0x3A4E78)
                panel[::5] = rgb(0x3A4E78)
                panel[:2] = rgb(0x8A9AB8)
                gravel[py + 20:py + 23, px + 2:px + 40] *= 0.6
    for _ in range(int(r.integers(1, 4))):
        uw, uh = int(r.integers(26, 60)), int(r.integers(18, 34))
        ux, uy = int(r.integers(14, max(15, w - uw - 14))), int(r.integers(14, max(15, roof_h - uh - 10)))
        if uy + uh + 8 >= roof_h or ux + uw + 8 >= w:
            continue
        gravel[uy + 4:uy + uh + 6, ux + 6:ux + uw + 6] *= 0.6  # shadow
        box = gravel[uy:uy + uh, ux:ux + uw]
        box[:] = rgb(0xC4C6C8)
        box[:4] = rgb(0xE2E4E6)
        box[-4:] = rgb(0x8E9094)
        if r.random() < 0.6:  # fan grille
            cy, cx = uh // 2, uw // 2
            yy, xx = np.mgrid[0:uh, 0:uw]
            fan = (yy - cy) ** 2 + (xx - cx) ** 2 < (min(uh, uw) // 3) ** 2
            box[fan] = rgb(0x4A4C50)
            box[fan & ((xx + yy) % 3 == 0)] = rgb(0x6A6C70)
    image[roof_y0:roof_y1, x0:x1] = gravel
    image[roof_y0:roof_y1, x0:x0 + 1] = rgb(0x24262A)
    image[roof_y0:roof_y1, x1 - 1:x1] = rgb(0x24262A)
    image[roof_y0:roof_y0 + 1, x0:x1] = rgb(0x24262A)
    image[roof_y1 - 1:roof_y1, x0:x1] = rgb(0x24262A)
    blocked[roof_y0:roof_y1, x0:x1] = True


def draw_building(x0, x1, base_y, depth, floors, seed):
    """A building whose front wall stands on `base_y`; the roof extends `depth` px behind it."""
    r = np.random.default_rng(seed)
    height = floors * FLOOR + 18
    roof_y0, roof_y1 = base_y - height - depth, base_y - height
    wall_y0 = roof_y1
    wall_color, finish = WALLS[r.integers(len(WALLS))]
    w = x1 - x0
    ys, xs = np.mgrid[wall_y0:base_y, x0:x1]
    local_y, local_x = ys - wall_y0, xs - x0
    wall = np.tile(rgb(wall_color), (base_y - wall_y0, w, 1))
    wall *= (0.94 + 0.06 * np.random.default_rng(seed + 1).random((base_y - wall_y0, w, 1)))
    if finish == "brick":
        mortar = (local_y % 6 == 0) | (((local_x + (local_y // 6) % 2 * 6) % 12) == 0)
        wall[mortar] = wall[mortar] * 0.7 + rgb(0xC8B8A8) * 0.3
    wall[:, :2] *= 1.08
    wall[:, -3:] *= 0.78
    # Cornice and floor bands.
    wall[0:6] = rgb(wall_color) * 1.08
    wall[6:9] = rgb(wall_color) * 0.55
    for f in range(1, floors):
        band = 18 + f * FLOOR
        wall[band - 2:band] *= 0.88
    # Windows on the upper floors.
    window_w, window_h = 20, 26
    spacing = int(r.choice([38, 44, 50]))
    first = (w - (w // spacing) * spacing) // 2 + (spacing - window_w) // 2
    balconies = r.random() < 0.5
    for f in range(floors - 1):
        top_edge = 18 + f * FLOOR + 8
        for wx in range(first, w - window_w, spacing):
            frame = wall[top_edge - 2:top_edge + window_h + 2, wx - 2:wx + window_w + 2]
            frame[:] = rgb(0xEDEBE6)
            glass = wall[top_edge:top_edge + window_h, wx:wx + window_w]
            gy, gx = np.mgrid[0:window_h, 0:window_w]
            reflection = ((gx + gy * 0.6 + seed) % 22) < 5
            glass[:] = rgb(0x30445A) * (0.85 + 0.25 * (1 - gy / window_h))[..., None]
            glass[reflection] = rgb(0x6F8FAE)
            glass[:, window_w // 2] = rgb(0xD8D6D0)
            glass[window_h // 2] = rgb(0xD8D6D0)
            if r.random() < 0.25:  # blinds pulled down
                glass[:window_h // 2] = rgb(0xCFC6B4)
            wall[top_edge + window_h + 2:top_edge + window_h + 5, wx - 4:wx + window_w + 4] = rgb(0xB7B2A8)
            if balconies and f > 0:
                rail = wall[top_edge + window_h - 6:top_edge + window_h + 4, wx - 6:wx + window_w + 6]
                rail[0] = rgb(0x2A2C30)
                rail[:, ::4] = rgb(0x2A2C30)
                rail[-1] = rgb(0x8C8880)
            if r.random() < 0.12:  # air conditioner
                unit = wall[top_edge + window_h + 6:top_edge + window_h + 16, wx + 2:wx + 16]
                unit[:] = rgb(0xD8D8D4)
                unit[2:-2, 2:-2:2] = rgb(0x9A9A96)
    # Ground floor: shop fronts with awnings, or a lobby door.
    shop_top = 18 + (floors - 1) * FLOOR
    shop = wall[shop_top:]
    shop[:] = rgb(0x5A5E64)
    shop[:4] = rgb(wall_color) * 0.7
    sx = 10
    while sx < w - 40:
        width = int(r.integers(70, 130))
        width = min(width, w - sx - 10)
        if width < 40:
            break
        if r.random() < 0.8:
            glass = shop[10:-4, sx:sx + width]
            gy, gx = np.mgrid[0:glass.shape[0], 0:glass.shape[1]]
            glass[:] = rgb(0x1E2A36) * (0.9 + 0.2 * gy / max(glass.shape[0], 1))[..., None]
            glass[((gx + gy + seed) % 34) < 6] = rgb(0x4E6880)
            glass[:, ::max(width // 3, 1)] = rgb(0x8A8E94)
            color = rgb(AWNINGS[r.integers(len(AWNINGS))])
            awning = shop[4:14, sx - 4:sx + width + 4]
            stripes = (np.arange(awning.shape[1]) // 8) % 2 == 0
            awning[:] = np.where(stripes[None, :, None], color, color * 0.6 + 255 * 0.4)
            awning[-2:] *= 0.6
        else:
            door = shop[12:, sx + width // 2 - 14:sx + width // 2 + 14]
            door[:] = rgb(0x3E2C22)
            door[:, 13:15] = rgb(0x22160F)
            door[2:-2, 2:12] = rgb(0x6A8AA4)
            door[2:-2, 16:26] = rgb(0x6A8AA4)
        sx += width + 16
    image[wall_y0:base_y, x0:x1] = wall

    draw_roof(x0, x1, roof_y0, roof_y1, seed)
    image[roof_y0:base_y, x0:x0 + 1] = rgb(0x24262A)
    image[roof_y0:base_y, x1 - 1:x1] = rgb(0x24262A)
    image[roof_y0:roof_y0 + 1, x0:x1] = rgb(0x24262A)
    blocked[roof_y0:base_y - 4, x0:x1] = True
    # Shadow cast to the east onto whatever lies there.
    shadow_w = 36
    image[roof_y0 + 20:base_y, x1:x1 + shadow_w] *= 0.7


blocks = []
xs = [0] + [v for x in STREETS_X for v in (x - ROAD // 2 - WALK, x + ROAD // 2 + WALK)] + [W]
ys = [0] + [v for y in AVENUES_Y for v in (y - ROAD // 2 - WALK, y + ROAD // 2 + WALK)] + [H]
for i in range(0, len(xs), 2):
    for j in range(0, len(ys), 2):
        bx0, bx1, by0, by1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
        if (bx0, by0) == (px0, py0):
            continue  # the plaza
        blocks.append((bx0, bx1, by0, by1))

seed = 100
for bx0, bx1, by0, by1 in blocks:
    # Each block has a row of buildings along its south edge facing the street, and one behind it.
    rows = [by1] if by1 - by0 < 700 else [by0 + (by1 - by0) // 2, by1]  # back row first
    for base in rows:
        x = bx0 + 8
        while x < bx1 - 8:
            width = int(rng.integers(220, 420))
            if bx1 - 8 - (x + width) < 180:
                width = bx1 - 8 - x
            floors = int(rng.integers(3, 6))
            height = floors * FLOOR + 18
            depth = int(min(rng.integers(160, 320), base - by0 - height - 10)) if base == by1 else 240
            if depth > 40:
                draw_building(x, x + width, base, depth, floors, seed)
            seed += 1
            x += width + int(rng.integers(0, 2)) * 24
    # Fill the rest of the block behind the buildings with rooftops of neighbors further back.
    # Rooftops of the buildings further back fill whatever is left of the block.
    column_free = ~blocked[by0:by1, bx0:bx1]
    x = bx0 + 8
    while x < bx1 - 8:
        width = min(int(rng.integers(160, 360)), bx1 - 8 - x)
        if bx1 - 8 - (x + width) < 120:
            width = bx1 - 8 - x
        free_rows = np.where(column_free[:, x - bx0:x - bx0 + width].all(axis=1))[0]
        if len(free_rows):
            runs = np.split(free_rows, np.where(np.diff(free_rows) != 1)[0] + 1)
            for run in runs:
                if len(run) > 30:
                    y0, y1 = by0 + run[0] + (8 if run[0] == 0 else 0), by0 + run[-1] + 1
                    split = y0 + int((y1 - y0) * rng.uniform(0.35, 0.65)) if y1 - y0 > 380 else None
                    for a, b in ([(y0, split), (split, y1)] if split else [(y0, y1)]):
                        draw_roof(x, x + width, a, b, seed)
                        seed += 1
        x += width + 8

# ------------------------------------------------------------------ street furniture

def tree(x, y, radius):
    """A street tree: trunk and shadow on the ground, leafy canopy on the top layer."""
    shade_y, shade_x = np.mgrid[y - 14:y + 15, x - 30:x + 50]
    ellipse = ((shade_x - x - 10) / 36) ** 2 + ((shade_y - y) / 12) ** 2 <= 1
    image[y - 14:y + 15, x - 30:x + 50][ellipse] *= 0.7
    pit = image[y - 10:y + 10, x - 12:x + 12]
    pit[:] = rgb(0x5A4636)
    pit[[0, -1]] = rgb(0x8C8880)
    pit[:, [0, -1]] = rgb(0x8C8880)
    image[y - 26:y + 2, x - 3:x + 4] = rgb(0x5E4430)
    image[y - 26:y + 2, x + 2:x + 4] = rgb(0x3E2C1E)
    blocked[y - 6:y + 4, x - 6:x + 7] = True
    cy = y - 44
    gy, gx = np.mgrid[-radius - 4:radius + 5, -radius - 4:radius + 5]
    angle = np.arctan2(gy, gx)
    edge = radius + 3 * np.sin(angle * 7 + x) + 2 * np.sin(angle * 13 + y)
    r = np.hypot(gx, gy * 1.1)
    inside = r < edge
    leaves = np.random.default_rng(x * 31 + y).random(gx.shape)
    light = np.clip(1 - np.hypot(gx + radius * 0.4, gy + radius * 0.45) / (radius * 2), 0, 1)
    value = light * 0.8 + leaves * 0.35
    palette = np.stack([rgb(c) for c in (0x1A3A1E, 0x24502A, 0x316834, 0x438240, 0x5E9C4E)])
    index = np.clip((value * 5 + BAYER[gy % 4, gx % 4] * 0.8).astype(int), 0, 4)
    colors = palette[index]
    colors[inside & (r > edge - 1.5)] = rgb(0x122A16)
    region = top[cy - radius - 4:cy + radius + 5, x - radius - 4:x + radius + 5]
    region[inside, :3] = colors[inside]
    region[inside, 3] = 255
    canopy[cy - radius - 4:cy + radius + 5, x - radius - 4:x + radius + 5] |= inside


def lamp(x, y):
    image[y - 4:y + 3, x - 4:x + 4] = rgb(0x2A2C30)
    image[y - 70:y, x - 1:x + 2] = rgb(0x3A3C42)
    image[y - 70:y, x + 1] = rgb(0x26282C)
    head = top[y - 78:y - 70, x - 8:x + 9]
    head[..., :3] = rgb(0x3A3C42)
    head[..., 3] = 255
    head[-2:, 2:-2, :3] = rgb(0xF4EDC8)
    top[y - 70:y - 30, x - 1:x + 2, :3] = rgb(0x3A3C42)
    top[y - 70:y - 30, x - 1:x + 2, 3] = 255
    blocked[y - 4:y + 3, x - 4:x + 4] = True


for y in AVENUES_Y:
    for side in (-1, 1):
        line_y = y + side * (ROAD // 2 + WALK // 2) + 10
        for x in range(120, W - 100, 230):
            if any(abs(x - sx) < ROAD // 2 + WALK + 40 for sx in STREETS_X):
                continue
            if plaza[line_y, x]:
                continue
            tree(x, line_y, int(rng.integers(30, 38)))
            lamp(x + 115, line_y - 4)
for x in STREETS_X:
    for side in (-1, 1):
        line_x = x + side * (ROAD // 2 + WALK // 2)
        for y in range(160, H - 100, 260):
            if any(abs(y - ay) < ROAD // 2 + WALK + 60 for ay in AVENUES_Y):
                continue
            if blocked[y, line_x]:
                continue
            tree(line_x, y, int(rng.integers(28, 34)))
for gx in range(px0 + 110, px1 - 60, 150):
    for gy in (py0 + 30, py1 - 20):
        tree(gx, gy, int(rng.integers(30, 40)))
for (bx, by) in ((pcx - 170, pcy), (pcx + 150, pcy), (pcx, pcy - 150), (pcx, pcy + 170)):
    bench = image[by - 8:by + 8, bx - 26:bx + 26]
    bench[:] = rgb(0x7A5636)
    bench[::4] = rgb(0x5A3E26)
    bench[-3:] = rgb(0x3A2A1C)
    blocked[by - 8:by + 8, bx - 26:bx + 26] = True

# ------------------------------------------------------------------ parked cars (pre-rendered boxes)
CAR_COLORS = [0xB8BCC2, 0x2A2E36, 0x9A2A26, 0xE8E6E0, 0x2E4E7A, 0x4A5A3A]


def car(x, y, horizontal, color):
    """A parked car seen from above at an angle: body, cabin glass, roof, wheels and shadow."""
    length, width = (120, 56) if horizontal else (56, 120)
    x0, y0 = x - length // 2, y - width // 2
    image[y0 + 10:y0 + width + 12, x0 + 8:x0 + length + 10] *= 0.6  # shadow
    body = np.tile(rgb(color), (width, length, 1))
    gy, gx = np.mgrid[0:width, 0:length]
    shade = 1.15 - 0.35 * gy / width if horizontal else 1.15 - 0.35 * gx / length
    body *= shade[..., None]
    corner = 10
    mask = ~(((gx < corner) | (gx >= length - corner)) & ((gy < corner) | (gy >= width - corner)) &
             ((np.minimum(gx, length - 1 - gx) - corner) ** 2 + (np.minimum(gy, width - 1 - gy) - corner) ** 2 > corner ** 2))
    if horizontal:
        cab = (gx > length * 0.28) & (gx < length * 0.75) & (gy > 6) & (gy < width - 6)
        glass = cab & ((gx < length * 0.38) | (gx > length * 0.66) | (gy < 12) | (gy > width - 12))
        lights = ((gx < 4) | (gx >= length - 4)) & (np.abs(gy - width / 2) > width * 0.25)
        wheels = ((np.abs(gx - length * 0.2) < 10) | (np.abs(gx - length * 0.8) < 10)) & ((gy < 4) | (gy >= width - 4))
    else:
        cab = (gy > width * 0.28) & (gy < width * 0.75) & (gx > 6) & (gx < length - 6)
        glass = cab & ((gy < width * 0.38) | (gy > width * 0.66) | (gx < 12) | (gx > length - 12))
        lights = ((gy < 4) | (gy >= width - 4)) & (np.abs(gx - length / 2) > length * 0.25)
        wheels = ((np.abs(gy - width * 0.2) < 10) | (np.abs(gy - width * 0.8) < 10)) & ((gx < 4) | (gx >= length - 4))
    body[cab] = body[cab] * 1.12
    body[glass] = rgb(0x1E2834)
    body[glass & (((gx + gy) % 16) < 3)] = rgb(0x5A7390)
    body[lights] = rgb(0xE8D8A0)
    body[wheels] = rgb(0x141416)
    region = image[y0:y0 + width, x0:x0 + length]
    region[mask] = body[mask]
    edge = mask & ~ndimage.binary_erosion(mask)
    region[edge] = rgb(0x15161A)
    blocked[y0 + 4:y0 + width, x0 + 2:x0 + length - 2] = True


for y in AVENUES_Y:
    for side in (-1, 1):
        lane_y = y + side * (ROAD // 2 - 40)
        x = 200
        while x < W - 200:
            if any(abs(x - sx) < ROAD // 2 + WALK + 120 for sx in STREETS_X):
                x += 60
                continue
            if rng.random() < 0.45:
                car(x, lane_y, True, CAR_COLORS[rng.integers(len(CAR_COLORS))])
            x += int(rng.integers(150, 220))
for sx in STREETS_X:
    for side in (-1, 1):
        lane_x = sx + side * (ROAD // 2 - 40)
        y = 200
        while y < H - 200:
            if any(abs(y - ay) < ROAD // 2 + WALK + 120 for ay in AVENUES_Y):
                y += 60
                continue
            if rng.random() < 0.35:
                car(lane_x, y, False, CAR_COLORS[rng.integers(len(CAR_COLORS))])
            y += int(rng.integers(150, 220))

# ------------------------------------------------------------------ output
blocked[:12] = blocked[-12:] = True
blocked[:, :12] = blocked[:, -12:] = True
for name, layer, mode in (("base", image, "RGB"), ("top", top, "RGBA")):
    data = np.clip(layer, 0, 255).astype(np.uint8)
    for row in range(H // CHUNK):
        for col in range(W // CHUNK):
            Image.fromarray(data[row * CHUNK:(row + 1) * CHUNK, col * CHUNK:(col + 1) * CHUNK], mode).save(OUT / f"city_{name}_{row}_{col}.png")

cols, rows = W // CELL, H // CELL
def cells(mask, threshold):
    return mask.reshape(rows, CELL, cols, CELL).mean(axis=(1, 3)) > threshold
grid = cells(blocked, 0.3).astype(np.uint8) | (cells(street & ~blocked, 0.6).astype(np.uint8) << 1) | (cells(canopy, 0.3).astype(np.uint8) << 2)
with open(OUT / "city_collision.bin", "wb") as handle:
    handle.write(np.array([cols, rows], dtype="<u2").tobytes())
    handle.write(grid.tobytes())
spawn = [float(pcx), float(H - (pcy + 150))]
(OUT / "city_info.json").write_text(json.dumps({"width": W, "height": H, "chunk": CHUNK, "cell": CELL, "spawn": spawn}))
Image.fromarray(np.clip(image, 0, 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BOX).save(Path("/tmp") / "city_overview.png")
print("city done")
