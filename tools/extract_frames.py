"""Extract animation frames from the PixelToy sprite sheet.

The sheet is a painted pixel-art mock-up: dark panels with a soft yellow glow
behind every sprite. Each sprite has a dark outline, so we flood-fill the
background from the panel edges (the fill can't cross the outline), keep what's
left as the sprite, and split it into frames by column.

Output: assets/frames/<anim>_<i>.png (RGBA, hard alpha) and assets/frames.json
"""
import json
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, "assets", "spritesheet.png")
OUT_DIR = os.path.join(ROOT, "assets", "frames")

# (name, x0, y0, x1, y1): the sprite strip of each panel, with the label excluded.
ROWS = [
    ("idle",    440,  12, 1515, 118),
    ("blink",   440, 126, 1515, 232),
    ("walk",    440, 240, 1515, 346),
    ("run",     440, 352, 1515, 460),
    ("sit",     430, 470,  835, 592),
    ("sleep",   975, 470, 1522, 592),
    ("jump",    440, 600, 1515, 714),
    ("play",    440, 724, 1515, 846),
    ("stretch", 440, 856, 1515, 970),
]

# Final sprite canvas: the art is drawn at about 3 sheet pixels per art pixel.
DOWNSCALE = 3


def foreground_mask(rgb):
    """True where the sprite is."""
    f = rgb.astype(np.float32)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    mx = f.max(axis=2)
    mn = f.min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1)

    # Background (panel + glow) is mid-dark and only slightly tinted.
    # Sprite pixels are either dark outline, bright cream, or strongly coloured.
    passable = (lum > 52) & (lum < 150) & (sat < 0.58)

    h, w = passable.shape
    pas = passable.astype(np.uint8)
    n, labels = cv2.connectedComponents(pas, connectivity=4)
    border = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])))
    bg = np.isin(labels, [l for l in border if l != 0]) & passable
    fg = ~bg

    # Drop the dark ground shadow: dark, unsaturated pixels that the background
    # reaches through a thin gap are cut by an opening on dark-only areas.
    dark = (lum <= 52)
    # Dark pixels survive only near the lit body: keeps the outline and the
    # eyes, drops the ground shadow and the dark gap between the legs.
    body = (fg & ~dark).astype(np.uint8)
    near_body = cv2.dilate(body, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0
    fg = fg & (~dark | near_body)
    fg_u8 = fg.astype(np.uint8)
    # Remove isolated specks and thin glow fringes.
    fg_u8 = cv2.morphologyEx(fg_u8, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    bright = (lum > 190)
    return fg_u8.astype(bool), bright


def split_columns(fg, bright, min_area=60, gap=10):
    n, labels, stats, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8), connectivity=8)
    comps = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < min_area:
            continue
        comps.append([x, x + w, i, area])
    comps.sort()
    groups = []
    for c in comps:
        if groups and c[0] <= groups[-1]["x1"] + gap:
            g = groups[-1]
            g["x1"] = max(g["x1"], c[1])
            g["ids"].append(c[2])
            g["area"] += c[3]
        else:
            groups.append({"x0": c[0], "x1": c[1], "ids": [c[2]], "area": c[3]})
    # Keep only groups that contain a real body (cream belly), not panel glow.
    W = fg.shape[1]
    keep = []
    for g in groups:
        m = np.isin(labels, g["ids"])
        if g["area"] < 1500 or g["x0"] <= 0 or g["x1"] >= W or (m & bright).sum() < 300:
            continue
        keep.append(g)
    return labels, keep


def body_only(labels, ids):
    """The biggest blob plus any blob touching it (legs cut off by an outline
    gap). Effects such as dust, zzz and sparkles float apart and are dropped:
    the pet app draws its own particles."""
    areas = {i: int((labels == i).sum()) for i in ids}
    main_id = max(areas, key=areas.get)
    body = labels == main_id
    rest = [i for i in ids if i != main_id]
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    for _ in range(3):
        grown = cv2.dilate(body.astype(np.uint8), kernel) > 0
        added = [i for i in rest if (grown & (labels == i)).any()]
        if not added:
            break
        for i in added:
            body |= labels == i
            rest.remove(i)
    return body


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for f in os.listdir(OUT_DIR):
        os.remove(os.path.join(OUT_DIR, f))
    sheet = cv2.cvtColor(cv2.imread(SHEET, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)

    meta = {"scale_note": "frames are on a common canvas, feet on the bottom edge", "anims": {}}
    debug_rows = []
    all_frames = []
    for name, x0, y0, x1, y1 in ROWS:
        crop = sheet[y0:y1, x0:x1]
        fg, bright = foreground_mask(crop)
        labels, groups = split_columns(fg, bright)
        frames = []
        for g in groups:
            m = body_only(labels, g["ids"])
            ys, xs = np.nonzero(m)
            fx0, fx1, fy0, fy1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
            rgba = np.zeros((fy1 - fy0, fx1 - fx0, 4), np.uint8)
            rgba[..., :3] = crop[fy0:fy1, fx0:fx1]
            rgba[..., 3] = m[fy0:fy1, fx0:fx1] * 255
            bys, bxs = np.nonzero(m & bright)
            frames.append({"img": rgba, "x0": fx0, "y0": fy0, "x1": fx1, "y1": fy1,
                           "cx": int(round(bxs.mean()))})
        all_frames.append((name, frames, y1 - y0))
        vis = crop.copy()
        vis[~fg] = (vis[~fg] * 0.25).astype(np.uint8) + np.array([0, 60, 0], np.uint8)
        debug_rows.append(vis)
        print(f"{name}: {len(frames)} frames, sizes {[(int(f['x1']-f['x0']), int(f['y1']-f['y0'])) for f in frames]}")

    # Common canvas: every frame stands with its feet on the bottom edge and
    # the middle of its cream body on the centre line, so switching frames or
    # animations never makes the toy jump sideways. Jump height is done by the
    # app's physics, not baked into the frames.
    CW, CH = 132, 114  # sheet pixels (44 x 38 art pixels)
    for name, frames, row_h in all_frames:
        out = []
        for i, f in enumerate(frames):
            canvas = np.zeros((CH, CW, 4), np.uint8)
            h, w = f["img"].shape[:2]
            top = CH - h
            left = CW // 2 - (f["cx"] - f["x0"])
            sy0, sx0 = max(0, -top), max(0, -left)
            dy0, dx0 = max(0, top), max(0, left)
            hh = min(h - sy0, CH - dy0)
            ww = min(w - sx0, CW - dx0)
            canvas[dy0:dy0 + hh, dx0:dx0 + ww] = f["img"][sy0:sy0 + hh, sx0:sx0 + ww]
            small = downscale(canvas, DOWNSCALE)
            path = os.path.join(OUT_DIR, f"{name}_{i}.png")
            cv2.imwrite(path, cv2.cvtColor(small, cv2.COLOR_RGBA2BGRA))
            out.append(f"{name}_{i}.png")
        meta["anims"][name] = out
    meta["frame_size"] = [CW // DOWNSCALE, CH // DOWNSCALE]
    with open(os.path.join(ROOT, "assets", "frames.json"), "w") as fh:
        json.dump(meta, fh, indent=2)

    if "--debug" in sys.argv:
        dbg = os.path.join(ROOT, "assets", "_debug")
        os.makedirs(dbg, exist_ok=True)
        for (name, *_), vis in zip(ROWS, debug_rows):
            cv2.imwrite(os.path.join(dbg, f"mask_{name}.png"), cv2.cvtColor(vis, cv2.COLOR_RGB2BGR))


def downscale(rgba, k):
    """Area-average colour, majority alpha: turns the blurry paint into crisp pixels."""
    h, w = rgba.shape[:2]
    h2, w2 = h // k, w // k
    a = rgba[:h2 * k, :w2 * k].astype(np.float32).reshape(h2, k, w2, k, 4)
    alpha = a[..., 3] / 255.0
    cover = alpha.mean(axis=(1, 3))
    wsum = np.maximum(alpha.sum(axis=(1, 3)), 1e-6)
    rgb = (a[..., :3] * alpha[..., None]).sum(axis=(1, 3)) / wsum[..., None]
    out = np.zeros((h2, w2, 4), np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = np.where(cover >= 0.5, 255, 0).astype(np.uint8)
    return out


if __name__ == "__main__":
    main()
