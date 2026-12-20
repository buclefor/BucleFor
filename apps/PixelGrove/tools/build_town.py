#!/usr/bin/env python3
"""Render the real street layout of Fuentes de Andalucia as detailed pixel art.

Input: GeoParquet extracts from Overture Maps (OpenStreetMap data), made by fetch_map_data.py.
Output (in Resources/):
  town_base_<row>_<col>.png  ground, walls and everything drawn under characters
  town_top_<row>_<col>.png   roof overhangs and tree canopies drawn over characters
  town_collision.bin         blocked cells (4 px each), header: uint16 columns, uint16 rows
  town_info.json             map size, spawn point and street names for the HUD
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely.wkb as wkb
from PIL import Image, ImageDraw
from scipy import ndimage

DATA = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

CENTER_LON, CENTER_LAT = -5.3472, 37.4626
SIZE_M = (400, 300)
PX_PER_M = 7
W, H = SIZE_M[0] * PX_PER_M, SIZE_M[1] * PX_PER_M
CHUNK = 1024
CELL = 4
rng = np.random.default_rng(7)

M_PER_LON = 111_320 * math.cos(math.radians(CENTER_LAT))
M_PER_LAT = 110_540


def project(lon, lat):
    x = (lon - CENTER_LON) * M_PER_LON * PX_PER_M + W / 2
    y = (CENTER_LAT - lat) * M_PER_LAT * PX_PER_M + H / 2
    return x, y


def polygons(geometry):
    shape = wkb.loads(geometry)
    return [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon"]


def hexrgb(value):
    return np.array([(value >> 16) & 255, (value >> 8) & 255, value & 255], dtype=np.float32)


def noise(scale, seed):
    """Smooth value noise in 0..1 at the full map size."""
    small = np.random.default_rng(seed).random((H // scale + 2, W // scale + 2)).astype(np.float32)
    big = ndimage.zoom(small, scale, order=3)[:H, :W]
    return np.clip(big, 0, 1)


BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + 0.5) / 16 - 0.5
YY, XX = np.mgrid[0:H, 0:W]
DITHER = BAYER[YY % 4, XX % 4].astype(np.float32)


def bands(value, palette, strength=0.6):
    """Quantize 0..1 values into a palette with ordered dithering, the classic console look."""
    levels = len(palette)
    index = np.clip(np.floor(value * levels + DITHER * strength), 0, levels - 1).astype(int)
    return np.stack([hexrgb(c) for c in palette])[index]


# ---------------------------------------------------------------- load data
buildings = pq.read_table(DATA / "buildings.parquet").to_pylist()
roads = pq.read_table(DATA / "roads.parquet").to_pylist()
landuse = pq.read_table(DATA / "landuse.parquet").to_pylist()


def mask_from(polys, holes=True):
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    for poly in polys:
        draw.polygon([project(*c) for c in poly.exterior.coords], fill=255)
        if holes:
            for ring in poly.interiors:
                draw.polygon([project(*c) for c in ring.coords], fill=0)
    return np.array(img) > 0


# ---------------------------------------------------------------- roads
ROAD_WIDTH_M = {"secondary": 9, "tertiary": 8, "residential": 7, "living_street": 6, "service": 5,
                "unclassified": 6, "unknown": 6, "pedestrian": 6, "footway": 3, "cycleway": 3, "path": 2, "track": 4}
road_img = Image.new("L", (W, H), 0)
paved_img = Image.new("L", (W, H), 0)
center_img = Image.new("L", (W, H), 0)
rdraw, pdraw, cdraw = ImageDraw.Draw(road_img), ImageDraw.Draw(paved_img), ImageDraw.Draw(center_img)
streets = []
for road in roads:
    if road["subtype"] != "road":
        continue
    line = wkb.loads(road["geometry"])
    if line.geom_type != "LineString":
        continue
    points = [project(*c) for c in line.coords]
    width = ROAD_WIDTH_M.get(road["class"], 6) * PX_PER_M
    pedestrian = road["class"] in ("pedestrian", "footway", "path", "cycleway")
    (pdraw if pedestrian else rdraw).line(points, fill=255, width=int(width), joint="curve")
    for p in points:
        r = width / 2
        (pdraw if pedestrian else rdraw).ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=255)
    if road["class"] in ("secondary", "tertiary"):
        cdraw.line(points, fill=255, width=1)
    name = (road["names"] or {}).get("primary")
    if name:
        streets.append({"name": name, "points": [[round(x, 1), round(H - y, 1)] for x, y in points]})
road_mask = np.array(road_img) > 0
paved_mask = np.array(paved_img) > 0
center_line = np.array(center_img) > 0

# ---------------------------------------------------------------- land use
park = mask_from([p for l in landuse if l["class"] in ("park", "grass", "recreation_ground") for p in polygons(l["geometry"])])
plaza = mask_from([p for l in landuse if l["class"] in ("pedestrian", "commercial") for p in polygons(l["geometry"])])
playground = mask_from([p for l in landuse if l["class"] == "playground" for p in polygons(l["geometry"])])
pitch = mask_from([p for l in landuse if l["class"] == "pitch" for p in polygons(l["geometry"])])


# ---------------------------------------------------------------- buildings (footprints, drawn north to south)
entries = []
for record in buildings:
    for poly in polygons(record["geometry"]):
        coords = [project(*c) for c in poly.exterior.coords]
        xs, ys = [c[0] for c in coords], [c[1] for c in coords]
        if max(xs) < 0 or min(xs) > W or max(ys) < 0 or min(ys) > H:
            continue
        holes = [[project(*c) for c in ring.coords] for ring in poly.interiors]
        entries.append((max(ys), record, coords, holes))
entries.sort(key=lambda e: e[0])
label_img = Image.new("I", (W, H), 0)
ldraw = ImageDraw.Draw(label_img)
for index, (_, _, coords, holes) in enumerate(entries, start=1):
    ldraw.polygon(coords, fill=index)
    for ring in holes:
        ldraw.polygon(ring, fill=0)
labels = np.array(label_img)
building_mask = labels > 0
print("buildings:", len(entries))

# ---------------------------------------------------------------- ground
dist_to_building = ndimage.distance_transform_edt(~building_mask)
streetish = (road_mask | paved_mask | plaza | park | playground | pitch) & ~building_mask
# Gaps next to streets that the road width did not reach still count as street.
street_area = ndimage.binary_closing(streetish, iterations=6) & ~building_mask
grain = noise(3, 1)
broad = noise(40, 2)

ground = bands(noise(8, 3) * 0.7 + grain * 0.3, [0x6E4B32, 0x81593A, 0x946A45])  # private yards and patios
patio_tiles = ((XX // 6 + YY // 6) % 2 == 0)
ground[patio_tiles & ~street_area] *= 0.92

asphalt = bands(np.clip(broad * 0.5 + grain * 0.5, 0, 1), [0x3C3F47, 0x464A53, 0x50545E, 0x5A5F69], 0.8)
cracks = (noise(2, 4) > 0.86) & (noise(25, 5) > 0.6)
asphalt[cracks] = hexrgb(0x30333A)
stones = bands(grain * 0.6 + broad * 0.4, [0xB7A88E, 0xC9BB9F, 0xD8CCB2], 0.7)  # paving stones
joints = (XX % 7 == 0) | ((YY % 5 == 0) & ((XX // 7) % 2 == 0)) | ((YY % 5 == 2) & ((XX // 7) % 2 == 1))
stones[joints] *= 0.82
sidewalk = bands(grain, [0xA9A39A, 0xBDB6AC, 0xCFC8BD], 0.6)
sidewalk[(XX % 8 == 0) | (YY % 8 == 0)] *= 0.86
grass = bands(np.clip(noise(6, 6) * 0.6 + grain * 0.4, 0, 1), [0x2F5E27, 0x3B7230, 0x4B873A, 0x5E9C45], 0.8)
grass[rng.random((H, W)) < 0.03] = hexrgb(0x7DB85A)
albero = bands(grain * 0.5 + broad * 0.5, [0xC99A4E, 0xD6A95C, 0xE2BA70], 0.7)  # ochre sand of Andalusian plazas

image = ground.copy()
pedestrian_zone = street_area & (paved_mask | plaza)
sidewalk_zone = street_area & (dist_to_building < 2.0 * PX_PER_M) & ~pedestrian_zone & ~park
image[street_area] = asphalt[street_area]
image[pedestrian_zone] = stones[pedestrian_zone]
image[sidewalk_zone] = sidewalk[sidewalk_zone]
curb = sidewalk_zone & ~ndimage.binary_erosion(sidewalk_zone | ~street_area | pedestrian_zone, iterations=1)
image[curb] = hexrgb(0x8C877F)
park_ground = street_area & park
image[park_ground] = albero[park_ground]
beds = park_ground & (noise(14, 8) > 0.55) & (dist_to_building > 10)
image[beds] = grass[beds]
image[beds & ~ndimage.binary_erosion(beds, iterations=1)] = hexrgb(0xE8E0CC)
image[playground & street_area] = albero[playground & street_area] * 1.05
image[pitch & street_area] = grass[pitch & street_area]
lines = center_line & ((XX // 10) % 2 == 0) & street_area & ~sidewalk_zone
image[ndimage.binary_dilation(lines)] = hexrgb(0xE6E2D6)
for _ in range(160):
    x, y = rng.integers(10, W - 10), rng.integers(10, H - 10)
    if street_area[y, x] and not sidewalk_zone[y, x] and not pedestrian_zone[y, x] and dist_to_building[y, x] > 18:
        image[y - 2:y + 3, x - 2:x + 3] = hexrgb(0x2E3036)
        image[y - 1:y + 2, x - 1:x + 2] = hexrgb(0x55585F)
# Backyards and patios inside the blocks: clay tiles, plants and potted flowers. Not walkable.
yard = ~street_area & ~building_mask
clay = bands(grain * 0.6 + broad * 0.4, [0x8E4C36, 0xA35A40, 0xB86C4C], 0.6)
clay[((XX % 6) == 0) | ((YY % 6) == 0)] = hexrgb(0xD9CBB5)
image[yard] = clay[yard]
garden = yard & (noise(10, 11) > 0.58)
image[garden] = grass[garden]
pots = yard & (rng.random((H, W)) < 0.004)
for y, x in np.argwhere(pots):
    image[y - 1:y + 2, x - 1:x + 2] = hexrgb(0x9A4A2A)
    image[y - 2, x - 1:x + 2] = hexrgb([0xD8344A, 0xF2C230, 0xF4F0F0, 0x4B873A][(x + y) % 4])
image[yard & ~ndimage.binary_erosion(yard, iterations=2)] = hexrgb(0xF1ECE2)  # whitewashed boundary walls
ground_only = image.copy()

# ---------------------------------------------------------------- buildings in 3/4 view
WALLS = [0xF3EFE6, 0xF5F1E8, 0xEFEAE0, 0xF2EDE2, 0xEDE3CC, 0xF0DDB4, 0xE9D6C8]
PLINTHS = [0xC79A44, 0x9C9A92, 0x7A3B2E, 0xB68B46, 0x6E7F8E]
TILE_ROOF = [0x7E3420, 0x9A4228, 0xB5562F, 0xC86A3B]
FLAT_ROOF = [0xC2BCB0, 0xD4CEC2, 0xE2DDD2]
FLOOR_PX = 11
extruded_all = np.zeros((H, W), dtype=bool)
objects = ndimage.find_objects(labels)


def shift_up(mask, k):
    if k == 0:
        return mask.copy()
    out = np.zeros_like(mask)
    out[:-k] = mask[k:]
    return out


for index, (_, record, _, _) in enumerate(entries, start=1):
    box = objects[index - 1]
    if box is None:
        continue
    is_church = record["subtype"] == "religious"
    floors = record["num_floors"] or 2
    h = 34 if is_church else min(floors, 3) * FLOOR_PX
    y0, y1 = max(box[0].start - h - 1, 0), box[0].stop
    x0, x1 = box[1].start, box[1].stop
    foot = labels[y0:y1, x0:x1] == index
    seed = int(abs(hash(record["id"])) % 100_000)
    brng = np.random.default_rng(seed)
    local_y, local_x = np.mgrid[y0:y1, x0:x1]

    roof = shift_up(foot, h)
    south_edge = foot & ~np.vstack([foot[1:], np.zeros((1, foot.shape[1]), bool)])
    level = np.full(foot.shape, -1)
    for k in range(h + 1):
        level[shift_up(south_edge, k)] = k
    wall = (level >= 0) & ~roof
    extruded = wall | roof
    extruded_all[y0:y1, x0:x1] |= extruded

    region = image[y0:y1, x0:x1]
    wall_color = hexrgb(0xE7D3A6 if is_church else WALLS[brng.integers(len(WALLS))])
    plinth = hexrgb(0xB89A5E if is_church else PLINTHS[brng.integers(len(PLINTHS))])
    wall_px = np.where(wall[..., None], wall_color, region)
    wall_noise = np.random.default_rng(seed + 1).random(foot.shape) * 0.05 + 0.97
    wall_px = wall_px * np.where(wall, wall_noise, 1)[..., None]
    k = level
    wall_px[wall & (k <= 2)] = plinth
    wall_px[wall & (k == 3)] = wall_color * 0.86
    wall_px[wall & (k >= h - 1)] = wall_color * 0.62  # shadow under the eaves

    # Windows with iron grilles, balconies and wooden doors, laid out per floor.
    column = (local_x + seed) % 18
    bay = (local_x + seed) // 18
    floor_k = k % FLOOR_PX
    floor_n = k // FLOOR_PX
    if not is_church:
        door = wall & (floor_n == 0) & (k <= 8) & (column >= 6) & (column <= 11) & ((bay + seed) % 3 == 0)
        window = wall & (floor_k >= 4) & (floor_k <= 8) & (column >= 7) & (column <= 10) & ~door & (k < h - 1)
        wall_px[window] = hexrgb(0x2B3644)
        wall_px[window & (floor_k == 8) & (column == 7)] = hexrgb(0x6F8AA3)  # glass glint
        grille = window & (floor_n == 0) & ((column % 2) == 0)
        wall_px[grille] = hexrgb(0x15171C)
        balcony = wall & (floor_n >= 1) & (floor_k == 4) & (column >= 6) & (column <= 11)
        wall_px[balcony] = hexrgb(0x1E2026)
        wall_px[wall & (floor_n >= 1) & (floor_k == 3) & (column >= 6) & (column <= 11)] = wall_color * 0.7
        wall_px[door] = hexrgb(0x6B3E22)
        wall_px[door & ((column == 6) | (column == 11) | (k == 8))] = hexrgb(0x3E2212)
        wall_px[door & (column == 9) & (k == 4)] = hexrgb(0xD8B25A)
        wall_px[window & (floor_n == 0) & (floor_k == 4)] = hexrgb(0x15171C)
    else:
        arch = wall & (k >= 6) & (k <= 20) & ((local_x + seed) % 18 >= 7) & ((local_x + seed) % 18 <= 10)
        wall_px[arch] = hexrgb(0x4A3A2A)
    side = wall & ~np.hstack([wall[:, 1:], np.zeros((wall.shape[0], 1), bool)])
    side |= wall & ~np.hstack([np.zeros((wall.shape[0], 1), bool), wall[:, :-1]])
    wall_px[side] *= 0.8

    # Roof: Arabic clay tiles or a flat whitewashed terrace with rooftop clutter.
    dist_edge = ndimage.distance_transform_edt(roof)
    roof_px = wall_px
    if is_church or brng.random() < 0.6:
        tone = np.clip(dist_edge / 8, 0, 1) * 0.55 + np.random.default_rng(seed + 2).random(foot.shape) * 0.3 + 0.1
        palette = np.stack([hexrgb(c) for c in TILE_ROOF])
        idx = np.clip(np.floor(tone * 4 + BAYER[local_y % 4, local_x % 4] * 0.6), 0, 3).astype(int)
        tiles = palette[idx]
        row = (local_y + seed) % 4
        tiles[row == 0] = hexrgb(0x6A2A18)
        tiles[(row != 0) & ((local_x + 2 * ((local_y + seed) // 4)) % 4 == 0)] *= 1.18
        roof_px = np.where(roof[..., None], tiles, roof_px)
        roof_px[roof & (dist_edge <= 1)] = hexrgb(0x5A2414)
    else:
        tone = np.random.default_rng(seed + 3).random(foot.shape)
        palette = np.stack([hexrgb(c) for c in FLAT_ROOF])
        idx = np.clip(np.floor(tone * 3 + BAYER[local_y % 4, local_x % 4] * 0.5), 0, 2).astype(int)
        flat = palette[idx]
        flat[((local_x + seed) % 7 == 0) | ((local_y + seed) % 7 == 0)] *= 0.92
        roof_px = np.where(roof[..., None], flat, roof_px)
        roof_px[roof & (dist_edge <= 2.5)] = hexrgb(0xF6F3EC)
        roof_px[roof & (dist_edge <= 1)] = hexrgb(0x8E8A82)
        inner = np.argwhere(roof & (dist_edge > 6))
        for _ in range(int(brng.integers(0, 3))):
            if len(inner) == 0:
                break
            cy, cx = inner[brng.integers(len(inner))]
            if brng.random() < 0.5:  # water tank
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        if dx * dx + dy * dy <= 5 and 0 <= cy + dy < roof.shape[0] and 0 <= cx + dx < roof.shape[1]:
                            roof_px[cy + dy, cx + dx] = hexrgb(0x5C6068 if dy >= 0 else 0x8E939C)
            else:  # solar panel
                roof_px[cy - 2:cy + 2, cx - 4:cx + 4] = hexrgb(0x1F3156)
                roof_px[cy - 2:cy + 2, cx - 4:cx + 4:2] = hexrgb(0x2C4678)
    region[extruded] = roof_px[extruded]

# Buildings cast soft shadows to the east onto the street.
shadow = np.zeros((H, W), bool)
shadow[:, 6:] = extruded_all[:, :-6]
shadow &= ~extruded_all & ~building_mask
image[shadow] *= 0.68
ground_only[shadow] *= 0.68

# ---------------------------------------------------------------- orange trees
top = np.zeros((H, W, 4), dtype=np.float32)
over_ground = extruded_all & ~building_mask
top[over_ground, :3] = image[over_ground]
top[over_ground, 3] = 255
base = np.where(over_ground[..., None], ground_only, image)
blocked = building_mask | yard

LEAVES = [0x1C3B1E, 0x285A27, 0x387832, 0x4F9640]
tree_spots = []
for y in range(20, H - 20, 26):
    for x in range(20, W - 20, 26):
        jx, jy = x + rng.integers(-6, 7), y + rng.integers(-6, 7)
        in_plaza = (park[jy, jx] or plaza[jy, jx]) and street_area[jy, jx] and dist_to_building[jy, jx] > 16
        in_patio = garden[jy, jx] and dist_to_building[jy, jx] > 10 and rng.random() < 0.25
        if (in_plaza and rng.random() < 0.8) or in_patio:
            tree_spots.append((jx, jy))
for x, y in tree_spots:
    for dy in range(-4, 5):  # shadow ellipse
        for dx in range(-12, 13):
            if (dx / 12) ** 2 + (dy / 4) ** 2 <= 1:
                px, py = x + dx + 4, y + dy
                if 0 <= px < W and 0 <= py < H:
                    base[py, px] *= 0.72
    base[y - 7:y + 1, x - 1:x + 2] = hexrgb(0x5A3A22)
    base[y - 7:y + 1, x + 1] = hexrgb(0x3A2414)
    blocked[y - 2:y + 2, x - 2:x + 3] = True
    radius = rng.uniform(9, 12)
    cx, cy = x, y - 15
    for dy in range(-13, 14):
        for dx in range(-13, 14):
            r = math.hypot(dx, dy * 1.1)
            wobble = radius + math.sin(math.atan2(dy, dx) * 5 + x) * 1.2
            if r > wobble:
                continue
            px, py = cx + dx, cy + dy
            if not (0 <= px < W and 0 <= py < H):
                continue
            light = 1 - math.hypot(dx + 4, dy + 5) / (radius * 1.9)
            value = light * 0.85 + rng.random() * 0.3
            if r > wobble - 1:
                color = hexrgb(0x13271A)
            else:
                color = hexrgb(LEAVES[int(np.clip(value * 4 + BAYER[py % 4, px % 4] * 0.6, 0, 3))])
                if rng.random() < 0.035 and r < wobble - 2:
                    color = hexrgb(0xF29A2E)  # oranges
            top[py, px, :3] = color
            top[py, px, 3] = 255

# ---------------------------------------------------------------- outputs
for name, layer, mode in (("base", base, "RGB"), ("top", top, "RGBA")):
    data = np.clip(layer, 0, 255).astype(np.uint8)
    for row in range(math.ceil(H / CHUNK)):
        for col in range(math.ceil(W / CHUNK)):
            part = data[row * CHUNK:(row + 1) * CHUNK, col * CHUNK:(col + 1) * CHUNK]
            Image.fromarray(part, mode).save(OUT / f"town_{name}_{row}_{col}.png")
Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).resize((W // PX_PER_M, H // PX_PER_M), Image.BOX).save(OUT / "town_minimap.png")

cols, rows = W // CELL, H // CELL
cells = blocked[:rows * CELL, :cols * CELL].reshape(rows, CELL, cols, CELL).mean(axis=(1, 3)) > 0.5
walkable = street_area[:rows * CELL, :cols * CELL].reshape(rows, CELL, cols, CELL).mean(axis=(1, 3)) > 0.5
covered = (top[:rows * CELL, :cols * CELL, 3] > 0).reshape(rows, CELL, cols, CELL).mean(axis=(1, 3)) > 0.3
# Bit 0: blocked. Bit 1: open street, where zombies may spawn. Bit 2: hidden under a roof or canopy.
# Row 0 is the top of the map.
grid = cells.astype(np.uint8) | ((walkable & ~cells).astype(np.uint8) << 1) | (covered.astype(np.uint8) << 2)
with open(OUT / "town_collision.bin", "wb") as handle:
    handle.write(np.array([cols, rows], dtype="<u2").tobytes())
    handle.write(grid.tobytes())

spawn_x, spawn_y = project(-5.34695, 37.46205)
free = np.argwhere(walkable & ~cells)
best = free[np.argmin((free[:, 1] * CELL - spawn_x) ** 2 + (free[:, 0] * CELL - spawn_y) ** 2)]
spawn = [float(best[1] * CELL + CELL / 2), float(H - (best[0] * CELL + CELL / 2))]
info = {"width": W, "height": H, "chunk": CHUNK, "cell": CELL, "spawn": spawn, "streets": streets}
(OUT / "town_info.json").write_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
print("done", W, H, "streets", len(streets))
