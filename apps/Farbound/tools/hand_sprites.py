"""Hand-drawn hero samples in several drawing styles, each at the resolution that suits it.

Each design is the left half of a front view, drawn pixel by pixel; the right half is its mirror,
then the eyes are copied (not mirrored) so both look the same way. A shader adds free-colour
light: ramps with hue shift, soft form shading, cloth and hair texture, rim light and coloured outlines.

python3 tools/hand_sprites.py  ->  /tmp/hand_sprites.png
"""
import colorsys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.5

# Materials: letter -> (name, shaded?). Lower case = the same material one step darker.
MATERIAL = {
    "H": "hair", "S": "skin", "T": "top", "B": "bottom", "K": "boots", "C": "cape", "L": "belt",
    "G": "gold", "M": "metal", "U": "under",
}
FIXED = {
    "P": (28, 20, 34), "W": (250, 250, 255), "I": (70, 120, 200), "R": None, "O": (170, 76, 76), "E": (20, 16, 24),
    "Y": (124, 52, 62),
}


def mirror(rows, width):
    half = width // 2
    left = [row.rjust(half, ".")[:half] for row in rows]
    swap = {}
    return [l + "".join(swap.get(ch, ch) for ch in reversed(l)) for l in left]


def copy_block(grid, x0, y0, w, h, x1):
    """Copy grid[y0:y0+h][x0:x0+w] to column x1 unflipped (so both eyes match)."""
    for y in range(y0, y0 + h):
        row = list(grid[y])
        row[x1:x1 + w] = grid[y][x0:x0 + w]
        grid[y] = "".join(row)


# MARK: - Designs

CHIBI = dict(
    name="CHIBI", bits="16-BIT", width=32, scale_note="32 x 40",
    rows=[
        "",
        "HHHHHH",
        "HHHHHHHH",
        "HHHHHHHHHH",
        "HHHHHHHHHHH",
        "HHHHHHHHHHHH",
        "HHHHHHhHHHHH",
        "HHHHHHhHHHHHH",
        "HHHHHhHHHHHHH",
        "HHHHHhHHHHHHhH",
        "HHHHHHHHHHHhHH",
        "HHHHHHHHHHSHHH",
        "HHHHHHSHHSSSHS",
        "HHHHHSSSSSSSSS",
        "HHHHSSSSSSSSSS",
        "HHHSSPPPPSSSSS",
        "HHHSPWWIIPSSSS",
        "HHHSPWIIIPSSSS",
        "HHHSPIIIIPSSSS",
        "HHHSSPIIPSSSSS",
        "HHHSSSPPSSSSSS",
        "HHSOOSSSSSSSSS",
        "HHSSSSSSSSSSSY",
        "HSSSSSSSSSSSS",
        "SSSSSSSSSSS",
        "SSSSSSS",
        "SSS",
        "CTTTTT",
        "CTTTTTTT",
        "CTTDTTTTT",
        "CTTDTTTTT",
        "CSSLLLLLG",
        "CSSDTTTTT",
        "CCTTTTTT",
        "BBBB.",
        "BBBB.",
        "KKKKK.",
        "KKKKKK.",
        "",
    ],
    eyes=(4, 15, 6, 6),
    colors=dict(hair=(150, 84, 46), skin=(246, 200, 168), top=(64, 104, 186), bottom=(86, 70, 62), boots=(112, 72, 46),
                cape=(170, 44, 60), belt=(70, 46, 34), gold=(238, 190, 80), top_fold=(64, 104, 186), under=(220, 220, 230)),
    iris=(70, 140, 210),
)

ADVENTURER = dict(
    name="ADVENTURER", bits="16-BIT", width=32, scale_note="32 x 48",
    rows=[
        "",
        "",
        "HHHHH",
        "HHHHHHH",
        "HHHHHHHH",
        "HHHHHHHHH",
        "HHHHHHHhHH",
        "HHHHHHhHHH",
        "HHHHHhHHHHH",
        "HHHHHHHHSHH",
        "HHHHHHSSSSH",
        "HHHHSSSSSSS",
        "HHHSRRSSSSS",
        "HHHSSPSSSSS",
        "HHHSSPSSSSS",
        "HHHSSSSSSSs",
        "HHSSSSSSSS",
        "HHSSSSSSSY",
        "SSSSSSSS",
        "SSSSSS",
        "SSS",
        "CTTTT",
        "CCTTTTTT",
        "CTTTTTTTTT",
        "CTTTTTTTTTT",
        "CTTTDTTTTTT",
        "CTTTDTTTTTT",
        "CTTTDTTTTTT",
        "CTTTDTTTTTT",
        "CTTTLLLLLLG",
        "CTTTDTTTTTT",
        "CSSSDTTTTTT",
        "CSSSTTTTTTT",
        "CCSSTTTTTTT",
        "CC..BBBBBB.",
        "CC..BBBBBB.",
        "C....BBBBB.",
        "C....BBBBB.",
        "C....BBBBB.",
        "C....BBBBB.",
        ".....KKKKK.",
        ".....KKKKK.",
        "....KKKKKK.",
        "....KKKKKKK",
        "",
        "",
    ],
    eyes=(4, 12, 2, 2),
    colors=dict(hair=(120, 70, 40), skin=(236, 186, 150), top=(70, 120, 90), bottom=(86, 70, 62), boots=(100, 64, 42),
                cape=(150, 40, 54), belt=(64, 42, 30), gold=(236, 186, 76), top_fold=(70, 120, 90), under=(220, 220, 230)),
    iris=(60, 120, 80),
)

HUNTER = dict(
    name="GOTHIC HUNTER", bits="32-BIT", width=48, scale_note="48 x 80",
    rows=[
        "", "", "",
        "HHHHHH",
        "HHHHHHHH",
        "HHHHHHHHH",
        "HHHHHHHhHH",
        "HHHHHHhHHH",
        "HHHHHhHHHH",
        "HHHHhHHHSH",
        "HHHHHHSSSS",
        "HHHSSSSSSS",
        "HHHRRRSSSS",
        "HHSWPWSSSS",
        "HHSSSSSSSS",
        "HHSSSSSSSs",
        "HHSSSSSSSs",
        "HHHSSSSSSS",
        "HHHSSSSSSY",
        "HHH.SSSSS",
        "HHH..SSS",
        "HHH..SSS",
        "CCUUUU",
        "CCCTTTTTUU",
        "CCTTTTTTTTTTU",
        "CTTTTTTTTTTTTU",
        "CTTTTTTTTTTTTU",
        "CTTTDTTTTTTTTU",
        "CTTTDTTTTTTTTG",
        "CTTTDTTTTTTTTU",
        "CTTTDTTTTTTTTU",
        "CTTTDTTTTTTTTU",
        "CTTTDTTTTTTTTG",
        "CTTTDTTTTTTTTU",
        "CTTTDTTTTTTTTU",
        "CTTTDLLLLLLLLG",
        "CTTTDTTTTTTTTU",
        "CTTTDTTTTTTTTT",
        "CTTTDTTTTTTTTT",
        "CTTTDTTTTTTTTT",
        "CSSSDTTTTTTTTT",
        "CSSSDTTTTTTTTT",
        "CSSSTTTTTTTTTT",
        "CCSSTTTTTTTTTT",
        "CCCDTTTTTTTTT.",
        "CCCCTTTTTTTTT.",
        "CCCC.TTTTTTTT.",
        "CCCCC.TTTTTTT.",
        "CCCCC..BBBBBB.",
        "CCCCC..BBBBBB.",
        "CCCCC..BBBBBB.",
        "CCCCCC.BBBBBB.",
        "CCCCCC..BBBBB.",
        "CCCCCC..BBBBB.",
        "CCCCCC..KKKKK.",
        "CCCCCC..KKKKK.",
        "CCCCCC..KKKKK.",
        "CCCCCCC.KKKKK.",
        "CCCCCCC.KKKKK.",
        "CCCCCCC.KKKKK.",
        "CCCCCCC.KKKKK.",
        "CCCCCCC.KKKKK.",
        ".CCCCCC.KKKKK.",
        "..CCCCC.KKKKK.",
        "...CCCC.KKKKK.",
        "....CCC.KKKKK.",
        "......KKKKKKK.",
        ".....KKKKKKKK.",
        "",
        "", "",
    ],
    eyes=(15, 12, 3, 1),
    colors=dict(hair=(220, 224, 236), skin=(232, 196, 172), top=(60, 44, 80), bottom=(52, 44, 56), boots=(70, 46, 40),
                cape=(140, 24, 40), belt=(80, 50, 36), gold=(230, 184, 80), top_fold=(60, 44, 80), under=(230, 226, 214)),
    iris=(60, 120, 80),
)

TINY = dict(
    name="TINY HERO", bits="8-BIT", width=16, scale_note="16 x 24",
    rows=[
        "",
        "HHHH",
        "HHHHHH",
        "HHHHHHH",
        "HHHSHSS",
        "HHSPSSS",
        "HHSPSSS",
        "HSSSSSS",
        "SSSSS",
        "CTTTT",
        "CTTTTT",
        "CTTLLG",
        "CSTTTT",
        "CSTTTT",
        "..BBB.",
        "..BBB.",
        "..KKK.",
        ".KKKK.",
        "", "", "", "", "", "",
    ],
    eyes=(3, 5, 1, 2),
    colors=dict(hair=(200, 110, 50), skin=(246, 200, 168), top=(60, 110, 200), bottom=(86, 70, 62), boots=(112, 72, 46),
                cape=(190, 50, 60), belt=(70, 46, 34), gold=(238, 190, 80), top_fold=(60, 110, 200), under=(220, 220, 230)),
    iris=(60, 120, 200),
)

DESIGNS = [TINY, CHIBI, ADVENTURER, HUNTER]


# MARK: - Shader

def ramp(color, t, hue_shift=0.3):
    """Colour at brightness t in 0..1: shadows lean to cool purple, lights to warm yellow."""
    r, g, b = [v / 255 for v in color]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    shift = (t - 0.55) * hue_shift
    target = 0.13 if shift > 0 else 0.72
    dh = ((target - h + 0.5) % 1) - 0.5
    h = (h + dh * abs(shift)) % 1
    v = min(1, v * (0.38 + 0.86 * t) + 0.1 * max(0, t - 0.8))
    s = min(1, max(0, s * (1.2 - 0.5 * t) + 0.06 * (1 - t)))
    return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h, s, v))


def render(design):
    rows = mirror(design["rows"], design["width"])
    height = len(rows)
    width = design["width"]
    # Find the left eye (and brow) and copy it, unmirrored, onto the right side.
    half = width // 2
    cells = [(x, y) for y, row in enumerate(rows) for x, ch in enumerate(row[:half]) if ch in "PWIR"]
    if cells:
        x0 = min(c[0] for c in cells)
        x1 = max(c[0] for c in cells)
        y0 = min(c[1] for c in cells)
        y1 = max(c[1] for c in cells)
        copy_block(rows, x0, y0, x1 - x0 + 1, y1 - y0 + 1, width - 1 - x1)
    letters = np.array([list(r) for r in rows])
    hi = width >= 40
    tiny = width <= 16
    mat = np.full(letters.shape, "", dtype=object)
    dark = np.zeros(letters.shape, bool)
    for ch, name in MATERIAL.items():
        mat[letters == ch] = name
        mat[letters == ch.lower()] = name
        dark |= letters == ch.lower()
    mat[letters == "D"] = "top"
    dark |= letters == "D"
    solid = letters != "."

    yy, xx = np.mgrid[0:height, 0:width]
    rng = np.random.default_rng(5)
    px = np.zeros((height, width, 4), float)
    value = np.zeros((height, width))
    for name in set(mat[solid]) - {""}:
        region = mat == name
        # Rounded form: brighter in the middle of each shape, darker toward its edges.
        dist = ndimage.distance_transform_edt(region)
        form = np.clip(dist / (3.0 if hi else 2.0), 0, 1) ** 0.7
        # Key light from the upper left.
        side = (width / 2 - xx) / width * 1.1 + (height * 0.3 - yy) / height * 0.35
        value[region] = (0.42 + 0.32 * form + 0.32 * side)[region]
    value[dark] -= 0.3
    # Inner lines: a darker edge wherever one material meets another, like hand-drawn line work.
    for name in set(mat[solid]) - {"", "skin"}:
        region = mat == name
        other = solid & ~region & (mat != "")
        touch = ndimage.binary_dilation(other, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & region
        value[touch] -= 0.16
    # Textures: cloth weave and folds, hair strands, soft skin.
    folds = ndimage.gaussian_filter(rng.random((height, width)), (1.6, 0.8))
    folds = (folds - folds.mean()) / (folds.std() + 1e-6)
    strands = ndimage.gaussian_filter(rng.random((height, width)), (2.4, 0.4))
    strands = (strands - strands.mean()) / (strands.std() + 1e-6)
    weave = ((xx + yy) % 2) - 0.5
    amount = 0.35 if tiny else (0.8 if not hi else 1.2)
    for name in ("top", "bottom", "cape", "under"):
        r = mat == name
        value[r] += amount * (0.07 * folds[r] + 0.04 * weave[r])
    for name in ("boots", "belt"):
        r = mat == name
        value[r] += amount * 0.06 * folds[r]
    r = mat == "hair"
    value[r] += amount * 0.12 * strands[r]
    # Shading under the head, the belt and between the legs (ambient occlusion).
    for name in set(mat[solid]) - {""}:
        region = mat == name
        above = np.zeros_like(region)
        above[1:] = solid[:-1] & ~region[:-1] & (mat[:-1] != "")
        value[region & above] -= 0.12
    levels = 5 if tiny else (8 if not hi else 14)
    if not tiny:
        cloth = np.isin(mat, ["top", "bottom", "cape", "under", "boots", "hair"])
        value[cloth] += (BAYER[yy % 4, xx % 4] / levels * 0.7)[cloth]
    value = np.clip(value, 0.05, 1)
    q = np.round(value * (levels - 1)) / (levels - 1)
    colors = dict(design["colors"])
    for name in set(mat[solid]) - {""}:
        region = mat == name
        base = colors[name]
        for y, x in zip(*np.where(region)):
            px[y, x, :3] = ramp(base, q[y, x])
        px[region, 3] = 255
    for ch, color in FIXED.items():
        region = letters == ch
        if not region.any():
            continue
        if ch == "R":
            color = ramp(colors["hair"], 0.25)
        if ch == "I":
            color = design["iris"]
        px[region, :3] = color
        px[region, 3] = 255
    # Iris gets a lighter lower half.
    iris = letters == "I"
    lower = iris & np.roll(iris, 1, axis=0)
    px[lower, :3] = np.clip(px[lower, :3] * 1.25 + 10, 0, 255)

    # Rim light: a cool line on the right edges, warm on the upper left ones.
    right_edge = solid & ~np.roll(solid, -1, axis=1)
    left_edge = solid & ~np.roll(solid, 1, axis=1)
    top_edge = solid & ~np.roll(solid, 1, axis=0)
    shaded = np.isin(letters, list("HSTBKCUL"))
    rim = right_edge & shaded
    px[rim, :3] = np.clip(px[rim, :3] * 0.88 + np.array([22, 36, 60]), 0, 255)
    key = top_edge & shaded & ~rim
    px[key, :3] = np.clip(px[key, :3] * 1.06 + np.array([14, 10, 0]), 0, 255)

    # Coloured outline from the darkest tone of the neighbouring material.
    ring = ndimage.binary_dilation(solid, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    iy, ix = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    for y, x in zip(*np.where(ring)):
        name = mat[iy[y, x], ix[y, x]]
        col = ramp(colors.get(name, (40, 30, 40)), 0.02) if name else (28, 20, 34)
        col = tuple(int(c * 0.75) for c in col)
        px[y, x, :3] = col
        px[y, x, 3] = 255

    # Soft see-through shadow on the ground.
    feet = max(y for y in range(height) if solid[y].any())
    shadow = np.zeros((height, width, 4), float)
    d = ((xx - width / 2 + 0.5) / (width * 0.32)) ** 2 + ((yy - feet - 0.5) / max(1.5, height * 0.035)) ** 2
    shadow[..., :3] = (10, 20, 30)
    shadow[..., 3] = np.clip(1 - d, 0, 1) ** 0.6 * 110
    base = Image.fromarray(shadow.astype(np.uint8), "RGBA")
    base.alpha_composite(Image.fromarray(px.astype(np.uint8), "RGBA"))
    return base


def ground(w, h, seed=3):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    noise = ndimage.gaussian_filter(rng.random((h, w)), 4)
    noise = (noise - noise.min()) / (noise.max() - noise.min())
    colors = [(46, 104, 74), (60, 128, 80), (78, 150, 86), (100, 172, 94), (128, 192, 104)]
    idx = np.clip(((noise + BAYER[yy % 4, xx % 4] * 0.15) * 5).astype(int), 0, 4)
    px = np.zeros((h, w, 3), np.uint8)
    for k, c in enumerate(colors):
        px[idx == k] = c
    return Image.fromarray(px, "RGB")


def sheet():
    zoom = 6
    panels = []
    for design in DESIGNS:
        sprite = render(design)
        panels.append(sprite)
    # Each sample shown at the same on-screen height, so detail per resolution is visible.
    target_h = 480
    gap = 40
    widths = []
    scaled = []
    for sprite in panels:
        k = max(1, target_h // sprite.height)
        scaled.append(sprite.resize((sprite.width * k, sprite.height * k), Image.NEAREST))
    total_w = sum(s.width for s in scaled) + gap * (len(scaled) + 1)
    out = Image.new("RGBA", (total_w, target_h + 120), (22, 20, 30, 255))
    draw = ImageDraw.Draw(out)
    x = gap
    for design, s in zip(DESIGNS, scaled):
        bg = ground(s.width // 6 + 1, s.height // 6 + 1).resize((s.width, s.height), Image.NEAREST)
        out.paste(bg, (x, 60))
        out.alpha_composite(s, (x, 60))
        draw.text((x, 16), f"{design['name']}", fill=(255, 230, 160))
        draw.text((x, 34), f"{design['bits']}  {design['scale_note']} px", fill=(200, 210, 255))
        x += s.width + gap
    out.save("/tmp/hand_sprites.png")
    # Game size: as big as on an iPhone (about 3 screen pixels per art pixel for 48 px art).
    game = Image.new("RGBA", (total_w // 2, 200), (22, 20, 30, 255))
    x = 20
    for design, sprite in zip(DESIGNS, panels):
        k = 3 if sprite.height <= 48 else 1.5
        s = sprite.resize((int(sprite.width * k), int(sprite.height * k)), Image.NEAREST)
        bg = ground(s.width // 4 + 1, s.height // 4 + 1).resize((s.width, s.height), Image.NEAREST)
        game.paste(bg, (x, 190 - s.height))
        game.alpha_composite(s, (x, 190 - s.height))
        x += s.width + 30
    game.save("/tmp/hand_sprites_game.png")


if __name__ == "__main__":
    sheet()
