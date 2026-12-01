"""Knight GIFs in source-colour density ASCII with a video-style shimmer.

Density spec (calibrated 70-char ramp, 24 levels, EMA + held glyph, stability STAB) fed by a source
that trembles like the "Rose figure" clip: horizontal row jitter concentrated on silhouette edges plus
a little per-cell luma noise, so glyphs swap frame to frame. Loop-safe: 2 passes, the 2nd is kept.

Run: python3 scripts/gen_ascii_shimmer.py [stream|sword|portrait|all]   (needs pillow, numpy, opencv-python-headless)
Out: assets/shimmer-{name}.gif
shortcut: GIF at 1100px backing, 30 frames, 48 colours; shrink FRAMES/COLORS if the file gets heavy.
"""
import math
import sys

import cv2
import numpy as np
from PIL import Image

from gen_ascii_knight import CONTRAST, EXPOSURE, LEVELS, ROOT, SOURCES, ASSETS, STAB, build_atlas, delin, lin, load_source

LONG, FRAMES, FPS, COLORS, GAIN = 1100, 30, 15, 48, 2.2
AMP = 1.3        # edge tremor in cells
NOISE = 0.05     # luma flicker (0..1)


def hash2(a, b, n):
    s = np.sin(a * 12.9898 + b * 78.233 + n * 37.719) * 43758.5453
    return s - np.floor(s)


def render(path):
    glyphs, _ = build_atlas()
    sw, sh = Image.open(path).size
    k = LONG / max(sw, sh)
    W, H = round(sw * k), round(sh * k)
    src = load_source(path, W, H)
    ref = min(W, H) / 1080
    cw, ch = max(7 * ref, 3), max(7 * ref * 1.9, 3)
    cols, rows = int(W // cw), int(H // ch)
    # silhouette-edge mask (blurred gradient of luma) -> where the tremor lives
    g = src @ np.array([.299, .587, .114], np.float32)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    edge = cv2.GaussianBlur(np.hypot(gx, gy), (0, 0), cw * 2)
    edge = np.clip(edge / max(np.percentile(edge, 99), 1e-3), 0, 1) ** 0.7
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rowid = np.floor(yy / (ch * 1.5))                               # rows jitter in small bands (smear look)
    px, py = np.meshgrid(np.arange(W), np.arange(H))
    ci, cj = np.minimum((py / ch).astype(int), rows - 1), np.minimum((px / cw).astype(int), cols - 1)
    ax = np.clip(((px / cw - np.floor(px / cw)) * 16).astype(int), 0, 15)
    ay = np.clip(((py / ch - np.floor(py / ch)) * 16).astype(int), 0, 15)
    gi, gj = np.meshgrid(np.arange(rows), np.arange(cols), indexing="ij")
    ema = held = None
    out = []
    for n in range(2 * FRAMES):
        f = n % FRAMES
        ph = 2 * math.pi * f / FRAMES
        jit = sum(np.sin(ph * kk + 6.2832 * hash2(rowid, 0, kk)) / kk for kk in (1, 2, 3)) / 1.83  # periodic per-row phase
        mx = xx + jit * AMP * cw * (0.15 + 0.85 * edge)
        warped = cv2.remap(src, mx.astype(np.float32), yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        cell_rgb = cv2.resize(warped, (cols, rows), interpolation=cv2.INTER_AREA)
        lum = lin(cell_rgb) @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        lum = np.clip(np.clip((delin(lum) - 0.5) * CONTRAST + 0.5, 0, 1) * EXPOSURE, 0, 1)
        lum = np.clip(lum + NOISE * (hash2(gi, gj, f) - 0.5), 0, 1)
        ema = lum if ema is None else ema + (lum - ema) * (1 - 0.85 * STAB)
        want = np.floor(ema * (LEVELS - 1) + 0.5) / (LEVELS - 1)
        held = want if held is None else np.where(abs(want - held) > 2.5 * STAB / (LEVELS - 1), want, held)
        if n < FRAMES:
            continue
        idx = np.clip((held * (LEVELS - 1) + 0.5).astype(int), 0, LEVELS - 1)
        ink = glyphs[idx[ci, cj], ay, ax][..., None] ** 0.6
        col = np.clip(cell_rgb * GAIN, 0, 1)
        out.append((np.clip(ink * col[ci, cj], 0, 1) * 255).astype(np.uint8))
    return out


def save(frames, dst):
    pal = Image.fromarray(np.concatenate(frames[::5], 0)).quantize(COLORS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    ims = [Image.fromarray(f).quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    ims[0].save(dst, save_all=True, append_images=ims[1:], duration=round(1000 / FPS), loop=0, optimize=True, disposal=1)
    d = [np.abs(frames[i].astype(np.float32) - frames[i - 1].astype(np.float32)).mean() for i in range(len(frames))]
    print(dst.name, f"{frames[0].shape[1]}x{frames[0].shape[0]}", f"{dst.stat().st_size / 1e6:.2f} MB", f"adjacent diff {np.median(d[1:]):.2f}, seam ratio {d[0] / np.median(d[1:]):.2f}")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "stream"
    for name in (SOURCES if which == "all" else [which]):
        save(render(ASSETS / SOURCES[name]), ROOT / f"assets/shimmer-{name}.gif")
