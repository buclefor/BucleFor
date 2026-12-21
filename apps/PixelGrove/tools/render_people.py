#!/usr/bin/env python3
"""Pre-render realistic human sprites: a small ray tracer draws a jointed 3D body,
animates it with a walking gait and shrinks it down to pixel art.

Sheets are 8 rows (directions, 45 degrees apart, row 0 faces the camera and turns
toward the east) by N columns of 84x84 frames.
  hero:      columns 0-7 walk, 8-15 walk while aiming, 16 idle, 17 idle aiming
  zombie_N:  columns 0-7 shamble, 8-13 falling down dead
"""
import math
import sys
from pathlib import Path

import numpy as np

np.seterr(all="ignore")
from PIL import Image

OUT = Path(sys.argv[1])
FW, FH = 84, 84
SS = 4  # supersampling
PIXEL_M = 0.025
ELEVATION = math.radians(35)
VIEW = np.array([0.0, -math.sin(ELEVATION), math.cos(ELEVATION)])
SCREEN_U = np.array([1.0, 0.0, 0.0])
SCREEN_V = np.array([0.0, math.cos(ELEVATION), math.sin(ELEVATION)])
LIGHT = np.array([-0.45, 0.8, -0.4])
LIGHT /= np.linalg.norm(LIGHT)
UP = np.array([0.0, 1.0, 0.0])

# Ray origins for every sub-pixel; the feet stand 5 px above the bottom edge.
sub_x = (np.arange(FW * SS) + 0.5) / SS - FW / 2
sub_y = FH - 10 - (np.arange(FH * SS) + 0.5) / SS
GX, GY = np.meshgrid(sub_x * PIXEL_M, sub_y * PIXEL_M)
ORIGINS = (GX[..., None] * SCREEN_U + GY[..., None] * SCREEN_V - VIEW * 5).reshape(-1, 3)


def hexrgb(value):
    return np.array([(value >> 16) & 255, (value >> 8) & 255, value & 255], dtype=np.float64) / 255


def dot(a, b):
    return np.einsum("ij,j->i", a, b) if a.ndim == 2 and b.ndim == 1 else np.sum(a * b, axis=-1)


# ------------------------------------------------------------------ primitives

def hit_capsule(a, b, r):
    ba, oa = b - a, ORIGINS - a
    baba, bard = ba @ ba, ba @ VIEW
    baoa, rdoa, oaoa = oa @ ba, oa @ VIEW, np.sum(oa * oa, axis=1)
    qa = baba - bard * bard
    qb = baba * rdoa - baoa * bard
    qc = baba * oaoa - baoa * baoa - r * r * baba
    h = qb * qb - qa * qc
    t = np.full(len(ORIGINS), np.inf)
    ok = h >= 0
    with np.errstate(invalid="ignore", divide="ignore"):
        tb = (-qb - np.sqrt(np.maximum(h, 0))) / qa
        y = baoa + tb * bard
        body = ok & (y > 0) & (y < baba)
        t[body] = tb[body]
        for end in (a, b):
            oc = ORIGINS - end
            b2 = oc @ VIEW
            c2 = np.sum(oc * oc, axis=1) - r * r
            h2 = b2 * b2 - c2
            tc = -b2 - np.sqrt(np.maximum(h2, 0))
            cap = (h2 > 0) & ~body & (tc < t)
            t[cap] = tc[cap]
    p = ORIGINS + t[:, None] * VIEW
    k = np.clip(((p - a) @ ba) / baba, 0, 1)
    normal = (p - (a + k[:, None] * ba)) / r
    return t, normal, p


def hit_ellipsoid(center, radii, rotation):
    radii = np.asarray(radii, dtype=np.float64)
    ro = ((ORIGINS - center) @ rotation) / radii
    rd = (VIEW @ rotation) / radii
    a = rd @ rd
    b = ro @ rd
    c = np.sum(ro * ro, axis=1) - 1
    h = b * b - a * c
    t = np.full(len(ORIGINS), np.inf)
    ok = h >= 0
    t[ok] = (-b[ok] - np.sqrt(h[ok])) / a
    local = ro + t[:, None] * rd
    normal = (local / radii) @ rotation.T
    normal /= np.linalg.norm(normal, axis=1, keepdims=True) + 1e-9
    return t, normal, local


def hit_box(center, half, rotation):
    half = np.asarray(half, dtype=np.float64)
    ro = (ORIGINS - center) @ rotation
    rd = VIEW @ rotation
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1 / np.where(np.abs(rd) < 1e-9, 1e-9, rd)
        t1, t2 = (-half - ro) * inv, (half - ro) * inv
    tmin, tmax = np.minimum(t1, t2), np.maximum(t1, t2)
    near, far = tmin.max(axis=1), tmax.min(axis=1)
    t = np.where((near < far) & (far > 0), near, np.inf)
    axis = tmin.argmax(axis=1)
    local_normal = np.zeros((len(ORIGINS), 3))
    local_normal[np.arange(len(ORIGINS)), axis] = -np.sign(rd[axis])
    return t, local_normal @ rotation.T, ro + t[:, None] * rd


def rotation_y(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rotation_x(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rotation_z(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def noise3(p, scale, seed):
    q = np.floor(p * scale).astype(np.int64)
    h = (q[:, 0] * 73856093) ^ (q[:, 1] * 19349663) ^ (q[:, 2] * 83492791) ^ (seed * 2654435761)
    return ((h ^ (h >> 13)) & 1023) / 1023.0


# ------------------------------------------------------------------ outfits

HERO = dict(skin=0xD9A07A, hair=0x2B1D14, top=0x2F3A4F, top_dark=0x232B3B, cuffs=0x3A465E, pants=0x3D5878,
            shoes=0xEDEDED, sole=0x8A8A8A, eyes=0x1B1410, lips=0xB06A5A, zombie=False, hood=True)
ZOMBIES = [
    dict(skin=0x93A386, hair=0x3C3A30, top=0xCFCBBF, top_dark=0xA8A498, cuffs=0xCFCBBF, pants=0x4E5058,
         shoes=0x2E2622, sole=0x1C1816, eyes=0xE8E2A0, lips=0x5A2A2A, zombie=True, hood=False, seed=1),
    dict(skin=0x8C9C80, hair=0x5A4630, top=0x2F5E46, top_dark=0x244A37, cuffs=0xD8D8D8, pants=0x2F5E46,
         shoes=0xD0D0D0, sole=0x707070, eyes=0xD84A3A, lips=0x5A2A2A, zombie=True, hood=False, seed=2),
    dict(skin=0x9AA48E, hair=0x1E1A16, top=0x9E3530, top_dark=0x7A2824, cuffs=0x9E3530, pants=0x3A4E6E,
         shoes=0x4A3A2A, sole=0x2A2018, eyes=0xE8E2A0, lips=0x5A2A2A, zombie=True, hood=False, seed=3),
]


# ------------------------------------------------------------------ body and poses

def limb_point(base, length, angle_forward, side_angle, frame):
    """A point reached from `base` by a limb hanging down, swung forward and sideways (body frame)."""
    s, f = frame
    direction = -UP * math.cos(angle_forward) * math.cos(side_angle) + f * math.sin(angle_forward) + s * math.sin(side_angle) * math.cos(angle_forward)
    return base + direction * length


def build_body(style, facing, pose):
    """Returns a list of (kind, geometry, material) primitives in world space."""
    forward = np.array([math.sin(facing), 0.0, -math.cos(facing)])
    right = np.cross(UP, forward)
    yaw = rotation_y(-facing) if False else None
    p = pose
    lean = p.get("lean", 0.0)
    fall = p.get("fall", 0.0)

    # Legs, solved first so the lowest foot can be put on the ground.
    hip_height = 0.93
    prims = []
    legs = {}
    for side, sign in (("left", -1), ("right", 1)):
        hip = UP * hip_height + right * 0.095 * sign
        thigh_angle = p[f"hip_{side}"]
        knee = limb_point(hip, 0.45, thigh_angle, 0.02 * sign, (right, forward))
        ankle = limb_point(knee, 0.43, thigh_angle - p[f"knee_{side}"], 0.0, (right, forward))
        legs[side] = (hip, knee, ankle)
    lowest = min(legs["left"][2][1], legs["right"][2][1]) - 0.075
    drop = UP * lowest

    def place(point):
        point = point - drop
        if fall:
            # Topple backward around the feet.
            pivot = np.zeros(3)
            axis_rotation = rotation_about(right, -fall)
            point = (point - pivot) @ axis_rotation.T + pivot
        return point + forward * p.get("slide", 0.0)

    pelvis_center = UP * (hip_height + 0.02)
    chest_center = pelvis_center + UP * 0.40 + forward * (0.05 * lean)
    neck_base = pelvis_center + UP * 0.58 + forward * (0.09 * lean)
    head_center = neck_base + UP * 0.17 + forward * (0.02 + 0.1 * lean) + right * p.get("head_tilt", 0) * 0.03
    body_rotation = np.stack([right, UP, forward], axis=1)

    for side, sign in (("left", -1), ("right", 1)):
        hip, knee, ankle = legs[side]
        prims.append(("capsule", (place(hip), place(knee), 0.085), "pants"))
        prims.append(("capsule", (place(knee), place(ankle), 0.065), "pants"))
        toe = ankle + forward * 0.17 - UP * 0.04
        prims.append(("capsule", (place(ankle - UP * 0.02 - forward * 0.03), place(toe), 0.05), "shoes"))

    prims.append(("ellipsoid", (place(pelvis_center), (0.17, 0.12, 0.115), body_rotation), "pants"))
    prims.append(("ellipsoid", (place(pelvis_center + UP * 0.18), (0.155, 0.15, 0.11), body_rotation), "top"))
    chest_rotation = rotation_about(right, -0.25 * lean) @ body_rotation
    prims.append(("ellipsoid", (place(chest_center), (0.19, 0.22, 0.12), chest_rotation), "top"))
    prims.append(("capsule", (place(neck_base), place(neck_base + UP * 0.09), 0.05), "skin"))
    head_rotation = rotation_about(forward, p.get("head_tilt", 0) * 0.3) @ rotation_about(right, -0.2 * lean) @ body_rotation
    prims.append(("ellipsoid", (place(head_center), (0.092, 0.115, 0.105), head_rotation), "head"))
    if style["hood"]:
        prims.append(("ellipsoid", (place(neck_base - forward * 0.08 + UP * 0.02), (0.13, 0.07, 0.07), body_rotation), "top_dark"))

    for side, sign in (("left", -1), ("right", 1)):
        shoulder = pelvis_center + UP * 0.52 + right * 0.2 * sign + forward * (0.06 * lean)
        upper = p[f"shoulder_{side}"]
        spread = p.get(f"spread_{side}", 0.08) * sign
        elbow = limb_point(shoulder, 0.29, upper, spread, (right, forward))
        wrist = limb_point(elbow, 0.26, upper + p[f"elbow_{side}"], spread + p.get(f"inward_{side}", 0) * -sign, (right, forward))
        prims.append(("capsule", (place(shoulder), place(elbow), 0.058), "top"))
        prims.append(("capsule", (place(elbow), place(wrist), 0.05), "sleeve"))
        prims.append(("ellipsoid", (place(wrist + (wrist - elbow) * 0.2), (0.042, 0.05, 0.042), body_rotation), "skin"))
        if side == "right" and p.get("aim"):
            gun_center = wrist + (wrist - elbow) / 0.26 * 0.1 + UP * 0.03
            direction = (wrist - elbow) / np.linalg.norm(wrist - elbow)
            gun_rotation = np.stack([right, np.cross(direction, right), direction], axis=1)
            prims.append(("box", (place(gun_center), (0.028, 0.045, 0.11), gun_rotation), "gun"))
    return prims, head_rotation, place(head_center)


def rotation_about(axis, angle):
    axis = axis / np.linalg.norm(axis)
    x, y, z = axis
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                     [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def walk_pose(phase, aim=False, zombie=False):
    s = math.sin(phase)
    c = math.cos(phase)
    amplitude = 0.36 if not zombie else 0.24
    pose = {
        "hip_left": amplitude * s, "hip_right": -amplitude * s,
        "knee_left": 0.12 + 0.75 * max(0.0, c) ** 1.4, "knee_right": 0.12 + 0.75 * max(0.0, -c) ** 1.4,
        "shoulder_left": -0.32 * s, "shoulder_right": 0.32 * s,
        "elbow_left": 0.25 + 0.2 * max(0.0, -s), "elbow_right": 0.25 + 0.2 * max(0.0, s),
    }
    if zombie:
        pose["knee_right"] = 0.06 + 0.25 * max(0.0, -c)  # a stiff, dragging leg
        pose.update(lean=0.9, head_tilt=0.8 + 0.25 * s)
        pose.update(shoulder_left=1.25 - 0.12 * s, shoulder_right=1.15 + 0.12 * s, elbow_left=0.15, elbow_right=0.25,
                    spread_left=0.12, spread_right=0.1)
    if aim:
        pose.update(shoulder_right=1.5, elbow_right=0.05, spread_right=-0.02, aim=True,
                    shoulder_left=1.38, elbow_left=0.2, spread_left=0.05, inward_left=0.55)
    return pose


def idle_pose(aim=False):
    pose = {"hip_left": 0.02, "hip_right": -0.02, "knee_left": 0.06, "knee_right": 0.06,
            "shoulder_left": 0.05, "shoulder_right": -0.02, "elbow_left": 0.18, "elbow_right": 0.2}
    if aim:
        pose.update(shoulder_right=1.5, elbow_right=0.05, spread_right=-0.02, aim=True,
                    shoulder_left=1.38, elbow_left=0.2, spread_left=0.05, inward_left=0.55)
    return pose


# ------------------------------------------------------------------ shading

def material_color(name, style, local, world):
    n = len(world)
    if name == "head":
        x, y, z = local[:, 0], local[:, 1], local[:, 2]
        color = np.tile(hexrgb(style["skin"]), (n, 1))
        hair = (y > 0.3) | ((z < -0.15) & (y > -0.55)) | ((np.abs(x) > 0.75) & (y > 0.05) & (z < 0.3))
        if style["zombie"]:
            hair &= noise3(world, 60, style["seed"]) > 0.35
        color[hair] = hexrgb(style["hair"])
        front = z > 0.55
        eyes = front & (np.abs(np.abs(x) - 0.38) < 0.14) & (np.abs(y - 0.05) < 0.1)
        color[eyes] = hexrgb(style["eyes"])
        brows = front & (np.abs(np.abs(x) - 0.38) < 0.18) & (np.abs(y - 0.24) < 0.06)
        color[brows] = hexrgb(style["hair"])
        mouth = front & (np.abs(x) < 0.22) & (np.abs(y + 0.48) < 0.06)
        color[mouth] = hexrgb(style["lips"])
        return color
    if name in ("top", "sleeve", "top_dark"):
        base = style["top_dark"] if name == "top_dark" else style["top"]
        color = np.tile(hexrgb(base), (n, 1))
        if style["zombie"]:
            holes = noise3(world, 28, style["seed"]) > 0.82
            color[holes] = hexrgb(style["skin"]) * 0.8
            blood = noise3(world, 12, style["seed"] + 5) > 0.72
            color[blood] = color[blood] * 0.4 + hexrgb(0x5A0A0A) * 0.6
        elif name == "top":
            stripe = (np.abs(world[:, 0] - np.round(world[:, 0] / 0.5) * 0.5) < 0.004)
            color[stripe] *= 0.9
        return color
    if name == "pants":
        color = np.tile(hexrgb(style["pants"]), (n, 1))
        color *= (0.92 + 0.08 * noise3(world, 90, 9))[:, None]
        if style["zombie"]:
            color[noise3(world, 14, style["seed"] + 7) > 0.8] *= 0.55
        return color
    if name == "shoes":
        color = np.tile(hexrgb(style["shoes"]), (n, 1))
        color[world[:, 1] < 0.028] = hexrgb(style["sole"])
        return color
    if name == "gun":
        return np.tile(hexrgb(0x2A2C31), (n, 1))
    return np.tile(hexrgb(style["skin"]), (n, 1))


def render(style, facing, pose):
    prims, head_rotation, head_center = build_body(style, facing, pose)
    depth = np.full(len(ORIGINS), np.inf)
    color = np.zeros((len(ORIGINS), 3))
    for kind, geometry, material in prims:
        if kind == "capsule":
            t, normal, world = hit_capsule(*geometry)
            local = None
        elif kind == "ellipsoid":
            t, normal, local = hit_ellipsoid(*geometry)
            world = ORIGINS + t[:, None] * VIEW
        else:
            t, normal, local = hit_box(*geometry)
            world = ORIGINS + t[:, None] * VIEW
        closer = t < depth
        if not closer.any():
            continue
        depth[closer] = t[closer]
        albedo = material_color(material, style, local[closer] if local is not None else None, world[closer])
        n = normal[closer]
        diffuse = np.clip(n @ LIGHT, 0, 1)
        rim = np.clip(1 - np.abs(n @ VIEW), 0, 1) ** 3
        shade = 0.38 + 0.72 * diffuse + 0.12 * rim
        color[closer] = albedo * shade[:, None]
    hit = np.isfinite(depth).reshape(FH * SS, FW * SS)
    color = color.reshape(FH * SS, FW * SS, 3)
    coverage = hit.reshape(FH, SS, FW, SS).mean(axis=(1, 3))
    summed = (color * hit[..., None]).reshape(FH, SS, FW, SS, 3).sum(axis=(1, 3))
    average = summed / np.maximum(hit.reshape(FH, SS, FW, SS).sum(axis=(1, 3)), 1)[..., None]
    frame = np.zeros((FH, FW, 4), dtype=np.uint8)
    solid = coverage >= 0.45
    rgb = np.clip(average ** (1 / 1.1), 0, 1)
    rgb = np.round(rgb * 63) / 63  # light posterization keeps it reading as pixel art
    frame[solid, :3] = (rgb[solid] * 255).astype(np.uint8)
    frame[solid, 3] = 255
    # Soft dark outline around the silhouette.
    grown = solid.copy()
    grown[1:] |= solid[:-1]
    grown[:-1] |= solid[1:]
    grown[:, 1:] |= solid[:, :-1]
    grown[:, :-1] |= solid[:, 1:]
    edge = grown & ~solid
    frame[edge] = (24, 18, 22, 200)
    return frame


def sheet(style, columns):
    out = np.zeros((FH * 8, FW * len(columns), 4), dtype=np.uint8)
    for direction in range(8):
        facing = direction * math.pi / 4
        for index, pose in enumerate(columns):
            out[direction * FH:(direction + 1) * FH, index * FW:(index + 1) * FW] = render(style, facing, pose)
    return Image.fromarray(out, "RGBA")


def main():
    phases = [i / 8 * 2 * math.pi for i in range(8)]
    hero_columns = [walk_pose(p) for p in phases] + [walk_pose(p, aim=True) for p in phases] + [idle_pose(), idle_pose(aim=True)]
    if "--zombies-only" not in sys.argv:
        sheet(HERO, hero_columns).save(OUT / "hero.png")
    for index, style in enumerate(ZOMBIES):
        columns = [walk_pose(p, zombie=True) for p in phases]
        for step in range(6):
            pose = walk_pose(0, zombie=True)
            t = (step + 1) / 6
            pose.update(fall=(t ** 1.6) * math.pi / 2, slide=0.8 * t ** 1.6, knee_left=0.3 + 0.6 * t, knee_right=0.2 + 0.5 * t,
                        shoulder_left=1.25 * (1 - t) + 2.4 * t, shoulder_right=1.15 * (1 - t) + 2.2 * t)
            columns.append(pose)
        sheet(style, columns).save(OUT / f"zombie_{index}.png")
    print("rendered")


if __name__ == "__main__":
    main()
