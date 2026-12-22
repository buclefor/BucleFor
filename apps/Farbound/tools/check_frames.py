"""Warn about sprite frames that touch the edge of their cell (they would look cut off in the game).

python3 tools/check_frames.py
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "Resources")

# Sheet name prefix -> (frame width, frame height). Sheets not listed are checked as one image.
SHEETS = {
    "enemy_slime": (26, 22), "enemy_beetle": (30, 20), "enemy_bat": (30, 24), "enemy_scorpion": (34, 24),
    "enemy_golem": (30, 32), "enemy_shroom": (24, 26), "hero_": (48, 48), "merchant": (48, 48),
    "slash": (80, 80), "campfire": None, "forge": None,
}


def check(path, frame):
    img = np.array(Image.open(path).convert("RGBA"))
    # A pixel at the edge only means a cut when it is not the dark outline: the outline may close a shape there.
    alpha = (img[..., 3] > 0) & (img[..., :3].max(axis=2) > 90)
    h, w = alpha.shape
    fw, fh = frame if frame else (w, h)
    problems = []
    for y0 in range(0, h, fh):
        for x0 in range(0, w, fw):
            cell = alpha[y0:y0 + fh, x0:x0 + fw]
            if not cell.any():
                continue
            edges = []
            if cell[0].any():
                edges.append("top")
            if cell[-1].any():
                edges.append("bottom")
            if cell[:, 0].any():
                edges.append("left")
            if cell[:, -1].any():
                edges.append("right")
            if edges:
                problems.append((x0 // fw, y0 // fh, edges))
    return problems


def main():
    bad = 0
    for name in sorted(os.listdir(RES)):
        if not name.endswith(".png") or name.startswith(("ground_", "blend", "title_bg", "tile_ghost")):
            continue
        frame = None
        for prefix, size in SHEETS.items():
            if name.startswith(prefix):
                frame = size
        if name.startswith("hero_"):
            frame = (48, 48)
        problems = check(os.path.join(RES, name), frame)
        # Ground-anchored sprites may touch the bottom on purpose.
        problems = [p for p in problems if p[2] != ["bottom"]]
        if problems:
            bad += 1
            print(f"{name}: {len(problems)} frame(s) touch the edge, e.g. column {problems[0][0]} row {problems[0][1]} {problems[0][2]}")
    print("ok" if not bad else f"{bad} sheet(s) with cut frames")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
