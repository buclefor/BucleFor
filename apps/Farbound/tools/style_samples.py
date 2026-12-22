"""Side-by-side samples of the hero in 8-bit, 16-bit and 32-bit looks, to choose the game's art style.

python3 tools/style_samples.py  ->  /tmp/style_samples.png
"""
import colorsys
import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

import build_art
import build_hero
from build_hero import FIXED, ID, hero_frame

BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.5


class ScaledCanvas(build_art.Canvas):
    """A canvas that keeps the 48 px coordinates but paints at `scale` times the resolution."""
    scale = 1.0

    def __init__(self, width, height):
        s = ScaledCanvas.scale
        w, h = int(round(width * s)), int(round(height * s))
        self.w, self.h = w, h
        self.px = np.zeros((h, w, 4), np.uint8)
        self.ids = np.zeros((h, w), np.int8)
        self.part = 0
        self._grid = np.mgrid[0:h, 0:w]
        self.set_transform((0, 0), (1, 1), (0, 0))

    def set_transform(self, origin, scale, target):
        """Draw later shapes scaled by `scale` around `origin`, with `origin` landing on `target`."""
        self._t = (origin, scale, target)
        s = ScaledCanvas.scale
        yy, xx = self._grid
        self.xx = ((xx + 0.5) / s - target[0]) / scale[0] + origin[0]
        self.yy = ((yy + 0.5) / s - target[1]) / scale[1] + origin[1]

    def forward(self, x, y):
        (ox, oy), (sx, sy), (tx, ty) = self._t
        return (x - ox) * sx + tx, (y - oy) * sy + ty

    def polygon_mask(self, points):
        s = ScaledCanvas.scale
        image = Image.new("L", (self.w, self.h), 0)
        ImageDraw.Draw(image).polygon([tuple(v * s for v in self.forward(x, y)) for x, y in points], fill=255)
        return np.array(image) > 0

    def rect(self, x0, y0, x1, y1, color):
        s = ScaledCanvas.scale
        x0, y0 = self.forward(x0, y0)
        x1, y1 = self.forward(x1, y1)
        a, b, c_, d = int(round(x0 * s)), int(round(y0 * s)), int(round(x1 * s)), int(round(y1 * s))
        if c_ <= a:
            c_ = a + 1
        if d <= b:
            d = b + 1
        self.px[b:d, a:c_] = (*color, 255)
        self.ids[b:d, a:c_] = self.part

    def dot(self, x, y, color):
        self.rect(x, y, x + 1, y + 1, color)


build_hero.Canvas = ScaledCanvas

ORDER = ["body", "bottom", "shoes", "top", "gear", "cape", "hair", "face", "head", "tool"]


def compose(direction, look, colors, female, scale, **args):
    """Paper-doll composite at a given resolution: colour, the part each pixel belongs to and its grey shade."""
    ScaledCanvas.scale = scale
    size = int(round(build_art.FRAME * scale))
    out = np.zeros((size, size, 4), np.uint8)
    part = np.zeros((size, size), np.int16)
    grey = np.zeros((size, size), float)
    tinted_mask = np.zeros((size, size), bool)
    for slot in ORDER:
        wear = {} if slot == "body" else ({slot: look[slot]} if slot in look else {slot: True})
        if slot == "tool" and "attack" not in args:
            continue
        frame = hero_frame(direction, wear, female=female, **args)
        for target, tint in ((ID[slot], colors.get(slot)), (ID[slot] + FIXED, None)):
            mask = (frame.ids == target) & (frame.px[..., 3] > 0)
            pix = frame.px[mask].astype(float)
            g = pix[:, 0] / 234 if tint is not None else np.full(len(pix), 1.0)
            if tint is not None:
                pix[:, :3] = np.minimum(255, pix[:, :3] * np.array(tint) / 234)
            out[mask] = pix.astype(np.uint8)
            part[mask] = target
            grey[mask] = g
            tinted_mask[mask] = tint is not None
    return out, part, grey, tinted_mask


def ramp(color, levels, hue_shift, contrast=1.0):
    """Colours from shadow to light; shadows lean toward cool purple, lights toward warm yellow."""
    r, g, b = [v / 255 for v in color]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    result = []
    for k in range(levels):
        t = k / max(levels - 1, 1)                     # 0 = darkest, 1 = brightest
        shift = (t - 0.55) * hue_shift
        # Move the hue toward yellow (0.14) in the light and toward blue-purple (0.72) in the shadow.
        target = 0.14 if shift > 0 else 0.72
        dh = ((target - h + 0.5) % 1) - 0.5
        hh = (h + dh * abs(shift)) % 1
        vv = np.clip(v * (0.42 + 0.82 * t * contrast) + (0.12 * max(0, t - 0.75)), 0, 1)
        ss = np.clip(s * (1.15 - 0.45 * t) + 0.08 * (1 - t), 0, 1)
        rr, gg, bb = colorsys.hsv_to_rgb(hh, ss, vv)
        result.append((int(rr * 255), int(gg * 255), int(bb * 255)))
    return result


def light(part, scale):
    """Light from the top left over a soft height field grown inside every part."""
    lit = np.zeros(part.shape, float)
    for pid in np.unique(part):
        if pid == 0:
            continue
        region = part == pid
        dist = ndimage.distance_transform_edt(region)
        height = np.sqrt(np.minimum(dist, 3.5 * scale))
        height = ndimage.gaussian_filter(height, 0.8 * scale)
        gy, gx = np.gradient(height)
        n = np.dstack([-gx, -gy, np.full_like(gx, 0.6)])
        n /= np.linalg.norm(n, axis=2, keepdims=True)
        L = np.array([-0.55, -0.75, 0.6])
        L /= np.linalg.norm(L)
        d = np.clip((n * L).sum(axis=2), 0, 1)
        lit[region] = d[region]
    return lit


def stylize(direction, look, colors, female, mode, **args):
    if mode == "8bit":
        scale, levels, dither, outline = 0.5, 2, False, "black"
    elif mode == "16bit":
        scale, levels, dither, outline = 1.0, 4, False, "dark"
    else:
        scale, levels, dither, outline = 2.0, 7, True, "selective"
    out, part, grey, tinted = compose(direction, look, colors, female, scale, **args)
    solid = out[..., 3] == 255
    lit = light(part, scale)
    value = 0.5 * lit + 0.5 * np.clip((grey - 0.55) / 0.55, 0, 1)
    if mode == "32bit":
        value = 0.7 * ndimage.gaussian_filter(lit, 1.0) + 0.3 * np.clip((grey - 0.55) / 0.55, 0, 1) + 0.08
    if mode == "8bit":
        value = np.clip(grey * 0.9 + lit * 0.4 - 0.2, 0, 1)
    if dither:
        h, w = value.shape
        yy, xx = np.mgrid[0:h, 0:w]
        value = value + BAYER[yy % 4, xx % 4] / levels * 0.55
    level = np.clip((value * levels).astype(int), 0, levels - 1)
    result = np.zeros_like(out)
    darkest = {}
    for pid in np.unique(part):
        if pid == 0:
            continue
        region = (part == pid) & solid
        slot = ORDER[(pid % FIXED) - 1]
        if pid < FIXED and slot in colors:
            base = colors[slot]
            rp = ramp(base, levels, 0.25 if mode != "8bit" else 0.0, contrast=1.0)
            for k in range(levels):
                result[region & (level == k)] = (*rp[k], 255)
            darkest[pid] = ramp(base, levels + 2, 0.3)[0]
        else:
            # Fixed colours (eyes, metal, leather) get a lighter and a darker step too.
            pix = out[region][:, :3].astype(float)
            factor = (0.7 + 0.6 * value[region])[:, None] if mode != "8bit" else 1.0
            result[region] = np.concatenate([np.clip(pix * factor, 0, 255), np.full((len(pix), 1), 255)], axis=1).astype(np.uint8)
            darkest[pid] = tuple(int(v * 0.45) for v in pix.mean(axis=0))
    if mode == "32bit":
        # Cool rim light along the edges that face away from the sun, like a backlit stage.
        edge = solid & ~ndimage.binary_erosion(solid, iterations=1)
        right = np.zeros_like(solid)
        right[:, :-2] = ~solid[:, 2:]
        rim = edge & right & (lit < 0.35)
        boosted = np.clip(result[..., :3].astype(int) + np.array([40, 60, 90]), 0, 255).astype(np.uint8)
        result[..., :3][rim] = boosted[rim]
    ring = ndimage.binary_dilation(solid, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    if outline == "black":
        result[ring] = (0, 0, 0, 255)
    elif outline == "dark":
        result[ring] = (34, 24, 38, 255)
    else:
        # Selective outline: each edge takes a deep shade of the part it borders.
        nearest = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
        iy, ix = nearest
        for y, x in zip(*np.where(ring)):
            pid = part[iy[y, x], ix[y, x]]
            col = darkest.get(pid, (34, 24, 38))
            if y < result.shape[0] * 0.3 or x < result.shape[1] * 0.35:
                col = tuple(min(255, int(v * 1.25) + 8) for v in col)
            result[y, x] = (*col, 255)
    if mode == "8bit":
        # A small fixed palette, like old consoles.
        nes = np.array([(0, 0, 0), (252, 252, 252), (188, 188, 188), (124, 124, 124), (248, 56, 0), (172, 124, 0),
                        (252, 160, 68), (248, 184, 0), (0, 120, 0), (0, 168, 0), (88, 216, 84), (0, 88, 248),
                        (60, 188, 252), (104, 68, 252), (216, 0, 204), (248, 120, 88), (252, 224, 168),
                        (136, 20, 0), (80, 48, 0), (0, 64, 88), (164, 228, 252), (228, 92, 16), (172, 124, 0)])
        flat = result[solid][:, :3].astype(int)
        d = ((flat[:, None, :] - nes[None, :, :]) ** 2).sum(axis=2)
        result[solid] = np.concatenate([nes[d.argmin(axis=1)], np.full((len(flat), 1), 255)], axis=1).astype(np.uint8)
    return Image.fromarray(result, "RGBA")


def ground(mode, w, h):
    yy, xx = np.mgrid[0:h, 0:w]
    rng = np.random.default_rng(3)
    if mode == "8bit":
        px = np.zeros((h, w, 3), np.uint8)
        px[:] = (0, 168, 0)
        px[((xx // 4 + yy // 4) % 5 == 0) & (yy % 4 == 0)] = (88, 216, 84)
        return px
    noise = ndimage.gaussian_filter(rng.random((h, w)), 2 if mode == "16bit" else 5)
    noise = (noise - noise.min()) / (noise.max() - noise.min())
    if mode == "16bit":
        colors = [(70, 150, 70), (92, 176, 82), (116, 198, 96)]
        idx = np.clip((noise * 3).astype(int), 0, 2)
    else:
        colors = [(40, 96, 72), (56, 122, 78), (76, 148, 84), (100, 172, 92), (132, 194, 104), (168, 212, 120)]
        idx = np.clip(((noise + BAYER[yy % 4, xx % 4] * 0.12) * 6).astype(int), 0, 5)
    px = np.zeros((h, w, 3), np.uint8)
    for k, color in enumerate(colors):
        px[idx == k] = color
    tufts = rng.random((h, w)) < (0.01 if mode == "16bit" else 0.008)
    px[tufts] = colors[-1]
    below = np.roll(tufts, 1, axis=0)
    px[below] = colors[0]
    return px


def main():
    looks = [
        (dict(face="classic", hair="short", head="hood", top="tunic", bottom="pants", shoes="boots", cape="cape"),
         dict(body=(236, 186, 148), bottom=(84, 66, 58), shoes=(110, 70, 42), top=(176, 78, 58), cape=(52, 116, 98),
              hair=(110, 64, 40), face=(110, 64, 40), head=(52, 116, 98)), False),
        (dict(face="bright", hair="ponytail", head="none", top="vest", bottom="skirt", shoes="tallboots", cape="none"),
         dict(body=(206, 148, 108), bottom=(60, 72, 140), shoes=(70, 50, 44), top=(150, 40, 60), cape=(0, 0, 0),
              hair=(196, 84, 44), face=(196, 84, 44), head=(0, 0, 0)), True),
    ]
    modes = [("8bit", "8-BIT"), ("16bit", "16-BIT"), ("32bit", "32-BIT")]
    cell = 4 * 48           # every sample is scaled to the same size on screen
    poses = [(0, dict(idle=0)), (1, dict(idle=0)), (2, dict(idle=0)), (1, dict(attack=("sword", 1, 3)))]
    width = cell * len(poses) * len(looks) + 40
    height = (cell + 40) * len(modes) + 20
    sheet = Image.new("RGBA", (width, height), (24, 20, 32, 255))
    draw = ImageDraw.Draw(sheet)
    for row, (mode, label) in enumerate(modes):
        y = 20 + row * (cell + 40)
        draw.text((14, y - 14), label, fill=(255, 230, 160))
        native = {"8bit": 24, "16bit": 48, "32bit": 96}[mode]
        g = ground(mode, native * len(poses) * len(looks), native)
        bg = Image.fromarray(g, "RGB").resize((cell * len(poses) * len(looks), cell), Image.NEAREST)
        sheet.paste(bg, (20, y))
        col = 0
        for look, colors, female in looks:
            for d, args in poses:
                sprite = stylize(d, look, colors, female, mode, **args)
                sprite = sprite.resize((cell, cell), Image.NEAREST)
                sheet.alpha_composite(sprite, (20 + col * cell, y))
                col += 1
    sheet.save("/tmp/style_samples.png")


if __name__ == "__main__":
    main()


# MARK: - Modern look at any resolution

def modern(direction, look, colors, female, scale, **args):
    """Free colour at any resolution: smooth light with dithering, ambient occlusion, a warm key light,
    a cool rim light, coloured outlines, a soft see-through shadow and a glow on the blade."""
    out, part, grey, tinted = compose(direction, look, colors, female, scale, **args)
    solid = out[..., 3] == 255
    h, w = solid.shape
    yy, xx = np.mgrid[0:h, 0:w]
    lit = ndimage.gaussian_filter(light(part, scale), 0.6 * scale)
    paint = np.clip((grey - 0.5) / 0.6, 0, 1)
    value = 0.62 * lit + 0.38 * paint
    # Ambient occlusion: darker where a part tucks under another one.
    occlusion = np.zeros_like(value)
    for pid in np.unique(part):
        if pid == 0:
            continue
        region = part == pid
        border = ndimage.binary_dilation(region, iterations=max(1, int(scale))) & ~region & solid
        near = ndimage.gaussian_filter(border.astype(float), 1.0 * scale)
        occlusion[region] = near[region]
    value = value - 0.35 * np.clip(occlusion * 2, 0, 1)
    # Material textures so no surface is flat: woven cloth, grainy leather, streaky hair, soft skin.
    rng = np.random.default_rng(direction * 7 + int(scale * 10))
    def field(sy, sx):
        f = ndimage.gaussian_filter(rng.random((h, w)), (sy, sx))
        return (f - f.mean()) / (f.std() + 1e-6)
    folds = field(1.4 * scale, 0.9 * scale)
    grain = field(0.5 * scale + 0.2, 0.5 * scale + 0.2)
    strands = field(2.2 * scale, 0.35 * scale + 0.15)
    weave = ((xx // max(1, int(scale))) + (yy // max(1, int(scale)))) % 2 - 0.5
    texture = np.zeros_like(value)
    for slot in ("top", "bottom", "cape", "head"):
        region = part == ID[slot]
        texture[region] = 0.09 * folds[region] + 0.05 * weave[region] + 0.03 * grain[region]
    for slot in ("shoes",):
        region = (part == ID[slot]) | (part == ID["gear"] + FIXED)
        texture[region] = 0.08 * grain[region] + 0.05 * folds[region]
    for slot in ("hair", "face"):
        region = part == ID[slot]
        texture[region] = 0.13 * strands[region]
    region = part == ID["body"]
    texture[region] = 0.025 * folds[region]
    value = value + texture * {0.5: 0.35, 1.0: 0.8}.get(scale, 1.25)
    levels = {0.5: 5, 1.0: 8, 2.0: 14}.get(scale, 10)
    value = value + BAYER[yy % 4, xx % 4] / levels * (0.35 if scale < 1 else 0.8)
    value = np.clip(value, 0, 1)
    result = np.zeros((h, w, 4), float)
    darkest = {}
    for pid in np.unique(part):
        if pid == 0:
            continue
        region = (part == pid) & solid
        slot = ORDER[(pid % FIXED) - 1]
        v = np.round(value[region] * (levels - 1)) / (levels - 1)
        if pid < FIXED and slot in colors:
            rp = np.array(ramp(colors[slot], 32, 0.35), float)
            idx = np.clip((v * 31).astype(int), 0, 31)
            result[region, :3] = rp[idx]
            darkest[pid] = tuple(int(c) for c in rp[2])
        else:
            pix = out[region][:, :3].astype(float)
            result[region, :3] = np.clip(pix * (0.6 + 0.75 * v)[:, None], 0, 255)
            darkest[pid] = tuple(int(c * 0.4) for c in pix.mean(axis=0))
        result[region, 3] = 255
    # Warm key light on edges facing the top left, cool rim light on the far side.
    edge = solid & ~ndimage.binary_erosion(solid, iterations=max(1, int(scale // 1)))
    left = np.zeros_like(solid)
    left[:, 1:] = ~solid[:, :-1]
    up = np.zeros_like(solid)
    up[1:, :] = ~solid[:-1, :]
    right = np.zeros_like(solid)
    right[:, :-1] = ~solid[:, 1:]
    key = edge & (left | up)
    rim = edge & right & ~key
    result[key, :3] = np.clip(result[key, :3] * 1.12 + np.array([26, 18, 4]), 0, 255)
    result[rim, :3] = np.clip(result[rim, :3] * 0.85 + np.array([40, 70, 110]), 0, 255)
    # Metal shines.
    metal = solid & (part == ID["tool"] + FIXED)
    shine = metal & (value > 0.7)
    result[shine, :3] = np.clip(result[shine, :3] + 50, 0, 255)
    # Coloured outline.
    ring = ndimage.binary_dilation(solid, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
    iy, ix = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    for y, x in zip(*np.where(ring)):
        col = darkest.get(part[iy[y, x], ix[y, x]], (34, 24, 38))
        result[y, x] = (*col, 255)
    # Glow around the blade, see-through.
    if metal.any():
        glow = ndimage.gaussian_filter(metal.astype(float), 1.6 * scale)
        halo = (glow > 0.04) & ~solid & ~ring
        alpha = np.clip(glow / glow.max() * 260, 0, 140)
        result[halo, :3] = (255, 244, 200)
        result[halo, 3] = alpha[halo]
    image = Image.fromarray(result.astype(np.uint8), "RGBA")
    # Soft shadow on the ground, under everything.
    shadow = np.zeros((h, w, 4), np.uint8)
    feet_y = h - 4.5 * scale
    ell = (((xx - w / 2) / (8 * scale)) ** 2 + ((yy - feet_y) / (2.4 * scale)) ** 2) <= 1
    falloff = np.clip(1 - (((xx - w / 2) / (8 * scale)) ** 2 + ((yy - feet_y) / (2.4 * scale)) ** 2), 0, 1)
    shadow[ell] = (10, 20, 30, 0)
    shadow[..., 3] = (np.sqrt(falloff) * 120 * ell).astype(np.uint8)
    base = Image.fromarray(shadow, "RGBA")
    base.alpha_composite(image)
    return base


def modern_sheet():
    cast = [
        (dict(face="classic", hair="short", head="hood", top="tunic", bottom="pants", shoes="boots", cape="cape"),
         dict(body=(236, 186, 148), bottom=(84, 66, 58), shoes=(110, 70, 42), top=(176, 78, 58), cape=(52, 116, 98),
              hair=(110, 64, 40), face=(110, 64, 40), head=(52, 116, 98)), False, "Wanderer"),
        (dict(face="bright", hair="ponytail", head="none", top="vest", bottom="skirt", shoes="tallboots", cape="none"),
         dict(body=(206, 148, 108), bottom=(60, 72, 140), shoes=(70, 50, 44), top=(150, 40, 60),
              hair=(196, 84, 44), face=(196, 84, 44)), True, "Scout"),
        (dict(face="scar", hair="spiky", head="none", top="armor", bottom="pants", shoes="boots", cape="scarf"),
         dict(body=(160, 104, 70), bottom=(52, 50, 62), shoes=(46, 40, 44), top=(170, 180, 198), cape=(150, 40, 60),
              hair=(44, 34, 38), face=(44, 34, 38)), False, "Knight"),
        (dict(face="blush", hair="bun", head="circlet", top="sweater", bottom="longskirt", shoes="shoes", cape="cape"),
         dict(body=(255, 222, 196), bottom=(110, 66, 150), shoes=(120, 50, 40), top=(222, 202, 160), cape=(52, 86, 160),
              hair=(232, 196, 110), face=(232, 196, 110), head=(226, 170, 60)), True, "Mage"),
        (dict(face="beard", hair="messy", head="hat", top="tshirt", bottom="shorts", shoes="sandals", cape="none"),
         dict(body=(222, 168, 126), bottom=(128, 86, 52), shoes=(162, 122, 82), top=(60, 160, 180),
              hair=(150, 96, 60), face=(150, 96, 60), head=(226, 170, 60)), False, "Islander"),
    ]
    resolutions = [(0.5, "8-BIT  (24 px)"), (1.0, "16-BIT  (48 px)"), (2.0, "32-BIT  (96 px)")]
    cell = 192
    poses = [(1, dict(idle=0)), (2, dict(attack=("sword", 2, 3)))]
    width = 20 + len(cast) * len(poses) * cell + 20
    height = 30 + len(resolutions) * (cell + 34)
    sheet = Image.new("RGBA", (width, height), (22, 20, 30, 255))
    draw = ImageDraw.Draw(sheet)
    for i, (_, _, _, name) in enumerate(cast):
        draw.text((20 + i * len(poses) * cell + cell - 20, 8), name.upper(), fill=(255, 230, 160))
    for row, (scale, label) in enumerate(resolutions):
        y = 30 + row * (cell + 34)
        draw.text((20, y), label, fill=(200, 210, 255))
        y += 14
        native = int(48 * scale)
        g = ground("32bit", native * len(cast) * len(poses), native)
        bg = Image.fromarray(g, "RGB").resize((cell * len(cast) * len(poses), cell), Image.NEAREST)
        sheet.paste(bg, (20, y))
        col = 0
        for look, colors, female, _ in cast:
            for d, args in poses:
                sprite = modern(d, look, colors, female, scale, **args).resize((cell, cell), Image.NEAREST)
                sheet.alpha_composite(sprite, (20 + col * cell, y))
                col += 1
    sheet.save("/tmp/style_modern.png")


STYLES = [
    ("CLASSIC", dict()),
    ("CHIBI", dict(head=(1.45, 1.45), body=(0.95, 0.7), eyes="cartoon")),
    ("FUNKO", dict(head=(1.9, 1.6), body=(0.9, 0.58), eyes="funko")),
    ("ANIME", dict(head=(1.05, 1.08), body=(0.88, 1.12), eyes="anime", iris=(70, 130, 220))),
    ("HEROIC", dict(head=(0.74, 0.74), body=(1.08, 1.22), eyes="small")),
    ("CARTOON", dict(head=(1.25, 1.2), body=(1.18, 0.88), eyes="cartoon")),
]


def drawing_styles_sheet():
    look = dict(face="classic", hair="ponytail", head="none", top="tunic", bottom="pants", shoes="boots", cape="cape")
    colors = dict(body=(236, 186, 148), bottom=(78, 64, 58), shoes=(110, 70, 42), top=(64, 96, 176), cape=(150, 40, 60),
                  hair=(140, 72, 40), face=(140, 72, 40), head=(52, 116, 98))
    resolutions = [(0.5, "8-BIT  (24 px)"), (1.0, "16-BIT  (48 px)"), (2.0, "32-BIT  (96 px)")]
    cell = 150
    poses = [(0, dict(idle=0)), (1, dict(idle=0)), (2, dict(attack=("sword", 2, 3)))]
    width = 20 + len(STYLES) * len(poses) * cell + 20
    height = 30 + len(resolutions) * (cell + 34)
    sheet = Image.new("RGBA", (width, height), (22, 20, 30, 255))
    draw = ImageDraw.Draw(sheet)
    for i, (name, _) in enumerate(STYLES):
        draw.text((20 + i * len(poses) * cell + cell - 20, 8), name, fill=(255, 230, 160))
    for row, (scale, label) in enumerate(resolutions):
        y = 30 + row * (cell + 34)
        draw.text((20, y), label, fill=(200, 210, 255))
        y += 14
        native = int(48 * scale)
        g = ground("32bit", native * len(STYLES) * len(poses), native)
        sheet.paste(Image.fromarray(g, "RGB").resize((cell * len(STYLES) * len(poses), cell), Image.NEAREST), (20, y))
        col = 0
        for _, proportions in STYLES:
            build_hero.PROPORTIONS = proportions
            for d, args in poses:
                sprite = modern(d, look, colors, True, scale, **args).resize((cell, cell), Image.NEAREST)
                sheet.alpha_composite(sprite, (20 + col * cell, y))
                col += 1
    build_hero.PROPORTIONS = None
    sheet.save("/tmp/style_drawing.png")


def styles_by_resolution():
    """Each resolution with the drawing styles that suit it best."""
    by_style = dict(STYLES)
    rows = [
        (0.5, "8-BIT (24 px): big heads read best when pixels are few", ["CHIBI", "FUNKO", "CARTOON"]),
        (1.0, "16-BIT (48 px): room for faces and outfits", ["CHIBI", "CLASSIC", "ANIME", "CARTOON"]),
        (2.0, "32-BIT (96 px): room for real proportions and fine detail", ["CLASSIC", "ANIME", "HEROIC"]),
    ]
    look = dict(face="classic", hair="ponytail", head="none", top="tunic", bottom="pants", shoes="boots", cape="cape")
    colors = dict(body=(236, 186, 148), bottom=(78, 64, 58), shoes=(110, 70, 42), top=(64, 96, 176), cape=(150, 40, 60),
                  hair=(140, 72, 40), face=(140, 72, 40), head=(52, 116, 98))
    cell = 168
    poses = [(0, dict(idle=0)), (1, dict(idle=0)), (2, dict(attack=("sword", 2, 3)))]
    most = max(len(r[2]) for r in rows)
    width = 20 + most * len(poses) * cell + 20
    height = 20 + len(rows) * (cell + 48)
    sheet = Image.new("RGBA", (width, height), (22, 20, 30, 255))
    draw = ImageDraw.Draw(sheet)
    for row, (scale, label, names) in enumerate(rows):
        y = 20 + row * (cell + 48)
        draw.text((20, y), label, fill=(200, 210, 255))
        native = int(48 * scale)
        g = ground("32bit", native * len(names) * len(poses), native)
        sheet.paste(Image.fromarray(g, "RGB").resize((cell * len(names) * len(poses), cell), Image.NEAREST), (20, y + 28))
        for i, name in enumerate(names):
            draw.text((20 + i * len(poses) * cell + 8, y + 14), name, fill=(255, 230, 160))
            build_hero.PROPORTIONS = by_style[name]
            for j, (d, args) in enumerate(poses):
                sprite = modern(d, look, colors, True, scale, **args).resize((cell, cell), Image.NEAREST)
                sheet.alpha_composite(sprite, (20 + (i * len(poses) + j) * cell, y + 28))
    build_hero.PROPORTIONS = None
    sheet.save("/tmp/style_by_res.png")
