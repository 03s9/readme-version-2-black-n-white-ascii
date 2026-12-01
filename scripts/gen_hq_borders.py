#!/usr/bin/env python3
"""Build the botanical border sprites for docs/knights from the three source images in assets/src (gitignored).
usage: python scripts/gen_hq_borders.py   (needs pillow, numpy, opencv-python-headless)
Writes docs/knights/b/{paper-tex.jpg,burn-edge.png,rose1-6.png,leaf1-4.png,moss1-3.png}. tulip.svg/daisy.svg are hand-coded."""
import cv2, numpy as np
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "assets/src", ROOT / "docs/knights/b"
ENGR = SRC / "hand-drawn-illustration-roses-surrounding-sword_471526-9624.png"
BURN = SRC / "textura-de-papel-queimado-realista_23-2149119792.png"
MOSS = SRC / "moss-blog.jpg"
INK, CREAM = np.array([0x14, 0x18, 0x1f], float), np.array([0xb4, 0xab, 0x94], float)  # engraved clippings, aged a bit darker than #cfc6b0
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(7)

def save_png(a, name):  # a: HxWx4 uint8
    Image.fromarray(a, "RGBA").save(OUT / name, optimize=True)

def smooth_noise(h, w, scale, oct=4, seed=0):
    r = np.random.default_rng(seed); out = np.zeros((h, w), np.float32); amp = 1.0; tot = 0
    for o in range(oct):
        s = max(2, int(scale / 2 ** o)); g = r.random((h // s + 3, w // s + 3)).astype(np.float32)
        out += amp * cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)[:h, :w]; tot += amp; amp *= .55
    out /= tot; return (out - out.min()) / (out.max() - out.min())

# ---- paper texture + burnt edge --------------------------------------------------------------------------
b = cv2.imread(str(BURN)); h, w = b.shape[:2]
cv2.imwrite(str(OUT / "paper-tex.jpg"), b[0:240, 0:w], [cv2.IMWRITE_JPEG_QUALITY, 70])
# bottom torn edge: flood white background from bottom border -> transparent
reg = b[190:h].copy(); rh = reg.shape[0]
mask = np.zeros((rh + 2, w + 2), np.uint8)
white = reg.copy(); cv2.floodFill(white, mask, (5, rh - 2), (0, 255, 0), (12,) * 3, (12,) * 3, 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
bg = mask[1:-1, 1:-1] > 0
alpha = cv2.GaussianBlur((~bg).astype(np.float32), (0, 0), .8)
edge = np.dstack([cv2.cvtColor(reg, cv2.COLOR_BGR2RGB), (alpha * 255).astype(np.uint8)])
ys = np.where(alpha.max(1) > .05)[0]; edge = edge[: ys.max() + 2]
# keep only the last ~125 rows of material so the strip is a thin burnt rim
edge = edge[max(0, edge.shape[0] - 125):]
save_png(edge, "burn-edge.png")

# ---- engraving cutouts -----------------------------------------------------------------------------------
e = cv2.cvtColor(cv2.imread(str(ENGR)), cv2.COLOR_BGR2RGB); eh, ew = e.shape[:2]
def cut(cx, cy, r, name, seed, blade=True):
    R = int(r * 1.12); x0, y0 = max(0, cx - R), max(0, cy - R); x1, y1 = min(ew, cx + R), min(eh, cy + R)
    crop = e[y0:y1, x0:x1].copy(); ch, cw = crop.shape[:2]
    m = np.zeros((ch + 2, cw + 2), np.uint8); flood = crop.copy()
    # flood from every light border pixel
    for x in range(0, cw, 3):
        for y in (0, ch - 1):
            if crop[y, x].min() > 225 and not m[y + 1, x + 1]: cv2.floodFill(flood, m, (x, y), (0, 255, 0), (14,) * 3, (14,) * 3, 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    for y in range(0, ch, 3):
        for x in (0, cw - 1):
            if crop[y, x].min() > 225 and not m[y + 1, x + 1]: cv2.floodFill(flood, m, (x, y), (0, 255, 0), (14,) * 3, (14,) * 3, 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    fg = (m[1:-1, 1:-1] == 0).astype(np.float32)
    # irregular feathered circle
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32); dx, dy = xx - (cx - x0), yy - (cy - y0)
    n = smooth_noise(ch, cw, 14, 3, seed)
    rad = np.sqrt(dx * dx + dy * dy) / r
    circ = np.clip((1.04 + (n - .5) * .22 - rad) / .12, 0, 1)
    a = cv2.GaussianBlur(fg * circ, (0, 0), .8)
    if blade:  # never keep the dagger blade (x 270-315 column) unless the sprite is centred on it
        bl = (xx + x0 > 268) & (xx + x0 < 316) & (yy + y0 < 560) & (np.abs(dx) > r * .5)
        a[bl] = 0
    lum = crop.astype(np.float32).mean(2) / 255; t = np.clip((lum - .12) / .8, 0, 1)[..., None]
    rgb = INK + (CREAM - INK) * t ** .9
    rgb = rgb * (.9 + .1 * n[..., None])  # slight uneven aging
    out = np.dstack([rgb.clip(0, 255), a * 255]).astype(np.uint8)
    bb = np.where(a > .04); out = out[bb[0].min():bb[0].max() + 1, bb[1].min():bb[1].max() + 1]
    save_png(out, name)
for i, (x, y, r) in enumerate([(160, 282, 55), (90, 475, 55), (212, 520, 60), (425, 340, 62), (437, 515, 65), (215, 395, 62)], 1):
    cut(x, y, r, f"rose{i}.png", i)
for i, (x, y, r) in enumerate([(505, 400, 55), (95, 370, 45), (205, 610, 45), (400, 600, 50)], 1):
    cut(x, y, r, f"leaf{i}.png", 20 + i)

# ---- moss ------------------------------------------------------------------------------------------------
ph = cv2.cvtColor(cv2.imread(str(MOSS)), cv2.COLOR_BGR2RGB)
def moss(name, W, H, seed, corner=False):
    r = np.random.default_rng(seed); x0 = int(r.integers(0, 800 - W)); y0 = int(r.integers(0, 800 - H))
    crop = ph[y0:y0 + H, x0:x0 + W].astype(np.uint8)
    hsv = cv2.cvtColor(crop, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] *= .55; hsv[..., 2] *= .52
    col = cv2.cvtColor(hsv.clip(0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    n = smooth_noise(H, W, 40, 5, seed); n2 = smooth_noise(H, W, 9, 3, seed + 1)
    if corner:  # round clump (used for corners and on flowers)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2); dens = 1.3 - d * 1.15  # round clump
    else:       # dense along the bottom, fading upward and toward both ends
        up = yy / H; ends = np.minimum(xx, W - 1 - xx) / (W * .18)
        dens = up ** .9 * 1.15 * np.clip(ends, 0, 1) ** .6 - .1
    # blade fringe: photo detail edges make the top ragged
    detail = cv2.GaussianBlur(crop.mean(2).astype(np.float32), (0, 0), 1.2); detail = (detail - detail.min()) / (np.ptp(detail) + 1e-6)
    v = dens + (n - .5) * .55 + (n2 - .5) * .22 + (detail - .5) * .35
    a = np.clip((v - .35) / .12, 0, 1); a = cv2.GaussianBlur(a, (0, 0), .7)
    col = (col.astype(np.float32) * (.55 + .8 * detail[..., None])).clip(0, 255)  # darker crevices
    save_png(np.dstack([col, a * 255]).astype(np.uint8), name)
moss("moss1.png", 480, 150, 3); moss("moss2.png", 420, 130, 5); moss("moss3.png", 200, 200, 11, corner=True)
print("done", sum(p.stat().st_size for p in OUT.iterdir()) // 1024, "KB")
