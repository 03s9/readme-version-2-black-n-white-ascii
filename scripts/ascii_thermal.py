"""Knight -> "Thermal glow" ASCII (blocks, 4px cells, stability 0) with liquid plasma-style motion.

Follows the glow-ASCII spec (tone bands -> glyph cycle '░▒▓█', Thermal palette indexed by tone,
lit = tone^0.3) and adds a loop-safe liquid warp of the SOURCE (waves + swirl + breathing),
which is where the plasma look comes from. Stability 0 => pure per-frame function.

  python scripts/ascii_thermal.py [stream|sword|portrait|all] [--still]
"""
import argparse, math, shutil, subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "New-Assets and Test"
STILL = Path("/private/tmp/claude-501/-Users-03s9-03s9-profile/5ddd886f-5182-45c3-a134-ad31a0a501f6/scratchpad")  # shortcut: --still debug output, dev machine only
SOURCES = {"stream": "ascii-art-knight-data-stream-desktop-wallpaper-preview.jpg",
           "sword": "ascii-knight-sword-raise-art-desktop-wallpaper-preview.jpg",
           "portrait": "images.jpeg"}
FONT, BOLD = "/System/Library/Fonts/Menlo.ttc", 1
CHARS, GLYPHS, BANDS = "░▒▓█", 4, 15
PAL = np.array([[0x08, 0x01, 0x0F], [0x3B, 0x07, 0x64], [0xE1, 0x1D, 0x48], [0xF5, 0x9E, 0x0B], [0xFE, 0xF0, 0x8A]], np.float32) / 255
BW, N, FPS = 800, 48, 20        # backing long edge (fill mode: container 800px), frames, fps


def atlas(cell, ss=16):
    """Glyphs rasterised large, ink box fitted to 86% of cell height, then box-reduced to the cell."""
    S = cell * ss
    out = np.zeros((GLYPHS, cell, cell), np.float32)
    best = 4
    for px in range(4, 12 * ss):
        f = ImageFont.truetype(FONT, px, index=BOLD)
        hs = []
        for ch in CHARS:
            im = Image.new("L", (S * 2, S * 2), 0)
            ImageDraw.Draw(im).text((S, S), ch, font=f, fill=255, anchor="mm")
            b = im.getbbox()
            hs.append((b[3] - b[1], b[2] - b[0]) if b else (0, 0))
        if max(h for h, _ in hs) <= S * 0.86 and max(w for _, w in hs) <= S * 0.9:
            best = px
        elif px > best + 4 * ss:
            break
    f = ImageFont.truetype(FONT, best, index=BOLD)
    for i, ch in enumerate(CHARS):
        im = Image.new("L", (S * 2, S * 2), 0)
        ImageDraw.Draw(im).text((S, S), ch, font=f, fill=255, anchor="mm")
        b = im.getbbox()
        tile = Image.new("L", (S, S), 0)
        c = im.crop(b)
        tile.paste(c, ((S - c.width) // 2, (S - c.height) // 2))
        out[i] = cv2.resize(np.asarray(tile, np.float32) / 255, (cell, cell), interpolation=cv2.INTER_AREA)
    return out


def load(path):
    im = Image.open(path).convert("RGB")
    H = round(BW * im.height / im.width)
    a = np.asarray(im.resize((BW, H), Image.LANCZOS), np.float32) / 255
    g = a @ np.array([.299, .587, .114], np.float32)
    gain = float(np.clip(0.85 / max(np.percentile(g, 97), 1e-3), 1, 4))   # dark sources: lift so tones reach the palette top
    return np.clip(a * gain, 0, 1) ** 0.5     # shadow lift (exposure) so the dark body reaches the purple/crimson bands


def warp(img, f):
    H, W = img.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v, ar, ph = xx / W, yy / H, W / H, 2 * math.pi * f / N
    tp = 2 * math.pi
    dx = .016 * (np.sin(tp * (1.7 * v + .6 * u) + ph + 1.3) + .6 * np.sin(tp * (3.1 * v - 1.2 * u) - 2 * ph + .4))
    dy = .016 * ar * (np.sin(tp * (1.3 * u - .8 * v) + ph + 2.1) + .6 * np.sin(tp * (2.7 * u + 1.5 * v) + 2 * ph + 5.0))
    cx, cy = (u - .5) * ar, v - .5
    r = np.hypot(cx, cy)
    th = .35 * np.exp(-(r / .4) ** 2) * math.sin(ph)                 # swirl around the middle
    sx, sy = cx * np.cos(th) - cy * np.sin(th), cx * np.sin(th) + cy * np.cos(th)
    k = 1 + .04 * math.sin(ph + 1.0)                                 # breathing
    mu, mv = (sx / k / ar + .5) + dx, (sy / k + .5) + dy
    return cv2.remap(img, (mu * W).astype(np.float32), (mv * H).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def frame(img, at, cell):
    H, W = img.shape[:2]
    gw, gh = math.ceil(W / cell), math.ceil(H / cell)
    pad = cv2.copyMakeBorder(img, 0, gh * cell - H, 0, gw * cell - W, cv2.BORDER_REPLICATE)
    c = cv2.resize(pad, (gw, gh), interpolation=cv2.INTER_AREA)              # box-reduce per cell
    c = np.clip((c - .5) * 1.19 + .5 + .03, 0, 1)
    grey = c @ np.array([.299, .587, .114], np.float32)
    tone = np.clip(np.power(grey, 1.05) * 1.1, 0, 1)
    glyph = np.floor(tone * (BANDS - 1)).astype(int) % GLYPHS
    lit = np.power(tone, .3)
    ink = PAL[np.minimum(np.floor(tone * 5).astype(int), 4)] * lit[..., None]
    tiles = at[glyph][..., None] * ink[:, :, None, None, :]
    out = tiles.transpose(0, 2, 1, 3, 4).reshape(gh * cell, gw * cell, 3)[:H, :W]
    return (out * 255 + .5).astype(np.uint8)


def export(name, still):
    src = load(SRC / SOURCES[name])
    H, W = src.shape[:2]
    cell = max(round(4 * min(W, H) / 1080), 4)
    at = atlas(cell)
    frames = [frame(warp(src, f), at, cell) for f in ([N // 4] if still else range(N))]
    print(name, f"{W}x{H}", f"cell={cell}", f"grid={math.ceil(W / cell)}x{math.ceil(H / cell)}", len(frames), "frames")
    if still:
        Image.fromarray(frames[0]).save(STILL / f"{name}.png")
        return frames
    h, w = (H // 2) * 2, (W // 2) * 2
    fr = [f[:h, :w] for f in frames]
    pal = Image.fromarray(np.concatenate(fr[::6], 0)).quantize(64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    ims = [Image.fromarray(f).quantize(palette=pal, dither=Image.Dither.NONE) for f in fr]
    gif = ROOT / f"assets/thermal-{name}.gif"
    ims[0].save(gif, save_all=True, append_images=ims[1:], duration=1000 // FPS, loop=0, optimize=True, disposal=1)
    mp4 = ROOT / f"assets/thermal-{name}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "18", str(mp4)], input=b"".join(f.tobytes() for f in fr), check=True)
    d = [np.abs(fr[i].astype(np.float32) - fr[i - 1].astype(np.float32)).mean() for i in range(N)]
    print(f"  {gif.name} {gif.stat().st_size / 1e6:.2f} MB, {mp4.name} {mp4.stat().st_size / 1e6:.2f} MB, seam ratio {d[0] / np.median(d[1:]):.2f}")
    return frames


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("which", nargs="?", default="stream"); ap.add_argument("--still", action="store_true"); a = ap.parse_args()
    for n in (SOURCES if a.which == "all" else [a.which]):
        export(n, a.still)
