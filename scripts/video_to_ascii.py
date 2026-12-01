#!/usr/bin/env python3
"""Video -> compact ASCII animation data (JSON) for the web.

Density spec: box-reduce each cell, linear-light luma, auto-levels, 24 tone levels, glyphs picked from the
70-char ramp CALIBRATED by measured ink coverage, temporal stability (EMA + held level with hysteresis).
Output stores per-frame tone LEVELS (1 byte/cell) plus one static tint class per cell; the page maps levels
to the calibrated ramp and draws them on a canvas.

  python3 scripts/video_to_ascii.py clip.mp4 --cols 130 --out docs/knights/v1.json
  python3 scripts/video_to_ascii.py --pin 46e6fae94cbad6beda56f528996d45ef --cols 130 --out docs/knights/v1.json
  python3 scripts/video_to_ascii.py "https://host/x.m3u8" --cols 96 --out out.json      # anything ffmpeg can open

Needs: ffmpeg/ffprobe on PATH, pillow, numpy.
shortcut: static tint per cell (mean colour), not per frame; raise --cols/--fps for detail at the cost of file size.
"""
import argparse, base64, json, math, subprocess, sys, tempfile, urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

CHARS = " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
FONT = "/System/Library/Fonts/Menlo.ttc"
CELL_ASPECT = 1.9


def pin_url(h: str) -> str:
    """Pinterest HLS masters in Downloads are named <hash>.m3u8; the public CDN also serves <hash>_720w.mp4."""
    return f"https://v1.pinimg.com/videos/iht/expMp4/{h[0:2]}/{h[2:4]}/{h[4:6]}/{h}_720w.mp4"


def probe(src: str):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", src],
                         capture_output=True, text=True, check=True).stdout.strip().split(",")
    return int(out[0]), int(out[1])


def calibrated_ramp(levels: int, font_path: str) -> str:
    """Pick `levels` glyphs whose ink coverage sits at evenly spaced tone levels (raw charset order is not monotone)."""
    try:
        font = ImageFont.truetype(font_path, 16, index=0)
    except OSError:
        sys.exit(f"font not found: {font_path} (pass --font /path/to/monospace.ttf)")
    cov = []
    for ch in CHARS:
        im = Image.new("L", (16, 16), 0)
        ImageDraw.Draw(im).text((8, 8), ch, font=font, fill=255, anchor="mm")
        cov.append(np.asarray(im, np.float32).mean() / 255)
    cov = np.array(cov)
    pick = [int(np.argmin(abs(cov - t))) for t in np.linspace(0, cov.max(), levels)]
    return "".join(CHARS[i] for i in pick)


def read_frames(src: str, cols: int, rows: int, fps: int, max_sec: float) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-t", str(max_sec), "-vf", f"fps={fps},scale={cols}:{rows}:flags=area",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, rows, cols, 3).astype(np.float32) / 255      # box-reduce done by ffmpeg `area`


def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def delin(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)


def tone_levels(fr: np.ndarray, levels: int, stab: float, lo_p: float, hi_p: float, gamma: float, contrast: float) -> np.ndarray:
    lum = lin(fr) @ np.array([0.2126, 0.7152, 0.0722], np.float32)          # linear-light luma
    g = delin(lum)
    lo, hi = np.percentile(g, lo_p), np.percentile(g, hi_p)                 # auto-levels over the whole clip (one curve, no pumping)
    g = np.clip((g - lo) / max(hi - lo, 1e-3), 0, 1) ** gamma
    g = np.clip((g - 0.5) * contrast + 0.5, 0, 1)
    out = np.empty(g.shape, np.uint8)
    ema = held = None
    resp, thr = 1 - 0.85 * stab, 2.5 * stab / (levels - 1)
    for i, f in enumerate(g):
        ema = f if ema is None else ema + (f - ema) * resp
        want = np.floor(ema * (levels - 1) + 0.5) / (levels - 1)
        held = want if held is None else np.where(abs(want - held) > thr, want, held)
        out[i] = np.round(held * (levels - 1)).astype(np.uint8)
    return out


def tint_classes(fr: np.ndarray) -> np.ndarray:
    """Static per-cell hue class: mean colour (luma-weighted) normalised to full value, 4 levels per channel (0..63)."""
    w = fr.max(-1, keepdims=True) + 1e-3
    m = (fr * w).sum(0) / w.sum(0)
    m = m / np.maximum(m.max(-1, keepdims=True), 1e-3)
    q = np.clip((m * 4).astype(int), 0, 3)
    return (q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="file, URL or .m3u8 that ffmpeg can open")
    ap.add_argument("--pin", help="Pinterest video hash (the m3u8 file name without extension)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cols", type=int, default=120)
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--max-sec", type=float, default=8)
    ap.add_argument("--levels", type=int, default=24)
    ap.add_argument("--stability", type=float, default=0.6)
    ap.add_argument("--black", type=float, default=2, help="percentile mapped to black")
    ap.add_argument("--white", type=float, default=99.5, help="percentile mapped to white")
    ap.add_argument("--gamma", type=float, default=0.8, help="<1 lifts shadows (dark footage)")
    ap.add_argument("--contrast", type=float, default=1.1)
    ap.add_argument("--font", default=FONT)
    a = ap.parse_args()
    src = pin_url(a.pin) if a.pin else a.input
    if not src:
        ap.error("give an input or --pin")
    w, h = probe(src)
    rows = round(a.cols * h / w / CELL_ASPECT)
    fr = read_frames(src, a.cols, rows, a.fps, a.max_sec)
    lv = tone_levels(fr, a.levels, a.stability, a.black, a.white, a.gamma, a.contrast)
    data = {"cols": a.cols, "rows": rows, "fps": a.fps, "n": len(fr), "levels": a.levels, "ramp": calibrated_ramp(a.levels, a.font),
            "aspect": CELL_ASPECT, "tint": base64.b64encode(tint_classes(fr).tobytes()).decode(),
            "frames": base64.b64encode(lv.tobytes()).decode()}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(data, separators=(",", ":")))
    print(f"{a.out}: {a.cols}x{rows} cells, {len(fr)} frames @ {a.fps} fps, {Path(a.out).stat().st_size / 1e3:.0f} KB, ramp {data['ramp']!r}")


if __name__ == "__main__":
    main()
