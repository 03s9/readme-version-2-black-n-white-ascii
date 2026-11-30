"""GIF -> animated ASCII with glyph motion (flow advection, glyph shimmer, wind, sparkle).

Offline renderer + data exporter. The browser page (docs/cat-butterfly/) runs the SAME step
function in JS from docs/cat-butterfly/data.json, so both stay in sync.

  python scripts/ascii_cat_butterfly.py            # data.json + assets/cat-butterfly-ascii.{gif,mp4}
  python scripts/ascii_cat_butterfly.py --check    # print loop-seam / motion metrics only
"""
import argparse, base64, json, math, shutil, subprocess, sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets/src/cat-butterfly.gif"
OUT_GIF = ROOT / "assets/cat-butterfly-ascii.gif"
OUT_MP4 = ROOT / "assets/cat-butterfly-ascii.mp4"
DATA = ROOT / "docs/cat-butterfly/data.json"
FONT, FONT_BOLD_IDX = "/System/Library/Fonts/Menlo.ttc", 1

# config (cellSize 22 @ refScale = min(W,H)/1080)
BW = 1100                       # backing long edge
CHARS = " .:+*#%@"
BANDS, STAB, THR, EXPO, CON, GLOW = 16, 0.5, 0.07, 1.8, 1.15, 0.45
RESP = 1 - 0.85 * STAB
HYST = 2.5 * STAB / (BANDS - 1)
FLOW_K, WIND_AMP = 0.9, 0.7


def hash1(a):
    s = np.sin(a * 127.1 + 311.7) * 43758.5453
    return s - np.floor(s)


def load_frames():
    im = Image.open(SRC)
    out, delays = [], []
    for i in range(im.n_frames):
        im.seek(i)
        out.append(im.convert("RGB").copy())
        delays.append(im.info.get("duration", 50))
    return out, delays


def geometry(size):
    w, h = size
    H = round(BW * h / w)
    cell = max(round(22 * min(BW, H) / 1080), 4)
    return BW, H, cell, BW // cell, H // cell


def grid_rgb(frames, gw, gh):
    return np.stack([cv2.resize(np.asarray(f, np.float32) / 255, (gw, gh), interpolation=cv2.INTER_AREA) for f in frames])


def compute_flow(frames, gw, gh):
    """Farneback at 4x grid res, expressed in grid cells; flow[f] = motion f-1 -> f (f=0 wraps)."""
    g = [cv2.cvtColor(cv2.resize(np.asarray(f), (gw * 4, gh * 4), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY) for f in frames]
    n, out = len(g), []
    for f in range(n):
        fl = cv2.calcOpticalFlowFarneback(g[f - 1], g[f], None, 0.5, 3, 15, 3, 5, 1.2, 0)
        out.append(cv2.resize(fl, (gw, gh), interpolation=cv2.INTER_AREA) / 4)
    return np.stack(out).astype(np.float32)


def quant_flow(fl):
    return np.clip(np.round(fl * 16), -127, 127).astype(np.int8)


def build_atlas(cell):
    """Glyphs white on black, ink box = 86% of cell height (<=90% width), centred on own ink bounds."""
    def ink(font, ch):
        im = Image.new("L", (cell * 4, cell * 4), 0)
        ImageDraw.Draw(im).text((cell * 2, cell * 2), ch, font=font, fill=255, anchor="mm")
        return im, im.getbbox()
    best = 4
    for px in range(4, 40):
        font = ImageFont.truetype(FONT, px, index=FONT_BOLD_IDX)
        hs = [(b[3] - b[1], b[2] - b[0]) for _, b in (ink(font, c) for c in CHARS) if b]
        if max(h for h, _ in hs) <= cell * 0.86 and max(w for _, w in hs) <= cell * 0.9:
            best = px
    font = ImageFont.truetype(FONT, best, index=FONT_BOLD_IDX)
    atlas = np.zeros((len(CHARS), cell, cell), np.float32)
    for i, ch in enumerate(CHARS):
        im, b = ink(font, ch)
        if not b:
            continue
        crop = im.crop(b)
        ox, oy = (cell - crop.width) // 2, (cell - crop.height) // 2
        tile = Image.new("L", (cell, cell), 0)
        tile.paste(crop, (ox, oy))
        atlas[i] = np.asarray(tile, np.float32) / 255
    return atlas


def bilinear(img, mx, my):
    return cv2.remap(img, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


class Sim:
    def __init__(self, rgb, flow, motion=1.0):
        self.rgb, self.flow, self.motion, self.n = rgb, flow, motion, len(rgb)
        self.gh, self.gw = rgb.shape[1:3]
        self.xs, self.ys = np.meshgrid(np.arange(self.gw, dtype=np.float32), np.arange(self.gh, dtype=np.float32))
        self.ema = self.held = self.m = None

    def step(self, f):
        mo, rgb, fl = self.motion, self.rgb[f % self.n], self.flow[f % self.n]
        phase = 2 * math.pi * (f % self.n) / self.n
        mag = np.hypot(fl[..., 0], fl[..., 1])
        # 3. ambient wind on foliage (green, not moving)
        if mo:
            r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
            green = ((g > r * 1.1) & (g > b * 1.1) & (g > 0.18) & (mag < 0.5)).astype(np.float32)
            green = cv2.GaussianBlur(green, (0, 0), 1.0)
            lift = 1 - self.ys / self.gh
            dx = WIND_AMP * mo * lift * np.sin(self.ys * 0.55 + phase + 6.2832 * hash1(self.ys)) * green
            rgb = np.dstack([bilinear(rgb[..., c], self.xs + dx, self.ys) for c in range(3)])
        c = np.clip((rgb - 0.5) * CON + 0.5, 0, 1)
        tone = np.clip((c @ np.array([0.299, 0.587, 0.114], np.float32)) * EXPO, 0, 1)
        if self.ema is None:
            self.ema, self.m = tone.copy(), np.zeros_like(tone)
            self.held = np.floor(tone * (BANDS - 1)) / (BANDS - 1)
        # 1. flow advection: state drags along real movement
        pe, ph = self.ema, self.held
        if mo:
            mx, my = self.xs - fl[..., 0] * FLOW_K * mo, self.ys - fl[..., 1] * FLOW_K * mo
            pe, ph = bilinear(self.ema, mx, my), bilinear(self.held, np.round(mx), np.round(my))
        ema = pe + (tone - pe) * RESP
        want = np.floor(ema * (BANDS - 1)) / (BANDS - 1)
        held = np.where(np.abs(want - ph) > HYST, want, ph)
        # 2. glyph phase shimmer where things move
        mraw = np.clip(mag * 1.5, 0, 1)
        m = self.m + (mraw - self.m) * 0.6
        self.ema, self.held, self.m = ema, held, m
        band = np.round(held * (BANDS - 1))
        glyph = (band + np.floor(mo * (m * 3 + m * 4 * math.sin(phase)))).astype(int) % len(CHARS)
        lit = np.where(ema < THR, 0, ema ** GLOW)
        if mo:  # flower sparkle
            white = (ema > 0.85) & (rgb.min(-1) / np.maximum(rgb.max(-1), 1e-4) > 0.7)
            lit = lit * (1 + 0.25 * mo * np.sin(2 * phase + 6.2832 * hash1(self.xs * 7.3 + self.ys)) * white)
        ink = rgb / np.maximum(rgb.max(-1, keepdims=True), 1e-4) * np.clip(lit, 0, 1.25)[..., None]
        return glyph, np.clip(ink, 0, 1)


def paint(glyph, ink, atlas):
    gh, gw = glyph.shape
    cell = atlas.shape[1]
    tiles = atlas[glyph][..., None] * ink[:, :, None, None, :]          # gh,gw,c,c,3
    img = tiles.transpose(0, 2, 1, 3, 4).reshape(gh * cell, gw * cell, 3)
    return (img * 255 + 0.5).astype(np.uint8)


def render(rgb, flow, atlas, motion=1.0, loops=2):
    sim, out = Sim(rgb, flow, motion), []
    for L in range(loops):
        out = []
        for f in range(sim.n):
            out.append(paint(*sim.step(f), atlas))
    return out


def seam(frames):
    d = [np.abs(frames[i].astype(np.float32) - frames[i - 1].astype(np.float32)).mean() for i in range(len(frames))]
    return d[0], float(np.median(d[1:])), d


def write_gif(frames, delay_ms):
    h, w = frames[0].shape[:2]
    h -= h % 2; w -= w % 2
    fr = [f[:h, :w] for f in frames]
    mosaic = Image.fromarray(np.concatenate(fr[::4], axis=0))
    pal = mosaic.quantize(32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    ims = [Image.fromarray(f).quantize(palette=pal, dither=Image.Dither.NONE) for f in fr]
    ims[0].save(OUT_GIF, save_all=True, append_images=ims[1:], duration=delay_ms, loop=0, optimize=True, disposal=1)
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(1000 // delay_ms),
                        "-i", "-", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "20", str(OUT_MP4)],
                       input=b"".join(f.tobytes() for f in fr), check=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); ap.add_argument("--motion", type=float, default=1.0); a = ap.parse_args()
    frames, delays = load_frames()
    W, H, cell, gw, gh = geometry(frames[0].size)
    print(f"gif {frames[0].size} n={len(frames)} delay={set(delays)}ms | backing {W}x{H} cell={cell} grid={gw}x{gh}")
    rgb, flow = grid_rgb(frames, gw, gh), compute_flow(frames, gw, gh)
    flow = quant_flow(flow).astype(np.float32) / 16     # same values the browser gets
    atlas = build_atlas(cell)
    print(f"flow |mean|={np.hypot(flow[..., 0], flow[..., 1]).mean():.3f} cells  max={np.abs(flow).max():.2f}")
    plain = render(rgb, flow, atlas, motion=0.0)
    moving = render(rgb, flow, atlas, motion=a.motion)
    for name, fr in (("motion=0", plain), ("motion=1", moving)):
        s0, med, _ = seam(fr)
        print(f"{name}: seam diff {s0:.3f} vs median adjacent {med:.3f} (ratio {s0 / med:.2f}, want <= 1.5)")
    diff = np.mean([np.abs(a.astype(np.float32) - b.astype(np.float32)).mean() for a, b in zip(plain, moving)])
    print(f"motion=1 vs motion=0 mean abs diff {diff:.2f}/255")
    if a.check:
        return
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps({
        "gw": gw, "gh": gh, "n": len(frames), "delay": delays[0], "cell": cell, "W": W, "H": H,
        "rgb": base64.b64encode(np.round(rgb * 255).astype(np.uint8).tobytes()).decode(),
        "flow": base64.b64encode(quant_flow(flow * 1.0).tobytes()).decode()}))
    write_gif(moving, delays[0])
    for p in (OUT_GIF, OUT_MP4, DATA):
        if p.exists():
            print(p.relative_to(ROOT), f"{p.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
