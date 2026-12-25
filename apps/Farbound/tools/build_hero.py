"""The player's character as a paper doll: a bare body plus clothes, hair, faces and headwear that combine.

Every style is painted in light grey on its own sheet (and, for parts that keep their colour, such as
eyes or a belt buckle, on an extra "_fx" sheet). The game tints each sheet with the chosen colour,
stacks them and draws the outline. Each style is drawn together with the body, so the parts of it
that the body hides (an arm swinging in front, the far leg) are left out of its sheet.

Run: python3 tools/build_hero.py   (writes hero_<m|f>_<walk|attack>_<slot>_<style>[_fx].png)
"""
import math
import os

import numpy as np
from PIL import Image

from build_art import FRAME, OUT, TOOLS, ATTACK_FRAMES, Canvas, draw_tool, shade, thick_line

G = (234, 234, 234)          # tint base
SKIN = G

# Slot ids painted into canvas.ids; fixed-colour pixels use id + 20.
SLOTS = ["body", "bottom", "shoes", "top", "gear", "cape", "hair", "face", "head", "tool"]
ID = {name: index + 1 for index, name in enumerate(SLOTS)}
FIXED = 20

FACES = ["classic", "bright", "narrow", "sleepy", "freckles", "beard", "moustache", "scar", "blush"]
HAIRS = ["short", "messy", "long", "ponytail", "braid", "bun", "spiky", "bob", "bald"]
HEADS = ["none", "hood", "hat", "bandana", "cap", "circlet"]
TOPS = ["tunic", "tshirt", "tank", "vest", "sweater", "bikini", "armor", "bare"]
BOTTOMS = ["pants", "shorts", "skirt", "longskirt", "trunks", "bikini"]
SHOES = ["boots", "tallboots", "shoes", "sandals", "barefoot"]
CAPES = ["none", "cape", "scarf"]
STYLES = dict(face=FACES, hair=HAIRS, head=HEADS, top=TOPS, bottom=BOTTOMS, shoes=SHOES, cape=CAPES)

BELT, BUCKLE, GOLD, WHITE = (62, 40, 30), (240, 196, 96), (236, 186, 70), (244, 244, 250)
EYE, MOUTH = (36, 26, 30), (150, 70, 70)


# Optional drawing-style proportions, used only by tools/style_samples.py: head and body scales and eye style.
PROPORTIONS = None


def hero_frame(direction, wear, female=False, step=None, idle=0, attack=None):
    """One frame. `wear` maps slot names to style names; slots left out are not drawn (body always is)."""
    K = FRAME / 40.0
    phi = direction * math.pi / 4
    fx, fz = math.sin(phi), math.cos(phi)
    px, pz = math.cos(phi), -math.sin(phi)
    c = Canvas(FRAME, FRAME)
    cx = FRAME / 2
    walking = step is not None
    theta = (step or 0) * 2 * math.pi / 8
    stride = math.sin(theta) * 3.4 if walking else 0
    bob = -0.9 * abs(math.sin(theta)) + 0.5 if walking else [0, 0.35, 0.7, 0.35][idle % 4]
    lean_x, lean_y = (fx * 0.5, 0) if walking else (0, 0)
    phase = attack[2] if attack is not None else None
    if attack is not None:
        lean = [-0.4, -0.8, 0.6, 1.5, 1.2, 0.5][phase]
        lean_x, lean_y = fx * lean * 1.1, fz * lean * 0.5
        bob = [0.6, 1.0, 0.2, 0.4, 0.6, 0.3][phase]
    bx, by = cx + lean_x, bob + lean_y
    shoulders = 5.3 if female else 6.1
    P = PROPORTIONS or {}
    feet_ground = FRAME - 4.5
    neck = (bx, 21.1 + by)
    body_s = P.get("body", (1.0, 1.0))
    head_s = P.get("head", (1.0, 1.0))
    new_neck_y = feet_ground + (neck[1] - feet_ground) * body_s[1]

    def body_space():
        if hasattr(c, "set_transform"):
            c.set_transform((cx, feet_ground), body_s, (cx, feet_ground))

    def head_space():
        if hasattr(c, "set_transform"):
            c.set_transform(neck, head_s, ((neck[0] - cx) * body_s[0] + cx, new_neck_y))

    body_space()
    torso_rx = 5.3 if female else 5.8
    sway = math.sin(theta) * 0.8 if walking else 0

    face_angle = math.atan2(fz * 0.75, fx)
    tool_angle = None
    grip = None
    if attack is not None:
        sign = -1 if fx > 0.2 or (abs(fx) <= 0.2 and fz > 0) else 1
        tool_angle = face_angle + sign * [2.4, 2.8, 1.4, 0.0, -0.45, -0.2][phase]
        reach = [3, 2, 5, 7.5, 7, 4.5][phase] * K
        lift = [3.6, 4.4, 2, 0, 0, 1][phase] * K
        grip = (bx + math.cos(face_angle) * reach * 0.8 + math.cos(tool_angle) * 1.8,
                24 * K + by + math.sin(face_angle) * reach * 0.45 + math.sin(tool_angle) * 1.4 - lift)
        if abs(fx) < 0.3:
            grip = (grip[0] + px * 4.2, grip[1])

    def tinted(slot):
        c.part = ID[slot]

    def fixed(slot):
        c.part = ID[slot] + FIXED

    top = wear.get("top")
    bottom = wear.get("bottom")
    shoes = wear.get("shoes")
    cape = wear.get("cape")
    hair = wear.get("hair")

    parts = []
    feet_y = FRAME - 4.5
    legs = []
    hands = []
    for side in (-1, 1):
        s = stride * side
        lift = max(0.0, math.cos(theta) * side) * 1.8 if walking else 0
        hip = (bx + side * 2.6 * px, 32.4 + by)
        foot = (cx + side * 2.7 * px + s * fx, feet_y - 1.8 + (side * 2.7 * pz + s * fz) * 0.45 - lift)
        depth = side * 2.7 * pz + s * fz
        legs.append(depth)
        parts.append((depth - 0.4, "leg", hip, foot))
        shoulder = (bx + side * shoulders * px, 23.4 + by + side * pz * 0.7)
        if grip is not None and (side == 1 or abs(fx) > 0.3):
            hand = grip
        else:
            arm_swing = -s * 0.75
            hand = (shoulder[0] + arm_swing * fx + side * px * 0.5, shoulder[1] + 7.2 - abs(arm_swing) * 0.25 + arm_swing * fz * 0.3)
        arm_depth = side * 6.0 * pz + (2 if grip is not None and fz > -0.3 else 0)
        parts.append((arm_depth, "arm", shoulder, hand))
        hands.append((arm_depth, hand))
    parts.append((0, "torso", (bx, 27.6 + by), None))
    if bottom in ("skirt", "longskirt"):
        parts.append((max(legs) + 0.05, "skirt", (bx, 27.6 + by), None))
    if cape == "cape":
        parts.append((-fz * 4.2, "cape", (bx, 22.2 + by), None))
    if cape == "scarf":
        parts.append((-fz * 4.2, "scarf_tail", (bx, 22.2 + by), None))
    if hair in ("long", "ponytail", "braid"):
        parts.append((-fz * 5.0, "hair_back", None, None))
    if "gear" in wear:
        parts.append((-5.3 * pz - 0.2, "sheath", (bx - 5.3 * px, 31.8 + by), None))
        parts.append((5.4 * pz - 0.1, "pouch", (bx + 5.4 * px, 31.5 + by), None))
    if attack is not None and "tool" in wear:
        tool_behind = math.sin(tool_angle) < -0.2 and fz < 0.2
        parts.append((-9 if tool_behind else 9, "tool", grip, None))
    parts.sort(key=lambda p: p[0])

    hx, hy = bx, 15 + by * 0.8
    rx, ry = 6.4, 6.1

    for depth, kind, a, b in parts:
        if kind == "leg":
            knee = (a[0] + (b[0] - a[0]) * 0.5, a[1] + (b[1] - a[1]) * 0.5)
            tinted("body")
            thick_line(c, a, (b[0], b[1] - 1), 3.0, SKIN)
            thick_line(c, (a[0] + 0.9 * px, a[1]), (b[0] + 0.9 * px, b[1] - 1.5), 0.8, shade(SKIN, 0.86))
            c.ball(b[0] + fx * 0.6, b[1] - 0.2, 1.9, 1.3, SKIN, highlight=False)
            if bottom == "pants":
                tinted("bottom")
                thick_line(c, a, (b[0], b[1] - 1.5), 3.4, G)
                thick_line(c, (a[0] + 0.9 * px, a[1]), (b[0] + 0.9 * px, b[1] - 2), 0.9, shade(G, 0.8))
            elif bottom in ("shorts", "trunks"):
                tinted("bottom")
                t = 0.45 if bottom == "shorts" else 0.3
                end = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                thick_line(c, (a[0], a[1] - 0.5), end, 3.7, G)
                thick_line(c, (a[0] + 0.9 * px, a[1]), end, 0.9, shade(G, 0.8))
                if bottom == "trunks":
                    fixed("bottom")
                    thick_line(c, (a[0] + 1.3 * px, a[1]), (end[0] + 1.3 * px, end[1]), 0.7, WHITE)
            if shoes == "boots":
                tinted("shoes")
                thick_line(c, (b[0], b[1] - 3.6), (b[0], b[1] - 1), 3.6, G)
                boot = c.ball(b[0] + fx * 0.8, b[1], 2.5, 1.8, G, highlight=False)
                c.fill(boot & (c.yy > b[1] + 0.8), shade(G, 0.62))
                c.rect(int(round(b[0] - 1.6)), int(round(b[1] - 3.8)), int(round(b[0] + 1.6)), int(round(b[1] - 2.8)), shade(G, 1.15))
            elif shoes == "tallboots":
                tinted("shoes")
                thick_line(c, knee, (b[0], b[1] - 1), 3.7, G)
                thick_line(c, (knee[0] + 0.9 * px, knee[1]), (b[0] + 0.9 * px, b[1] - 1.5), 0.8, shade(G, 0.8))
                boot = c.ball(b[0] + fx * 0.8, b[1], 2.5, 1.8, G, highlight=False)
                c.fill(boot & (c.yy > b[1] + 0.8), shade(G, 0.62))
                c.rect(int(round(knee[0] - 2)), int(round(knee[1] - 0.6)), int(round(knee[0] + 2)), int(round(knee[1] + 0.6)), shade(G, 1.15))
            elif shoes == "shoes":
                tinted("shoes")
                shoe = c.ball(b[0] + fx * 0.8, b[1] + 0.1, 2.3, 1.5, G, highlight=False)
                c.fill(shoe & (c.yy > b[1] + 0.7), shade(G, 0.6))
            elif shoes == "sandals":
                tinted("shoes")
                sole = c.ellipse_mask(b[0] + fx * 0.6, b[1] + 0.8, 2.3, 0.8)
                c.fill(sole, shade(G, 0.7))
                c.rect(int(round(b[0] - 1.5)), int(round(b[1] - 0.6)), int(round(b[0] + 1.5)), int(round(b[1] + 0.2)), G)
                c.rect(int(round(b[0] - 0.5)), int(round(b[1] - 2.4)), int(round(b[0] + 0.5)), int(round(b[1] - 0.6)), G)
        elif kind == "arm":
            tinted("body")
            thick_line(c, a, b, 2.6, SKIN)
            c.ball(b[0], b[1], 1.5, 1.5, SKIN, highlight=False)
            if top in ("tunic", "sweater"):
                tinted("top")
                end = (b[0] + (a[0] - b[0]) * 0.12, b[1] + (a[1] - b[1]) * 0.12)
                thick_line(c, a, end, 2.9, G)
                thick_line(c, (a[0], a[1] + 0.8), (end[0], end[1] + 0.6), 1.0, shade(G, 0.82))
                if top == "sweater":
                    thick_line(c, end, (end[0] + (b[0] - end[0]) * 0.3, end[1] + (b[1] - end[1]) * 0.3), 3.0, shade(G, 1.12))
            elif top == "tshirt":
                tinted("top")
                end = (a[0] + (b[0] - a[0]) * 0.42, a[1] + (b[1] - a[1]) * 0.42)
                thick_line(c, a, end, 3.1, G)
                thick_line(c, (a[0], a[1] + 0.8), end, 1.0, shade(G, 0.82))
            elif top == "armor":
                tinted("top")
                c.ball(a[0], a[1] + 0.4, 2.4, 2.0, G, light=1.3, dark=0.7)
                fixed("top")
                c.dot(int(round(a[0])), int(round(a[1] - 0.4)), (250, 250, 255))
        elif kind == "torso":
            x, y = a
            tinted("body")
            body = c.ball(x, y, torso_rx, 6.5, SKIN, light=1.1, dark=0.86)
            c.rect(int(round(x - 1.5)), int(round(y - 8.5)), int(round(x + 1.5)), int(round(y - 5.5)), shade(SKIN, 0.9))
            if female and fz > -0.3:
                c.fill(body & (np.abs(c.yy - (y - 1.6)) < 0.5) & (np.abs(c.xx - x) < 3.5), shade(SKIN, 0.84))
            tnx = (c.xx - x) / torso_rx
            tny = (c.yy - y) / 6.5
            tnz = np.sqrt(np.clip(1 - tnx ** 2 - tny ** 2, 0, 1))
            toward = tnx * fx + tnz * fz
            lateral = tnx * px + tnz * pz
            pelvis = body & (c.yy > y + 3.0)
            if bottom in ("pants", "shorts", "trunks"):
                tinted("bottom")
                c.fill(pelvis, G)
                c.fill(pelvis & (c.yy > y + 5.4), shade(G, 0.8))
                if bottom != "trunks":
                    fixed("bottom")
                    c.fill(body & (np.abs(c.yy - (y + 3.6)) < 0.9), BELT)
                    if fz > -0.2:
                        bxk = int(round(x + fx * 3.8))
                        c.rect(bxk, int(round(y + 3)), bxk + 2, int(round(y + 4.5)), BUCKLE)
                else:
                    fixed("bottom")
                    c.fill(pelvis & (np.abs(lateral) > 0.75), WHITE)
            elif bottom == "bikini":
                tinted("bottom")
                brief = pelvis & (c.yy > y + 4.0) & (np.abs(c.xx - x) < torso_rx * 0.9)
                c.fill(brief, G)
                c.fill(brief & (c.yy > y + 5.6), shade(G, 0.8))
            elif bottom in ("skirt", "longskirt"):
                tinted("bottom")
                c.fill(pelvis, G)
            hem = None
            if top == "tunic":
                tinted("top")
                if female:
                    c.poly([(x - 5, y + 2.5), (x + 5, y + 2.5), (x + 6.8, y + 9), (x - 6.8, y + 9)], shade(G, 0.86))
                    c.poly([(x + 1, y + 2.5), (x + 5, y + 2.5), (x + 6.8, y + 9), (x + 2, y + 9)], shade(G, 0.74))
                shirt = c.ball(x, y, torso_rx, 6.5, G, light=1.15, dark=0.8)
                c.fill(shirt & (c.yy > y + 5.0), shade(G, 0.66))
                if fz > -0.2:
                    c.fill(shirt & (np.abs(c.xx - (x + fx * 2.2)) < 0.5) & (c.yy > y - 2) & (c.yy < y + 3), shade(G, 0.78))
                c.fill(shirt & (c.yy > y + 5.0) & (c.yy < y + 6.0), shade(G, 1.18))
                fixed("top")
                c.fill(shirt & (np.abs(c.yy - (y + 3.6)) < 0.9), BELT)
                if fz > -0.2:
                    bxk = int(round(x + fx * 3.8))
                    c.rect(bxk, int(round(y + 3)), bxk + 2, int(round(y + 4.5)), BUCKLE)
            elif top in ("tshirt", "sweater", "armor"):
                tinted("top")
                hem = y + (4.6 if top != "armor" else 4.0)
                shirt = body & (c.yy < hem)
                c.fill(shirt, G)
                c.fill(shirt & ~c.ellipse_mask(x - torso_rx * 0.16, y - 1.3, torso_rx * 0.95, 6.0), shade(G, 0.8))
                c.fill(shirt & c.ellipse_mask(x - torso_rx * 0.35, y - 2.6, torso_rx * 0.3, 1.7), shade(G, 1.15))
                if top == "sweater":
                    c.fill(shirt & (c.yy > hem - 1.2), shade(G, 1.1))
                    c.fill(shirt & (c.yy < y - 5.2), shade(G, 1.1))
                    c.fill(shirt & (c.yy > hem - 1.2) & (c.xx.astype(int) % 2 == 0), shade(G, 0.9))
                if top == "armor":
                    fixed("top")
                    c.fill(shirt & (np.abs(c.yy - hem + 0.6) < 0.5), (90, 70, 60))
                    if fz > -0.2:
                        for k in (-2, 2):
                            c.dot(int(round(x + k * px + fx * 1.2)), int(round(y - 1)), (250, 250, 255))
            elif top == "tank":
                tinted("top")
                shirt = body & (c.yy < y + 4.4) & (c.yy > y - 4.4) & (np.abs(lateral) < 0.85)
                c.fill(shirt, G)
                c.fill(shirt & ~c.ellipse_mask(x - torso_rx * 0.16, y - 1.3, torso_rx * 0.95, 6.0), shade(G, 0.8))
                for side in (-1, 1):
                    sx = x + side * 2.4 * px
                    c.rect(int(round(sx - 0.5)), int(round(y - 6.4)), int(round(sx + 0.6)), int(round(y - 4.2)), G)
            elif top == "vest":
                tinted("top")
                open_front = (toward > 0.2) & (np.abs(lateral) < 0.32)
                shirt = body & (c.yy < y + 4.6) & ~open_front
                c.fill(shirt, G)
                c.fill(shirt & ~c.ellipse_mask(x - torso_rx * 0.16, y - 1.3, torso_rx * 0.95, 6.0), shade(G, 0.78))
                edge = body & (c.yy < y + 4.6) & (toward > 0.2) & (np.abs(np.abs(lateral) - 0.36) < 0.06)
                c.fill(edge, shade(G, 1.18))
                fixed("top")
                if fz > 0.2:
                    for k in (0, 2.4):
                        bxk = x + px * 2.0 * (1 if fx >= 0 else -1) * 0 + fx * 1.4 - 1.6
                        c.dot(int(round(bxk)), int(round(y - 1 + k)), GOLD)
            elif top == "bikini":
                tinted("top")
                band = body & (np.abs(c.yy - (y - 2.0)) < 0.6)
                c.fill(band, G)
                if fz > -0.2:
                    for side in (-1, 1):
                        cup = c.ellipse_mask(x + side * 2.1 * px + fx * 0.8, y - 2.0, 1.7, 1.3) & body
                        c.fill(cup, G)
                        c.fill(cup & (c.yy > y - 1.6), shade(G, 0.8))
                    for side in (-1, 1):
                        sx = x + side * 2.1 * px
                        c.rect(int(round(sx - 0.4)), int(round(y - 6.0)), int(round(sx + 0.5)), int(round(y - 3.2)), G)
            if cape == "scarf":
                tinted("cape")
                wrap = c.ellipse_mask(x, y - 5.6, shoulders - 1.2, 1.7)
                c.fill(wrap, G)
                c.fill(wrap & (c.yy > y - 5.0), shade(G, 0.8))
            if wear.get("head") == "hood":
                tinted("head")
                mantle = c.ellipse_mask(x, y - 5, shoulders + 0.9, 2.9)
                c.fill(mantle, G)
                c.fill(mantle & (c.yy > y - 4.0), shade(G, 0.8))
                c.fill(mantle & (c.yy < y - 6.6), shade(G, 1.2))
        elif kind == "skirt":
            x, y = a
            tinted("bottom")
            low = y + (10.5 if bottom == "skirt" else 16.2)
            spread = 7.4 if bottom == "skirt" else 8.2
            s2 = sway * (0.6 if bottom == "skirt" else 1.0)
            c.poly([(x - torso_rx + 0.4, y + 2.6), (x + torso_rx - 0.4, y + 2.6), (x + spread + s2, low), (x - spread + s2, low)], G)
            c.poly([(x + 1, y + 2.6), (x + torso_rx - 0.4, y + 2.6), (x + spread + s2, low), (x + 2 + s2, low)], shade(G, 0.8))
            for k in (-3.0, 0.4, 3.6):
                thick_line(c, (x + k * 0.6, y + 4), (x + k + s2, low - 0.4), 0.7, shade(G, 0.7))
            c.fill(c.polygon_mask([(x - spread + s2, low - 1.2), (x + spread + s2, low - 1.2), (x + spread + s2, low), (x - spread + s2, low)]), shade(G, 1.15))
            fixed("bottom")
            c.fill(c.ellipse_mask(x, y + 2.9, torso_rx - 0.2, 0.9), BELT)
            # Hands in front of the skirt stay in front.
            tinted("body")
            for hand_depth, hand in hands:
                if hand_depth >= -1:
                    c.ball(hand[0], hand[1], 1.5, 1.5, SKIN, highlight=False)
        elif kind == "cape":
            x, y = a
            tinted("cape")
            spread = 1.0 - 0.35 * abs(fx)
            s2 = sway - fx * 1.8
            low = y + 14.5
            pts = [(x - 6 * spread, y), (x + 6 * spread, y), (x + 7.8 * spread + s2, low), (x - 7.8 * spread + s2, low)]
            c.poly(pts, shade(G, 0.92))
            c.poly([(x, y), (x + 6 * spread, y), (x + 7.8 * spread + s2, low), (x + 1.2 + s2, low)], shade(G, 0.78))
            for k in (-3.4, 3.0):
                thick_line(c, (x + k * spread * 0.6, y + 3), (x + k * spread + s2, low - 0.5), 0.8, shade(G, 0.7))
        elif kind == "scarf_tail":
            x, y = a
            tinted("cape")
            start = (x - fx * 2.5 + px * 2, y)
            end = (x - fx * 7.5 + px * 3 + sway, y + 7 - fz * 1.5)
            thick_line(c, start, end, 2.2, shade(G, 0.9))
            thick_line(c, (start[0] + 0.6, start[1]), (end[0] + 0.6, end[1]), 0.7, shade(G, 0.7))
        elif kind == "hair_back":
            head_space()
            tinted("hair")
            if hair == "long":
                back_x = hx - fx * 1.8
                pts = [(back_x - 6.0, hy - 1), (back_x + 6.0, hy - 1), (back_x + 6.6 + sway * 0.5, hy + 10.5), (back_x - 6.6 + sway * 0.5, hy + 10.5)]
                c.poly(pts, G)
                c.poly([(back_x + 1, hy - 1), (back_x + 6.0, hy - 1), (back_x + 6.6 + sway * 0.5, hy + 10.5), (back_x + 2, hy + 10.5)], shade(G, 0.8))
                for k in (-3, 0, 3):
                    thick_line(c, (back_x + k, hy + 2), (back_x + k * 1.1 + sway * 0.5, hy + 10), 0.6, shade(G, 0.72))
            elif hair == "ponytail":
                tie = (hx - fx * 5.6, hy - 2.4 - fz * 0.4)
                for k in range(6):
                    c.ball(tie[0] - fx * 0.9 * k + (math.sin(theta + k) * 0.4 if walking else 0), tie[1] + 1.2 + k * 1.6, 1.9 - k * 0.15, 1.5, G, highlight=False)
            elif hair == "braid":
                braid_x = hx - fx * 4.2
                for k in range(6):
                    c.ball(braid_x - fx * 0.5 * k + (math.sin(theta + k) * 0.3 if walking else 0), hy + 3.5 + k * 2.0, 1.6, 1.25, G, highlight=False)
        if kind == "hair_back":
            body_space()
        if kind == "sheath":
            x, y = a
            fixed("gear")
            back = (x - fx * 5.4, y + 7.8 - fz * 1.8)
            thick_line(c, (x, y), back, 2.4, (78, 50, 36))
            thick_line(c, (x, y), back, 0.8, shade((78, 50, 36), 1.3))
            c.dot(int(round(back[0])), int(round(back[1])), BUCKLE)
            if attack is None:
                hilt = (x + fx * 3, y - 3 + fz * 0.6)
                thick_line(c, (x, y), hilt, 1.6, (220, 200, 150))
                thick_line(c, (x - 1.8 * px, y - 0.6), (x + 1.8 * px, y + 0.6), 1.2, (200, 160, 70))
        elif kind == "pouch":
            x, y = a
            fixed("gear")
            c.ball(x, y + 1.2, 1.9, 1.7, (128, 88, 56), highlight=False)
            c.dot(int(round(x)), int(round(y + 0.4)), BUCKLE)
        elif kind == "tool":
            fixed("tool")
            draw_tool(c, attack[0], attack[1], a, tool_angle)

    # Head: skin, then hair, face and headwear.
    head_space()
    nx = (c.xx - hx) / rx
    ny = (c.yy - hy) / ry
    head = nx ** 2 + ny ** 2 <= 1
    nz = np.sqrt(np.clip(1 - nx ** 2 - ny ** 2, 0, 1))
    toward = nx * fx + nz * fz
    lateral = nx * px + nz * pz
    tinted("body")
    c.fill(head, SKIN)
    c.fill(head & ((nx * 0.6 + ny * 0.8) > 0.45), shade(SKIN, 0.86))
    for side in (-1, 1):
        # Ears peek out at the sides.
        ear_x = hx + side * px * rx * 0.98
        if abs(px) > 0.3:
            c.ball(ear_x, hy + 0.6, 1.1, 1.4, shade(SKIN, 0.92), highlight=False)

    if hair and hair != "bald":
        tinted("hair")
        line = {"bob": -0.3, "messy": -0.2, "spiky": -0.15}.get(hair, -0.28)
        side = {"bob": 0.55, "long": 0.62}.get(hair, 0.8)
        face_area = (toward > 0.05) & (ny > line) & (np.abs(lateral) < side)
        if hair == "bob":
            face_area &= ny < 0.75
        cap = head & ~face_area
        if hair in ("short", "messy", "spiky", "ponytail", "bun", "braid"):
            cap &= ny < 0.55
        grown = c.ellipse_mask(hx, hy - 0.6, rx + 0.7, ry + 0.6) & ~face_area & (ny < (0.9 if hair in ("bob", "long") else 0.4))
        cap |= grown
        c.fill(cap, G)
        c.fill(cap & (((c.xx + c.yy).astype(int) % 3) == 0), shade(G, 0.8))
        c.fill(cap & ((nx * 0.6 + ny * 0.8) > 0.4), shade(G, 0.74))
        c.fill(cap & ((nx * 0.5 + ny * 0.85) < -0.75), shade(G, 1.2))
        # A ragged fringe edge.
        fringe = head & face_area & (ny < line + 0.18) & (((c.xx * 1.7).astype(int) % 3) == 0)
        c.fill(fringe, G)
        if hair in ("messy", "spiky"):
            count = 5 if hair == "spiky" else 4
            height = 3.6 if hair == "spiky" else 2.0
            for k in range(count):
                ang = -math.pi / 2 + (k - (count - 1) / 2) * (0.5 if hair == "spiky" else 0.6)
                base_x = hx + math.cos(ang) * rx * 0.85
                base_y = hy - 0.6 + math.sin(ang) * ry * 0.85
                tip = (hx + math.cos(ang) * (rx + height), hy - 0.6 + math.sin(ang) * (ry + height) + (0.6 if k % 2 else 0))
                perp = (-math.sin(ang) * 1.8, math.cos(ang) * 1.8)
                c.poly([(base_x - perp[0], base_y - perp[1]), tip, (base_x + perp[0], base_y + perp[1])], G if k % 2 else shade(G, 0.88))
        if hair == "bun":
            c.ball(hx - fx * 2.4, hy - ry - 0.6 - fz * 0.4, 2.7, 2.3, G)
        if hair == "ponytail" and fz < 0.9:
            c.ball(hx - fx * 5.4, hy - 2.4, 1.3, 1.3, shade(G, 0.7), highlight=False)

    face = wear.get("face")
    if face:
        blink = idle == 3
        eyes = []
        for offset in (-0.38, 0.38):
            ang = phi + offset
            if math.cos(ang) > 0.35:
                eyes.append((int(round(hx - 0.5 + rx * 0.7 * math.sin(ang))), int(round(hy + 0.4)), math.sin(ang)))
        fixed("face")
        eye_mode = P.get("eyes")
        for ex, ey, s in eyes:
            if eye_mode and not blink:
                if eye_mode == "funko":
                    c.rect(ex, ey - 1, ex + 2, ey + 2, (12, 10, 14))
                elif eye_mode == "anime":
                    c.rect(ex, ey - 2, ex + 2, ey + 2, EYE)
                    c.rect(ex, ey, ex + 2, ey + 2, P.get("iris", (60, 120, 220)))
                    c.dot(ex + (0 if s > 0 else 1), ey - 2, (255, 255, 255))
                    c.rect(ex - 1, ey - 3, ex + 3, ey - 2, EYE)
                elif eye_mode == "small":
                    c.dot(ex, ey + 1, EYE)
                elif eye_mode == "cartoon":
                    c.rect(ex, ey - 1, ex + 2, ey + 2, (250, 250, 255))
                    c.rect(ex + (1 if s > 0 else 0), ey, ex + (2 if s > 0 else 1), ey + 2, EYE)
                continue
            if blink:
                c.rect(ex, ey + 1, ex + (2 if face == "bright" else 1), ey + 2, EYE)
            elif face == "bright":
                c.rect(ex, ey, ex + 2, ey + 2, EYE)
                c.dot(ex, ey, (250, 250, 255))
            elif face in ("narrow", "sleepy"):
                c.rect(ex, ey + 1, ex + 2, ey + 2, EYE)
                if face == "sleepy":
                    c.dot(ex + (1 if s > 0 else 0), ey, shade(EYE, 1.6))
            else:
                c.rect(ex, ey, ex + 1, ey + 2, EYE)
                c.dot(ex, ey, (240, 240, 255))
            if female:
                c.dot(ex + (1 if s > 0 else -1) + (1 if face == "bright" and s > 0 else 0), ey - (0 if not blink else -1), EYE)
            if face == "freckles":
                for dx, dy in ((-1, 2), (1, 3), (0, 3)):
                    c.dot(ex + dx, ey + dy, (196, 120, 90))
            if face == "blush":
                c.rect(ex - (1 if s < 0 else 0), ey + 2, ex + (2 if s > 0 else 1), ey + 3, (240, 130, 140))
        if face == "scar" and eyes:
            ex, ey, _ = eyes[-1]
            for k in range(4):
                c.dot(ex + 1 - k // 2, ey - 1 + k, (200, 96, 96))
        if math.cos(phi) > 0.5 and face != "beard" and P.get("eyes") != "funko":
            mx = int(round(hx - 0.5 + rx * 0.62 * math.sin(phi)))
            c.dot(mx, int(round(hy + 3.4)), MOUTH)
        if eyes and not blink:
            tinted("face")
            for ex, ey, s in eyes:
                c.rect(ex - (1 if s < 0 else 0), ey - 2, ex + (2 if s > 0 else 1) + (1 if face == "bright" else 0), ey - 1, G)
        if face == "beard":
            tinted("face")
            beard = head & (toward > 0.15) & (ny > 0.32) & (np.abs(lateral) < 0.9)
            c.fill(beard, G)
            c.fill(beard & (ny > 0.75), shade(G, 0.8))
            if fz > -0.2:
                c.fill(c.ellipse_mask(hx + fx * rx * 0.62, hy + 6.6, 2.6, 1.6), G)
        if face == "moustache" and math.cos(phi) > 0.3:
            tinted("face")
            mx = int(round(hx - 0.5 + rx * 0.62 * math.sin(phi)))
            c.rect(mx - 1, int(round(hy + 2.4)), mx + 2, int(round(hy + 3.4)), G)

    head_style = wear.get("head")
    if head_style == "hood":
        tinted("head")
        hood = c.ellipse_mask(hx - fx * 0.7, hy - 0.7, rx + 1.6, ry + 1.4)
        window = head & (toward > 0.3) & (ny > -0.5) & (np.abs(lateral) < 0.7)
        c.fill(hood & ~window, G)
        c.fill(hood & ~window & ((c.xx - hx) * 0.55 + (c.yy - hy) * 0.85 > 3.8), shade(G, 0.78))
        c.fill(hood & ~window & ((c.xx - hx) * 0.55 + (c.yy - hy) * 0.85 < -5.4), shade(G, 1.22))
        c.fill(head & (toward > 0.2) & (ny > -0.6) & (np.abs(lateral) < 0.8) & ~window, shade(G, 0.6))
        if fz < 0.8:
            tip = (hx - fx * 7.8, hy + 1.8 - fz * 1.8)
            c.poly([(hx - fx * 3.6, hy - 4.8), tip, (hx - fx * 3.6, hy + 2.4)], shade(G, 0.88))
    elif head_style == "hat":
        tinted("head")
        brim_y = hy - ry * 0.45
        crown = c.ellipse_mask(hx, brim_y - 2.6, rx * 0.78, 4.2) & (c.yy < brim_y + 0.5)
        brim = c.ellipse_mask(hx, brim_y, rx * 1.45, 1.9)
        c.fill(crown, G)
        c.fill(crown & (c.xx > hx + 1.5), shade(G, 0.82))
        c.fill(brim, shade(G, 0.9))
        c.fill(brim & (c.yy > brim_y + 0.6), shade(G, 0.7))
        fixed("head")
        c.fill(crown & (np.abs(c.yy - (brim_y - 1.2)) < 0.6), BELT)
        feather = (hx - px * 3.5, brim_y - 2)
        thick_line(c, feather, (feather[0] - px * 2.5, feather[1] - 4.5), 1.2, (226, 70, 70))
    elif head_style == "bandana":
        tinted("head")
        band = (head | c.ellipse_mask(hx, hy - 0.6, rx + 0.5, ry + 0.4)) & (ny > -0.75) & (ny < -0.32)
        c.fill(band, G)
        c.fill(band & (ny > -0.45), shade(G, 0.8))
        top_cover = head & (ny <= -0.75)
        c.fill(top_cover, shade(G, 1.05))
        if fz < 0.7:
            knot = (hx - fx * rx * 0.95, hy - 2.6)
            thick_line(c, knot, (knot[0] - fx * 2.5 + sway * 0.3, knot[1] + 4), 1.4, shade(G, 0.85))
            thick_line(c, knot, (knot[0] - fx * 1.2 + sway * 0.3, knot[1] + 5), 1.2, shade(G, 0.75))
    elif head_style == "cap":
        tinted("head")
        dome = c.ellipse_mask(hx, hy - 0.5, rx + 0.5, ry + 0.4) & (ny < -0.3)
        c.fill(dome, G)
        c.fill(dome & (nx * 0.6 + ny * 0.8 > -0.3), shade(G, 0.82))
        if fz > -0.4:
            visor = c.ellipse_mask(hx + fx * rx * 0.85, hy - ry * 0.34 + fz * 0.8, 3.4 + 1.6 * fz, 1.2)
            c.fill(visor, shade(G, 0.72))
        fixed("head")
        c.dot(int(round(hx)), int(round(hy - ry - 0.2)), WHITE)
    elif head_style == "circlet":
        fixed("head")
        ring = (c.ellipse_mask(hx, hy - 0.5, rx + 0.4, ry + 0.3)) & (np.abs(ny + 0.5) < 0.09)
        c.fill(ring, GOLD)
        if math.cos(phi) > 0.4:
            tinted("head")
            gx = int(round(hx - 0.5 + rx * 0.7 * math.sin(phi)))
            c.rect(gx, int(round(hy - 3.8)), gx + 2, int(round(hy - 2.4)), G)

    if attack is not None and phase in (2, 3) and "tool" in wear:
        sign = -1 if fx > 0.2 or (abs(fx) <= 0.2 and fz > 0) else 1
        r = 14.5 * K
        for k in range(14):
            ang = face_angle + sign * (1.6 if phase == 3 else 2.6) * (1 - k / 14)
            x, y = grip[0] + math.cos(ang) * r, grip[1] + math.sin(ang) * r * 0.8
            sx, sy = int(x * c.w / FRAME), int(y * c.h / FRAME)
            if 0 <= sx < c.w and 0 <= sy < c.h and c.px[sy, sx, 3] == 0:
                c.px[sy, sx] = (255, 255, 255, 70 + k * 10)
                c.ids[sy, sx] = ID["tool"] + FIXED
    return c


def frames_for(kind):
    """(direction, keyword arguments) of every frame of a sheet, row by row."""
    if kind == "walk":
        columns = [dict(idle=i) for i in range(4)] + [dict(step=s) for s in range(8)]
    else:
        columns = [dict(attack=(t, l, p)) for t in TOOLS for l in range(3) for p in range(ATTACK_FRAMES)]
    return columns


def layer_sheets(kind, female, slot, style):
    """The tinted and fixed sheets of one style of one slot."""
    columns = frames_for(kind)
    tinted = np.zeros((FRAME * 8, FRAME * len(columns), 4), np.uint8)
    fixed = np.zeros_like(tinted)
    wear = {} if slot == "body" else {slot: style}
    target = ID[slot]
    for d in range(8):
        for col, args in enumerate(columns):
            frame = hero_frame(d, wear, female=female, **args)
            solid = frame.px[..., 3] > 0
            block = (slice(d * FRAME, (d + 1) * FRAME), slice(col * FRAME, (col + 1) * FRAME))
            mask = solid & (frame.ids == target)
            tinted[block][mask] = frame.px[mask]
            mask = solid & (frame.ids == target + FIXED)
            fixed[block][mask] = frame.px[mask]
    return tinted, fixed


def save_layer(px, name):
    path = os.path.join(OUT, name)
    if px[..., 3].any():
        Image.fromarray(px, "RGBA").save(path)
        return True
    if os.path.exists(path):
        os.remove(path)
    return False


def preview():
    """A grid of outfits to look at, outlined like the game does."""
    from scipy import ndimage
    looks = [
        dict(face="classic", hair="short", head="hood", top="tunic", bottom="pants", shoes="boots", cape="cape"),
        dict(face="bright", hair="long", head="none", top="bikini", bottom="bikini", shoes="sandals", cape="none"),
        dict(face="beard", hair="messy", head="hat", top="vest", bottom="shorts", shoes="tallboots", cape="none"),
        dict(face="freckles", hair="ponytail", head="bandana", top="tshirt", bottom="skirt", shoes="shoes", cape="scarf"),
        dict(face="moustache", hair="bald", head="cap", top="bare", bottom="trunks", shoes="barefoot", cape="none"),
        dict(face="blush", hair="bun", head="circlet", top="sweater", bottom="longskirt", shoes="shoes", cape="cape"),
        dict(face="scar", hair="spiky", head="none", top="armor", bottom="pants", shoes="boots", cape="scarf"),
        dict(face="sleepy", hair="bob", head="none", top="tank", bottom="shorts", shoes="sandals", cape="none"),
    ]
    colors = dict(body=(236, 186, 148), bottom=(70, 80, 130), shoes=(110, 70, 42), top=(176, 78, 58), cape=(52, 116, 98),
                  hair=(110, 64, 40), face=(110, 64, 40), head=(60, 110, 160))
    order = ["body", "bottom", "shoes", "top", "gear", "cape", "hair", "face", "head", "tool"]
    image = Image.new("RGBA", (FRAME * 8, FRAME * len(looks) * 2), (120, 190, 110, 255))
    for row, look in enumerate(looks):
        female = row % 2 == 1
        for d in range(8):
            for variant in range(2):
                args = dict(idle=0) if variant == 0 else dict(attack=("sword", 1, 3))
                out = np.zeros((FRAME, FRAME, 4), np.uint8)
                for slot in order:
                    wear = {} if slot == "body" else ({slot: look[slot]} if slot in look else {slot: True})
                    frame = hero_frame(d, wear, female=female, **args)
                    for target, tint in ((ID[slot], colors.get(slot)), (ID[slot] + FIXED, None)):
                        mask = (frame.ids == target) & (frame.px[..., 3] > 0)
                        pix = frame.px[mask].astype(float)
                        if tint is not None:
                            pix[:, :3] = np.minimum(255, pix[:, :3] * np.array(tint) / 234)
                        out[mask] = pix.astype(np.uint8)
                solid = out[..., 3] == 255
                ring = ndimage.binary_dilation(solid, [[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~solid
                out[ring] = (34, 24, 38, 255)
                tile = Image.fromarray(out, "RGBA")
                image.alpha_composite(tile, (d * FRAME, (row * 2 + variant) * FRAME))
    image.resize((image.width * 3, image.height * 3), Image.NEAREST).save("/tmp/hero_styles.png")


def main():
    import sys
    if "--preview" in sys.argv:
        preview()
        return
    for name in os.listdir(OUT):
        if name.startswith("hero_") and name.endswith(".png"):
            os.remove(os.path.join(OUT, name))
    jobs = [("body", "base"), ("gear", "base"), ("tool", "base")]
    for slot, names in STYLES.items():
        jobs += [(slot, name) for name in names]
    for female in (False, True):
        tag = "f" if female else "m"
        for kind in ("walk", "attack"):
            for slot, style in jobs:
                if slot == "tool" and kind == "walk":
                    continue
                tinted, fixed_px = layer_sheets(kind, female, slot, style)
                base = f"hero_{tag}_{kind}_{slot}_{style}"
                save_layer(tinted, base + ".png")
                save_layer(fixed_px, base + "_fx.png")
        print("done", tag)


if __name__ == "__main__":
    main()
