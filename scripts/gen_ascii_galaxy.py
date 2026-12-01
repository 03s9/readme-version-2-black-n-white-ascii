"""Particle-field galaxy video -> continuous, looping ASCII spiral GIF (density spec, calibrated 70-char ramp).

The clip is not a seamless loop, so the tail is cross-faded into the head in SOURCE space (1 s) before
the ASCII pass; the EMA/held-glyph state (stability STAB) runs two passes and keeps the second.

Run: python3 scripts/gen_ascii_galaxy.py <clip.mp4>   (needs ffmpeg, pillow, numpy)
Out: assets/likings-galaxy.gif
"""
import subprocess
import sys

import numpy as np
from PIL import Image

from gen_ascii_knight import CONTRAST, EXPOSURE, LEVELS, ROOT, STAB, build_atlas, delin, lin

W, H, FPS, FADE, COLORS = 1100, 622, 15, 15, 32
BLACK = 0.16
CURVE = 1.9   # tone curve: arms pop out of the dust haze


def frames(clip):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-vf", f"fps={FPS},scale={round(W * 1.35)}:{round(H * 1.35)},crop={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32) / 255


def loop(fr):
    n = len(fr) - FADE
    out = fr[:n].copy()
    for i in range(FADE):                       # head = tail fading into the original head
        w = (i + 1) / (FADE + 1)
        out[i] = fr[n + i] * (1 - w) + fr[i] * w
    return out


def main(clip):
    glyphs, _ = build_atlas()
    src = loop(frames(clip))
    gain = float(np.clip(0.95 / max(np.percentile(src, 99.9), 1e-3), 1, 3))   # dim clip: lift peak to ~white
    ref = min(W, H) / 1080
    cw, ch = max(7 * ref, 3), max(7 * ref * 1.9, 3)
    cols, rows = int(W // cw), int(H // ch)
    px, py = np.meshgrid(np.arange(W), np.arange(H))
    ci, cj = np.minimum((py / ch).astype(int), rows - 1), np.minimum((px / cw).astype(int), cols - 1)
    ax = np.clip(((px / cw - np.floor(px / cw)) * 16).astype(int), 0, 15)
    ay = np.clip(((py / ch - np.floor(py / ch)) * 16).astype(int), 0, 15)
    ema = held = None
    out = []
    for n in range(2 * len(src)):
        im = np.clip((src[n % len(src)] * gain - BLACK) / (1 - BLACK), 0, 1) ** CURVE   # paper stays black: drop the clip's dim background
        small = np.asarray(Image.fromarray((im * 255).astype(np.uint8)).resize((cols, rows), Image.BOX), np.float32) / 255
        lum = lin(small) @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        lum = np.clip(np.clip((delin(lum) - 0.5) * CONTRAST + 0.5, 0, 1) * EXPOSURE, 0, 1)
        ema = lum if ema is None else ema + (lum - ema) * (1 - 0.85 * STAB)
        want = np.floor(ema * (LEVELS - 1) + 0.5) / (LEVELS - 1)
        held = want if held is None else np.where(abs(want - held) > 2.5 * STAB / (LEVELS - 1), want, held)
        if n < len(src):
            continue
        idx = np.clip((held * (LEVELS - 1) + 0.5).astype(int), 0, LEVELS - 1)
        ink = glyphs[idx[ci, cj], ay, ax][..., None] ** 0.6
        out.append((np.clip(ink, 0, 1).repeat(3, -1) * 255).astype(np.uint8))   # clip is grey: white ink
    pal = Image.fromarray(np.concatenate(out[::6], 0)).quantize(COLORS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    ims = [Image.fromarray(f).quantize(palette=pal, dither=Image.Dither.NONE) for f in out]
    dst = ROOT / "assets/likings-galaxy.gif"
    ims[0].save(dst, save_all=True, append_images=ims[1:], duration=round(1000 / FPS), loop=0, optimize=True, disposal=1)
    d = [np.abs(out[i].astype(np.float32) - out[i - 1].astype(np.float32)).mean() for i in range(len(out))]
    print(dst.name, f"{W}x{H}", len(out), "frames", f"{dst.stat().st_size / 1e6:.2f} MB", f"grid {cols}x{rows}", f"gain {gain:.2f}", f"seam ratio {d[0] / np.median(d[1:]):.2f}")


if __name__ == "__main__":
    main(sys.argv[1])
