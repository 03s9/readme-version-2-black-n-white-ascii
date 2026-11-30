"""ASCII knight GIFs (scanline reveal + data rain). Port of the WebGL2 spec in docs/ascii/.

Run: python3 scripts/gen_ascii_knight.py   (needs pillow + numpy)
Out: assets/ascii/knight-scan.gif, assets/ascii/knight-rain.gif
shortcut: Menlo regular (weight 500 n/a), macOS-only font path; swap FONT on Linux/CI.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "New-Assets and Test"
SOURCES = {  # name -> file; canvas aspect = source aspect (spec)
    "stream": "ascii-art-knight-data-stream-desktop-wallpaper-preview.jpg",
    "sword": "ascii-knight-sword-raise-art-desktop-wallpaper-preview.jpg",
    "portrait": "images.jpeg",
}
OUT = ROOT / "assets"
FONT = "/System/Library/Fonts/Menlo.ttc"
CHARS = " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
LEVELS, EXPOSURE, CONTRAST, STAB = 24, 1.1, 1.05, 0.6
LONG, OUT_SCALE = 1920, 800 / 1920  # internal backing long edge; GIF downscaled
FRAMES, FPS = 48, 16
PINK = np.array([0xFC, 0x3B, 0x7F]) / 255
CREAM = np.array([0xFE, 0xF1, 0xCF]) / 255


def build_atlas():
    """Calibrated ramp: 24 glyphs at evenly spaced ink coverage, gain-normalised."""
    font = ImageFont.truetype(FONT, 16)
    cov, atl = [], []
    for ch in CHARS:
        im = Image.new("L", (16, 16), 0)
        ImageDraw.Draw(im).text((8, 8), ch, font=font, fill=255, anchor="mm")
        a = np.asarray(im, np.float32) / 255
        cov.append(a.mean())
        atl.append(a)
    cov = np.array(cov)
    targets = np.linspace(0, cov.max(), LEVELS)
    pick = [int(np.argmin(abs(cov - t))) for t in targets]
    glyphs = [atl[i] for i in pick]
    # ink gain: lift so the densest glyph reads as ~white ink
    peak = max(g.max() for g in glyphs) or 1
    return np.stack(glyphs) / peak, pick


def load_source(path, W, H):
    im = Image.open(path).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2
    return np.asarray(im.crop((l, t, l + W, t + H)), np.float32) / 255


def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def delin(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.clip(c, 0, 1) ** (1 / 2.4) - 0.055)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def hash2(i, j, k=0):
    return (np.sin(i * 12.9898 + j * 78.233 + k * 37.719) * 43758.5453) % 1.0


def anim_scan(tt, gi, gj, rows, cols):
    """Scanline reveal: sweep down (show), hold, sweep down again (hide). Returns (vis, band)."""
    v = (gi + 0.5) / rows
    if tt < 0.45:
        f = tt / 0.45 * 1.1
        vis = 1 - smooth(f - 0.03, f, v)
    elif tt < 0.6:
        f, vis = 2, np.ones_like(v)
    else:
        f = (tt - 0.6) / 0.4 * 1.1
        vis = smooth(f - 0.03, f, v)
    band = 1 - smooth(0.0, 0.012, abs(v - f)) if f < 1.1 else np.zeros_like(v)
    return vis, band, np.zeros_like(v)


def anim_rain(tt, gi, gj, rows, cols):
    """Data rain: per-column streams falling over a dim knight. Returns (vis, band, head)."""
    phase, speed = hash2(gj, 1.0), 1 + (hash2(gj, 2.0) > 0.5)  # 1 or 2 laps per loop
    tail = 0.18 + 0.25 * hash2(gj, 3.0)
    y = (tt * speed + phase) % 1.0 * (1 + tail)  # head position in [0, 1+tail)
    v = (gi + 0.5) / rows
    d = y - v
    trail = np.where(d >= 0, np.exp(-d / (tail * 0.9)), 0)
    head = (abs(d) < 1.0 / rows).astype(np.float32)
    return np.clip(0.28 + 0.9 * trail, 0, 1), np.zeros_like(v), head


def render(path, mode):
    glyphs, _ = build_atlas()
    sw, sh = Image.open(path).size
    k = LONG / max(sw, sh)
    W, H = round(sw * k), round(sh * k)
    OUT_W, OUT_H = round(W * OUT_SCALE), round(H * OUT_SCALE)
    src = load_source(path, W, H)
    refscale = min(W, H) / 1080
    cw = max(7 * refscale, 3)
    ch = max(cw * 1.9, 3)
    cols, rows = int(W // cw), int(H // ch)
    # box-reduce per cell
    small = Image.fromarray((src * 255).astype(np.uint8)).resize((cols, rows), Image.BOX)
    cell_rgb = np.asarray(small, np.float32) / 255
    rgb_lin = lin(cell_rgb)
    lum = rgb_lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum = np.clip((delin(lum) - 0.5) * CONTRAST + 0.5, 0, 1)
    lum = np.clip(lum * EXPOSURE, 0, 1)
    gi, gj = np.meshgrid(np.arange(rows), np.arange(cols), indexing="ij")
    # pixel -> cell / atlas lookups (GL origin bottom-left in the shader; here top-left, grid anchored top)
    px, py = np.meshgrid(np.arange(W), np.arange(H))
    ci, cj = np.minimum((py / ch).astype(int), rows - 1), np.minimum((px / cw).astype(int), cols - 1)
    ax = np.clip(((px / cw - np.floor(px / cw)) * 16).astype(int), 0, 15)
    ay = np.clip(((py / ch - np.floor(py / ch)) * 16).astype(int), 0, 15)
    fn = anim_scan if mode == "scan" else anim_rain
    ema = held = None
    frames = []
    for n in range(FRAMES + 6):  # 6 warm-up frames (reset + settle), dropped below
        tt = (n - 6) / FRAMES if n >= 6 else 0.0
        vis, band, head = fn(tt % 1.0, gi, gj, rows, cols)
        l = np.clip(lum * vis + band * 0.9, 0, 1)
        l = np.where(head > 0, np.maximum(l, 0.95), l)
        ema = l if ema is None else ema + (l - ema) * (1 - 0.85 * STAB)
        want = np.floor(ema * (LEVELS - 1) + 0.5) / (LEVELS - 1)
        if held is None:
            held = want
        else:
            held = np.where(abs(want - held) > 2.5 * STAB / (LEVELS - 1), want, held)
        if n < 6:
            continue
        idx = np.clip((held * (LEVELS - 1) + 0.5).astype(int), 0, LEVELS - 1)
        if mode == "rain":  # stream heads flicker through random glyphs
            idx = np.where(head > 0, 8 + (hash2(gi, gj, n) * (LEVELS - 8)).astype(int), idx)
        ink = glyphs[idx[ci, cj], ay, ax][..., None] ** 0.6
        col = np.clip(cell_rgb / np.maximum(cell_rgb.max(-1, keepdims=True), 0.2), 0, 1)  # hue only; glyph density carries luma
        col = np.ones_like(col)  # black & white: white ink on black paper
        tint = np.zeros_like(band)[..., None]
        img = ink * col[ci, cj]
        frames.append(Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((OUT_W, OUT_H), Image.LANCZOS))
    return frames


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, f in SOURCES.items():
        fr = render(ASSETS / f, "rain")
        dst = OUT / f"rain-{name}.gif"
        fr[0].save(dst, save_all=True, append_images=fr[1:], duration=round(1000 / FPS), loop=0, optimize=True)
        print(name, len(fr), "frames", dst.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
